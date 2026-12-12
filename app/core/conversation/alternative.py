"""Consider different means to a stated end when the speaker invites ideas."""
import re

from app.core.conversation.implicit_need import MODE_WITNESS, explicit_reply_mode, unquoted_text
from app.core.services.history_metadata import strip_history_age_prefix


_ASK = re.compile(
    r"(?:^|[.!?,;:\n]\s*|\b(?:so|then|got|do you have) )(?:any (?:other )?"
    r"(?:ideas|suggestions|alternatives)|"
    r"what (?:else )?(?:could|can|should|would) (?:I|we|you) (?:do|try|suggest|recommend)|"
    r"(?:is there|can you (?:suggest|think of)) (?:a different|another|any other) way|"
    r"how (?:else )?(?:could|can) (?:I|we) (?:still |instead )?\w+|"
    r"(?:please )?suggest (?:an alternative|another way)|do I need to change anything)\b",
    re.I,
)
_AIM = re.compile(
    r"\b(?:(?:I|we) (?:really |mainly |still )?(?:want(?:ed)?|need(?:ed)?|planned|"
    r"hoped?|was hoping|were hoping|care about)|(?:my|our|the) (?:goal|aim|point|purpose)|"
    r"what matters(?: most)?|(?:I|we)['’]d (?:like|love)|so (?:that )?(?:I|we) can)\b", re.I,
)
_REFUSAL = re.compile(
    r"\b(?:refus\w*|declined?|opted out|(?:don't|doesn't|do not|does not) "
    r"(?:want|agree|consent))\b", re.I,
)
_BAN = re.compile(
    r"\b(?:forbidden|prohibited|banned|not allowed|(?:don't|doesn't) allow|"
    r"no [\w -]{1,50} allowed)\b", re.I,
)
_LIMIT = re.compile(r"\b(?:but|except|without|only|can(?:not|'t)|won't|couldn't|must)\b", re.I)
_SHIFT = re.compile(r"\b(?:(?:different|new) (?:topic|subject)|unrelated|changing the subject|"
                    r"by the way|anyway|on another note)\b", re.I)
_DECLINE = re.compile(r"\bno (?:more )?(?:advice|ideas|suggestions|solutions)\b", re.I)

ALTERNATIVE_GUIDANCE = (
    "Consider the user's latest stated aim separately from the way they first proposed. "
    "Respect refusals and rules at every step. Leave out any option that would do the "
    "forbidden thing even briefly, secretly, indirectly or before undoing it. "
    "Check what the person would actually end up with. If the original works, it can stand. "
    "Otherwise offer one concrete way to keep the part that matters. If the exact result "
    "is impossible, say so plainly and be honest about what a substitute would lose. "
    "Leave unstated priorities, permissions and resources open. Ask only if it matters. "
    "Speak briefly as a friend. This is a suggestion, not an action."
)
ALTERNATIVE_CONTRACT = (
    'Return {"quote":"exact words from the user about what matters most",'
    '"reject":"which option directly violates that priority and why, or none",'
    '"reply":"name the better option and its cost in ONE short sentence"}. '
    'Use the remaining option as described. Accept its cost. Never change the facts '
    'to make the rejected one work. Keep a working plan. If unclear, ask. No tags.'
)


_MEANS = re.compile(
    r"^((?:I|We) (?:wanted|planned|hoped|was hoping|were hoping) [^.!?\n]{2,130}) "
    r"because (?=(?:what (?:I|we) |(?:I|we) (?:really |mainly )?want |"
    r"what matters |(?:my|our) (?:aim|goal) ))", re.I,
)
_REPLACE = re.compile(
    r"^(?:actually,? )?[^.!?\n]{1,100}\b(?:doesn['’]t|don['’]t|does not|do not) matter "
    r"(?:to (?:me|us) )?anymore[.!]\s+(?=(?:I|we) (?:really )?(?:want|need) )", re.I,
)
_JOINT = re.compile(
    r"\b(?:everyone|all|every(?:body)?)\b[^.!?\n]{0,80}\b(?:together|at once|"
    r"simultaneously|in person|at the same time)\b", re.I,
)
_LOCATE = re.compile(r"\b(?:remember|find|know|locate|mark|exactly|precisely) (?:where|when)\b",
                     re.I)


def focus_on_aim(text: str) -> str:
    """Keep the original circumstances while separating the proposed means from the end."""
    method = _MEANS.match(text)
    if method and not any(p.search(method[0]) for p in (_LIMIT, _REFUSAL, _BAN)):
        return "First idea: " + method[1] + "\nPriority: " + text[method.end():]
    return text


