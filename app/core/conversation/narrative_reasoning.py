"""Turn-local guidance for questions about the order of narrated events."""
import re

from app.core.conversation.clarification_reply import REFERENCE_QUESTION
from app.core.conversation.story_reply import refers_to_story
from app.core.conversation.practical_answer import PracticalAnswer


_TIME = re.compile(
    r"\b(?:before|after|earlier|later|beforehand|afterwards?|by then|first|"
    r"back (?:up|then)|by the time|had already|on (?:the|my|our) way)\b", re.I,
)
_EVENT = re.compile(
    r"\b(?:handed|gave|lent|returned|took|got|had|left|moved|put|packed|tucked|"
    r"arrived|went|found|sent|received|changed|started|stopped|finished|was|were)\b", re.I,
)
_STATE_QUESTION = re.compile(
    r"\b(?:who (?:last |still )?(?:has|had|holds|held|got|ended up)|where (?:was|were|is|are|did)|"
    r"what (?:happened|came) (?:first|next|before|after)|which [^?.!]{1,35} "
    r"(?:first|did (?:I|we|they) have))\b", re.I,
)
TIMELINE_GUIDANCE = (
    "Put the reported events in time order. Answer for the moment asked about. "
    "Give just the holder for 'who' or the stated location for 'where', in one short "
    "sentence. A return establishes who got the object, never where they put it afterward. "
    "Keep different objects separate. If a pronoun could name either, ask which one. "
    "Skip scene-setting and extra details."
)


def timeline_guidance(text, previous=""):
    questions = list(_STATE_QUESTION.finditer(text or ""))
    if not questions:
        return ""
    question = questions[-1]
    account = text[:question.start()]
    earlier = (_TIME.search(previous) and _EVENT.search(previous)
               and (refers_to_story(text, previous) or re.fullmatch(
                r"\s*(?:who (?:has|had) it|where (?:was|is) it)(?: (?:now|then))?\?\s*",
                text, re.I)))
    if not earlier and not (_TIME.search(account) and _EVENT.search(account)):
        return ""
    if re.search(r"\b(?:forget|forgot|can't remember|don't know) (?:which|the order)\b",
                 account + " " + previous, re.I):
        return TIMELINE_GUIDANCE + (" The narrator says the order is unknown. If the answer "
                                    "depends on it, explain that gap directly.")
    if re.search(r"\b(?:meant|promised|intended|planned) to\b", account + " " + previous, re.I):
        return TIMELINE_GUIDANCE + (" If a handoff was only intended, phrase the answer as "
                                    "the last known holder. Its later completion is unknown.")
    if re.search(r"\bon (?:my|our|the) way to\b", text[question.start():], re.I):
        return TIMELINE_GUIDANCE + " The journey to an event precedes what happened there."
    return TIMELINE_GUIDANCE


_HOLDER = re.compile(r"who (?:has|holds|last had) (?:the |my )?([\w -]+?)(?: now)?\?", re.I)
_AT = re.compile(r"who had (?:the |my )?([\w -]+?) at ([\w -]+)\?", re.I)
_WHERE = re.compile(r"where is (?:the |my )?([\w -]+?) now\?", re.I)
_JOURNEY = re.compile(r"where was (?:the |my )?([\w -]+) on my way to ([\w -]+)\?", re.I)
_WHEN = r"(before leaving for|before|at|after) ([\w -]+?)"
_ACTOR = r"([A-Z][\w'-]*|she|he|they) (.+)"
_STAMP = re.compile(_WHEN + r",? " + _ACTOR)
_TRAILING = re.compile(_ACTOR + " " + _WHEN)
_OBJECT = r"(?:(?:the|my) ([\w -]+?)|it)"
_INTENT = r"(?:planned|intended|meant|promised) to "
_ACTION = re.compile(rf"(?:{_INTENT}(?:hand|give|lend)|handed|gave|lent) "
                     rf"(?:([A-Z][\w'-]*) {_OBJECT}|{_OBJECT} to ([A-Z][\w'-]*))")
_PACK = re.compile(rf"packed {_OBJECT}")
_STOW = re.compile(rf"(?:put|tucked|placed) {_OBJECT} (in(?:side|to)?|on) (my [\w -]+?)"
                   r"(?: so I (?:wouldn't|would not|could) \w+ it)?")
_RETURN = re.compile(rf"(?:(?:{_INTENT}(?:hand|give)|handed|gave) {_OBJECT} back(?: to me)?|"
                     rf"(?:{_INTENT}return|returned) {_OBJECT} to me)")
_TWO_TRANSFERS = re.compile(
    r"(?:The (?P<item>[\w-]+(?: [\w-]+)?) went|I (?:lent|gave|handed) the "
    r"(?P<lent>[\w-]+(?: [\w-]+)?)) to (?P<a>[A-Z][\w'-]*) at one (?P<occasion>[\w-]+) "
    r"and to (?P<b>[A-Z][\w'-]*) at another(?: (?P=occasion))?\.")
_ORDER_GAP = re.compile(r"I (?:forget|forgot|can't remember|don't know) which ([\w-]+) "
                        r"(?:came|was) (?:first|last)\.")


