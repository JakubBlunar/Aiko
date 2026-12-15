"""Use the existing reply read for an open invitation to make a connection."""
import json
import re

from app.core.conversation.implicit_need import MODE_NEUTRAL, classify, unquoted_text
from app.core.conversation.perspective_sources import terms
from app.core.infra import timephrase
from app.core.memory.recalled_report import REPORT_HEADER
from app.core.services.history_metadata import strip_history_age_prefix


GUIDANCE = (
    "Choose what the resemblance brings to mind. You can play with a fresh comparison or "
    "recall a particular detail from the earlier conversation. The speaker and the people "
    "in that account determine who experienced it. A resemblance is enough for an image. "
    "An image alone cannot supply an episode from your life. Keep the connection brief "
    "and leave room for their story."
)
CONTRACT = (
    'Return a JSON object with source (number) and image (string or null). Pick the '
    'number of an earlier account worth bringing up, or 0. For image, invent a vivid '
    'comparison that fits the current turn. Write just the thing it resembles, in '
    'a few words. Keep personal experiences in the sourced part. Either part may stand alone.'
)
OBSERVATION = (
    "They volunteered a detail. Stay with what caught their attention. Choose freely whether "
    "a particular earlier account adds something here. The same object alone needn't bring "
    "back its story. You can simply enjoy the present detail, or picture a fresh comparison. "
    "Keep the earlier speaker and participants with a memory. An invented image is yours "
    "to imagine in this moment."
)
OBSERVATION_CONTRACT = (
    "Return a JSON object with source (number) and image (string or null). Choose an earlier "
    "account only if its detail fits and still holds after later corrections, otherwise 0. "
    "For image, invent "
    "a vivid comparison with the same shape, sound or movement. Write just the thing it "
    "resembles in a few words. Either part may stand alone."
)
FRESH_IMAGE = (
    "Return a JSON object with one field, image. What does the detail suggest to your "
    "imagination? Give a fresh comparison in a few words. Just name the thing it resembles. "
    "Keep it playful if you like. Use null if you would simply acknowledge the observation."
)
_SEQUENCE = re.compile(r"\b(?:one|two|three|four)\b[^.!?]{2,45}\bthen "
                       r"(?:one|two|three|another)\b", re.I)
_PERCEPTION = re.compile(
    r"\b(?:shaped|looked|sounded|looks|sounds) like (?:a|an|two|three)\b", re.I)
_SCENE = re.compile(r"^(?:there(?:['’]s| (?:is|was|were|are))|"
                    r"I (?:just )?(?:noticed|spotted|caught sight of))\b", re.I)
_PARTICIPANT_CHANGE = re.compile(
    r"\b(?:(?:it|that) (?:was not|wasn['’]t) (?:you|us|me)|"
    r"(?:you|we) (?:were not|weren['’]t) (?:with|there|at)|"
    r"(?:you|we) (?:did not|didn['’]t) (?:come|go|join|see|hear))\b", re.I)
_RETRACTION = re.compile(
    r"\b(?:I (?:was mistaken|got (?:it|that|(?:the|that) [\w ]{1,35}) wrong|"
    r"take (?:it|that) back)|(?:that|it) (?:wasn['’]t true|never happened)|"
    r"forget (?:what I (?:just )?said|that story))\b", re.I)
_TASK_OR_PIVOT = re.compile(
    r"(?:^|[.!;]\s*)(?:please |could you|can you|tell me|help me|show me|remind me|"
    r"explain|translate|write|let['’]s|anyway|actually)\b|"
    r"\b(?:I need|I have to|I wish|I hope|can't|didn't|don['’]t|stop|instead)\b", re.I)


def retracts(text):
    return bool(_RETRACTION.search(unquoted_text(text)))


def _retracted(turns):
    latest = next((m["content"] for m in reversed(turns)
                   if m["role"] == "user" and isinstance(m.get("content"), str)), "")
    return retracts(latest)