def alternative_input(context, latest, sources):
    """Keep the original turns intact for chat and citation checks."""
    latest = strip_history_age_prefix(latest)
    if _SHIFT.search(unquoted_text(latest)):
        sources = sources[-1:]
    else:
        sources = sources[-2:]
    if len(sources) == 2 and isinstance(sources[0], str):
        previous = strip_history_age_prefix(sources[0])
        if (aim := focus_on_aim(previous)) != previous:
            context = list(context)
            for i in reversed(range(len(context))):
                if context[i]["role"] == "user":
                    context[i] = {**context[i], "content": sources[0].removesuffix(previous) + aim}
                    break
    if (revision := _REPLACE.match(latest)) and not any(
        p.search(revision[0]) for p in (_REFUSAL, _BAN, _LIMIT)
    ):
        # A retracted wish cannot validate an answer. Earlier limits still apply.
        latest = latest[revision.end():]
        contract = alternative_contract([*sources[:-1], latest])
        if _REFUSAL.search(latest) and not _JOINT.search(latest) and not _BAN.search(latest):
            contract = (
                'Return {"quote":"exact wording of their new priority",'
                '"reply":"one simple sentence offering an optional way to contribute '
                'independently, if feasible"}. Respect the refusal. If it blocks '
                'the new goal too, say why. No pressure, new commitments, disclosure '
                'of identities or assumptions about consent. No tags.'
            )
        return context, "Revised priority: " + latest, [latest], contract
    return context, focus_on_aim(latest), sources, alternative_contract(sources)


def alternative_contract(sources):
    evidence = " ".join(unquoted_text(s) for s in sources if isinstance(s, str))
    current = unquoted_text(sources[-1]) if sources else ""
    if _REFUSAL.search(evidence):
        if _JOINT.search(current):
            return (
                'Return {"quote":"exact wording of their latest priority alone",'
                '"reply":"one short sentence saying whether everyone can take part '
                'together and why"}. Treat a refusal as final. State the constraint '
                'and stop. No workarounds, old priorities or tags.'
            )
        return (
            'Return {"quote":"exact wording of their latest priority alone",'
            '"loss":"say briefly what is impossible given who declined and why",'
            '"reply":"suggest one way to keep EVERY contribution separate from the '
            'people themselves, changing the format if needed",'
            '"missing":"null if the suggestion keeps their priority, otherwise copy '
            'exact words from quote for the missing part"}. Exclude the people '
            'completely from the declined activity. Can you use what they made or '
            'invite a voluntary contribution in another form? A subset cannot stand '
            'for everyone together. No tags.'
        )
    if _BAN.search(evidence):
        if _LOCATE.search(evidence):
            return (
                'Return {"quote":"exact words from their latest priority",'
                '"reference":"a stable position within the work or sequence",'
                '"reply":"one short sentence saying what to write down for each entry '
                'so they can find it days later"}. Keep each item paired with its '
                'position on paper. A count alone loses the locations. Respect the ban '
                'across all devices. No tags.'
            )
        if re.search(r"\b(?:the exact|identical|perfect replica|word for word)\b", evidence, re.I):
            return (
                'Return {"quote":"exact wording of their latest priority alone",'
                '"lost":"what quality cannot be reproduced from memory?",'
                '"reply":"one sentence explaining which specific detail a reminder '
                'cannot reproduce exactly"}. Use simple words. A memory is approximate. '
                'Respect the ban across all devices. '
                'No workarounds or tags.'
            )
        return (
            'Return {"quote":"copy exact words from their latest priority",'
            '"loss":"tell them in one sentence what cannot be saved and why",'
            '"reply":"one practical idea using simple materials like pen and paper",'
            '"missing":"copy ONLY words from the quote that the suggestion fails to '
            'deliver, or null"}. A reminder cannot reproduce an exact experience. '
            'A ban covers all devices. Work with the materials they already have. No tags.'
        )
    if _LIMIT.search(evidence) and any(
        _MEANS.match(strip_history_age_prefix(s)) for s in sources if isinstance(s, str)
    ):
        return (
            'Return {"quote":"copy the exact priority",'
            '"reply":"one simple idea to get that result through a different activity"}. '
            'Leave out the original activity completely. Use what is available. No tags.'
        )
    return ALTERNATIVE_CONTRACT


def ungrounded_limit(result, sources):
    """Avoid a second unconstrained suggestion after a failed reading of a hard limit."""
    if not any(p.search(unquoted_text(s)) for s in sources if isinstance(s, str)
               for p in (_BAN, _REFUSAL)):
        return False
    quote = result.get("quote") if isinstance(result, dict) else None
    return not (isinstance(quote, str) and 3 <= len(quote.strip()) <= 300
                and any(isinstance(s, str) and quote.strip() in s for s in sources))


def alternative_reply(result):
    """A lost feature of the method need not be a loss of the stated aim."""
    quote, missing = result.get("quote"), result.get("missing")
    if isinstance(quote, str) and isinstance(missing, str):
        part = missing.strip(" .!?").casefold()
        if len(part) >= 3 and re.search(r"(?<!\w)" + re.escape(part) + r"(?!\w)", quote.casefold()):
            return result.get("loss")
    return result.get("reply")


def alternative_guidance(text: str, previous: str = "") -> str:
    """Use the existing reply slot. Do not copy dialogue into instructions or choose a plan."""
    if not text or not _ASK.search(text):
        return ""
    current = unquoted_text(text)
    if (not _ASK.search(current) or _DECLINE.search(current)
            or explicit_reply_mode(current, vent_counts_as_listening=True) == MODE_WITNESS):
        return ""
    prior = unquoted_text(previous) if previous and not _SHIFT.search(current) else ""
    if not (_AIM.search(current) or _AIM.search(prior)):
        return ""
    if not (any(p.search(s) for s in (current, prior) for p in (_LIMIT, _BAN, _REFUSAL))
            or re.search(r"\b(?:instead|another way|change anything)\b", current, re.I)):
        return ""
    return ALTERNATIVE_GUIDANCE
