"""Manual goal management through the same journal used during conversation."""
import json

from tests.test_goal_reflection_evidence import setup
from tests.test_web_server_settings import _build_client


def test_panel_shows_supported_notes_and_tracks_edits_and_archive_state():
    goals, worker, model, goal = setup({"note": ""})
    client, session, _ = _build_client()
    session._goal_store = goals
    memory = goals._memory_store
    source = memory.add("Noah tried a clear tool example.", "event", goal.embedding)
    model.payload = json.dumps({"note": source.content, "note_kind": "reported_step",
                                "evidence_memory_ids": [source.id]})
    assert worker.run()["wrote"] == 1
    goals.add_progress(goal_id=goal.id, note="I want to understand what he liked.", source="tool")

    def snapshot():
        response = client.get("/api/goals")
        assert response.status_code == 200
        row, = response.json()["goals"]
        return row

    row = snapshot()
    assert {n["label"] for n in row["progress"]} == {"Reported step", "Journal entry"}
    memory.update(source.id, content="Noah corrected which tool he tried.")
    assert [n["label"] for n in snapshot()["progress"]] == ["Journal entry"]
    path = f"/api/goals/{goal.id}"
    summary = "Learn how to describe everyday tools"
    assert client.patch(path, json={"summary": summary, "revision": row["revision"]}).is_success
    assert snapshot()["summary"] == summary == memory.get(goal.id).content
    assert memory.get(goal.id).metadata["summary"] == summary
    assert client.patch(path, json={"summary": "Overwriting an old edit",
                                    "revision": row["revision"]}).status_code == 409
    for archived in (True, False):
        result = client.patch(path, json={"archived": archived, "revision": snapshot()["revision"]})
        assert result.is_success
        assert snapshot()["archived"] is archived
        assert bool(goals.list_active()) is not archived
    assert client.patch(f"/api/goals/{source.id}", json={
        "archived": True, "revision": snapshot()["revision"],
    }).status_code == 404
    invalid = client.patch(path, json={"summary": " ", "revision": snapshot()["revision"]})
    assert invalid.status_code == 422


def test_goal_edit_retires_typed_notes_from_prior_wording_and_preserves_journal():
    goals, worker, _, goal = setup({"note": "Try a smaller example.", "note_kind": "intention"})
    assert worker.run()["wrote"] == 1
    client, session, _ = _build_client()
    session._goal_store = goals

    def snapshot():
        return client.get("/api/goals").json()["goals"][0]

    old = snapshot()
    assert [n["label"] for n in old["progress"]] == ["Intention"]
    assert client.patch(f"/api/goals/{goal.id}", json={
        "revision": old["revision"], "summary": "Explore arrangements for string quartet",
    }).is_success
    assert snapshot()["progress"] == []
    assert len(goals.list_progress(goal.id)) == 1


def test_goal_panel_reads_without_embedder_and_preserves_prior_summary_on_failed_edit():
    goals, _, _, goal = setup({"note": ""})
    client, session, _ = _build_client()
    session._goal_store, session._embedder = None, None
    session._memory_store = goals._memory_store
    original = client.get("/api/goals").json()["goals"][0]
    url = f"/api/goals/{goal.id}"
    assert client.patch(url, json={"summary": "A different goal",
                                   "revision": original["revision"]}).status_code == 503
    assert session._memory_store.get(goal.id).content == original["summary"]
    assert client.patch(url, json={"archived": True, "revision": original["revision"]}).is_success
    assert client.get("/api/goals").json()["goals"][0]["archived"]
    session._memory_store = None
    assert client.get("/api/goals").status_code == 503


def test_archiving_pinned_goal_invalidates_pending_edit():
    goals, _, _, goal = setup({"note": ""})
    goals._memory_store.set_pinned(goal.id, True)
    client, session, _ = _build_client()
    session._goal_store = goals
    edit_version = client.get("/api/goals").json()["goals"][0]["revision"]
    url = f"/api/goals/{goal.id}"
    assert client.patch(url, json={"archived": True, "revision": edit_version}).is_success
    assert goals.get_goal(goal.id).tier == "long_term"
    assert client.patch(url, json={"summary": "Edit from another window",
                                   "revision": edit_version}).status_code == 409
