"""Ground conversation about a shared item in what the speaker says happened to it."""
import json
import re

from app.core.conversation.perspective_sources import terms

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
_CREATIVE_ACT = (r"made|took|filmed|recorded|wrote|drew|painted|created|composed|designed|"
                 r"carved|built|wove|knitted|crafted|came up with")
_CREDIT_ASK = re.compile(
    rf"\b(?:who (?:actually |originally |first )?(?P<act>{_CREATIVE_ACT})|"
    r"who(?:['’]s| is| was) the "
    r"(?P<role>artist|author|maker|photographer|creator|composer))\b", re.I)
_RECALL_CREDIT = re.compile(
    r"\b(?:remember|remind me|recall|(?:did i|have i) (?:ever )?(?:say|tell|mention|"
    r"describe|said|told|mentioned|described))\b", re.I)
_MAKING = re.compile(
    rf"\b(?:{_CREATIVE_ACT}|by|shot|devised|invented|author|creator|photographer|artist)\b", re.I)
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
RECALLED_CREDIT = (
    "Answer each part from the speaker's remembered account of this particular item. "
    "Give the description they actually shared. For maker credit, find words saying who "
    "made that same item. Their 'I made it' gives them credit. Describing, using or "
    "displaying it leaves its maker open, as does a credit about a different item. "
    "If the account gives no maker, say you don't know who made it and leave it there."
)
CREDIT_RECALL_CONTRACT = (
    'Return {"description":"copy the full sentence describing the item, or null if not asked",'
    '"credit":"copy the full sentence saying who made that item, or null"}. Use only the '
    "speaker's accounts of this item. Handling or displaying it does not identify its maker."
)
PLANNED_ITEM = (
    "They are talking about the idea of making something. Use the speaker's latest account "
    "of how far it got. If it hasn't happened yet, speak in the conditional about what it "
    "would be like. Treat the work, its contents and how it would be made as possibilities. "
    "Keep that distinction and whose idea it was in any private note too."
)


def credit_tool_sources(turns):
    """Recover original user words from read-only recall results on the current turn."""
    last_user = next((i for i in range(len(turns) - 1, -1, -1)
                      if turns[i]["role"] == "user"), None)
    if last_user is None:
        return [], []
    sources = []
    for msg in turns[last_user + 1:]:
        if msg["role"] != "tool":
            continue
        if msg.get("name") not in {"recall", "conversation_history"}:
            return [], []  # Let the normal turn report any other tool's result.
        try:
            page = json.loads(msg["content"])
        except (ValueError, TypeError):
            continue
        if not isinstance(page, dict):
            continue
        if msg["name"] == "recall":
            for hit in page.get("hits") or []:
                if not isinstance(hit, dict) or hit.get("text_omitted"):
                    continue
                if hit.get("source") == "message" and hit.get("role") == "user":
                    sources.append(hit.get("text"))
                report = hit.get("original_report")
                if (hit.get("source_state") == "receipts_present" and isinstance(report, dict)
                        and report.get("speaker_role") == "user"):
                    sources.append(report.get("quote"))
        else:
            for field in ("messages", "context", "message"):
                records = page.get(field)
                for row in records if isinstance(records, list) else [records]:
                    if isinstance(row, dict) and row.get("role") == "user":
                        sources.append(row.get("text"))
    return turns[:last_user + 1], [{"role": "user", "content": s} for s in sources
                                    if isinstance(s, str) and not s.endswith("…")]


def _credit_subject(request):
    return terms(_CREDIT_ASK.sub(" ", request)) - {
        "tell", "told", "mention", "remember", "recall", "remind", "said", "looked",
        "made", "describe", "described", "maker", "look", "please",
    }


def credit_accounts(rows, request):
    """Match the named subject using speaker testimony already present in the turn."""
    targets = _credit_subject(request)
    return [words for role, words in rows if role == "user" and targets & terms(words)]


