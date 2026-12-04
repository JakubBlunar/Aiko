"""One reply decision when a recalled digest cannot answer for a requested reference."""
import json
import logging
import re

from app.core.memory.public_knowledge import requested_version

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


def _reference_passage(source, messages, question):
    if not _safe_quote(source, 4):
        return False
    version = requested_version(question)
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
                    and (not version or requested_version(context) == version)):
                return True
    return False


def _render(fields, messages, notes, question):
    source = fields.get("source_quote")
    reply = _GAP_REPLY
    if _reference_passage(source, messages, question):
        reply = f'The passage says, “{source.strip()}”'
    request = fields.get("separate_request")
    # A model may restate "what did I use?" in the second person. Look for an
    # independent question in the user's own words before admitting a personal answer.
    parts = re.split(r"(?<=\?)\s+|\s+and\s+(?=(?:what|which|where|when|who|how|did)\b)",
                     question, flags=re.I)
    separate = (isinstance(request, str) and bool(request.strip())
                and len(parts) > 1 and any("?" in part and not REFERENCE_QUESTION.search(part)
                                           for part in parts))
    lead = fields.get("lead_quote")
    version = requested_version(question)
    if isinstance(lead, str) and version:
        named = re.search(r"\b" + _REFERENCE + r"\b", question, re.I)
        cited_version = requested_version(lead)
        if cited_version != version and (cited_version or not named
                                         or named[0].casefold() not in lead.casefold()):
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
    with_contract = {**head, "content": head["content"] + "\n\n" + _CONTRACT}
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
