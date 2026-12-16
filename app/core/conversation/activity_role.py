"""Follow the part the user invites Aiko to play on this occasion."""
import re

from app.core.conversation.perspective_sources import evidence, remarks
from app.core.conversation.practical_answer import PracticalAnswer


_ACTIVITIES = {
    "puzzle": re.compile(r"\b(?:crosswords?|puzzles?|clues?|riddles?)\b", re.I),
    "writing": re.compile(r"\b(?:stor(?:y|ies)|drafts?|chapters?|scenes?|poems?)\b", re.I),
}
_REVIEW = re.compile(r"\bhow (?:has|have|did) (?:doing|we|our|your (?:part|role)|the way we)"
                     r"\b[^?!.]{0,80}\bchang(?:e|ed)\b", re.I)
_REQUESTS = {
    "try": re.compile(r"\b(?:try (?:this|solving|my)|(?:your|a) first (?:guess|reaction|"
                      r"impression)|see where you get stuck|read (?:this|it) as a reader|"
                      r"can you solve|guess the answer)\b", re.I),
    "edit": re.compile(r"\b(?:can you (?:help (?:me )?)?(?:edit|tighten|revise|improve)|"
                       r"help me (?:edit|tighten|revise)|give me (?:editorial )?feedback|"
                       r"please (?:edit|tighten|revise))\b", re.I),
    "hint": re.compile(r"\b(?:a (?:little )?(?:hint|nudge)|(?:walk|talk) me through|"
                       r"hint please|help me solve)\b", re.I),
}
_INTRO = re.compile(r"\b(?:i (?:brought|wrote|made|have)|here['’]s|here is) "
                    r"(?:a|an|my|another|the) (?:new |little |different )?"
                    r"(?:crossword|puzzle|riddle|clue|story|draft|chapter|scene|poem)[.!]?\s*$",
                    re.I)
_NAMES = {"try": "try it myself", "edit": "help edit it", "hint": "give you a hint"}

# A short reply can change who plays next without naming the puzzle again.
# Require the whole message so a request about another subject cannot inherit the clue.
_PUZZLE_TURN = re.compile(
    r"\s*(?:(?:ok(?:ay)?|actually|please|no spoilers)[,!. ]+)*(?:just\s+)?"
    r"(?:(?P<hint>(?:(?:(?:can|could) I (?:get|have) |(?:(?:can|could) you )?give me )?"
    r"(?:(?:just )?(?:a|one) (?:little |small )?)?(?:hint|nudge)"
    r"(?: (?:for|on|about) (?:it|this|that)(?: one)?)?|"
    r"(?:walk|talk) me through (?:it|this)(?: one)?))|"
    r"(?P<solve>what['’]s your guess|(?:now )?(?:(?:give|tell) me )?your (?:best |first )?guess|"
    r"(?:tell me|what['’]s) the answer|(?:can you )?solve (?:it|this one))|"
    r"(?P<wait>let me think(?: out loud|(?: for)? a (?:second|minute|moment))?|"
    r"give me a (?:moment|minute)"
    r"|let me (?:try|work it out)(?: myself)?))"
    r"(?:[, ]+please)?[.!?]*\s*", re.I)

_QUESTION_CLUE = re.compile(
    r"(?:(?:a |one )?(?:new |different |another )?(?:puzzle|riddle)[.!:]\s+)"
    r"(?P<body>(?:what|which|who) [\w ’',-]{3,145})\?\s*(?P<request>[^?!\n]{0,80}[!?]?)", re.I)
_CLUE_TEXT = re.compile(
    r"\b(?:clue|riddle)\b[^.!?\n\"“'‘]{0,24}?"
    r"(?:[\"“](?P<double>[^\"”\n]{3,160})[\"”]|['‘](?P<single>[^\n]{3,160}?)['’](?!\w))"
    r"(?:\s*\((?P<length>\d{1,2})\))?", re.I)
_UNQUOTED_CLUE = re.compile(
    r"\b(?:clue|riddle)\s*:\s*(?P<body>[^.!?\n]{3,160}?)(?:\s*\((?P<length>\d{1,2})\))?"
    r"\s*(?:[.!?]|$)", re.I)

