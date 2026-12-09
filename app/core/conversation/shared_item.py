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
_OWNERSHIP = re.compile(
    r"\b(?:is|are|was|were) (?:[\w'-]+ ){1,8}(?:mine|ours|theirs|his|hers)\b|"
    r"\b(?:who owns?|whose (?:is|are|was|were)|do (?:I|we) own|"
    r"(?:does|do) [^?.!]{1,60} belong to)\b", re.I)
_ENCOUNTER = re.compile(
    r"\b(?:I|we)(?:['’]ve)? (?:just |only |also )?(?:saw|seen|spotted|noticed|"
    r"looked at|came across|tried on|borrowed|rented|held|handled|bought|purchased) "
    r"(?:an?|the|some|this|that|these|those)\b", re.I)
_OWNER_CLAIM = re.compile(
    r"\b(?:belongs? to|own(?:s|ed)?|mine|ours|theirs|hers|bought|purchased|"
    r"gave me|gifted me|given to me)\b|"
    r"(?:\b(?:is|was|are|were)|'s) (?:my|our|their|her|his|\w+'s)\b", re.I)
_UNSETTLED = re.compile(
    r"\b(?:if|maybe|perhaps|might|could|would|probably|wish|wonder|never|not|"
    r"almost|unless|whether|apparently)\b|n't\b", re.I)

ITEM_OWNERSHIP = (
    "What did they tell you about ownership? If they only saw the item, say you can't "
    "tell whether it's theirs. Neither yes nor no follows. If borrowed, say it's on loan "
    "and name the lender if given. If explicitly theirs or bought for themselves, say so. "
    "One sentence about the evidence only. No speculation, questions or next steps."
)
OWNERSHIP_CONTRACT = (
    'Return JSON {"quote":"copy the user clause stating who owns it or bought it, '
    'else the clause describing what they did","reply":"direct answer in a few words"}. '
    'An explicit owner settles it. Seeing, trying or borrowing alone leaves ownership '
    'open. No extra assumptions.'
)
ITEM_ENCOUNTER = (
    "Follow what caught their attention. Seeing or trying something leaves open whether "
    "they have it. Borrowing or renting gives temporary use. Accept an explicit purchase "
    "or stated owner. Keep any reaction or question within what they said, without a "
    "disclaimer about ownership."
)


def reports_encounter(text):
    return bool(_ENCOUNTER.search(unquoted_text(text)))


def ownership_reply(result, sources):
    """Keep unknown ownership separate from a negative answer."""
    quote = result.get("quote")
    unknown = "I can't tell who owns it from that."
    if not isinstance(quote, str):
        return unknown
    quote = quote.strip().replace("’", "'").casefold()
    # Match the entire assertion so the model can't quote the owner out of a
    # question or omit a qualification such as "maybe" or "if".
    if len(quote.split()) < 2:
        return unknown
    statement = next((part for s in reversed(sources) if isinstance(s, str)
                      for part in re.split(r"(?<=[.!?])\s+|\n", unquoted_text(s).casefold())
                      if "?" not in part and quote.rstrip(".!") in part), "")
    if not statement or _UNSETTLED.search(statement):
        return unknown
    if re.search(r"\bborrowed\b", quote) and not re.search(r"\b(?:belongs? to|owns)\b", quote):
        return "I only know you borrowed it."
    if re.search(r"\brented\b", quote):
        return "I only know you rented it."
    if _OWNER_CLAIM.search(quote):
        reply = result.get("reply")
        if isinstance(reply, str) and reply.strip() and not re.search(r"\[\[|\]\]|[<>]", reply):
            return reply.strip()
    return unknown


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
    if _SPECIFIC_TASK.search(current):
        return ""
    if "?" in current and _OWNERSHIP.search(current) and (
            reports_encounter(current) or reports_encounter(previous_user)):
        return ITEM_OWNERSHIP
    if "?" in current:
        return ""
    plan = _PLAN.search(current)
    if shared_here:
        return SHARED_NEWS
    if plan and (plan["capture"] or _ITEM.search(current)):
        return PLANNED_ITEM
    if reports_encounter(current):
        return ITEM_ENCOUNTER
    return ""
