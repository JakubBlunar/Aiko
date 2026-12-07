"""Commit Aiko's independent ballot before either pick becomes public in chat."""
from dataclasses import dataclass
import json
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.services.history_metadata import strip_history_age_prefix
from app.core.session.session_text_utils import sanitize_assistant_text, sanitize_user_text


ACK = "I've picked mine and saved my reason. Which one do you pick?"
CLARIFY = "Give me two or three different options in double quotes, and I'll pick privately."
FAILED = "I couldn't settle on a pick that time. Shall I try those options again?"
UNKNOWN_VOTE = "Which of the listed options do you mean? My pick is still hidden."
_HIDE = re.compile(r"\b(?:keep (?:your|it|yours|the)[^.!?]{0,20}(?:hidden|secret|private)|"
                   r"hide (?:it|yours|your (?:pick|choice))|pick (?:in secret|privately)|"
                   r"don't (?:tell|show) me (?:your (?:pick|choice)|which one) yet)\b", re.I)
_OPTIONS = re.compile(r'"([^"\n]*)"|“([^”\n]*)”')
_EDIT = re.compile(r'^(?:actually[, ]+)?(?:change|replace|rename|swap)\s+["“][^"”]+["”]'
                   r'\s+(?:to|with|for)\s+["“][^"”]+["”][.!]?$', re.I)
_VOTE = re.compile(r"^(?:I (?:pick|choose|chose|picked)|my (?:vote|pick|choice) is|mine is|"
                   r"I(?:'ll| will) (?:pick|go with))\s+", re.I)
_REVEAL = re.compile(r"^(?:reveal (?:our|both) (?:picks|choices)|what were our picks)[?!.]*$",
                     re.I)


@dataclass(frozen=True)
class Round:
    opening_id: int
    options: list[str]
    choice: str | None
    reason: str | None
    user_choice: str | None
    user_reason: str | None
    vote_id: int | None


def _read(db, key):
    row = db.execute_fetchone(
        "SELECT h.opening_id,h.options,h.choice,h.reason,"
        "CASE WHEN v.content=h.vote_text THEN h.user_choice END,h.user_reason,h.vote_id "
        "FROM hidden_picks h JOIN messages m ON m.id=h.opening_id "
        "LEFT JOIN messages v ON v.id=h.vote_id WHERE h.session_id=? AND m.content=h.opening_text",
        (key,),
    )
    return Round(row[0], json.loads(row[1]), *row[2:]) if row else None


def _labels(text):
    return [sanitize_assistant_text(a or b) for a, b in _OPTIONS.findall(text)]


def _valid(options):
    return (2 <= len(options) <= 3 and all(0 < len(opt) <= 90 for opt in options)
            and len({opt.casefold() for opt in options}) == len(options)
            and all("[[" not in opt and "<|" not in opt for opt in options))


def choose_hidden_option(client, options, model, context_window, stop):
    messages = [
        {"role": "system", "content": "You are Aiko. Pick the option whose wording appeals to "
         "you personally. In one short sentence name a specific word in your pick and say what "
         "image, sound or feeling that word gives you. The other person "
         "has not voted. Return JSON with index (1-based integer) and reason (a sentence)."},
        {"role": "user", "content": json.dumps(options, ensure_ascii=False)},
    ]
    try:
        raw = "".join(client.chat_stream(messages, model=model, stop_event=stop, format_json=True,
                                         options={"num_predict": 128, "num_ctx": context_window},
                                         surface="hidden_pick"))
        if stop.is_set() or client.last_usage.done_reason != "stop":
            return None, client.last_usage
        data = json.loads(raw)
    except (RuntimeError, OSError):
        return None, None
    except ValueError:
        return None, client.last_usage
    if not isinstance(data, dict):
        return None, client.last_usage
    index, reason = data.get("index"), data.get("reason")
    if (type(index) is not int or not 1 <= index <= len(options)
            or not isinstance(reason, str) or not 4 <= len(reason.strip()) <= 280
            or any(t in reason for t in ("[[", "<|", "\n"))):
        return None, client.last_usage
    reason = sanitize_assistant_text(reason)
    return ((options[index - 1], reason) if reason else None), client.last_usage


