from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.core.conversation import wants_ledger as wl
from app.core.goals.goal_conversation import goal_opening, settle_invitation
from app.core.goals.goal_families import goal_families, invitations, project_goal_wants
from app.core.infra import timephrase


NOW = datetime(2026, 8, 24, 16, tzinfo=timezone.utc)


def goal(mid, content, age=0):
    stamp = (NOW - timedelta(days=age)).isoformat()
    return SimpleNamespace(id=mid, content=content, created_at=stamp,
                           metadata={}, embedding=[1., 0.])


def test_delivered_topic_and_answer_settle_the_exact_invitation_across_restart():
    row = goal(1, "Learn lino printing")
    store = SimpleNamespace(list_active=lambda: [row], get=lambda mid: row)
    session = SimpleNamespace(_memory_store=store, _embedder=SimpleNamespace(
        embed=lambda text: [0., 1.] if "basil" in text else [1., 0.]))
    pending = {"goal_ref": "goal:1"}
    assert goal_opening(session, pending, "I watered the basil.") is None
    opened = goal_opening(session, pending, "Hello.\n\nShall we try the blue ink?")
    assert opened[0].endswith("ink?")
    state, _ = wl.add_want(wl.LedgerState(), text=row.content, source="goal", kind="steer",
                           source_ref="goal:1", now=NOW)
    kv = {wl.KV_WANTS_LEDGER: wl.serialize(state)}
    db = SimpleNamespace(kv_get=kv.get, kv_set=kv.__setitem__)
    with timephrase.scoped_now(lambda: NOW):
        settle_invitation(db, "goal:1", "another-want")
        assert wl.deserialize(kv[wl.KV_WANTS_LEDGER]).wants
        settle_invitation(db, "goal:1", state.wants[0].id)
    assert not wl.deserialize(kv[wl.KV_WANTS_LEDGER]).wants
    assert not invitations(store, dict(kv).get, NOW, 5)


def test_overlapping_directions_share_one_place_and_cooldown_without_merging_journals():
    rows = [goal(2, "Build a small shelf of shared memories with Robin"),
            goal(1, "Keep building shared memories with Robin"),
            goal(3, "Keep building shared memories with Robin on tired nights"),
            goal(4, "Keep a shared little diary for Robin while apart")]
    store = SimpleNamespace(list_active=lambda: rows)
    assert [[r.id for r in f] for f in goal_families(rows)] == [[4], [1, 2, 3]]
    offers = invitations(store, {"goal_invitation.handled.goal:2": NOW.isoformat()}.get, NOW, 5)
    assert set(offers) == {"goal:4"}
    state, _ = wl.add_want(wl.LedgerState(), text=rows[0].content, source="goal",
                           source_ref="goal:2", kind="steer", now=NOW)
    assert not project_goal_wants(state, offers).wants
    assert not invitations(store, {}.get, NOW + timedelta(days=8), 5)


def test_shorter_later_goal_groups_without_collapsing_opposite_aims():
    rows = [goal(1, "Learn blues piano"), goal(2, "Learn piano"),
            goal(3, "Teach blues piano"), goal(4, "Learn piano without a score")]
    assert [[r.id for r in f] for f in goal_families(rows)] == [[4], [3], [1, 2]]


def test_normal_thread_provider_settles_before_another_offer_but_preview_does_not():
    from app.core.conversation.thread_ownership import OwnedThread
    from app.core.session.inner_life_part3 import InnerLifePart3Mixin
    from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt

    state, _ = wl.add_want(wl.LedgerState(), text="Practice folding maps", kind="steer",
                           source="goal", source_ref="goal:8", now=NOW)
    kv = {wl.KV_WANTS_LEDGER: wl.serialize(state)}
    host = SimpleNamespace(_settings=SimpleNamespace(agent=SimpleNamespace()),
                           _chat_db=SimpleNamespace(kv_get=kv.get, kv_set=kv.__setitem__),
                           _embedder=SimpleNamespace(embed=lambda _: [1., 0.]),
                           _owned_thread=OwnedThread("Shall we try the blue paper?", "initiative",
                               [1., 0.], goal_ref="goal:8", want_id=state.wants[0].id))
    token = current_attempt.set(SurfaceAttempt(preview=True))
    try:
        assert not InnerLifePart3Mixin._render_thread_ownership_block(host, "Use the thin sheet.")
    finally:
        current_attempt.reset(token)
    assert host._owned_thread and not kv.get("goal_invitation.handled.goal:8")
    assert not InnerLifePart3Mixin._render_thread_ownership_block(host, "Use the thin sheet.")
    assert not host._owned_thread and kv.get("goal_invitation.handled.goal:8")
