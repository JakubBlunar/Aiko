"""Ground conversation about a shared item in what the speaker says happened to it."""
import re

from app.core.conversation.implicit_need import unquoted_text


_ITEM = re.compile(
    r"\b(?:videos?|clips?|recordings?|photos?|photographs?|pictures?|sketch(?:es)?|drawings?|"
    r"paintings?|designs?|maps?|recipes?|cards?|songs?|tracks?|poems?|letters?|drafts?|"
    r"documents?|files?|articles?|posters?|prints?|patterns?|voice (?:notes?|memos?))\b", re.I)
_HANDOFF = re.compile(
    r"\b(?:sent|shared|forwarded|passed|showed|shown|posted|gave|received|handed|"
    r"mailed|emailed|lent|uploaded|attached)\b", re.I)
_PASSED_ITEM = re.compile(
    r"\b(?:(?:sent|forwarded|showed|handed|mailed) (?:me|us|you|him|her|them)|"
    r"(?:passed|sent) along) (?:an?|the|this|that|some)\s+\w+\b", re.I)
_PLAN = re.compile(
    r"\b(?:wants? to|hopes? to|plans? to|might|hasn['’]t|haven['’]t|never) "
    r"(?:(?P<capture>record(?:ed)?|film(?:ed)?|photograph(?:ed)?)|draw|drawn|write|written|"
    r"make|made)"
    r"\b", re.I)
_CREDIT_ASK = re.compile(
    r"\b(?:who (?:actually |originally |first )?(?:made|took|filmed|recorded|wrote|drew|"
    r"painted|created|composed|designed|came up with)|who(?:['’]s| is| was) the "
    r"(?P<role>artist|author|maker|photographer|creator|composer))\b", re.I)
_MAKING = re.compile(
    r"\b(?:by|made|took|shot|filmed|recorded|wrote|drew|painted|created|composed|designed|"
    r"devised|invented|came up with|author|creator|photographer|artist)\b", re.I)
_REFERENT = re.compile(r"\s+(?:it|this|that|them|these|those)\b", re.I)
_SPECIFIC_TASK = re.compile(
    r"(?:^|[.!;]\s+)(?:please\s+)?(?:summarize|translate|edit|rewrite|draft|compare|"
    r"explain|help|check|review|describe)\b", re.I)

SHARED_NEWS = (
    "Follow the event the speaker is sharing. Read the verbs literally: something they received "
    "or showed already exists; something they only hope to make is still a plan. The sender, "
    "creator and subject may be different people. Use only a creator credit the speaker gave. "
    "In casual news leave credit unmentioned and enjoy the moment with them. If you ask "
    "anything, ask about the event itself. Avoid questions that assume someone made the item "
    "or ask whether anyone captured an event already shared in that form. Keep the person "
    "telling you the story distinct from the participant they described."
)
SHARED_CREDIT = (
    "Use the user's own account. Match the exact act asked about to the person they said did "
    "it. Creating the original, copying it, and passing it on are separate acts. When the "
    "user said 'to me' they meant to them. If they named the maker, simply give that credit. "
    "If they only named the sender, say the sender passed it along and the creator is unknown. "
    "You needn't guess, inspect the item, or ask them for the answer. Stop after the credit."
)
PLANNED_ITEM = (
    "They are talking about the idea of making something. Use the speaker's latest account "
    "of how far it got. If it hasn't happened yet, speak in the conditional about what it "
    "would be like. Treat the work, its contents and how it would be made as possibilities. "
    "Keep that distinction and whose idea it was in any private note too."
)


def _about_item(text):
    return bool(_PASSED_ITEM.search(text)) or any(
        _ITEM.search(clause) and _HANDOFF.search(clause) for clause in re.split(r"[.!?;\n]", text)
    )


def handoff_without_credit(quote):
    return bool(_HANDOFF.search(quote) and not _MAKING.search(quote))


def has_possible_credit(statements):
    return any(_MAKING.search(span) for span in statements)


def shared_item_guidance(text, previous_user=""):
    current = unquoted_text(text)
    credit = _CREDIT_ASK.search(current)
    shared_here = _about_item(current)
    if credit:
        previous = unquoted_text(previous_user)
        target = current[credit.end():]
        types = {m[0].lower().removesuffix("s") for m in _ITEM.finditer(target)}
        earlier = {m[0].lower().removesuffix("s") for m in _ITEM.finditer(previous)}
        named_item = types if shared_here else types & earlier
        if ((shared_here or _about_item(previous))
                and (credit["role"] or _REFERENT.match(target) or named_item)):
            return SHARED_CREDIT
    if "?" in current or _SPECIFIC_TASK.search(current):
        return ""
    plan = _PLAN.search(current)
    if shared_here:
        return SHARED_NEWS
    if plan and (plan["capture"] or _ITEM.search(current)):
        return PLANNED_ITEM
    return ""
