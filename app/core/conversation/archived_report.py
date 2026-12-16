"""Recover a few original user statements for an explicit question about their words."""
import json
import re
from datetime import timedelta
from zoneinfo import ZoneInfo

from app.core.conversation.shared_retrospective import original_rows
from app.core.infra import timephrase
from app.core.infra.time_expr import parse_time_window


HEADER = "Original user statements (sent dates, possible matches only):"
_REVISION = re.compile(
    r"^(?:correction\b|actually\b|sorry[, ]+I meant\b|I was wrong\b|make that\b)", re.I,
)


def _single_detail(subject):
    return (re.match(r"^(?:when|where|what time|what day|what date)\b", subject, re.I)
            and not re.search(r"\b(?:and|or|both|either)\b", subject, re.I))


def _compared_feature(subject):
    match = re.fullmatch(r"([a-z]{4,24}) (?:on|in|at|for) each [\w-]+", subject, re.I)
    if not match:
        return None
    word = match[1]
    return re.compile(r"\b" + word + (r"d?\b" if word.endswith("e") else r"(?:ed)?\b"), re.I)


def _different_owner(subject, statement):
    """Keep a different person's identically named activity out of a single-detail lookup."""
    if not _single_detail(subject):
        return False
    names = re.findall(r"\b([\w-]+)['’]s\s+([\w-]+)", subject.casefold())
    if len(names) != 1:
        return False
    wanted, item = names[0]
    people = set(re.findall(r"\b([\w-]+)['’]s\s+" + re.escape(item) + r"\b",
                            statement.casefold()))
    return bool(people and wanted not in people and not re.search(
        r"\b" + re.escape(wanted) + r"\b", statement, re.I))


def archive_contract(subject, *, pair=False, version=""):
    if version:
        select = ("the earliest report before correction" if version == "first"
                  else "the decision or corrected estimate, if stated")
        return (
            f'For {subject} select {select}. Statements are oldest first. '
            'Check that the subject and property match. Return {"status":"supported, '
            'ambiguous or missing","ids":[one matching message number]}. '
            'A different object cannot revise this one. If missing, use empty ids.'
        )
    if _single_detail(subject):
        return (
            f'Find the specific answer to "{subject}". Check each speaker, owner AND '
            'requested detail. One person’s location cannot answer for another. A time '
            'cannot answer where. Return {"answer":"exact detail or null",'
            '"status":"supported or missing","ids":[only the answering message ID]}. '
            'Prefer an explicit correction. Missing means empty ids.'
        )
    if pair:
        return (
            f'Which lines tell you about {subject}, even in other words? '
            'Return {"first":"how it answers or unrelated","second":"how it answers or '
            'unrelated","status":"supported, ambiguous or missing","ids":[answering ids]}. '
            'One answer is enough. Keep both for different subjects. A correction '
            'replaces an earlier answer. Missing only if neither answers.'
        )
    return (
        f'Which statements actually answer the question about {subject}? '
        'Return {"described":"what the evidence describes","asked":"what they want",'
        '"status":"missing, ambiguous or supported","ids":[matching message numbers]}. '
        'Size cannot answer price. For two subjects include both IDs. A correction '
        'replaces an earlier answer. No match means missing and empty ids.'
    )


def numbered_statements(system):
    """Only complete source lines from the archive region can attest to a quote."""
    for section in system.split(HEADER + "\n")[1:]:
        for line in section.splitlines():
            match = re.fullmatch(r"- \[(\d{1,20}), sent \d{4}-\d\d-\d\d\] (.+)", line)
            if not match:
                break
            try:
                value = json.loads(match[2])
            except ValueError:
                break
            if (isinstance(value, str) and value.isprintable()
                    and not re.search(r"[\[\]<>?]", value)):
                yield int(match[1]), value


