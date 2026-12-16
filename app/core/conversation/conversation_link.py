"""Ground an invited connection in an earlier turn or a personal recall passage."""
import re

from app.core.conversation.archived_report import numbered_statements
from app.core.conversation.perspective_sources import terms
from app.core.conversation.shared_item import reports_encounter
from app.core.memory.activity_reports import practical_feature
from app.core.memory.recalled_report import REPORT_HEADER
from app.core.services.history_metadata import strip_history_age_prefix


REPORT_CONTRACT = (
    'Find what the USER reported about the requested aspect. Match meaning. A negative '
    'or absence counts. Ignore assistant guesses. If the story omits this detail, return '
    '{"value":null}. For competing subjects return {"status":"ambiguous"}. Otherwise '
    'return {"quote":"complete user sentence giving the final answer after corrections",'
    '"value":"exact words answering the question"}.'
)


CONNECTION_GUIDANCE = (
    "Answer any factual question in one short sentence. Give one brief connection "
    "only if you can point to a relevant earlier message or recalled account. Stick to "
    "the actual detail, without extra guesses, backstory, diagnosis or advice. If no such "
    "source is in view, say simply that nothing comes to mind. Never guess what you have "
    "or haven't discussed. Stop there."
)
CONNECTION_CONTRACT = (
    'Return JSON {"answer":"general fact only, one sentence",'
    '"quote":"verbatim earlier user words or recall excerpt, else null",'
    '"link":"one sentence naming the related memory, else null"}. '
    'Preserve exactly who did what. Stop at the remembered detail. No interpretations, '
    'diagnosis or added history.'
)
LINK_ONLY_CONTRACT = (
    'What specific detail do the new subject and an earlier exchange have in common? '
    'Return JSON {"shared":"concrete overlap","quote":"exact earlier words by either '
    'speaker","link":"one sentence about the earlier detail or suggestion alone"}. '
    'If a link needs an invented purpose or story, return {"quote":null,"link":null}.'
)
_SHARED_LINK = (
    'In recalled chat "You said" means I, Aiko, said it. Return JSON '
    '{"quote":"verbatim earlier words from a related exchange","link":"one sentence '
    'recalling that specific detail, keeping my suggestions as my suggestions"}. '
    'If unrelated return {"quote":null,"link":null}.'
)
_USER_LINK = (
    'They ask about THEIR words. In recalled chat, "You said" is Aiko, never evidence '
    'of what the user said. Return {"quote":"exact earlier user words","link":"one '
    'sentence addressing that speaker as you, preserving ownership"}. If no relevant '
    'user words, return {"quote":null,"link":null}.'
)
_SNIPPETS = "Snippets you remembered from past chats:"
_ENCOUNTER_LINK = (
    'What specific detail do the new subject and an earlier exchange have in common? '
    'Return JSON {"shared":"concrete overlap","quote":"exact earlier words by either '
    'speaker","link":"recall ONLY the earlier detail or suggestion in one sentence"}. '
    'Leave the new sighting and ownership out. If unrelated return {"quote":null,"link":null}.'
)
_CONNECTION = re.compile(
    r"\b(?:reminds? you of|(?:tie|connect|relate|link)s? (?:in )?(?:to|with)) "
    r"(?:anything|something|what) (?:(?P<user>I)(?:['’]ve)? (?:told you|said|mentioned|shared)|"
    r"we(?:['’]ve)? (?:discussed|talked about))\b", re.I,
)


def asks_for_connection(report):
    return "?" in report and bool(_CONNECTION.search(report))


def connection_only(request):
    match = _CONNECTION.search(request)
    if not match:
        return False
    before = request[:match.start()]
    return "?" not in before and not re.search(
        r"\b(?:what|who|where|when|how|why|which)\b[^.!?]*\band\b", before, re.I)


def _their_words(request):
    match = _CONNECTION.search(request)
    return bool(match and match["user"])


def connection_contract(request, system):
    if not connection_only(request):
        return CONNECTION_CONTRACT
    if _SNIPPETS in system:
        return _USER_LINK if _their_words(request) else _SHARED_LINK
    if reports_encounter(request):
        return _ENCOUNTER_LINK
    return LINK_ONLY_CONTRACT


def _personal_rows(system, *, user_only, verbatim=False):
    # The prompt also contains examples, general knowledge and document extracts.
    # Only the personal recall sections and source-labelled episode lines qualify.
    personal = False
    snippets = False
    for line in system.splitlines():
        if line.endswith(("(long-term memory):", "Memories about your shared relationship:",
                          _SNIPPETS, REPORT_HEADER)):
            personal = True
            snippets = line.endswith(_SNIPPETS)
        elif personal and line.lstrip().startswith("- "):
            if snippets:
                # recall_format labels Aiko's own lines "You said".
                source = re.match(r'^\s*- (?:\[[^]]+\] )?(.+?) said: "(.*)"$', line)
                if source and (not user_only or source[1] != "You"):
                    yield source[2]
            elif not verbatim:
                yield line
        else:
            personal = False
            if not verbatim and re.match(
                r"^(?:\[[^]]+\] )?User: (?:Problem|Action taken|Latest reported result):", line
            ):
                yield line