def quiet_observation(text):
    """A brief neutral observation, with no task or change of subject taking priority."""
    plain = unquoted_text(text or "")
    if (not 4 <= len(plain.split()) <= 45 or re.search(r"[?\n]|[.!;]\s+\S", plain)
            or _TASK_OR_PIVOT.search(plain)):
        return ""
    return plain


def volunteered_observation(text, history, region):
    """Reserve this reading for a short observation already holding the floor."""
    plain = quiet_observation(text)
    patterned = _PERCEPTION.search(plain) or _SEQUENCE.search(plain)
    if not (patterned or _SCENE.match(plain)) or classify(plain).mode != MODE_NEUTRAL:
        return False
    if patterned:
        return True
    turns = [{"role": m.role, "content": m.content} for m in history[-12:]]
    return _retracted(turns) or bool(observation_accounts(accounts(turns, region), plain, []))


def observation_accounts(sources, text, recent_assistant):
    # A single shared object often retrieves a quite different episode. Require
    # a second detail before offering an old account on our own initiative.
    stop = {"noticed", "spotted", "heard", "saw", "looked", "sound", "shaped", "named",
            "called", "then", "three", "four", "little", "just"}
    focus = terms(text) - stop
    sequence = _SEQUENCE.search(text)
    feature = terms(text[sequence.start():]) - stop if sequence else focus
    recent = [line.casefold() for line in recent_assistant]
    return [(role, words) for role, words in sources
            if len(focus & terms(words)) >= 2
            and feature & terms(words)
            and not any(_tell(role, words).casefold() in line for line in recent)]


def observation_input(turns, system, latest):
    # A directly withdrawn account can still be visible in chat. Use the
    # existing imagination-only reading for the next standalone observation.
    if _retracted(turns):
        return [], [], latest
    recent = [strip_history_age_prefix(m["content"]) for m in turns
              if m["role"] == "assistant" and isinstance(m["content"], str)]
    sources = observation_accounts(accounts(turns, system), strip_history_age_prefix(latest),
                                   recent[-2:])
    # The model can still select an obsolete numbered account even when it sees
    # the subsequent correction. Withhold it for this turn without editing history.
    dialogue = [(m["role"], strip_history_age_prefix(m["content"]).strip()) for m in turns
                if isinstance(m.get("content"), str)]
    for pos, (role, words) in enumerate(dialogue):
        if role != "user" or not _PARTICIPANT_CHANGE.search(unquoted_text(words)):
            continue
        previous = dialogue[:pos]
        previous_user = next((row for row in reversed(previous) if row[0] == "user"), None)
        context = terms(_PARTICIPANT_CHANGE.sub("", words)) - {"sorry", "actually", "with"}
        sources = [row for row in sources if row in dialogue[pos:]
                   or (not (row == previous_user and not context)
                       and not context & terms(row[1]))]
    if not sources:
        return sources, [], latest
    # Keep corrections and qualifications in their original order. Give a source
    # already in the dialogue its number in place instead of duplicating its words.
    numbers = {row: i for i, row in enumerate(sources, 1)}
    labelled = []
    visible = set()
    for message in turns:
        body = message.get("content")
        if isinstance(body, str):
            key = (message["role"], strip_history_age_prefix(body).strip())
            if key in numbers:
                visible.add(key)
                message = {**message, "content": f"Account {numbers[key]}: {body}"}
        labelled.append(message)
    recalled = [f"Account {i} ({role}): {json.dumps(words, ensure_ascii=False)}"
                for (role, words), i in numbers.items() if (role, words) not in visible]
    if recalled:
        latest = "\n".join([*recalled, "", "Current observation:", latest])
    return sources, labelled, latest
_INVITE = re.compile(
    r"(?:^|[.!]\s+)(?:does (?:that|this|it) remind you of anything|"
    r"(?:does )?anything (?:come|spring) to mind|what does (?:that|this|it) remind you of)\?$"
    r"|(?:^|[.!]\s+)(?:it|that|this) (?:makes me think of|reminds me of) [^?.!]{1,120}[.!]?$",
    re.I,
)