def archived_report(db, key, subject, hits, budget, estimate, *, tz_name="system", limit=6,
                    neighbors=None):
    """Use vector hits as pointers only. SQLite owns text, speaker and session scope."""
    owner, _, session = key.partition(":")
    if not db or not owner or not session or key.endswith(":noremember") or limit <= 0:
        return "", []
    now = timephrase.now().astimezone(None if tz_name == "system" else ZoneInfo(tz_name))
    window = parse_time_window(subject, now)
    start, end = now - timedelta(days=180), now
    dated = window and (window.guardable or window.label == "today")
    if dated:
        start, end = window.start, min(now, window.end)
    # Include the same chat. Its early turns may have fallen out of the model window.
    rows = original_rows(db, owner, key, None, start, end)
    window = window if dated else None
    candidates = _matches(db, rows, hits, owner, subject, now, window)
    if not candidates and neighbors:
        wider = neighbors()
        if wider:
            candidates = _matches(db, rows, wider, owner, subject, now, window)
    return _pack(candidates, budget, estimate, now.tzinfo, limit)


def _matches(db, rows, hits, owner, subject, now, window):
    from app.core.conversation.exchange_recall import _terms
    from app.core.conversation.clarification_reply import report_subject

    rows = list(rows)
    linked = set()
    known = {row["message_id"] for row in rows}
    for hit in hits[:18]:
        if hit.source not in ("message", "memory"):
            continue
        field = "message_id" if hit.source == "message" else "source_message_id"
        mid = getattr(hit.record, field, None)
        if type(mid) is not int or mid <= 0 or mid in linked:
            continue
        linked.add(mid)
        if mid in known:
            continue
        # A semantic hit can predate the bounded scan. Never trust the index's
        # copy of the message, even when it came through an extracted memory.
        original = db.get_message_row(mid)
        if (not original or original.role != "user"
                or not original.session_id.startswith(owner + ":")
                or original.session_id == owner + ":"
                or original.session_id.endswith(":noremember")):
            continue
        sent = timephrase.parse_iso(original.created_at)
        if not sent or sent > now or (window and not window.contains(sent)):
            continue
        rows.append(dict(message_id=mid, session_id=original.session_id, role="user",
                         created_at=original.created_at, content=original.content))
    terms = _terms(subject)
    feature = _compared_feature(subject)
    candidates = []
    prior = {}
    for row in sorted(rows, key=lambda row: (row["created_at"], row["message_id"])):
        text = row["content"].strip()
        mid = row["message_id"]
        if row["role"] != "user":
            continue
        previous = prior.pop(row["session_id"], None)
        if (not text or len(text) > 500 or "?" in text
                or not text.isprintable() or re.search(r"[\[\]<>]", text) or report_subject(text)):
            continue
        if _different_owner(subject, text):
            continue
        overlap = len(terms & _terms(text))
        if feature and feature.search(text):
            # Keep short inflections that don't share a six-letter stem in
            # the candidate set. The reader still checks which options fit.
            overlap = max(overlap, 1)
        stamp = timephrase.parse_iso(row["created_at"])
        if not stamp:
            continue
        if previous and stamp - previous[0] <= timedelta(minutes=10) and _REVISION.match(text):
            overlap = max(previous[1], overlap)
        if overlap or mid in linked:
            prior[row["session_id"]] = (stamp, overlap)
            candidates.append((overlap, stamp, mid, row))
    return candidates


def _pack(candidates, budget, estimate, zone, limit):
    # Keep competing direct matches together. Don't fill spare room with unrelated
    # semantic neighbours when the subject has a literal match.
    exact = any(item[0] for item in candidates)
    selected = []
    cost = estimate(HEADER)
    for score, stamp, mid, row in sorted(candidates, reverse=True):
        if len(selected) >= min(limit, 6) or (exact and not score):
            break
        sent = stamp.astimezone(zone).date()
        quote = json.dumps(row["content"].strip(), ensure_ascii=False)
        line = f"- [{mid}, sent {sent}] {quote}"
        cost += estimate("\n" + line)
        if cost > budget:
            break
        selected.append((stamp, mid, line))
    if not selected:
        return "", []
    selected.sort()
    text = "\n".join([HEADER, *(line for _, _, line in selected)])
    if estimate(text) > budget:
        return "", []
    return text, [mid for _, mid, _ in selected]
