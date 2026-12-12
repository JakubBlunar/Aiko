"""Tests for the typed-proactive + activity-awareness slice of
``/api/settings`` REST surface.

Uses a MagicMock-backed ``SessionController`` so we don't pay the full
``create_web_app`` startup cost. We only configure the
``_settings.agent`` / ``_settings.tools`` slots that the endpoint
reads, plus the small handful of properties / methods the GET helper
hits to compute the response body.

What we cover here:

  - GET surfaces the four new ``proactive`` keys + the ``activity``
    block.
  - PATCH applies typed-proactive knobs and forwards the typed
    cooldown to ``ProactiveDirector.update_runtime``.
  - PATCH applies the ``activity.awareness_enabled`` toggle and
    clears any cached ``_user_active_app`` when the toggle flips off.
"""
from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.web.server import create_web_app
from web_fake_session import FakeSession


@dataclass
class _AgentBlock:
    proactive_silence_seconds: float = 45.0
    proactive_cooldown_seconds: float = 120.0
    proactive_typed_enabled: bool = True
    proactive_silence_seconds_typed: float = 240.0
    proactive_cooldown_seconds_typed: float = 600.0
    proactive_typed_when_away: bool = False
    activity_awareness_enabled: bool = False
    activity_title_allowlist: list[str] = field(default_factory=list)
    # Companion-feel knobs (I4).
    world_notice_enabled: bool = True
    grounding_line_mode: str = "off"
    touch_enabled: bool = True
    user_reactions_enabled: bool = True
    persona_touch_banner_enabled: bool = True
    persona_touch_banner_duration_seconds: int = 20
    persona_task_banner_enabled: bool = True
    # L30: the only two hypothesis knobs a live PATCH can change.
    hypothesis_invention_enabled: bool = True
    concept_hypothesis_ask_enabled: bool = True
    behavior_posture: str = "turn_based"
    live_quiet: bool = False
    live_unprompted_speech: bool = True
    live_main_wake_max_per_hour: int = 6
    live_min_gap_after_speech_ms: int = 8000
    live_mic_consented: bool = False
    live_impulse_bus_enabled: bool = False
    backchannel_audio_enabled: bool = True


@dataclass
class _ToolsBlock:
    enabled: bool = True
    get_time: bool = True
    recall: bool = True
    web_search: bool = True
    world: bool = True


@dataclass
class _EndpointingBlock:
    enabled: bool = True
    use_partial_transcript: bool = True
    phrase_silence_seconds: float = 1.0
    turn_silence_seconds: float = 3.0
    fast_close_silence_seconds: float = 0.6
    hesitation_extend_to_turn: bool = True
    barge_in_min_speech_seconds: float = 0.7


@dataclass
class _OllamaBlock:
    temperature: float = 0.6


@dataclass
class _ChatLlmBlock:
    max_tokens: int = 512


@dataclass
class _SttBlock:
    language: str | None = None


@dataclass
class _TtsBlock:
    enabled: bool = True


@dataclass
class _AudioBlock:
    earcons_enabled: bool = True


@dataclass
class _MemoryBlock:
    enabled: bool = True
    world_notice_interval_seconds: int = 300
    world_notice_cooldown_seconds: int = 3600
    world_notice_ttl_seconds: int = 1800


@dataclass
class _LoggingBlock:
    ui_log_enabled: bool = False
    ui_log_categories: list[str] = field(
        default_factory=lambda: ["ws", "channel", "settings", "voice"],
    )
    ui_log_max_batch: int = 50
    ui_log_max_payload_bytes: int = 2048


@dataclass
class _SettingsStub:
    agent: _AgentBlock = field(default_factory=_AgentBlock)
    tools: _ToolsBlock = field(default_factory=_ToolsBlock)
    endpointing: _EndpointingBlock = field(default_factory=_EndpointingBlock)
    ollama: _OllamaBlock = field(default_factory=_OllamaBlock)
    chat_llm: _ChatLlmBlock = field(default_factory=_ChatLlmBlock)
    stt: _SttBlock = field(default_factory=_SttBlock)
    tts: _TtsBlock = field(default_factory=_TtsBlock)
    audio: _AudioBlock = field(default_factory=_AudioBlock)
    memory: _MemoryBlock = field(default_factory=_MemoryBlock)
    logging: _LoggingBlock = field(default_factory=_LoggingBlock)


