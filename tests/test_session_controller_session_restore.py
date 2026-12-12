"""Tests for last-active-session restoration in
:class:`app.core.session.session_controller.SessionController`.

When the user reloads the browser tab or restarts the app, the
controller should bring them back to the conversation they were
viewing rather than always defaulting to ``"main"``. The plumbing
involves two pieces:

1. ``switch_session`` persists the current session id under
   ``session.last_active_id`` in ``user.json`` (best-effort).
2. ``__init__`` reads that persisted id back via
   ``_resolve_initial_session_id`` with a chained fallback: persisted
   id → most-recently-active session in the chat DB → ``"main"``.

The tests below construct a partially-instantiated controller (via
``__new__``) so they can exercise just the resolver / switch surface
without booting the full app stack (TTS, MCP, model client, …).

A correction, because it cost a second investigation. The live symptom
that prompted the ``_touch_last_active_session`` work below — "it always
reopens an old conversation" — was **not** caused by the pointer
recording intent. It was caused by *this suite* writing the developer's
real ``config/user.json``: any test that drives a controller through a
turn reaches the persist call, and the ids they use are plausible enough
to be real (``main`` and ``s2`` are both genuine conversations in the
live install). Every full test run therefore repointed the app at a
months-old thread. The pointer logic was doing its job the whole time.
That is now prevented in ``conftest.py`` by an autouse redirect plus a
tripwire that fails the run if the live file is touched; the tests here
keep their own per-test redirect because they assert on file contents.
"""
from __future__ import annotations

import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock
from unittest.mock import MagicMock

from app.core.infra import settings as settings_mod
from app.core.infra.settings import USER_CONFIG_PATH as COLLECTION_USER_CONFIG_PATH
from app.core.session.session_controller import SessionController


def _make_controller() -> SessionController:
    """Build the smallest possible SessionController stub for resolver
    tests: ``_user_id`` set, ``_chat_db`` mocked, no other
    dependencies wired."""
    controller = SessionController.__new__(SessionController)
    controller._session_transition_lock = threading.RLock()
    controller._user_id = "default"
    controller._chat_db = MagicMock()
    controller._chat_db.list_sessions = MagicMock(return_value=[])
    controller._merge_buffer = {}
    controller._vocal_tone_lock = MagicMock()
    controller._vocal_tone_lock.__enter__ = MagicMock(return_value=None)
    controller._vocal_tone_lock.__exit__ = MagicMock(return_value=False)
    controller._last_vocal_tone = None
    return controller


class ResolveInitialSessionIdTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.user_json = Path(self._tmp.name) / "user.json"
        patcher = mock.patch.object(settings_mod, "USER_CONFIG_PATH", self.user_json)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _write_user_json(self, payload: dict[str, Any]) -> None:
        self.user_json.write_text(json.dumps(payload), encoding="utf-8")

    def test_persisted_last_active_id_wins_over_db(self) -> None:
        # user.json points at "abc123" — that should beat the most-recent
        # session in the DB even when the DB lists something else.
        self._write_user_json({"session": {"last_active_id": "abc123"}})
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "default:newest", "message_count": 5},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "abc123")

    def test_persisted_id_is_honoured_even_for_empty_session(self) -> None:
        # "New session" → close tab → reopen: the freshly-created empty
        # session should still be the one we land on rather than being
        # silently rerouted to whichever older session has messages.
        self._write_user_json({"session": {"last_active_id": "fresh-empty"}})
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "default:older-but-has-messages", "message_count": 12},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "fresh-empty")

    def test_falls_back_to_most_recent_when_no_persisted_id(self) -> None:
        # No user.json entry at all → use whichever session the DB lists
        # first (DB returns rows ordered by ``last_at DESC``).
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "default:recent", "message_count": 3},
            {"session_id": "default:older", "message_count": 17},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "recent")

    def test_strips_user_prefix_from_db_session_id(self) -> None:
        # ``list_sessions`` returns the composite ``user:id`` key; the
        # in-memory ``_session_id`` is the bare id (the ``session_key``
        # property re-attaches the prefix). The resolver must split.
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "alice:my-session", "message_count": 2},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "my-session")

    def test_falls_back_to_default_when_db_is_empty(self) -> None:
        # First-run experience: no user.json, no DB rows → land on the
        # primordial "main" conversation (the existing legacy default).
        controller = _make_controller()
        self.assertEqual(controller._resolve_initial_session_id(), "main")
        self.assertEqual(
            controller._resolve_initial_session_id(default="zero"), "zero",
        )

    def test_blank_persisted_id_is_ignored(self) -> None:
        # Defensive: someone hand-edited user.json to an empty string.
        # Treat it like "no preference" and continue down the chain.
        self._write_user_json({"session": {"last_active_id": "   "}})
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "default:from-db", "message_count": 1},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "from-db")

    def test_corrupt_user_json_does_not_crash_resolver(self) -> None:
        # A truncated / invalid JSON shouldn't take the app down — the
        # resolver should swallow the read failure and fall through.
        self.user_json.write_text("{not valid json", encoding="utf-8")
        controller = _make_controller()
        controller._chat_db.list_sessions.return_value = [
            {"session_id": "default:rescue", "message_count": 1},
        ]
        self.assertEqual(controller._resolve_initial_session_id(), "rescue")

    def test_db_failure_does_not_crash_resolver(self) -> None:
        # An exception from list_sessions (e.g. DB locked at startup)
        # should not propagate; the resolver lands on ``default``.
        controller = _make_controller()
        controller._chat_db.list_sessions.side_effect = RuntimeError("db locked")
        self.assertEqual(controller._resolve_initial_session_id(), "main")