_LOCAL_RULE = re.compile(
    r"\s*(?:on|in|for) (?:my|our) (?:[^.!?\n]{1,100}?[:,]\s*|"
    r"[^.!?\n]{1,100}?\s+(?=(?:an?|the)\s)|[^.!?\n]{1,100}?\s+)"
    r"(?P<mark>[^.!?\n]{1,90}?) "
    r"(?:means?|stands? for|indicates?|marks?)\s+(?P<condition>[^.!?\n]{2,180})[.!]?\s*", re.I)
_TRY_EXAMPLE = re.compile(r"\b(?:try|give me|show me) (?:a |one )?"
                          r"(?:fresh|different|another|new)(?: example| one)?[.!?]*\s*$", re.I)
_WHICH_MARK = re.compile(r"\bwhich (?:one )?(?:gets|takes|needs) (?:the |a |an )?"
                         r"([\w-]+(?: [\w-]+){0,3})\?\s*$", re.I)
TEACHING_GUIDANCE = (
    "They are sharing a convention they use. Think through the condition in their own words. "
    "Preserve what the mark belongs to and exactly what qualifies it, including event order. "
    "If they give you cases to choose from, apply their condition to those cases. "
    "If an example would be fun, imagine one new case and show how you'd apply their convention. "
    "They supplied the rule. An object you invent to illustrate it belongs to the example. "
    "Only connect it to something they own, do or like if they actually told you that. "
    "Frame an invented scene as a possibility before describing it. You can say how you'd "
    "mark it from outside the scene. Its sights aren't things you have witnessed, and its "
    "setting isn't somewhere you live. Even if you phrased a previous example like a memory, "
    "leave that invented experience behind and try the new case on its own terms. "
    "If the listener described the scene, it's their account. If they corrected your previous "
    "example, keep the rule and change the part they corrected. They get to judge your reading."
)


def taught_condition(text):
    match = _LOCAL_RULE.fullmatch(text)
    return match["condition"].strip() if match else ""


def taught_mark(text):
    match = _LOCAL_RULE.fullmatch(text)
    return match["mark"].strip() if match else ""


def teaching_guidance(text, recent_users):
    if taught_condition(text):
        return TEACHING_GUIDANCE
    if recent_users and not re.search(r"\b(?:unrelated|change of subject|switching topics)\b",
                                      text, re.I):
        if ((_TRY_EXAMPLE.search(text) and taught_condition(recent_users[0]))
                or asks_which_mark(text, recent_users[0])):
            return TEACHING_GUIDANCE
    return ""


def asks_which_mark(text, convention):
    question = _WHICH_MARK.search(text)
    rule = _LOCAL_RULE.fullmatch(convention) if question else None
    return bool(rule and re.search(r"\b" + re.escape(question[1]) + r"\s*$", rule["mark"], re.I))


def _activity(text):
    found = [key for key, pattern in _ACTIVITIES.items() if pattern.search(text)]
    return found[0] if len(found) == 1 else ""


def _roles(text):
    asks = []
    for name, pattern in _REQUESTS.items():
        for m in pattern.finditer(text):
            prefix = text[max(0, m.start() - 40):m.start()]
            if re.search(r"\b(?:don['’]t|do not|didn['’]t|never|without|instead of|"
                         r"(?:he|she|they|my friend) asked(?: me)? for)\s+"
                         r"(?:give me |giving me |asking for )?$", prefix, re.I):
                continue
            asks.append(name)
            break
    return asks


COUNTED_GUESS = (
    "You are a first-time solver. The speaker wants your guess for a puzzle with an "
    "explicit answer length. Focus on the newest clue, even if a different puzzle appeared "
    "first. Choose one ordinary word that fits both the clue and the count. If you have no "
    "fitting guess you may pass. Keep your reasoning to yourself."
)


def counted_clue(text):
    clue = _CLUE_TEXT.search(text) or _UNQUOTED_CLUE.search(text)
    if not clue or not clue["length"] or not 1 <= int(clue["length"]) <= 40:
        return None
    # The compact reader sees only the clue. Leave any extra constraints,
    # other clues or discussion in the full conversation.
    before, after = text[:clue.start()].strip(), text[clue.end():].lstrip(" .!?")
    if not re.fullmatch(r"(?:(?:my|our|the|a|another) )?(?:new )?crossword", before, re.I):
        return None
    if after and not _PUZZLE_TURN.fullmatch(after):
        return None
    return clue[0], int(clue["length"])