def _build_client() -> tuple[TestClient, MagicMock, _SettingsStub]:
    settings = _SettingsStub()
    session = FakeSession()
    session._settings = settings
    session.session_key = "u:s"
    session.effective_chat_model = "test-model"
    session.context_window_size = 8192
    session.context_window_source = "fallback"
    session.tts_provider = "fake"
    session.tts_voice = "fake"
    # Same reason as the chat_llm snapshot below: the TTS block now
    # reports the effective device and the engine catalogue, and a bare
    # MagicMock is not JSON-serialisable.
    session.get_tts_device.return_value = "cpu"
    session.describe_tts_providers.return_value = []
    session.stt_model = "fake"
    session.vad_level_threshold = 0.02
    session.vad_silence_seconds = 1.0
    session.barge_in_enabled.return_value = False
    session.available_tool_names.return_value = []
    # GET /api/settings now includes the masked chat_llm snapshot.
    # Return a real serialisable dict from the mocked accessor so
    # FastAPI's JSON encoder doesn't choke on a MagicMock placeholder.
    session._chat_llm_public_snapshot.return_value = {
        "provider": "ollama",
        "provider_preset": "",
        "model": "",
        "base_url": "",
        "has_api_key": False,
        "api_key_env": "",
        "max_tokens": 512,
        "temperature": None,
        "context_window": None,
        "keep_alive": "30m",
        "workers_use_local": True,
        "extra_headers": {},
    }
    # GET /api/settings also embeds the masked weather snapshot; return a
    # serialisable dict so FastAPI's JSON encoder doesn't choke on a mock.
    session._weather_public_snapshot.return_value = {
        "provider": "open_meteo",
        "location_name": "",
        "has_api_key": False,
    }
    # Track active-app state on the mock so the PATCH path can drop it.
    session._user_active_app = "Discord"

    def _set_active_app(app):
        if not settings.agent.activity_awareness_enabled:
            session._user_active_app = None
            return
        session._user_active_app = app

    session.set_user_active_app.side_effect = _set_active_app

    app = create_web_app(session)
    client = TestClient(app)
    return client, session, settings


def test_calendar_panel_shares_the_chat_tool_store(tmp_path):
    import json

    from app.core.infra.chat_database import ChatDatabase
    from app.llm.tools.calendar import CalendarTool

    client, session, _ = _build_client()
    session._user_id, session.session_key = "lena", "lena:practice"
    session._chat_db = ChatDatabase(tmp_path / "calendar.db")
    tool = CalendarTool(session._chat_db, session.user_id, session.session_key)
    fields = {
        "title": "Quartet practice", "starts_at": "2026-10-01T10:00:00+02:00",
        "ends_at": "2026-10-01T11:00:00+02:00", "notes": "Bring tuner",
    }
    chat_event = json.loads(tool.run({"action": "create", **fields}))["result"]
    bounds = {"starts_after": "2026-10-01T00:00:00+02:00", "starts_before": "2026-11-01T00:00Z"}
    response = client.get("/api/calendar", params=bounds)
    assert response.status_code == 200
    assert response.json() == {"events": [chat_event], "has_more": False}
    manual = client.post("/api/calendar", json={**fields, "title": "Instrument repair"})
    assert manual.status_code == 200
    event = manual.json()["event"]
    assert event["source_session"] == session.session_key
    assert json.loads(tool.run({"action": "get", "event_id": event["id"]}))["result"] == event
    invalid = client.post("/api/calendar", json={**fields, "ends_at": fields["starts_at"]})
    assert invalid.status_code == 400
    session._user_id = "other"
    assert client.get("/api/calendar", params=bounds).json()["events"] == []
    assert client.delete(f"/api/calendar/{event['id']}").status_code == 404
    session._user_id = "lena"
    for _ in range(2):
        result = client.delete(f"/api/calendar/{event['id']}")
        assert result.json()["event"]["status"] == "cancelled"
    assert client.get("/api/calendar", params=bounds).json()["events"] == [chat_event]

    for n in range(25):
        tool.run({"action": "create", **fields, "title": f"Slot {n}"})
    first = client.get("/api/calendar", params=bounds).json()
    last = client.get("/api/calendar", params={**bounds, "page": 2}).json()
    assert first["has_more"] and len(first["events"]) == 25
    assert not last["has_more"] and len(last["events"]) == 1
    assert len({row["id"] for row in first["events"] + last["events"]}) == 26