class TouchLastActiveSessionTests(unittest.TestCase):
    """The pointer has to follow the transcript, not just explicit clicks.

    ``switch_session`` records **intent**. Anything that lands on a
    session without a click — the startup fallback chain, a persist that
    failed and logged at debug — leaves the pointer naming a conversation
    the user has moved on from, and the resolver honours it over the
    database. It was found a full day stale in the live install: the
    pointer said ``s2``, last used on the 10th, while 75 messages had
    since landed in another session, so every restart reopened the older
    thread.
    """

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.user_json = Path(self._tmp.name) / "user.json"
        patcher = mock.patch.object(
            settings_mod, "USER_CONFIG_PATH", self.user_json,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _persisted(self) -> str:
        body = json.loads(self.user_json.read_text(encoding="utf-8"))
        return body["session"]["last_active_id"]

    def test_a_turn_repoints_a_stale_pointer(self) -> None:
        self.user_json.write_text(
            json.dumps({"session": {"last_active_id": "s2"}}),
            encoding="utf-8",
        )
        settings_mod._config_cache.pop(str(self.user_json), None)
        controller = _make_controller()
        # Landed here via the fallback chain, not via a click.
        controller._session_id = "fa7593d7"
        controller._touch_last_active_session()
        self.assertEqual(self._persisted(), "fa7593d7")

    def test_repeat_turns_do_not_rewrite_the_file(self) -> None:
        controller = _make_controller()
        controller._session_id = "chatty"
        controller._touch_last_active_session()
        first = self.user_json.stat().st_mtime_ns
        for _ in range(10):
            controller._touch_last_active_session()
        self.assertEqual(self.user_json.stat().st_mtime_ns, first)

    def test_a_switch_marks_the_pointer_clean(self) -> None:
        """``switch_session`` already wrote it, so the first turn in the
        new session must not write it a second time."""
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("picked")
        before = self.user_json.stat().st_mtime_ns
        controller._touch_last_active_session()
        self.assertEqual(self.user_json.stat().st_mtime_ns, before)

    def test_a_blank_session_id_is_ignored(self) -> None:
        controller = _make_controller()
        controller._session_id = "   "
        controller._touch_last_active_session()
        self.assertFalse(self.user_json.exists())

    def test_a_write_failure_does_not_break_the_turn(self) -> None:
        controller = _make_controller()
        controller._session_id = "unwritable"
        with mock.patch(
            "app.core.session.lifecycle_mixin.persist_user_overrides",
            side_effect=OSError("read-only volume"),
        ):
            controller._touch_last_active_session()
        # Still dirty, so a later turn retries rather than giving up.
        self.assertEqual(controller._persisted_last_active_id, "")


class LiveConfigIsolationTests(unittest.TestCase):
    """The suite must not be able to reach the real ``user.json``.

    Stated as a test rather than left to the fixture, because the failure
    mode is invisible from inside the run: the tests all pass, and the
    damage shows up days later as the app reopening a conversation from
    May. Anything that reintroduces a live-config write should fail here
    first, and in ``conftest.py``'s teardown tripwire second.
    """

    def test_the_configured_path_is_not_the_repo_config(self) -> None:
        live = Path(__file__).resolve().parents[1] / "config" / "user.json"
        self.assertNotEqual(
            settings_mod.USER_CONFIG_PATH.resolve(), live.resolve(),
            "tests are pointed at the live user config; the autouse "
            "redirect in conftest.py is not in effect",
        )

    def test_collection_time_import_uses_disposable_config(self) -> None:
        self.assertEqual(
            COLLECTION_USER_CONFIG_PATH.resolve(),
            Path(os.environ["AIKO_USER_CONFIG"]).resolve(),
        )

    def test_each_test_starts_with_default_settings(self) -> None:
        default = json.loads(settings_mod.DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(settings_mod.read_user_overrides(), {})
        self.assertEqual(settings_mod.load_settings().assistant.name, default["assistant"]["name"])

    def test_guard_rejects_live_config_access_without_opening_it(self) -> None:
        import conftest

        live = (
            Path(conftest._original_user_config_env).expanduser()
            if conftest._original_user_config_env
            else Path(__file__).resolve().parents[1] / "config" / "user.json"
        )
        with mock.patch.object(conftest, "_live_config_accesses", []) as attempts:
            with self.assertRaisesRegex(AssertionError, "live user config"):
                conftest._reject_live_user_config_access("open", (str(live), "r", 0))
            with self.assertRaisesRegex(AssertionError, "live user config"):
                conftest._reject_live_user_config_access(
                    "os.rename", (str(live.with_suffix(".json.tmp")), str(live)),
                )
            self.assertEqual(attempts, ["open", "os.rename"])

    def test_the_by_value_importer_is_redirected_too(self) -> None:
        """``gate_tuning_store`` binds the path with ``from ... import``,
        so it holds a copy that patching the settings module does not
        reach — the trap that makes a per-test patch look sufficient."""
        from app.core.infra import gate_tuning_store

        live = Path(__file__).resolve().parents[1] / "config" / "user.json"
        self.assertNotEqual(
            Path(gate_tuning_store.USER_CONFIG_PATH).resolve(),
            live.resolve(),
        )

    def test_a_persist_lands_somewhere_disposable(self) -> None:
        """The end-to-end version: write through the real function and
        confirm the bytes went to the redirect."""
        settings_mod.persist_user_overrides(
            {"session": {"last_active_id": "isolation-probe"}}
        )
        body = json.loads(
            settings_mod.USER_CONFIG_PATH.read_text(encoding="utf-8")
        )
        self.assertEqual(body["session"]["last_active_id"], "isolation-probe")


class SwitchSessionPersistenceTests(unittest.TestCase):
    """Calling ``switch_session`` should write the new id to user.json
    so the next ``_resolve_initial_session_id`` finds it."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.user_json = Path(self._tmp.name) / "user.json"
        patcher = mock.patch.object(settings_mod, "USER_CONFIG_PATH", self.user_json)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_switch_writes_last_active_id(self) -> None:
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("abc123")
        body = json.loads(self.user_json.read_text(encoding="utf-8"))
        self.assertEqual(body, {"settings_revision": 1, "session": {"last_active_id": "abc123"}})
        self.assertEqual(controller._session_id, "abc123")

    def test_switch_preserves_unrelated_keys(self) -> None:
        # An existing avatar / tts override block must survive the switch.
        self.user_json.write_text(
            json.dumps({
                "avatar": {"scale_multiplier": 1.6},
                "tts": {"voice": "aiko1.safetensors"},
            }),
            encoding="utf-8",
        )
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("def456")
        body = json.loads(self.user_json.read_text(encoding="utf-8"))
        self.assertEqual(body["avatar"], {"scale_multiplier": 1.6})
        self.assertEqual(body["tts"], {"voice": "aiko1.safetensors"})
        self.assertEqual(body["session"], {"last_active_id": "def456"})

    def test_blank_id_is_a_noop(self) -> None:
        # An empty / whitespace switch should not mutate state or write
        # the file (the API layer already validates non-empty ids, but
        # the controller is the last line of defence).
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("   ")
        self.assertEqual(controller._session_id, "main")
        self.assertFalse(self.user_json.exists())

    def test_repeated_switches_overwrite_prior_value(self) -> None:
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("first")
        controller.switch_session("second")
        body = json.loads(self.user_json.read_text(encoding="utf-8"))
        self.assertEqual(body["session"]["last_active_id"], "second")

    def test_persistence_failure_does_not_break_switch(self) -> None:
        # The in-memory state must still flip even if the disk write
        # blows up — the user shouldn't be stuck on the old session
        # because user.json happens to be locked.
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        with mock.patch(
            "app.core.session.lifecycle_mixin.persist_user_overrides",
            side_effect=OSError("locked"),
        ):
            controller.switch_session("survives")
        self.assertEqual(controller._session_id, "survives")

    def test_round_trip_through_resolver(self) -> None:
        # End-to-end: switch persists, resolver reads back the value,
        # the next ``__init__`` would land the user on the same session.
        controller = _make_controller()
        controller._session_id = "main"
        controller._clear_merge_buffer = MagicMock()
        controller.switch_session("round-trip-ok")
        # Drop the cached read so the resolver hits the freshly-written
        # file, not whatever was cached before the persist call.
        settings_mod._config_cache.pop(str(self.user_json), None)
        fresh = _make_controller()
        self.assertEqual(
            fresh._resolve_initial_session_id(),
            "round-trip-ok",
        )


if __name__ == "__main__":
    unittest.main()
