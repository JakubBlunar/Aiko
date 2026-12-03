"""Account for individual T3 concept bullets at their actual positions in the prompt."""


from app.core.infra.text_layout import row_visibility


def record_line_visibility(trace, selected, spans, offset, retained):
    """Keep complete bullets in surfaced and account for every selected ID."""
    visibility = {}
    for concept in selected:
        cid = concept.concept_id
        visibility[cid] = row_visibility(spans.get(cid), offset, retained)
    trace["line_visibility"] = [
        {"concept_id": cid, "status": status} for cid, status in visibility.items()
    ]
    trace["surfaced"] = [
        row for row in trace["surfaced"] if visibility[row["concept_id"]] == "full"
    ]
    if not trace["surfaced"] and trace["reason"] == "surfaced":
        trace["reason"] = "no_complete_line"