def test_calendar_permission_rebuilds_registry_and_saves_choice():
    client, session, _ = _build_client()
    assert client.get("/api/settings").json()["tools"]["calendar"] is False
    for value in (True, False):
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides") as persist:
            response = client.patch("/api/settings", json={"tools": {"calendar": value}})
        assert response.status_code == 200
        persist.assert_called_once_with({"tools": {"calendar": value}})
        assert client.get("/api/settings").json()["tools"]["calendar"] is value
    assert session.rebuild_tool_registry.call_count == 2


class GetSettingsTests(unittest.TestCase):
    def test_get_surfaces_typed_proactive_and_activity(self) -> None:
        client, _session, _settings = _build_client()
        response = client.get("/api/settings")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        proactive = body["proactive"]
        self.assertIn("typed_enabled", proactive)
        self.assertIn("silence_seconds_typed", proactive)
        self.assertIn("cooldown_seconds_typed", proactive)
        self.assertEqual(proactive["typed_enabled"], True)
        self.assertEqual(proactive["silence_seconds_typed"], 240.0)
        self.assertEqual(proactive["cooldown_seconds_typed"], 600.0)
        self.assertIn("activity", body)
        self.assertEqual(body["activity"]["awareness_enabled"], False)
        self.assertEqual(body["activity"]["title_allowlist"], [])
        self.assertEqual(body["activity"]["keep_days"], 30)


