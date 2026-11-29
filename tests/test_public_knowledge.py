from types import SimpleNamespace

from app.core.memory.public_knowledge import browse, personal_recall, prompt_line, status


def row(mid, **metadata):
    return SimpleNamespace(id=mid, content="The gallery opens at nine except on Sundays.",
                           metadata=metadata, tier="long_term")


def test_old_claims_keep_identity_and_strength_when_browsed():
    records = [row(1), row(2, source_url="https://gallery.example/hours"),
               row(3, source_url="javascript:alert(1)")]
    store = SimpleNamespace(iter_by_kind=lambda kind: records if kind == "knowledge" else [])
    assert browse(store, "gallery", 0, 2)["total"] == 3
    assert browse(store, "gallery.example", 0, 2)["items"][0]["id"] == 2
    assert "URL only" in prompt_line(records[1])
    assert "untraced" in prompt_line(records[2])


def test_stale_and_disputed_rows_remain_inspectable():
    assert status(row(1, valid_until="2001-01-01")) == "expired"
    assert status(row(2, superseded_by=4)) == "superseded"
    assert status(row(3, flags={"conflict": True})) == "disputed"
    assert personal_recall("What did we decide about the gallery?")
    assert not personal_recall("When did the gallery open?")