def invites_association(text):
    plain = unquoted_text(text or "").strip()
    match = _INVITE.search(plain)
    if not match:
        return False
    before = plain[:match.start()]
    return "?" not in before and not re.search(
        r"(?:^|[.!]\s+)(?:please |could you |can you )?(?:explain|show me|tell me how|"
        r"translate|write|summarize|help me)\b", before, re.I)


def accounts(turns, system):
    """Keep the original speaker with each whole utterance, including recalled chat excerpts."""
    rows = []
    section = ""
    for line in system.splitlines():
        if line in (REPORT_HEADER, "Snippets you remembered from past chats:"):
            section = line
        elif not line.startswith("- "):
            section = ""
        elif section == REPORT_HEADER:
            report = re.match(r"- Original words from ([^:]+): (.*)", line)
            if report:
                try:
                    quote, _ = json.JSONDecoder().raw_decode(report[2])
                except ValueError:
                    continue
                if isinstance(quote, str):
                    rows.append(("assistant" if report[1] == "Aiko" else "user", quote))
        elif section:
            snippet = re.fullmatch(r'- (?:\[[^]]+\] )?(.+?) said: "(.*)"', line)
            if snippet and not snippet[2].endswith("…"):
                rows.append(("assistant" if snippet[1] == "You" else "user", snippet[2]))
    rows.extend((m["role"], strip_history_age_prefix(m["content"])) for m in turns
                if m.get("role") in ("assistant", "user") and isinstance(m.get("content"), str))
    return list(dict.fromkeys((role, words.strip()) for role, words in rows
                              if 3 <= len(words.split()) <= 45 and words.isprintable()
                              and not re.search(r'[?<>\[\]]', words)))[-12:]


def _tell(role, words):
    if timephrase.has_relative_deictic(words):
        said = "I" if role == "assistant" else "You"
        return f'{said} said, “{words}”'
    if role == "assistant":
        return words
    # Simple changes of address are enough for many short accounts. Preserve
    # the user's wording when it contains dialogue or an ambiguous first person.
    change = {"My": "Your", "You and I": "We", "I": "You", "You": "I"}
    direct = re.compile(r"(?:^|(?<=[.!] ))(My|You and I|"
                        r"(?:You|I)(?= (?:called|named|noticed|saw|heard)\b))\b")
    remaining = direct.sub("", words)
    if (direct.match(words) and not re.search(r'["“”]|\b(?:said|wrote|asked|told|I|me|my|mine|'
                                              r'we|us|our|ours|you|your)\b', remaining, re.I)):
        return direct.sub(lambda m: change[m[1]], words)
    return f'You told me, “{words}”'


def association_reply(value, sources, *, unsolicited=False):
    value = value if isinstance(value, dict) else {}
    source = value.get("source")
    if type(source) is int and 1 <= source <= len(sources):
        return _tell(*sources[source - 1])
    return imagined_comparison(value.get("image")) or (
        "I can picture that." if unsolicited else "Nothing specific comes to mind.")


def imagined_comparison(image):
    """Render a fresh comparison if its words do not claim a personal episode."""
    if isinstance(image, str):
        image = image.strip().rstrip(".!")
        frame = re.match(r"(?:I (?:can (?:almost )?(?:picture|imagine)|picture|imagine)|"
                         r"I['’]m picturing|(?:it|that|this) reminds me of|"
                         r"(?:it['’]s|that['’]s|sounds|looks|almost feels) like|like)\s+",
                         image, re.I)
        detail = image[frame.end():] if frame else image
        if (1 <= len(detail.split()) <= 20 and re.fullmatch(r"[\w ,’'-]+", detail)
                and not re.search(r"\b(?:I|my|me|mine|we|our|us|your|you|myself|ourselves|"
                                  r"he|she|they|remember|remembered|null|phrase|analogy)\b",
                                  detail, re.I)):
            if frame:
                return image[:1].upper() + image[1:] + "."
            if re.match(r"(?:a|an|the|two)\s", image, re.I):
                return "Like " + image[:1].lower() + image[1:] + "."
            return f"I'm picturing {image}."
    return ""