def puzzle_guess(data, length):
    guess = data.get("guess") if isinstance(data, dict) else None
    candidates = guess[:3] if isinstance(guess, list) else [guess]
    for word in candidates:
        if (isinstance(word, str) and word.strip().isalpha() and len(word.strip()) == length
                and word.strip().casefold() not in {"null", "none", "unknown"}):
            return f"My guess is {word.strip()}."
    return f"I haven't got a {length}-letter guess yet."


def _clue_hint(text):
    clue = _CLUE_TEXT.search(text)
    if clue:
        body = clue["double"] or clue["single"]
    else:
        clue = _UNQUOTED_CLUE.search(text)
        if not clue:
            question = _QUESTION_CLUE.fullmatch(text.strip())
            if not question:
                return ""
            ask = question["request"]
            request = _PUZZLE_TURN.fullmatch(ask)
            if ask and (not request or not request["hint"]):
                return ""
            body = question["body"]
        else:
            body = clue["body"]
    crossword = bool(re.search(r"\bcrossword\b", text, re.I))
    parts = [body] if crossword else re.split(r"\s+(?:but|yet)\s+", body, maxsplit=1, flags=re.I)
    words = [w for w in re.findall(r"\b[^\W\d_]{3,}\b", parts[0]) if w.casefold() not in
             {"and", "with", "the", "for", "this", "that", "your", "who", "has", "its"}]
    if not words:
        return ""
    length = f" with {clue['length']} letters" if clue and clue["length"] else ""
    if crossword:
        return (f"Start with “{words[-1]}”. What could that word describe{length}? "
                "Try one possibility against your crossing letters.")
    if len(parts) == 2:
        constraint = parts[1].rstrip(".!?")
        if re.fullmatch(r"[\w ’',-]{2,80}", constraint):
            return f"What could “{words[-1]}” describe if “{constraint}” also has to be true?"
    return f"Start with “{words[-1]}”. What else could fit that detail{length}?"


SOLVING_ALOUD = (
    "This is their turn to solve. Reply with a short, friendly bit of company while they "
    "think. Keep every guess, clue and solution private, even as a question or joke. "
    "Skip any explanation of the rules or what happened before."
)
_QUIET_PUZZLE = re.compile(
    r"(?P<opening>I(?:'m|’m| am) (?:working on|trying|solving|doing) "
    r"(?:a |the |my )?(?:new |different )?(?P<kind>riddle|crossword|puzzle)[.!:]) "
    r"(?:what|which|who) [\w ’',-]{3,145}\?(?P<aside> (?:h+m+|let me think)[.!]*)?", re.I)
_QUIET_REQUEST = re.compile(
    r"\b(?:when (?:we|I) (?:do|solve)|during|for) (?P<kind>puzzle|riddle|crossword)s, "
    r"(?:please )?(?:let me (?:finish|try|solve it) without hints|"
    r"(?:don't|do not) give me (?:any )?hints|no hints)"
    r"(?: unless I ask(?: for (?:one|them))?)?[.!](?: \(|$)", re.I)


def puzzle_opening(text, context):
    """In a reply to thinking aloud, keep the clue out of the generation prompt only."""
    match = _QUIET_PUZZLE.fullmatch(text)
    if not match:
        return text
    for line in context.splitlines():
        if (line.startswith("- [subject=user; source=observation; domain=conversation] ")
                and (request := re.search(r"\basked: (.+)", line))
                and (scope := _QUIET_REQUEST.match(request[1]))
                and scope["kind"].casefold() in {"puzzle", match["kind"].casefold()}):
            return match["opening"] + (match["aside"] or "")
    return text