def _seal(db, key, mid, text, options, choose):
    source = sanitize_user_text(text)
    db.execute_commit(
        "INSERT INTO hidden_picks(session_id, opening_id, opening_text, options) "
        "SELECT session_id,id,content,? FROM messages WHERE id=? AND session_id=? AND content=? "
        "ON CONFLICT(session_id) DO UPDATE SET opening_id=excluded.opening_id,"
        "opening_text=excluded.opening_text,options=excluded.options,choice=NULL,reason=NULL,"
        "vote_id=NULL,vote_text=NULL,user_choice=NULL,user_reason=NULL "
        "WHERE excluded.opening_id>opening_id OR (excluded.opening_id=opening_id "
        "AND excluded.opening_text<>opening_text)", (json.dumps(options), mid, key, source))
    current = _read(db, key)
    if not current or current.opening_id != mid:
        return "The options changed before I could pick."
    if not current.choice:
        picked = choose(options)
        if not picked:
            return FAILED
        db.execute_commit("UPDATE hidden_picks SET choice=?, reason=? WHERE session_id=? "
                          "AND opening_id=? AND opening_text=? AND choice IS NULL",
                          (*picked, key, mid, source))
    current = _read(db, key)
    return ACK if current and current.opening_id == mid and current.choice else (
        "The options changed before I could pick.")


def _vote(text, options):
    ballot = _VOTE.sub("", text, count=1)
    for label in options:
        match = re.fullmatch(r'["“]?' + re.escape(label) + r'["”]?'
                             r'(?:\s*[,—-]?\s+because\s+(.{1,280}))?[.!]?', ballot, re.I)
        if match:
            return label, sanitize_user_text(match[1] or "")
    return None


def hidden_pick_reply(db, key, mid, text, messages, choose):
    if not text or not mid or len(text) > 1200:
        return ""
    public = unquoted_text(text)
    labels = []
    opening = False
    if _HIDE.search(public):
        labels = _labels(text)
        if not labels:
            prior = next((m.get("content") for m in reversed(messages[:-1])
                          if m.get("role") == "user"), None)
            if isinstance(prior, str) and re.search(r"\bor\b", prior, re.I):
                labels = _labels(prior)
        opening = bool(labels or re.search(r"\b(?:pick|choice|titles?|options?)\b", public, re.I))
    editing = _EDIT.fullmatch(text) and _labels(text)
    explicit = _VOTE.match(text) or _REVEAL.fullmatch(text)
    previous = messages[-2] if len(messages) >= 2 else {}
    prior_text = previous.get("content") if previous.get("role") == "assistant" else None
    last_reply = strip_history_age_prefix(prior_text) if isinstance(prior_text, str) else ""
    prompted = last_reply in (ACK, UNKNOWN_VOTE)
    retry = last_reply == FAILED and re.fullmatch(r"(?:yes|sure|try again|please do)[.!]?",
                                                 text, re.I)
    if last_reply == CLARIFY and _labels(text):
        labels = _labels(text)
        opening = True
    if not (opening or editing or explicit or prompted or retry):
        return ""
    current = _read(db, key)
    if current and ((editing and current.opening_id == mid) or retry):
        source = db.get_message_row(current.opening_id)
        if source:
            return _seal(db, key, current.opening_id, source.content, current.options, choose)
    if opening or (editing and current and not current.user_choice
                   and editing[0] in current.options):
        if editing and not opening:
            old, new = editing
            labels = [new if label == old else label for label in current.options]
        if not _valid(labels):
            return CLARIFY
        return _seal(db, key, mid, text, labels, choose)
    if not current:
        return ""
    vote = _vote(text, current.options)
    if not vote and not _REVEAL.fullmatch(text):
        if prompted and _VOTE.match(text):
            return UNKNOWN_VOTE
        return ""
    if not current.choice:
        return "I haven't sealed a pick for those options yet. Let's start that round again."
    if current.user_choice and vote and not prompted and current.vote_id != mid:
        return ""
    if not current.user_choice and vote:
        source = sanitize_user_text(text)
        db.execute_commit(
            "UPDATE hidden_picks SET vote_id=?,vote_text=?,user_choice=?,user_reason=? "
            "WHERE session_id=? AND opening_id=? AND opening_id<? AND EXISTS "
            "(SELECT 1 FROM messages WHERE id=? AND session_id=? AND role='user' AND content=?) "
            "AND (vote_id IS NULL OR NOT EXISTS "
            "(SELECT 1 FROM messages WHERE id=vote_id AND content=vote_text))",
            (mid, source, *vote, key, current.opening_id, mid, mid, key, source))
        after = _read(db, key)
        if not after or after.opening_id != current.opening_id:
            return "That round changed before the reveal."
        current = after
    if not current.user_choice:
        return ACK
    reason = f" because {current.user_reason.rstrip('.!')}" if current.user_reason else ""
    return (f'You picked "{current.user_choice}"{reason}.\n'
            f'I picked "{current.choice}". {current.reason}')