def _supported(quote, link, rows):
    if not isinstance(quote, str) or not isinstance(link, str):
        return False
    if len(quote.split()) < 3 or not terms(quote) & terms(link):
        return False
    return any(quote.strip().casefold() in row.casefold() for row in rows)


def _attribute(passage):
    if re.match(r"^(?:The|It|They|That|There)\b", passage) and not re.search(
            r"\b(?:I|me|my|we|us|our|you|your)\b|[.!?]\s", passage, re.I):
        return "You said " + passage[0].lower() + passage[1:]
    return f'You said, “{passage}”'


def report_reply(result, earlier, system):
    """Aiko's own guesses and the current request cannot establish a prior report."""
    def missing():
        if any(numbered_statements(system)):
            return "I don't see that detail in the messages I found."
        # A summary can still inform ordinary recall, but isn't a verbatim quotation.
        return ("" if any(_personal_rows(system, user_only=True))
                else "I don't see that detail in what you told me here.")

    if "value" in result and result["value"] is None:
        return missing()
    archived = dict(numbered_statements(system))
    if archived and result.get("status") == "supported":
        ids = result.get("ids")
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 2
                or any(type(mid) is not int or mid not in archived for mid in ids)):
            return ""
        sources = [line for mid, line in archived.items() if mid in ids]
        if sum(map(len, sources)) > 320:
            return ""
        if len(sources) == 1:
            return _attribute(sources[0])
        if all(practical_feature(line) for line in sources):
            subjects = {re.split(r" (?:has|is) ", line, maxsplit=1)[0].casefold()
                        for line in sources}
            if len(subjects) == 2:
                details = ["t" + line[1:].rstrip(".!") for line in sources]
                return f"You said {details[0]}, and {details[1]}."
        return f'You said, “{sources[0]}” Later you added, “{sources[1]}”'
    quote, value = result.get("quote"), result.get("value")
    if not isinstance(quote, str) or not isinstance(value, str) or not value.strip():
        return ""
    quote = quote.strip()
    value = value.strip().rstrip(".!").casefold()
    if (len(quote) > 320 or not quote.isprintable() or re.search(r"[\[\]<>]", quote)
            or not value):
        return ""
    rows = [strip_history_age_prefix(m["content"]) for m in earlier
            if m.get("role") == "user" and isinstance(m.get("content"), str)]
    rows.extend(_personal_rows(system, user_only=True, verbatim=True))
    rows.extend(archived.values())
    if quote.endswith("?") and any(
        m.get("role") == "assistant" and quote in m["content"]
        for m in earlier if isinstance(m.get("content"), str)
    ):
        return missing()
    if value not in quote.casefold():
        return ""
    # Require the whole statement so dropping a negation or a qualifier can't
    # create evidence. Keep the actual wording if the retelling adds anything.
    for row in reversed(rows):
        sentences = re.split(r"(?<=[.!?])\s+", row.strip())
        for i, sentence in enumerate(sentences):
            for passage in (sentence, " ".join(sentences[i:i + 2])):
                if passage.rstrip(".!") != quote.rstrip(".!") or "?" in passage:
                    continue
                return _attribute(passage)
    return ""


def connection_reply(result, earlier, system, request):
    """Keep factual answers separate from links to an earlier account."""
    answer, quote, link = (result.get(k) for k in ("answer", "quote", "link"))
    if connection_only(request):
        answer = ""
    elif not isinstance(answer, str) or answer.strip().lower() in ("", "null", "none"):
        return ""
    else:
        # A proposed callback sometimes spills into the factual field. It
        # cannot bypass the source check by following the answer there.
        answer = re.split(r"(?<=[.!?])\s+(?=(?:you (?:told|said|mentioned)|"
                          r"we (?:discussed|talked)|i remember|in our (?:chat|conversation))\b)",
                          answer.strip(), maxsplit=1, flags=re.I)[0]
        if answer[-1] not in ".!?":
            answer += "."
    user_only = _their_words(request)
    roles = ("user",) if user_only else ("user", "assistant")
    rows = [m["content"] for m in earlier
            if m.get("role") in roles and isinstance(m.get("content"), str)]
    rows.extend(_personal_rows(system, user_only=user_only))
    if not _supported(quote, link, rows):
        link = "Nothing specific comes to mind."
    reply = (answer.strip() + " " + link.strip()).strip()
    return "" if re.search(r"\[\[|\]\]|[<>]", reply) else reply
