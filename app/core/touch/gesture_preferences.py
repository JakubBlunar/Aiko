"""Resolve explicit directions about Aiko initiating a particular kind of touch."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.infra.archive_schema import OWNER_SQL
from app.core.services.history_metadata import strip_history_age_prefix


_NOUN = r"(?P<kind>hugs?|cuddles?|head[ -]pats?|high[ -]fives?|boops?|pokes?|nudges?)"
_ACTION = r"(?P<act>hug me|cuddle me|pat my head|boop me|poke me|nudge me)"
_ASK = r"I ask(?: for (?:one|it))?(?: first)?"
_STOP = re.compile(
    rf"(?:please )?(?:don't|do not) (?:(?:offer(?: me)?|initiate) (?:a )?{_NOUN}|{_ACTION})"
    rf"(?: anymore| any more| unless {_ASK})", re.I)
_WAIT = re.compile(rf"(?:please )?no {_NOUN} unless {_ASK}", re.I)
_ONLY = re.compile(rf"(?:{_NOUN} only|(?:please )?only {_ACTION}) (?:if|when) {_ASK}", re.I)
_LET_ASK = re.compile(rf"(?:please )?(?:let me ask for {_NOUN} from now on|"
                      rf"wait for me to ask before you {_ACTION})", re.I)
_ALLOW = re.compile(rf"(?:you can|feel free to) (?:offer(?: me)?|initiate) {_NOUN} again", re.I)
_WELCOME = re.compile(rf"(?:surprise |unsolicited )?{_NOUN} (?:are|is) welcome again", re.I)
_TEMP = re.compile(rf"(?:please )?(?:no {_NOUN}|(?:don't|do not) {_ACTION})"
                   r"(?: (?:right now|for now|just now))?", re.I)
_INVITE = re.compile(rf"(?:(?:could|can|may) I (?:have|get)|I'd (?:love|like)|I want) "
                     rf"(?:a|another|one) {_NOUN}(?: (?:please|now|this time))?", re.I)
_DIRECT = re.compile(rf"(?:please |could you |can you |would you |you can )?{_ACTION}"
                     r"(?: (?:please|now|again|this time))?", re.I)
_GIVE = re.compile(rf"(?:please |could you |can you |would you )?give me "
                   rf"(?:a|another|one) {_NOUN}(?: (?:please|now|again|this time))?", re.I)
_OFFER = re.compile(rf"(?:(?:would you like|do you want|want|how about|up for|can I give you) "
                    rf"(?:a|another) )?{_NOUN}\?", re.I)
_ACCEPT = re.compile(r"(?:yes|yeah|yep|sure)(?:,? please)?|please do|I'd (?:love|like) that", re.I)
_DECLINE = re.compile(r"(?:no(?:,? thank(?:s| you))?|nope|maybe later|later|"
                      r"(?:no thanks[, ]*|maybe )?(?:not (?:right )?now|later)|I'd rather not)"
                      r"(?:,? thanks)?", re.I)
_ACTIONS = {"pat my head": "head_pat"}
_STANDING = ((_STOP, "wait"), (_WAIT, "wait"), (_ONLY, "wait"), (_LET_ASK, "wait"),
             (_ALLOW, "allow"), (_WELCOME, "allow"))
_LIMIT = re.compile(
    rf"(?:(?:I'm |I am )?(?:too tired for|not up for)|I don't feel like) (?:a |any )?{_NOUN}"
    r"(?: (?:right now|tonight|this time))?", re.I)
_THIS_TURN = (*_STANDING, (_TEMP, "wait"), (_LIMIT, "wait"), (_INVITE, "allow"),
              (_DIRECT, "allow"), (_GIVE, "allow"))

# SQLite maintains this small index for historical, edited and deleted source
# messages. The inexpensive filter is deliberately broader than the interpreter.
_OWNER = OWNER_SQL.removesuffix(" = ?")
_MARKERS = ("unless", "only", "anymore", "any more", "again", "from now on", "wait for me")
_GESTURES = ("hug", "cuddle", "pat", "five", "boop", "poke", "nudge")


def _contains(words):
    return "(" + " OR ".join(f"instr(lower(content), '{word}') > 0" for word in words) + ")"


_SOURCES = ("role = 'user' AND session_id NOT LIKE '%:noremember' AND "
            + _contains(_MARKERS) + " AND " + _contains(_GESTURES))
INDEX_SQL = (f"CREATE INDEX IF NOT EXISTS idx_messages_gesture_preferences "
             f"ON messages({_OWNER}, id) WHERE {_SOURCES}")
_READ = f"SELECT content FROM messages WHERE {OWNER_SQL} AND {_SOURCES} AND id > ? ORDER BY id"


def _kind(noun):
    return noun.casefold().rstrip("s").replace("-", "_").replace(" ", "_")


def _directions(text, *, current=False):
    text = unquoted_text(text).replace("’", "'").casefold()
    rules = _THIS_TURN if current else _STANDING
    for sentence in re.findall(r"[^.!?;\n]+[.!?;]?", text):
        clause = sentence.strip().rstrip(".!?;")
        if current and sentence.endswith("?") and (match := re.fullmatch(_NOUN, clause)):
            yield _kind(match["kind"]), "allow"
            continue
        clause = re.sub(r"^(?:(?:actually|from now on|on second thought),?\s+)+", "",
                        clause.strip()).removesuffix(", please")
        for pattern, direction in rules:
            match = pattern.fullmatch(clause)
            if match:
                parts = match.groupdict()
                noun = parts.get("kind") or ""
                act = parts.get("act") or ""
                kind = _kind(noun) or _ACTIONS.get(act, act.removesuffix(" me"))
                yield kind, direction
                break


def offer_reply(text, previous):
    """Only an answer to a single direct offer can grant a one-turn exception."""
    if not previous or "?" not in previous:
        return None
    before = strip_history_age_prefix(previous).strip()
    if before.count("?") != 1:
        return None
    offer = _OFFER.fullmatch(re.split(r"(?<=[.!])\s+", before)[-1])
    if not offer:
        return None
    answer = text.strip().replace("’", "'")
    kind = _kind(offer["kind"])
    if _DECLINE.fullmatch(re.split(r"[.!;\n]", answer, maxsplit=1)[0].strip()):
        return kind, "wait"
    if _ACCEPT.fullmatch(answer.rstrip(".!")):
        return kind, "allow"
    return None


def waiting_kinds(db, session_key, user_text, previous="", *, after_id=0):
    """Source dialogue owns durable instructions. A direct invitation applies to this turn."""
    owner, sep, _ = session_key.partition(":")
    blocked = set()
    if owner and sep and not session_key.endswith(":noremember"):
        for row in db.execute_fetchall(_READ, (owner, after_id)):
            for kind, direction in _directions(row[0]):
                if direction == "wait":
                    blocked.add(kind)
                else:
                    blocked.discard(kind)
    reply = offer_reply(user_text, previous)
    if reply:
        kind, direction = reply
        if direction == "wait":
            blocked.add(kind)
        else:
            blocked.discard(kind)
    for kind, direction in _directions(user_text, current=True):
        if direction == "wait":
            blocked.add(kind)
        else:
            blocked.discard(kind)
    return blocked


_CUSTOM = {
    "hug": (r"\b(?:hugs?|hugged|hugging|embrac(?:e|ed|ing)|"
            r"arms? (?:gently |tightly |softly )?around (?:you|them|"
            r"(?:(?:your|their|\w+['’]s|the) )?(?:shoulders?|waist|back|torso))|"
            r"(?:pull|draw|gather|hold)(?:s|ing)? (?:you|them) "
            r"(?:(?:in )?close|(?:in|into|to) (?:my |her )?(?:chest|arms)))\b"),
    "head_pat": (r"\b(?:head pats?|pat(?:s|ted|ting)? (?:the top of )?"
                 r"(?:your|their|\w+['’]s) (?:head|hair))\b"),
    "high_five": r"\bhigh fiv(?:e|ed|ing)\b",
    "cuddle": r"\bcuddl(?:e|es|ed|ing)\b",
    "boop": r"\bboop(?:s|ed|ing)?\b",
    "poke": r"\bpok(?:e|es|ed|ing)\b",
    "nudge": r"\bnudg(?:e|es|ed|ing)\b",
}


def blocks_action(blocked, kind, label):
    action = (kind + " " + label).replace("_", " ").replace("-", " ")
    return kind in blocked or any(re.search(_CUSTOM[item], action, re.I) for item in blocked)


def declines_example(text, example):
    """A present limit can rule out a previously welcomed gesture."""
    if not example:
        return False
    current = dict(_directions(text, current=True))
    blocked = {kind for kind, direction in current.items() if direction == "wait"}
    return bool(blocked and blocks_action(blocked, "", example))


def guidance(blocked):
    if not blocked:
        return ""
    names = ", ".join(sorted(kind.replace("_", " ") + "s" for kind in blocked))
    return (f"They have asked you to hold off on {names}. Leave those out of your reply, "
            "including offers, stage directions and equivalent actions with other names. "
            "When the answer to a choice is unclear, leave the choice open. "
            "You can stay with what "
            "they're saying or respond to a different gesture they invite.")
