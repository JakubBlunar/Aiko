"""One reply decision when a recalled digest cannot answer for a requested reference."""
from dataclasses import dataclass
import json
import logging
import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.memory.release_scope import scope

log = logging.getLogger(__name__)

REFERENCE_GAP = ("[No applicable external reference in this digest. "
                 "Its other notes leave the requested reference unverified.]")

_GAP_REPLY = "I don't have enough here to verify what that source says."
_REFERENCE = r"(?:guides?|manuals?|handbooks?|documentation|references?)"
REFERENCE_QUESTION = re.compile(
    r"\baccording to (?:the|a|an) (?:[\w-]+ ){0,2}" + _REFERENCE + r"\b"
    r"|\b(?:does|do|did) (?:the|a|an) (?:[\w-]+ ){0,2}" + _REFERENCE +
    r" (?:say|list|recommend|describe|specify)\b"
    r"|\b(?:in|from|according to|does) (?:edition|version) \d+(?:\.\d+)* of "
    r"(?:(?:the|a|an) )?(?:[\w-]+ ){0,3}" + _REFERENCE + r"\b", re.I)
_CITED_LINE = re.compile(r"(?:- )?\[subject=\w+; scope=\w+; domain=[\w, ]+; sources=[\d, ]+\] ")


def reference_notes(messages, question, *, recalled_gap):
    """Only take notes from a visible digest in this turn's recall, including fast tools."""
    if not messages or (not recalled_gap and messages[-1]["role"] == "user"):
        return ()
    if not REFERENCE_QUESTION.search(question) or any(m.get("images") for m in messages):
        return ()
    system = messages[0]["content"] if messages[0]["role"] == "system" else ""
    if " [excerpt-backed, " in system or "\nFrom your notes:\n" in system:
        return ()  # A separate finding or document can supply its own answer.
    contents = []
    if recalled_gap and messages and messages[0]["role"] == "system":
        contents.append(messages[0]["content"])
    for msg in reversed(messages):
        if msg["role"] == "user":
            break
        if msg["role"] != "tool":
            continue
        if msg.get("name") not in {"recall", "recall_topic"}:
            return ()  # Another tool may have answered, or performed a separate action.
        try:
            packet = json.loads(msg["content"])
        except (ValueError, TypeError):
            continue
        if (isinstance(packet, dict) and packet.get("status") in {"ok", "partial"}
                and isinstance(packet.get("hits"), list)):
            if any(isinstance(h, dict) and (h.get("source") in {"document", "message"}
                   or h.get("domain") == "external") and h.get("text") for h in packet["hits"]):
                return ()  # Let the ordinary reply consider the other retrieved evidence.
            contents.extend(h["text"] for h in packet["hits"] if isinstance(h, dict)
                            and h.get("kind") == "topic_digest" and isinstance(h.get("text"), str))
    notes = []
    for content in contents:
        if "scope=world_knowledge; domain=external;" in content:
            return ()
        inside = False
        for line in content.splitlines():
            if line.removeprefix("- ").startswith(REFERENCE_GAP):
                inside = True
            elif inside:
                match = _CITED_LINE.match(line)
                if match:
                    note = re.sub(r" \(noted [^()\n]+\)$", "", line[match.end():])
                    notes.append(note)
                else:
                    inside = False
    return tuple(notes)


_CONTRACT = (
    'Return JSON with fields "source_reply", "source_quote", "separate_request", '
    '"personal_quote" and "lead_quote". First decide what answers the source question. '
    'In source_reply, briefly assess whether the requested reference is available. '
    'Copy a verbatim passage from '
    'the requested reference supplied elsewhere into source_quote, or null if unavailable. '
    'The public reply will leave a missing answer open. Then decide what, if '
    'anything, the other notes contribute. Copy the user’s distinct personal question into '
    'separate_request and the exact passage answering it into personal_quote, otherwise null. '
    'For lead_quote, copy the sentence locating a way to verify the specific source, or null '
    'if the notes only describe a related experience. Pick a complete, self-contained passage '
    'only if you want to share it. The chosen note will be attributed separately.'
)


_ATTRIBUTION = re.compile(r"\b(?:says?|reads?|states?|lists?|specifies|recommends?|"
                          r"according to|(?:the|this) (?:passage|excerpt|text)[: ])\b", re.I)


def _safe_quote(text, minimum):
    return (isinstance(text, str) and minimum <= len(text.strip()) <= 600
            and "[[" not in text and "]]" not in text)


EDITION_GUIDE = (
    "Check the specific edition or release requested. A different edition or a publication "
    "date cannot establish its contents. Use only a complete applicable finding about the "
    "requested source. Leave the answer open if the right information is missing."
)
EDITION_CONTRACT = (
    'Return {"quote":"copy the entire public finding that answers the question, without '
    'its source label"}. Use null if no finding directly answers for this source and release.'
)


@dataclass(frozen=True)
class EditionOffer(PracticalAnswer):
    cards: tuple[str, ...] = ()


