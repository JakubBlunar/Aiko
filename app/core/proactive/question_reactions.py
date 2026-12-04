"""Read explicit reactions to an identified cue question from its retained exchange."""
from __future__ import annotations

import re
from datetime import timedelta

from app.core.concepts.hypothesis_expression import direct_questions, subject_words
from app.core.infra import timephrase
from app.core.memory.recall_records import owned
from app.core.proactive.cue_store import _decode_payload


_REACTION = re.compile(
    r"(?:(?P<welcome>i(?:'m| m| am) (?:glad|happy) you asked|i appreciated you asking)"
    r"|(?:i wish|i(?:'d| d| would) rather) you hadn[' ]t asked|i didn[' ]t like you asking) about "
    r"(?P<subject>[\w'-]+(?: [\w'-]+){0,11})[.!]*", re.I)
_QUALIFICATION = re.compile(r"\b(but|actually|unless|except|sarcas\w*|kidding|joking|regret\w*|"
                            r"take (?:it|that) back|changed my mind|mean\w* the opposite|"
                            r"didn't mean|hated?|uncomfortable|wish|ask|asked|asking|though)"
                            r"\b", re.I)


def explicit_reaction(question, reply):
    """A first-person statement about the act of asking, with its named subject."""
    first, *rest = re.split(r"(?<=[.!?])\s+", reply.strip().replace("’", "'"))
    match = _REACTION.fullmatch(first)
    if not match or _QUALIFICATION.search(" ".join(rest)):
        return None
    subject = re.sub(r"^(?:the|my|a|an) ", "", match["subject"].lower())
    if len(subject_words(subject)) < 2 or not re.search(
            r"(?<!\w)" + re.escape(subject) + r"(?!\w)", question.casefold()):
        return None
    return "welcomed" if match["welcome"] else "unwelcome"


def reaction_report(db, user_id, *, window_days=None, cue=None):
    """One retained ask per pool row. Only inspect the feedback attributed to its own turn."""
    params = [user_id]
    since = ""
    if window_days is not None:
        since = " WHERE last_asked_at >= ?"
        params.append((timephrase.utcnow() - timedelta(days=max(0, window_days))).isoformat())
    rows = db._get_conn().execute("""
        WITH asks AS (
            SELECT p.id, p.cue_type, p.payload, p.last_asked_at,
                   CASE WHEN json_valid(p.payload)
                        THEN json_extract(p.payload, '$.asked_message_id') END AS ask_id
            FROM cue_pool p WHERE p.user_id=? AND p.ask_count>0
        ), counted AS (
            SELECT *, COUNT(*) OVER (PARTITION BY ask_id) AS claimants FROM asks
        )
        SELECT id, cue_type, payload, claimants FROM counted
        """ + since + " ORDER BY last_asked_at DESC, id DESC", params)

    counts = dict(retained_asks=0, linked_pairs=0, welcomed=0, unwelcome=0, unknown=0)
    examples = []
    for cid, family, raw, claimants in rows:
        if cue and family != cue:
            continue
        counts["retained_asks"] += 1
        payload = _decode_payload(raw)
        pair = _linked_pair(db, user_id, family, payload) if claimants == 1 else None
        if pair:
            ask_id, reply_id, question, reply = pair
            counts["linked_pairs"] += 1
            reaction = explicit_reaction(question, reply)
            if reaction:
                counts[reaction] += 1
                if len(examples) < 20:
                    examples.append(dict(cue_id=cid, cue=family, assistant_message_id=ask_id,
                                         user_message_id=reply_id, reaction=reaction))
                continue
        counts["unknown"] += 1
    return {**counts, "recent_explicit": examples}


def _linked_pair(db, owner, family, payload):
    ask_id = payload.get("asked_message_id")
    session = payload.get("asked_session_id")
    question = payload.get("asked_text") if payload.get("ask_verified") is True else None
    if family == "long_arc_callback" and payload.get("repair_revision"):
        question = payload.get("question")
    if (type(ask_id) is not int or not isinstance(session, str) or not session
            or not owned(session, owner)
            or not isinstance(question, str) or not question or payload.get("competing_question")):
        return None
    feedback = payload.get("feedback")
    if not isinstance(feedback, list):
        return None
    reply_ids = {f["user_message_id"] for f in feedback if isinstance(f, dict)
                 and f.get("assistant_message_id") == ask_id
                 and type(f.get("user_message_id")) is int and f["user_message_id"] > ask_id}
    if not reply_ids:
        return None
    reply_id = min(reply_ids)
    pair = db._get_conn().execute("""
        SELECT a.content, u.content FROM messages a JOIN messages u ON u.session_id=a.session_id
        WHERE a.id=? AND u.id=? AND a.session_id=? AND a.role='assistant' AND u.role='user'
          AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.id>a.id AND m.id<u.id
                          AND m.session_id=a.session_id)
        """, (ask_id, reply_id, session)).fetchone()
    if pair and direct_questions(pair[0]) == [question]:
        return ask_id, reply_id, question, pair[1]
    return None
