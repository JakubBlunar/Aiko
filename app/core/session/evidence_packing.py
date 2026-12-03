"""Fit the rendered retrieval region without splitting evidence from its qualifications."""

from app.llm.token_utils import chars_per_token, estimate_tokens


def pack_evidence(sections, layouts, guard, budget_tokens):
    """Return prompt text and retained ranges in the original section coordinates."""
    body = "\n\n".join(sections)
    full = "\n".join(part for part in (body, guard) if part)
    if estimate_tokens(full) <= budget_tokens:
        return full, [(0, len(body))], False

    capacity = int(budget_tokens * chars_per_token())
    if guard and len(guard) > capacity:
        guard = "No memory surfaced for the requested period."
        if len(guard) > capacity:
            return "", [], True
    available = capacity - (len(guard) + 1 if guard else 0)
    kept = []
    parts = []
    offset = 0
    for section in sections:
        room = available - (2 if parts else 0)
        if len(section) <= room:
            piece, ranges = section, [(0, len(section))]
        elif layout := layouts.get(offset):
            piece, ranges = layout.fit(room)
        else:
            piece, ranges = "", []
        if piece:
            parts.append(piece)
            available = room - len(piece)
            kept.extend((offset + lo, offset + hi) for lo, hi in ranges)
        offset += len(section) + 2
    body = "\n\n".join(parts)
    return "\n".join(part for part in (body, guard) if part), kept, True