class CompanionSettingsTests(unittest.TestCase):
    """I4: the new ``companion`` block + ``audio.earcons_enabled``."""

    def test_get_surfaces_companion_and_earcons(self) -> None:
        client, _session, _settings = _build_client()
        body = client.get("/api/settings").json()
        self.assertIn("companion", body)
        comp = body["companion"]
        self.assertEqual(comp["world_notice_enabled"], True)
        self.assertNotIn("world_notice_daily_cap", comp)
        self.assertEqual(comp["world_notice_cooldown_seconds"], 3600)
        self.assertEqual(comp["grounding_line_mode"], "off")
        self.assertEqual(comp["touch_enabled"], True)
        self.assertEqual(comp["persona_touch_banner_duration_seconds"], 20)
        self.assertEqual(comp["behavior_posture"], "turn_based")
        self.assertEqual(comp["live_quiet"], False)
        self.assertEqual(comp["live_impulse_bus_enabled"], False)
        self.assertTrue(body["audio"]["earcons_enabled"])
        self.assertTrue(body["audio"]["backchannel_audio_enabled"])

    def test_task_banner_switch_is_reachable_from_the_api(self) -> None:
        """A7: the setting existed, the ``enabled`` prop existed, and
        nothing connected them -- so the toggle could not turn off.

        Both halves of the plumbing are asserted here because either one
        alone leaves the switch dead: it has to be readable (or the UI
        has no state to render) and patchable (or the UI cannot change
        it).
        """
        client, _session, settings = _build_client()
        comp = client.get("/api/settings").json()["companion"]
        self.assertIn("persona_task_banner_enabled", comp)
        self.assertTrue(comp["persona_task_banner_enabled"])

        with patch(
            "app.web.rest.sessions_settings_routes.persist_user_overrides"
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={"companion": {"persona_task_banner_enabled": False}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(settings.agent.persona_task_banner_enabled)
        persist.assert_called_once()

        comp = client.get("/api/settings").json()["companion"]
        self.assertFalse(comp["persona_task_banner_enabled"])

    def test_patch_grounding_line_mode_runs_hook(self) -> None:
        client, session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides") as persist:
            response = client.patch(
                "/api/settings",
                json={"companion": {"grounding_line_mode": "replace"}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(settings.agent.grounding_line_mode, "replace")
        session._prompt_assembler.set_grounding_line_mode.assert_called_with(
            "replace",
        )
        persist.assert_called_once()

    def test_patch_grounding_line_mode_invalid_falls_back(self) -> None:
        client, _session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides"):
            client.patch(
                "/api/settings",
                json={"companion": {"grounding_line_mode": "bogus"}},
            )
        self.assertEqual(settings.agent.grounding_line_mode, "off")

    def test_patch_world_notice_clamps_and_persists(self) -> None:
        client, _session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides") as persist:
            client.patch(
                "/api/settings",
                json={
                    "companion": {
                        "world_notice_enabled": False,
                        "world_notice_interval_seconds": 5,
                        "world_notice_cooldown_seconds": 7200,
                    },
                },
            )
        self.assertFalse(settings.agent.world_notice_enabled)
        # interval floor is 30s.
        self.assertEqual(settings.memory.world_notice_interval_seconds, 30)
        self.assertEqual(settings.memory.world_notice_cooldown_seconds, 7200)
        persist.assert_called_once()

    def test_patch_banner_duration_clamps(self) -> None:
        client, _session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides"):
            client.patch(
                "/api/settings",
                json={
                    "companion": {
                        "persona_touch_banner_duration_seconds": 9999,
                    },
                },
            )
        self.assertEqual(
            settings.agent.persona_touch_banner_duration_seconds, 120,
        )

    def test_get_surfaces_the_two_hypothesis_switches(self) -> None:
        client, _session, _settings = _build_client()
        comp = client.get("/api/settings").json()["companion"]
        self.assertTrue(comp["hypothesis_invention_enabled"])
        self.assertTrue(comp["concept_hypothesis_ask_enabled"])

    def test_patch_hypothesis_switches_takes_effect_and_persists(self) -> None:
        """No restart hook, because both workers re-read on every tick.

        Their ``enabled_provider``s read ``settings.agent`` per call, so
        setting the live object is the whole mechanism -- and the
        persisted patch is what makes it survive a restart. The numeric
        knobs are deliberately absent: those are captured at worker
        construction, so a PATCH would look like it worked.
        """
        client, _session, settings = _build_client()
        with patch(
            "app.web.rest.sessions_settings_routes.persist_user_overrides",
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={
                    "companion": {
                        "hypothesis_invention_enabled": False,
                        "concept_hypothesis_ask_enabled": False,
                    },
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(settings.agent.hypothesis_invention_enabled)
        self.assertFalse(settings.agent.concept_hypothesis_ask_enabled)
        patch_arg = persist.call_args[0][0]
        self.assertIs(
            patch_arg["agent"]["hypothesis_invention_enabled"], False
        )
        self.assertIs(
            patch_arg["agent"]["concept_hypothesis_ask_enabled"], False
        )

    def test_get_surfaces_expression_mask(self) -> None:
        client, _session, _settings = _build_client()
        comp = client.get("/api/settings").json()["companion"]
        self.assertEqual(comp["expression_mask"], "off")

    def test_patch_expression_mask_sets_and_persists(self) -> None:
        client, _session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides") as persist:
            response = client.patch(
                "/api/settings",
                json={"companion": {"expression_mask": "tsundere_light"}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(settings.agent.expression_mask, "tsundere_light")
        persist.assert_called_once()
        patch_arg = persist.call_args[0][0]
        self.assertEqual(
            patch_arg["agent"]["expression_mask"], "tsundere_light",
        )

    def test_patch_expression_mask_invalid_falls_back(self) -> None:
        client, _session, settings = _build_client()
        with patch("app.web.rest.sessions_settings_routes.persist_user_overrides"):
            client.patch(
                "/api/settings",
                json={"companion": {"expression_mask": "bogus"}},
            )
        self.assertEqual(settings.agent.expression_mask, "off")

    def test_patch_earcons_runs_runtime_hook(self) -> None:
        client, session, settings = _build_client()
        # Persistence moved with the sync it belongs to: the controller now
        # owns "settings write + tell the player + write the override".
        with patch(
            "app.core.session.web_facade_mixin.persist_user_overrides",
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={"audio": {"earcons_enabled": False}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(settings.audio.earcons_enabled)
        # The runtime hook flips the live EarconPlayer too.
        self.assertFalse(session._earcons.enabled)
        persist.assert_called_once()

    def test_patch_backchannel_audio_runs_runtime_hook(self) -> None:
        client, _session, settings = _build_client()
        with patch(
            "app.core.session.web_facade_mixin.persist_user_overrides",
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={"audio": {"backchannel_audio_enabled": False}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(settings.agent.backchannel_audio_enabled)
        persist.assert_called_once()


class PatchSettingsTests(unittest.TestCase):
    def test_enable_memory_persists_and_rejects_malformed_switch(self):
        client, _, settings = _build_client()
        settings.memory.enabled = False
        with patch("app.core.session.web_facade_mixin.persist_user_overrides") as persist:
            self.assertFalse(client.get("/api/settings").json()["memory"]["enabled"])
            self.assertEqual(client.patch("/api/settings", json={
                "memory": {"enabled": "false"}}).status_code, 400)
            result = client.patch("/api/settings", json={"memory": {"enabled": True}})
            self.assertTrue(result.json()["memory"]["enabled"])
            persist.assert_called_once_with({"memory": {"enabled": True}})

    def test_patch_typed_proactive(self) -> None:
        client, session, settings = _build_client()
        response = client.patch(
            "/api/settings",
            json={
                "proactive": {
                    "typed_enabled": False,
                    "silence_seconds_typed": 360,
                    "cooldown_seconds_typed": 1200,
                },
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(settings.agent.proactive_typed_enabled, False)
        self.assertEqual(settings.agent.proactive_silence_seconds_typed, 360.0)
        self.assertEqual(
            settings.agent.proactive_cooldown_seconds_typed, 1200.0,
        )
        # The PATCH path forwards the typed cooldown so an in-flight
        # director picks up the change without a restart.
        session._proactive.update_runtime.assert_called_with(
            cooldown_seconds_typed=1200.0,
        )

    def test_patch_typed_silence_clamps_floor(self) -> None:
        client, _session, settings = _build_client()
        response = client.patch(
            "/api/settings",
            json={"proactive": {"silence_seconds_typed": 5}},
        )
        self.assertEqual(response.status_code, 200)
        # 60 s minimum — anything shorter reads as nag-y at typed speed.
        self.assertEqual(settings.agent.proactive_silence_seconds_typed, 60.0)

    def test_patch_activity_enable_then_disable_clears_app(self) -> None:
        client, session, settings = _build_client()
        # Pretend the user enabled awareness earlier in the session and
        # an app was captured. Toggling off via PATCH must drop it.
        settings.agent.activity_awareness_enabled = True
        session._user_active_app = "Code"
        response = client.patch(
            "/api/settings",
            json={"activity": {"awareness_enabled": False}},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(settings.agent.activity_awareness_enabled)
        session.set_user_active_app.assert_called_with(None)
        self.assertIsNone(session._user_active_app)

    def test_patch_activity_enable(self) -> None:
        client, _session, settings = _build_client()
        with patch(
            "app.web.rest.sessions_settings_routes.persist_user_overrides",
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={"activity": {"awareness_enabled": True}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(settings.agent.activity_awareness_enabled)
        persist.assert_called()

    def test_patch_activity_allowlist(self) -> None:
        client, _session, settings = _build_client()
        with patch(
            "app.web.rest.sessions_settings_routes.persist_user_overrides",
        ) as persist:
            response = client.patch(
                "/api/settings",
                json={"activity": {"title_allowlist": ["Code.exe", "Cursor"]}},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            settings.agent.activity_title_allowlist, ["Code", "Cursor"],
        )
        persist.assert_called()


class LoggingSettingsRoundTripTests(unittest.TestCase):
    """``logging.ui_log_enabled`` round-trips through GET / PATCH.

    The Settings drawer's "Debug logging" toggle drives this. Flipping
    it must persist on the backend and surface back on the next GET so
    a freshly-opened tab sees the same state.
    """

    def test_get_exposes_logging_block_with_defaults(self) -> None:
        client, _session, _settings = _build_client()
        body = client.get("/api/settings").json()
        self.assertIn("logging", body)
        self.assertFalse(body["logging"]["ui_log_enabled"])
        self.assertEqual(
            body["logging"]["ui_log_categories"],
            ["ws", "channel", "settings", "voice"],
        )
        self.assertEqual(body["logging"]["ui_log_max_batch"], 50)
        self.assertEqual(body["logging"]["ui_log_max_payload_bytes"], 2048)

    def test_patch_flips_ui_log_enabled(self) -> None:
        client, _session, settings = _build_client()
        response = client.patch(
            "/api/settings",
            json={"logging": {"ui_log_enabled": True}},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(settings.logging.ui_log_enabled)
        # And the response body should reflect it so the UI can sync
        # without a follow-up GET.
        self.assertTrue(response.json()["logging"]["ui_log_enabled"])

    def test_patch_clamps_batch_and_payload(self) -> None:
        client, _session, settings = _build_client()
        client.patch(
            "/api/settings",
            json={
                "logging": {
                    "ui_log_max_batch": 9999,
                    "ui_log_max_payload_bytes": 50,
                },
            },
        )
        # 500 ceiling on the batch, 256 floor on the payload — keep the
        # rotating log from being smothered by a misbehaving client.
        self.assertEqual(settings.logging.ui_log_max_batch, 500)
        self.assertEqual(settings.logging.ui_log_max_payload_bytes, 256)


if __name__ == "__main__":
    unittest.main()
