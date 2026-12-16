"""Controller-level tests for the follow-up cue provider.

Exercises :meth:`InnerLifeProvidersMixin._render_follow_up_block` via a
minimal mixin host stub (the same approach as
``tests/test_forward_curiosity_provider.py``). Focuses on the provider
plumbing: master-switch gate, the surfacing watermark (one-shot),
empty-ring silence, the optional LLM question suffix, and the force-next
bypass.

Unlike the K34 gap-return cues, the follow-up cue is time-anchored and
independent of the ``_gap_cue_surfaced`` family — it surfaces on the
very next turn after a plan's event time passes, regardless of any other
gap cue.
"""
from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from typing import Any

from app.core.proactive.follow_up_worker import FOLLOW_UP_JOURNAL_KEY
from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin


class _FakeChatDb:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def kv_get(self, key: str) -> str | None:
        return self.store.get(key)

    def kv_set(self, key: str, value: str) -> None:
        self.store[key] = value


def _make_agent_settings(**overrides: Any) -> SimpleNamespace:
    base = dict(follow_up_enabled=True)
    base.update(overrides)
    return SimpleNamespace(**base)


class _Host(InnerLifeProvidersMixin):
    def __init__(
        self,
        *,
        cues: list[dict[str, Any]] | None = None,
        force_next: bool = False,
        agent_settings: SimpleNamespace | None = None,
    ) -> None:
        self._settings = SimpleNamespace(
            agent=agent_settings or _make_agent_settings(),
        )
        self._chat_db = _FakeChatDb()
        if cues:
            self._chat_db.store[FOLLOW_UP_JOURNAL_KEY] = json.dumps(cues)
        self.debug_overrides.arm("follow_up_force_next", force_next)
        self.user_display_name = "Jacob"


def _cue(
    at: str = "2026-06-13T18:55:00+00:00",
    question: str = "",
) -> dict[str, Any]:
    return {
        "at": at,
        "plan": "you were planning to take a bath and watch anime later "
        "this evening",
        "clock": "20:55",
        "question": question,
        "source_id": "7",
        "event_time": "2026-06-13T18:55:00+00:00",
    }


class MasterSwitchTests(unittest.TestCase):
    def test_disabled_returns_empty(self) -> None:
        host = _Host(
            cues=[_cue()],
            agent_settings=_make_agent_settings(follow_up_enabled=False),
        )
        self.assertEqual(host._render_follow_up_block(), "")


class SurfacingTests(unittest.TestCase):
    def test_fires_and_advances_watermark(self) -> None:
        host = _Host(cues=[_cue()])
        out = host._render_follow_up_block()
        self.assertTrue(out.startswith("Earlier"))
        self.assertIn("you were planning to take a bath", out)
        self.assertIn("ask how it went", out)
        self.assertIn("20:55", out)
        # Watermark advanced to the cue timestamp.
        self.assertEqual(
            host._chat_db.store.get("follow_up.last_surfaced_at"),
            _cue()["at"],
        )

    def test_empty_ring_silent(self) -> None:
        host = _Host(cues=[])
        self.assertEqual(host._render_follow_up_block(), "")

    def test_already_surfaced_is_silent(self) -> None:
        host = _Host(cues=[_cue()])
        host._chat_db.store["follow_up.last_surfaced_at"] = _cue()["at"]
        self.assertEqual(host._render_follow_up_block(), "")

    def test_optional_llm_question_appended(self) -> None:
        host = _Host(cues=[_cue(question="How was the bath and the anime?")])
        out = host._render_follow_up_block()
        self.assertIn("How was the bath and the anime?", out)

    def test_independent_of_gap_cue_flag(self) -> None:
        # Even when a gap cue already surfaced, the follow-up still fires
        # (it does not read or set _gap_cue_surfaced).
        host = _Host(cues=[_cue()])
        host._gap_cue_surfaced = True
        out = host._render_follow_up_block()
        self.assertTrue(out.startswith("Earlier"))
        # It must NOT clobber the gap-cue flag either way.
        self.assertTrue(host._gap_cue_surfaced)


class ForceNextTests(unittest.TestCase):
    def test_force_next_bypasses_watermark(self) -> None:
        host = _Host(cues=[_cue()], force_next=True)
        host._chat_db.store["follow_up.last_surfaced_at"] = _cue()["at"]
        out = host._render_follow_up_block()
        self.assertTrue(out.startswith("Earlier"))
        # Force flag consumed.
        self.assertFalse(host.debug_overrides.peek("follow_up_force_next"))


def test_lookahead_draft_waits_for_the_scheduled_time():
    from datetime import timedelta

    from app.core.infra import timephrase

    now = timephrase.utcnow()
    cue = dict(_cue(), event_time=(now + timedelta(minutes=20)).isoformat())
    host = _Host(cues=[cue])
    assert not host._render_follow_up_block()
    assert not host._chat_db.kv_get("follow_up.last_surfaced_at")
    with timephrase.scoped_now(lambda: now + timedelta(hours=1)):
        assert "ask how it went" in host._render_follow_up_block()
        assert not host._render_follow_up_block()


def test_plan_boundary_and_intervening_news_are_checked_at_delivery(tmp_path):
    from contextlib import closing

    import numpy as np

    from app.core.infra.chat_database import ChatDatabase
    from app.core.memory.memory_store import MemoryStore
    from app.core.proactive.event_invitation import invitation, invitation_open, offer_still_open
    from scripts.event_invitation_replay import Host

    path = tmp_path / "events.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        host = Host(db, store)
        for i, (extra, expected) in enumerate((
            ("I'll tell you when I'm ready.", False),
            ("Please don't ask how it went.", False),
            ("I will let you know in my own time.", False),
            ('My friend said "I will tell you when I am ready."', True),
            ("Ask me how it went.", True),
        )):
            mid = db.add_message("fiction:earlier", "user", f"I have a reading. {extra}")
            memory = store.add(f"Mira has a reading at {i + 1} pm.", "event",
                               np.ones(4), source_session="fiction:earlier",
                               source_message_id=mid, skip_dedupe=True)
            assert invitation_open(memory, store, "fiction") is expected
            assert (invitation(memory, store, "fiction") == "asked") == extra.startswith("Ask")
            assert not invitation_open(memory, store, "other")
            cue = {"source_id": str(memory.id)}
            assert offer_still_open(cue, store, db, host.session_key, "fiction") is expected
        db.add_message(host.session_key, "user", "The reading went well!")
        assert not offer_still_open(cue, store, db, host.session_key, "fiction")
        assert not offer_still_open({"source_id": "999"}, store, db, host.session_key, "fiction")


if __name__ == "__main__":
    unittest.main()
