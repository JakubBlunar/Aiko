"""Account for individual T3 concept bullets at their actual positions in the prompt."""


def render_groups(groups, spans, *, preamble=""):
    """Preserve group order and record each bullet's span within this block."""
    parts = [preamble] if preamble else []
    length = len(preamble)
    for header, rows in groups:
        if parts:
            parts.append("\n\n")
            length += 2
        parts.append(header)
        length += len(header)
        for cid, bullet in rows:
            parts.extend(("\n", bullet))
            start = length + 1
            length = start + len(bullet)
            if spans is not None:
                spans[cid] = (start, length)
    return "".join(parts)


def record_line_visibility(trace, selected, spans, offset, retained):
    """Keep complete bullets in surfaced and account for every selected ID."""
    visibility = {}
    for concept in selected:
        cid = concept.concept_id
        status = "omitted"
        if cid in spans:
            left, right = spans[cid]
            start, end = offset + left, offset + right
            if any(lo <= start and end <= hi for lo, hi in retained):
                status = "full"
            elif any(start < hi and lo < end for lo, hi in retained):
                status = "partial"
        visibility[cid] = status
    trace["line_visibility"] = [
        {"concept_id": cid, "status": status} for cid, status in visibility.items()
    ]
    trace["surfaced"] = [
        row for row in trace["surfaced"] if visibility[row["concept_id"]] == "full"
    ]
    if not trace["surfaced"] and trace["reason"] == "surfaced":
        trace["reason"] = "no_complete_line"