def check_activity_role(text, previous, db, owner, key, current_id, *, older_users=()):
    review = _REVIEW.search(text)
    roles = _roles(text)
    activity = _activity(text)
    source = text
    if activity == "puzzle" and not roles:
        request = _PUZZLE_TURN.fullmatch(re.split(r"[.!?]\s+", text)[-1])
        if request:
            if request["wait"]:
                return PracticalAnswer("Let them take their turn.", "Take your time.")
            roles = ["try" if request["solve"] else "hint"]
    turn = _PUZZLE_TURN.fullmatch(text)
    if turn:
        # A player can ask her to guess immediately after asking for a nudge.
        prior = older_users[0] if older_users and _PUZZLE_TURN.fullmatch(previous) else previous
        if _activity(prior) == "puzzle":
            activity, source = "puzzle", prior
            if turn["wait"]:
                return PracticalAnswer("Let them take their turn.", "Take your time.")
            roles = ["hint" if turn["hint"] else "try"]
    if not (review or roles or _INTRO.search(text)):
        if (activity == "puzzle" and _QUIET_PUZZLE.fullmatch(text)
                and not re.search(r"\b(?:you|help|please|tell me|answer)\b", text, re.I)):
            return PracticalAnswer(SOLVING_ALOUD)
        return PracticalAnswer()
    points_back = re.search(r"\b(?:it|this|one|these|another)\b", text, re.I)
    if not activity and (review or (points_back and (roles != ["hint"] or turn))):
        activity = _activity(previous)
    if review and (activity or re.search(r"\bdoing these together\b", text, re.I)):
        rows = remarks(db, owner, key, current_id) if activity else []
        occasions = []
        for row in rows:
            if row["role"] == "user" and _activity(row["content"]) == activity:
                earlier = _roles(row["content"])
                if len(earlier) == 1:
                    occasions.append((earlier[0], row))
        if occasions:
            last_role, last = occasions[-1]
            first = next(((role, r) for role, r in occasions if role != last_role), None)
            if first:
                role, row = first
                reply = (f"Earlier you asked me to {_NAMES[role]}. More recently you asked me "
                         f"to {_NAMES[last_role]}.")
                return PracticalAnswer("These were invitations on separate occasions:\n"
                                       + evidence([row, last]), reply)
        reply = ("Which two occasions are you thinking of? I don't have enough here to say "
                 "how my part changed.")
        return PracticalAnswer(reply, reply)
    if not activity:
        return PracticalAnswer()
    if len(roles) > 1:
        return PracticalAnswer("Follow the parts the user requested in their stated order. "
                               "Keep a first impression separate from later editorial feedback.")
    if roles == ["hint"]:
        hint = _clue_hint(source) if activity == "puzzle" else ""
        if activity == "puzzle" and not hint:
            intro, *rest = re.split(r"[.!?]\s+", source.strip(), maxsplit=1)
            fresh = re.fullmatch(r"(?:new|different|another) (?:crossword|puzzle|riddle|clue)",
                                 intro, re.I)
            if (fresh or _INTRO.fullmatch(intro)) and (not rest or _PUZZLE_TURN.fullmatch(rest[0])):
                hint = "What's the clue?"
        return PracticalAnswer("Give one small usable hint toward the supplied problem. "
                               "Keep the solution for the user to find. A new puzzle needs "
                               "its own clue. If you lack it, ask to see it.", hint)
    if roles == ["edit"]:
        return PracticalAnswer("Return ONE proposed edit of the supplied wording, followed by "
                               "one short reason. For a clue keep the answer out of the edit. "
                               "If the text is missing, ask to see it. Stop after that.")
    if roles == ["try"]:
        if activity == "puzzle" and counted_clue(source):
            return PracticalAnswer(COUNTED_GUESS)
        return PracticalAnswer(
            "You are a first-time solver. Output exactly one sentence: 'My guess is [one answer] "
            "because [a detail from the clue].' Use only the most recent puzzle. Check the "
            "whole clue and the stated letter count. Stop at that first guess. If there is no "
            "clue, ask to see it." if activity == "puzzle" else
            "Give your first reaction as a reader in one or two sentences. Name the image or "
            "line that gave you that impression. If the passage is missing, ask to read it.")
    if _INTRO.fullmatch(text.strip()):
        reply = ("Would you like me to try solving it, give you a hint, or help edit it?"
                 if activity == "puzzle" else
                 "Would you like my first reaction as a reader, or help editing it?")
        return PracticalAnswer(reply, reply)
    return PracticalAnswer()