def edition_offer(question, knowledge, recent):
    """Offer only public bullets already selected by the scoped knowledge reader."""
    if (question.count("?") != 1 or not REFERENCE_QUESTION.search(question)
            or not question.endswith("?") or re.search(r"!|\.(?!\d)", question)
            or re.search(r"\b(?:imagine|invent|story|translate|guess|remember)\b", question, re.I)
            or any(_ATTRIBUTION.search(line) for line in (recent or ()) if isinstance(line, str))):
        return None
    requested = scope(question)
    if not (requested.channel or requested.number or requested.ambiguous):
        return None
    name = re.search(r"\b(?:the|an?) ((?:[\w-]+ ){1,2}" + _REFERENCE + r")\b", question, re.I)
    cards = []
    for line in (knowledge or "").splitlines():
        if line.startswith("- ") and " [" in line:
            claim, _, label = line[2:].rpartition(" [")
            if name and name[1].casefold() not in claim.casefold():
                continue
            if _safe_quote(claim, 8) and label.endswith("]") and "<" not in claim:
                cards.append(claim)
    return EditionOffer(EDITION_GUIDE, cards=tuple(cards))


def edition_reply(fields, cards, prompt):
    quote = fields.get("quote") if isinstance(fields, dict) else None
    if _safe_quote(quote, 3):
        # A selected fragment can identify a finding. Reproduce the entire
        # finding so exceptions and negations survive the reader's selection.
        matches = [line for line in cards if "- " + line + " [" in prompt
                   and re.search(r"(?<!\w)" + re.escape(quote.strip()) + r"(?!\w)", line)]
        if len(matches) == 1:
            return f'My note says, “{matches[0]}”'
    return _GAP_REPLY


def _reference_passage(source, messages, question):
    if not _safe_quote(source, 4):
        return False
    version = scope(question)
    for msg in messages:
        content = msg.get("content")
        if msg["role"] != "user" or not isinstance(content, str) or source not in content:
            continue
        # A question naming the right edition cannot authenticate an unrelated quote.
        context = ""
        for part in re.split(r"(?<=[.!?])['\"”’]?\s+", content):
            if part.rstrip().endswith("?"):
                context = ""
                continue
            context += " " + part
            attribution = _ATTRIBUTION.search(part)
            delimiters = " \t:,.!?\"'“”‘’"
            if (attribution and source.strip(delimiters)
                    == part[attribution.end():].strip(delimiters)
                    and version.applies(scope(context))):
                return True
    return False


def _personal_request(question):
    parts = re.split(r"(?<=\?)\s+|\s+and\s+(?=(?:what|which|where|when|who|how|did)\b)",
                     question, flags=re.I)
    if len(parts) > 1:
        for part in parts:
            if ("?" in part and not REFERENCE_QUESTION.search(part)
                    and re.search(r"\b(?:I|me|my|mine|we|us|our|ours)\b", part, re.I)):
                return part
    return ""


def _render(fields, messages, notes, question):
    source = fields.get("source_quote")
    reply = _GAP_REPLY
    if _reference_passage(source, messages, question):
        reply = f'The passage says, “{source.strip()}”'
    request = fields.get("separate_request")
    # A model may restate "what did I use?" in the second person. Look for an
    # independent question in the user's own words before admitting a personal answer.
    separate = isinstance(request, str) and bool(request.strip()) and _personal_request(question)
    lead = fields.get("lead_quote")
    version = scope(question)
    if isinstance(lead, str):
        named = re.search(r"\b" + _REFERENCE + r"\b", question, re.I)
        cited = scope(lead)
        # A note mentioning what a reference doesn't say isn't a way to check it.
        if (not named or not re.search(rf"\b{re.escape(named[0])}\b", lead, re.I)
                or not re.search(r"\b(?:scan|copy|photo|photograph|page|printout|link|file|"
                                 r"bookmarked|saved|kept|downloaded|screenshot)\b", lead, re.I)
                or ((version.number or version.channel or version.ambiguous)
                    and not version.applies(cited))):
            lead = None
    quotes = (fields.get("personal_quote") if separate else None, lead)
    for quote in quotes:
        if _safe_quote(quote, 8):
            for note in notes:
                # Preserve negation and qualifications on either side of a chosen fragment.
                if quote in note and _safe_quote(note, 8):
                    return f'{reply} My note says, “{note}”'
    return reply


def read_reference_reply(client, messages, notes, *, question, model, options, stop_event):
    head, *rest = messages
    contract = _CONTRACT
    if _personal_request(question):
        contract += (" There are two questions. Even if the reference is unavailable, "
                     "copy the personal question into separate_request and its whole "
                     "answering note verbatim into personal_quote, preserving names.")
    with_contract = {**head, "content": head["content"] + "\n\n" + contract}
    try:
        raw = "".join(client.chat_stream(
            [with_contract, *rest], model=model, options=options, format_json=True,
            stop_event=stop_event, surface="digest_reference_reply",
        ))
        if stop_event.is_set():
            return ""
        if client.last_usage.done_reason != "stop":
            return _GAP_REPLY
        fields = json.loads(raw)
        if not isinstance(fields, dict):
            return _GAP_REPLY
        return _render(fields, messages, notes, question)
    except Exception:
        log.debug("reference reply unavailable", exc_info=True)
        return _GAP_REPLY
