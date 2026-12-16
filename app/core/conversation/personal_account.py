"""Read a single intact personal account without giving a guess the speaker's voice."""
from dataclasses import dataclass
import json
import re
import sqlite3

from app.core.conversation.perspective_sources import terms
from app.core.infra import timephrase
from app.core.memory.participant_observation import attachment_action, attachment_words

# Restrict extractive replies to short factual checks. Other questions, including
# requests for speculation, keep the full conversational reply.
_RECALL = re.compile(r"\b(?:remember|recall|did i (?:ever )?(?:say|tell|mention)|"
                     r"what do you (?:actually )?know about my|whose)\b", re.I)
_REASON = re.compile(r"\b(?:why|my (?:reason|motivation)|what made me)\b", re.I)
_CHOICE = re.compile(r"\b(?:which|what) (?:one )?(?:appeals to you|would you "
                     r"(?:choose|pick|prefer|go for)|do you (?:prefer|like))\b", re.I)
_OTHER = re.compile(r"\b(?:guess|imagine|might|maybe|suppose|think|should|advice|"
                    r"recommend|why do you|pretend|write|quote|exactly|instead|changed|corrected|"
                    r"explain|also|compare|lately|yesterday|now|date|how long|what time)\b", re.I)
_CAUSE = re.compile(r"\b(?:because|so (?:that |I |we )|in order to|to [a-z]+ (?:the|my|a) )", re.I)

_SWAP = {"i": "you", "me": "you", "you": "I", "my": "your", "your": "my",
         "mine": "yours", "yours": "mine", "i was": "you were", "you were": "I was",
         "i am": "you are", "you are": "I am"}


@dataclass(frozen=True)
class Account:
    answer: str
    choice: str = ""


def _tool_words(message):
    """Only original complete messages, never the tool's synthesis or a memory label."""
    name = message.get("name")
    if name not in {"conversation_history", "recall"}:
        return None
    try:
        page = json.loads(message.get("content"))
    except (ValueError, TypeError):
        return None
    if not isinstance(page, dict) or page.get("error"):
        return None
    if name == "conversation_history" and page.get("status") == "no_topic_match":
        return []  # An empty literal search cannot invalidate a visible report.
    if page.get("status", "ok") != "ok":
        return None
    keys = ("hits",) if name == "recall" else ("messages", "context")
    found = []
    for key in keys:
        rows = page.get(key, [])
        if not isinstance(rows, list):
            return None
        for row in rows:
            if not isinstance(row, dict):
                return None
            if key == "hits" and row.get("source") == "memory":
                original = row.get("original_report")
                if not isinstance(original, dict) or original.get("speaker_role") != "user":
                    continue
                ids = row.get("source_message_ids")
                if (not isinstance(ids, list) or len(ids) != 1
                        or row.get("text_complete") is not True
                        or row.get("source_state") != "receipts_present"):
                    return None
                found.append((ids[0], row.get("source_session"), original.get("quote")))
                continue
            if row.get("role") != "user" or key == "hits" and row.get("source") != "message":
                continue
            if row.get("text_complete") is not True:
                return None
            mid = row.get("source_id" if key == "hits" else "message_id")
            found.append((mid, row.get("session_id"), row.get("text")))
    return found


def _roots(text):
    """Only for topic matching. Never use a stem to change the recalled wording."""
    anchors = terms(text) - {
        "remember", "recall", "reason", "say", "said", "told", "tell", "ever",
        "mention", "special", "motivation", "whose", "happened", "made",
    }
    return {word.removesuffix("ing").removesuffix("ed").removesuffix("e")
            for word in anchors}


def _single(question, records, db, session, current_id, history):
    owner = session.partition(":")[0]
    topic = _roots(question)
    accounts = set()
    seen = set()
    for mid, key, words in records:
        if not isinstance(words, str) or not topic.intersection(_roots(words)):
            continue
        if (not isinstance(key, str) or not key.startswith(owner + ":") or key == owner + ":"
                or key.endswith(":noremember")):
            return ""
        if not str(mid).isascii() or not str(mid).isdecimal() or len(str(mid)) > 18:
            return ""
        if int(mid) == current_id or (int(mid), key, words) in seen:
            continue
        try:
            row = db.get_message_row(int(mid))
        except (AttributeError, sqlite3.Error):
            return ""
        if (row is None or row.session_id != key or row.role != "user"
                or row.content != words or int(mid) >= current_id):
            return ""
        seen.add((int(mid), key, words))
        accounts.add(words)
    if len(accounts) != 1:
        return ""
    words = accounts.pop()
    # A shared adverb alone is too weak to choose an episode.
    if _REASON.search(question) and (len(topic) < 2 or not topic <= _roots(words)):
        return ""
    # A more recent remark may qualify or retract the original.
    if any(m.get("role") == "user" and m.get("content") != words
           and topic.intersection(_roots(str(m.get("content")))) for m in history):
        return ""
    return words


