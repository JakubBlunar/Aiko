"""Render grouped prompt rows and retain their source positions."""


def render_groups(groups, spans=None, *, preamble=""):
    """Map row keys to half-open spans. Unkeyed rows still occupy space."""
    parts = [preamble] if preamble else []
    length = len(preamble)
    for header, rows in groups:
        if parts:
            parts.append("\n\n")
            length += 2
        parts.append(header)
        length += len(header)
        for key, line in rows:
            parts.extend(("\n", line))
            start = length + 1
            length = start + len(line)
            if spans is not None and key is not None:
                spans[key] = (start, length)
    return "".join(parts)


def row_visibility(span, offset, retained):
    if span is not None:
        start, end = offset + span[0], offset + span[1]
        if any(lo <= start and end <= hi for lo, hi in retained):
            return "full"
        if any(start < hi and lo < end for lo, hi in retained):
            return "partial"
    return "omitted"