def _credit_for(subject, sentence, account, request):
    # The same report can credit a different object, or credit a different act
    # (writing a song versus recording it). Keep the verb with its direct object.
    action = re.search(rf"\b({_CREATIVE_ACT}) (.+)", sentence, re.I)
    asked = _CREDIT_ASK.search(request)
    if not action:
        attribution = re.match(r"(.+?) (?:was|is) by (\S.+)", sentence, re.I)
        return bool(attribution and subject & terms(attribution[1]) and asked
                    and (asked["role"] or asked["act"].lower() in {"made", "created"}))
    verb = action[1].casefold()
    if asked and asked["act"] and asked["act"].lower() not in {"made", "created", verb}:
        return False
    if action[2].lower().startswith("by "):
        return bool(subject & terms(sentence[:action.start()]))
    if verb == "took" and not re.search(r"\b(?:photo|picture|shot)", sentence, re.I):
        return False
    obj = re.split(r"[,;]|\b(?:for|from|with|on|at|to|of|beside|after|before|and|but|which|"
                   r"that (?=\w+ed\b)|myself|herself|himself|themselves)\b", action[2],
                   maxsplit=1, flags=re.I)[0]
    if re.match(r"^(?:it|them)\b", obj, re.I):
        prior = re.split(r"(?<=[.!?])\s+", account[:account.index(sentence)].strip())[-1]
        return bool(subject & terms(prior or sentence))
    nouns = re.findall(r"[\w'-]+", obj)
    return bool(nouns and subject & terms(nouns[-1]))


def recalled_credit_reply(result, accounts, request):
    """Only speak complete sentences from a matching first-hand account."""
    if not isinstance(result, dict):
        return ""
    subject = _credit_subject(request)
    originals = {s.strip().rstrip(".!").casefold(): (s, words) for words in accounts
                 for s in re.split(r"(?<=[.!?])\s+", words)}

    def selected(field):
        value = result.get(field)
        return (originals.get(value.strip().rstrip(".!").casefold())
                if isinstance(value, str) else None)

    details = selected("description")
    credit = selected("credit")
    if credit and not _credit_for(subject, *credit, request):
        credit = None
    if not credit:
        supported = [pair for pair in originals.values() if _credit_for(subject, *pair, request)]
        if len(supported) == 1:
            credit = supported[0]
    parts = []
    if not details and re.search(r"\b(?:what|how)\b", request, re.I):
        matches = [pair for pair in originals.values()
                   if pair != credit and subject & terms(pair[0])]
        if len(matches) == 1:
            details = matches[0]
        elif len(accounts) == 1:
            # One short first-hand report is a better answer than losing the
            # description because the model shortened or combined its sentences.
            parts.append(f'You said, “{accounts[0]}”')
            if credit:
                return parts[0]
    if details and details != credit:
        detail = details[0]
        if re.match(r"^(?:The|A|An) ", detail) and not re.search(r"\b(?:my|your|I)\b", detail):
            parts.append("You said " + detail[:1].lower() + detail[1:])
        else:
            parts.append(f'You said, “{detail}”')
    if credit:
        sentence = credit[0]
        if re.fullmatch(r"I [\w -]+ myself[.!]?", sentence) and not re.search(
            r"\b(?:my|me|your)\b", sentence, re.I
        ):
            parts.append("You " + sentence[2:].replace("myself", "yourself"))
        else:
            parts.append(f'You said, “{sentence}”')
    else:
        parts.append("I don’t remember who made it.")
    return " ".join(parts)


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
    if "attached" in current.casefold():
        from app.core.memory.actor_revision import actor_contrast
        from app.core.memory.participant_observation import attachment_action

        if actor_contrast(current) or attachment_action(current):
            return ""  # The object need not be a file or a shared work.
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
        if (_RECALL_CREDIT.search(current) and not _SPECIFIC_TASK.search(current)
                and re.search(r"\b(?:i|my|our|that|those|it|them)\b", current, re.I)):
            return RECALLED_CREDIT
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