def _perspective(words):
    """Switch once, only where the grammatical role is unambiguous."""
    # Retain a causal link if the speaker supplied one in a second sentence.
    words = re.sub(r"\. That['’]s why ", ". That is why ", words)
    if not re.fullmatch(r"[A-Za-z -]+(?:\. [A-Za-z -]+)?[.!]?", words):
        return ""
    if re.search(r"\b(?:if|unless|would|could|might|said|told|asked|wish|"
                 r"yourselves|ourselves|myself|yourself|imagine|dreamed|think|"
                 r"plan|never|often|maybe)\b", words, re.I):
        return ""
    parts = []
    for sentence in words.rstrip(".!").split(". "):
        if not re.match(r"(?:I|You|We) |The [a-z -]+ was when |That is why ", sentence):
            return ""
        # An embedded 'you' could be subject or object. Accept it only at a
        # clause boundary. Do not silently drop an unparsed second sentence.
        for token in re.finditer(r"\byou\b", sentence, re.I):
            if token.start() and not re.search(
                    r"\b(?:when|until|after|before|while|because) $", sentence[:token.start()]):
                return ""
        result = re.sub(r"\b(?:I was|you were|I am|you are|I|you|my|your|mine|yours|me)\b",
                        lambda m: _SWAP[m[0].lower()], sentence, flags=re.I)
        parts.append(result[0].upper() + result[1:] + ".")
    return " ".join(parts)


def _answer(question, words):
    if (not words or len(words) > 200 or not words.isprintable()
            or timephrase.has_relative_deictic(words)):
        return ""
    if re.search(r"\bwhose\b", question, re.I) and not _REASON.search(question):
        if not re.search(r"\b(?:remember|recall|did|was|were|[a-z]+ed)\b", question, re.I):
            return ""
        spans = attachment_action(words)
        if (not spans or "actor" not in spans or words[slice(*spans["actor"])] not in {"I", "You"}
                or re.search(r"\b(?:their|his|her|our)\b", words, re.I)):
            return ""
        reply = attachment_words(words, "user", spans)
        for obj, owner in (("item", "owner"), ("target", "target_owner")):
            noun = words[slice(*spans[obj])]
            if not re.search(rf"\b{re.escape(noun)}\b", question, re.I):
                return ""
            if owner not in spans:
                reply += f" I don't know whose {noun} it was."
        return reply
    reply = _perspective(words)
    if not reply:
        return ""
    if _REASON.search(question) and words.startswith("I ") and ". " not in words:
        if _CAUSE.search(words):
            return "You told me " + reply[0].lower() + reply[1:]
        # A destination can be part of the very action under discussion.
        action = words.rstrip(".!").casefold()
        if (action in question.casefold() or not re.search(
                r"\b(?:for|from|since|so|to|as|due|avoid|want|like|love|hate)\b", words)):
            return "I remember " + reply[0].lower() + reply[1:-1] + ", but not why."
    if re.search(r"\b(?:who \w+ first|which (?:one )?of us \w+ first)\b", question, re.I):
        if " first" in words and re.search(r"\b(?:until|after|before)\b", words):
            return reply
        if words.startswith("We ") and not re.search(r"\b(?:first|then|before|after)\b", words):
            return reply + " I can't tell who went first."
    if (re.search(r"\b(?:made|meant|mattered|feel|felt|meaning)\b", question, re.I)
            and re.search(r"\bwhen\b", words) and "I felt " in words):
        return reply
    return ""


def personal_account(question, messages, visible, db, session, current_id):
    """Resolve just the factual part. Keep Aiko's own decision in the normal model pass."""
    if (not question or len(question) > 600 or not _RECALL.search(question)
            or _OTHER.search(question) or question.count("?") > 2
            or ":" not in session or session.startswith(":") or session.endswith(":noremember")
            or not isinstance(current_id, int) or not isinstance(visible, tuple)
            or any(m.get("images") for m in messages)):
        return None
    original = question
    choice = ""
    if _CHOICE.search(question):
        parts = re.split(r",? and (?=(?:what do you|did I|do you remember)\b)",
                         question, flags=re.I)
        if len(parts) != 2 or not _CHOICE.search(parts[0]) or not _REASON.search(parts[1]):
            return None
        choice, question = parts[0] + "?", parts[1]
    elif not re.match(r"(?:who|whose|what|(?:can|do) you (?:remember|recall)|did I)\b",
                      question, re.I):
        return None
    records = list(visible)
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("role") == "user":
            if m.get("content") != original:
                return None
            break
        if m.get("role") == "tool":
            items = _tool_words(m)
            if items is None:
                return None
            records.extend(items)
    else:
        return None
    words = _single(question, records, db, session, current_id, messages[:i])
    if answer := _answer(question, words):
        return Account(answer, choice)
    return None
