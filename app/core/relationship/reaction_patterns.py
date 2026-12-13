"""Weak style evidence from distinct surviving replies, never a permission grant."""
from collections import Counter
from datetime import timedelta
import json
import re
from types import SimpleNamespace

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.relationship import humor_style, intimacy_pacing
from app.core.relationship.reaction_targets import counts
from app.core.touch import gesture_preferences
from app.core.touch.conversation_gestures import gesture_choices, requests_physical_space

# Read both the clicks and any contrary feedback in one bounded snapshot. Click times
# aren't stored, so recency always refers to the original message.
_READ = """
SELECT role, content, gestures, reactions, session_id FROM messages
WHERE created_at BETWEEN ? AND ?
AND substr(session_id, 1, instr(session_id, ':') - 1) = ?
AND session_id NOT LIKE '%:noremember' AND session_id != ?
AND role IN ('user', 'assistant')
ORDER BY created_at DESC, id DESC LIMIT 400
"""
_PLAY = re.compile(r"(?:^|[.!?] )(?:please |could you |can you )?"
                   r"(?:make me laugh|tell me (?:a |another )?joke|give me (?:a |your )?"
                   r"(?:funny|silly|playful)|say something (?:funny|silly)|"
                   r"(?:you can |go ahead and )?tease me|make (?:a )?joke)\b")
_QUALIFIER = re.compile(r"\b(?:if|don't|do not|not|never|stop|no|without|instead|except|"
                        r"serious|please avoid|asked|said|imagine|pretend|script|story)\b")
_LIMIT = re.compile(r"\b(?:stop|no more|no|don't|do not|never|hate|dislike|avoid|"
                    r"didn't|wasn't|not|too much|rather you didn't)\b")
_STYLE = re.compile(r"\b(?:jokes?|teas\w*|puns?|wordplay|roast\w*|laugh\w*|funny|"
                    r"humou?r|kidding|poking fun)\b")
_LABELS = {"pun": "a little wordplay", "absurdist": "a silly unexpected twist",
           "playful_roast": "a gentle tease", "self_deprecating": "a joke at your own expense"}


_REASON = re.compile(
    r"(?:actually,? |i mean,? )?(?:it was (?:the )?(.+) that made me laugh|"
    r"i laughed (?:at |because i (?:liked|loved|enjoyed) )(?:the )?(.+?))[.!]?"
)


def _laugh_reason(words):
    match = _REASON.fullmatch(words.strip())
    if not match:
        return None
    subject = match[1] or match[2]
    # Even an unclassified explicit explanation weakens the style inference.
    if subject in {"teasing", "tease", "gentle teasing"}:
        return "playful_roast"
    if subject in {"pun", "puns", "wordplay"}:
        return "pun"
    return ""


def style_of(row, kind):
    """Credit a single action alone or a single identifiable written register."""
    try:
        gestures = json.loads(row.gestures or "[]")
    except (ValueError, TypeError):
        return ""
    if not isinstance(gestures, list):
        return ""
    if gestures:
        if (row.content.strip() or len(gestures) != 1 or not isinstance(gestures[0], dict)
                or kind not in {"heart", "hug"}):
            return ""
        action = gestures[0].get("kind")
        return action if action in ("hug", "high_five", "head_pat") else ""
    if kind != "laugh" or len(row.content) > 240 or "?" in row.content:
        return ""
    styles = humor_style.classify_turn_humor(row.content, None)
    return styles[0] if len(styles) == 1 else ""


def reaction_fit(db, key, text, agent):
    """Only enter on a fresh invitation. A click can't create one."""
    owner, sep, session = key.partition(":")
    if not owner or not sep or not session or key.endswith(":noremember"):
        return None
    line = " ".join(unquoted_text(text).lower().split())
    if not line or len(line) > 200 or _QUALIFIER.search(line) or requests_physical_space(text):
        return None
    choice = gesture_choices(text)
    if choice:
        if not getattr(agent, "affection_style_enabled", True):
            return None
        allowed = choice
        if gesture_preferences.waiting_kinds(db, key, text) & allowed:
            return None
    elif _PLAY.search(line) and getattr(agent, "humor_style_enabled", True):
        if re.search(r"\b(?:pun[s]?|wordplay|knock.knock|one.liner|riddle[s]?)\b", line):
            return None
        allowed = set(_LABELS)
        if "tease me" not in line:
            allowed.discard("playful_roast")
    else:
        return None
    ceiling = getattr(agent, "intimacy_ceiling", 0.7)
    if intimacy_pacing.ceiling_band(ceiling) == intimacy_pacing.BAND_RESERVED:
        return None
    now = timephrase.utcnow()
    rows = db.execute_fetchall(_READ, ((now - timedelta(days=14)).isoformat(), now.isoformat(),
                                      owner, owner + ":"))
    support = Counter()
    revised = False
    # Newest first. Only the immediately following explanation (or a
    # contiguous correction) can disqualify an otherwise eligible laugh.
    explanation = None
    for role, content, gestures, reactions, session_id in rows:
        if role == "user":
            words = unquoted_text(content).lower()
            reason = _laugh_reason(words)
            if reason is None:
                explanation = None
            elif not explanation or explanation[0] != session_id:
                explanation = (session_id, reason)
            if not choice and not revised:
                if re.fullmatch(r"(?:actually,? )?(?:puns are (?:fine|okay|welcome) again|"
                                r"i like puns again)[.!]?", words):
                    revised = True
                elif re.fullmatch(r"(?:no more puns|stop teasing me|no more teasing)"
                                  r"(?:,? please)?[.!]?", words):
                    limit = "puns. Skip wordplay." if "puns" in words else "teasing. Be kind."
                    return PracticalAnswer("They explicitly asked to stop " + limit)
            if revised and re.fullmatch(r"no more puns(?:,? please)?[.!]?", words):
                continue
            if _LIMIT.search(words) and (
                (_STYLE.search(words) and not choice)
                or (choice and re.search(r"\b(?:touch|hugs?|high fives?|head pats?)\b", words))
            ):
                return None
            continue
        feedback, explanation = explanation, None
        if not reactions:
            continue
        row = SimpleNamespace(content=content, gestures=gestures, reactions=reactions)
        clicks = counts(row)
        if len(clicks) == 1 and (style := style_of(row, next(iter(clicks)))) in allowed:
            if ("laugh" in clicks and feedback and feedback[0] == session_id
                    and feedback[1] != style):
                continue
            support[style] += 1
    winners = [style for style, n in support.items() if n >= 2]
    if len(winners) != 1:
        return None
    style = winners[0]
    option = "a " + style.replace("_", " ") if choice else _LABELS[style]
    if style == "playful_roast":
        return PracticalAnswer(
            "An optional idea is a gentle tease about the situation. You're on their team. "
            "Give the obstacle or the opponent an absurdly grand imaginary title. "
            "Keep the person you're talking to entirely out of the punchline. "
            "Write just one warm sentence about the formidable challenge. Stop there."
        )
    if style == "pun":
        return PracticalAnswer(
            "An optional idea is a little wordplay. Try one very short pun if it fits. "
            "Pick a word from their topic with two meanings and land on the second meaning. "
            "Keep it to the punchline. No explanation."
        )
    return PracticalAnswer(
        f"An optional idea for their invitation is {option}. Similar replies drew warm "
        "reactions more than once. That's a weak clue about style only. Use your judgment. "
        "Stay within what they invite now. Keep the feedback private. "
        "No invented history."
    )
