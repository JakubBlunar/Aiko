"""Render grouped prompt rows and retain their source positions."""


class GroupLayout(dict):
    """Source spans plus the shared framing needed to render a subset of rows."""

    def __init__(self):
        super().__init__()
        self.groups = []
        self.preamble = ""

    def fit(self, capacity):
        parts = []
        kept = []
        used = 0
        for header, rows in self.groups:
            # Unkeyed guidance applies to every source in its group.
            framing = len(header) + sum(1 + len(line) for key, line in rows if key is None)
            if parts:
                framing += 2
            elif self.preamble:
                framing += len(self.preamble) + 2
            selected = set()
            for key, line in rows:
                if key is None:
                    continue
                cost = len(line) + 1 + (0 if selected else framing)
                if used + cost <= capacity:
                    used += cost
                    selected.add(key)
                    kept.append(self[key])
            if selected:
                parts.append((header, [(key, line) for key, line in rows
                                       if key is None or key in selected]))
        text = render_groups(parts, preamble=self.preamble) if parts else ""
        return text, kept


def render_groups(groups, spans=None, *, preamble=""):
    """Map row keys to half-open spans. Unkeyed rows still occupy space."""
    if isinstance(spans, GroupLayout):
        spans.groups = [(header, tuple(rows)) for header, rows in groups]
        spans.preamble = preamble
        groups = spans.groups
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