def _event(clause):
    clause = clause.replace("’", "'")
    clause = re.sub(r"\bI(?:'d| had) (?=packed|tucked|put|placed|handed|lent)", "I ", clause)
    if stamp := _STAMP.fullmatch(clause[:1].lower() + clause[1:]):
        when, scene, actor, verb = stamp.groups()
    elif stamp := _TRAILING.fullmatch(clause):
        actor, verb, when, scene = stamp.groups()
    else:
        return None
    rank = {"before leaving for": 0, "before": 1, "at": 2, "after": 3}[when]
    if actor == "I" and (move := _ACTION.fullmatch(verb)):
        name, obj, other, recipient = move.groups()
        kind = "plan" if re.match(_INTENT, verb) else "give"
        return rank, scene, obj or other, kind, name or recipient
    if actor == "I" and rank < 2 and (packed := _PACK.fullmatch(verb)):
        return rank, scene, packed[1], "pack", ""
    if actor == "I" and (stow := _STOW.fullmatch(verb)):
        obj, prep, place = stow.groups()
        prep = "in" if prep == "into" else prep
        return rank, scene, obj, "stow", prep + " " + place.replace("my ", "your ", 1)
    if returned := _RETURN.fullmatch(verb):
        kind = "planned return" if re.match(_INTENT, verb) else "return"
        return rank, scene, returned[1] or returned[2], kind, actor
    return None


def _possession(text, previous):
    # Compare event times within one narrated occasion. Every assertion must
    # parse before a computed answer can replace ordinary conversation.
    parts = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    question = parts.pop()
    holder, journey = _HOLDER.fullmatch(question), _JOURNEY.fullmatch(question)
    at, where = _AT.fullmatch(question), _WHERE.fullmatch(question)
    target = holder or journey or at or where
    if not target:
        return ""
    if previous:
        parts = re.split(r"(?<=[.!?])\s+|\n+", previous.strip()) + parts
    if holder and len(parts) == 2:
        pair, gap = _TWO_TRANSFERS.fullmatch(parts[0]), _ORDER_GAP.fullmatch(parts[1])
        if (pair and gap and gap[1] == pair["occasion"] and pair["a"] != pair["b"]
                and holder[1].lower() in ("it", pair["item"] or pair["lent"])):
            return (f"Either {pair['a']} or {pair['b']} could have had it last. "
                    "That depends on which handoff happened later.")
    parsed = []
    for part in parts:
        clause = part.strip().rstrip(".")
        if clause.casefold() in ("oh, i should back up", "i should back up"):
            continue
        if re.search(r"\b(?:if|unless|except|and|but|maybe|or|until|instead|only if)\b",
                     clause, re.I):
            return ""
        event = _event(clause)
        if not event:
            return ""
        parsed.append(event)
    if len({event[1] for event in parsed}) != 1:
        return ""
    occasion = parsed[0][1]
    asked = target[1].lower()
    items = {event[2] for event in parsed if event[2]}
    matches = {obj for obj in items
               if asked == "it" or obj == asked or obj.endswith(" " + asked)}
    if len(matches) > 1 and asked != "it":
        return REFERENCE_QUESTION
    if len(matches) != 1:
        return ""
    item = matches.pop()
    if any(item.endswith(" " + other) for other in items - {item}):
        # A later "key" could be shorthand for the spare key.
        return ""
    events = {}
    for rank, _, obj, kind, value in parsed:
        # A pronoun in a multi-object account could change the requested object's
        # state. Only discard events explicitly attached to a different object.
        if not obj and len(items) > 1:
            if holder and kind == "return" and value.lower() in {"she", "he", "they"}:
                hands = [person for _, _, named, action, person in parsed
                         if named == item and action == "give"]
                if len(hands) == 1:
                    return f"You handed the {item} to {hands[0]}. Which item came back?"
            return ""
        if obj and obj != item:
            continue
        if rank in events or (rank < 2 and events.keys() & {0, 1}):
            return ""
        events[rank] = (kind, value)
    owner = ""
    planned = False
    for kind, value in (events[k] for k in sorted(events)):
        if kind in ("return", "planned return") and owner != value:
            return ""
        if kind in ("plan", "planned return"):
            planned = True
        else:
            owner = value if kind == "give" else "you"
            planned = False
    if journey:
        if journey[2].lower() == occasion and 0 in events and events[0][0] == "stow":
            return f"Last you mentioned, it was {events[0][1]} on the way there."
        return ""
    if at:
        if at[2].lower() == occasion and 2 in events and events[2][0] == "give":
            return f"You handed it to {events[2][1]} at {occasion}."
        return ""
    # An isolated packing detail may be a flashback to before another
    # transfer outside the timed account. It only answers the journey.
    if not owner or (len(events) == 1 and kind in {"stow", "pack"}):
        return ""
    if where:
        if kind == "return":
            return "You got it back, but you haven't said where you put it afterward."
        return ""
    if planned:
        return f"Last you mentioned, it was with {owner}. The handoff was still a plan."
    return "You have it back." if owner == "you" and kind == "return" else f"It's with {owner}."


def check_timeline(text, previous=""):
    if not _STATE_QUESTION.search(text or ""):
        return PracticalAnswer()
    # Newest first. Only contiguous, explicitly timed remarks can
    # contribute to the same account. Verify object and occasion above.
    recent = (previous,) if isinstance(previous, str) else previous or ()
    turns = []
    for turn in recent[:3]:
        if not (_TIME.search(turn) or re.search(r"\bat\b", turn, re.I)):
            break
        turns.append(turn)
    previous = "\n".join(reversed(turns))
    guide = timeline_guidance(text, previous)
    return PracticalAnswer(guide, _possession(text, previous)) if guide else PracticalAnswer()
