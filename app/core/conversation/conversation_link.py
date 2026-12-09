"""Ground an invited connection in an earlier turn or a personal recall passage."""
import re

from app.core.conversation.perspective_sources import terms
from app.core.memory.recalled_report import REPORT_HEADER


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
    'What specific detail do the new subject and an earlier user message or memory '
    'have in common? Return JSON {"shared":"concrete overlap","quote":"verbatim earlier '
    'words","link":"one natural sentence connecting them"}. If a link needs an invented '
    'purpose or story, return {"quote":null,"link":null}.'
)
_CONNECTION = re.compile(
    r"\b(?:reminds? you of|(?:tie|connect|relate|link)s? (?:in )?(?:to|with)) "
    r"(?:anything|something|what) (?:I(?:['’]ve)? (?:told you|said|mentioned|shared)|"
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


def _personal_rows(system):
    # The prompt also contains examples, general knowledge and document extracts.
    # Only the personal recall sections and source-labelled episode lines qualify.
    personal = False
    for line in system.splitlines():
        if line.endswith(("(long-term memory):", "Memories about your shared relationship:",
                          "Snippets you remembered from past chats:", REPORT_HEADER)):
            personal = True
        elif personal and line.lstrip().startswith("- "):
            yield line
        else:
            personal = False
            if re.match(r"^(?:\[[^]]+\] )?User: (?:Problem|Action taken|Latest reported result):",
                        line):
                yield line


def _supported(quote, link, rows):
    if not isinstance(quote, str) or not isinstance(link, str):
        return False
    if len(quote.split()) < 3 or not terms(quote) & terms(link):
        return False
    return any(quote.strip().casefold() in row.casefold() for row in rows)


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
    rows = [s for s in earlier if isinstance(s, str)]
    rows.extend(_personal_rows(system))
    if not _supported(quote, link, rows):
        link = "Nothing specific comes to mind."
    reply = (answer.strip() + " " + link.strip()).strip()
    return "" if re.search(r"\[\[|\]\]|[<>]", reply) else reply
