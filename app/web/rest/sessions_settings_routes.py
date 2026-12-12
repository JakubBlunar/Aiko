from __future__ import annotations

from app.web.build_info import BACKEND_BUILD

import json
import logging
import threading
import time
from uuid import uuid4
from typing import Any
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.core.infra import crash_logging
from app.core.infra.settings import _norm_api_style, _parse_grounding_line_mode
from app.core.infra.settings import LlmProvider, persist_user_overrides, settings_revision
from app.core.session.lifecycle_mixin import DisplayNameAlreadySet
from app.llm.factory import build_probe_client
from app.llm.probe_errors import classify_probe_error
from app.web.server import _search_public_snapshot


log = logging.getLogger("app.web.server")

# Model names with a pull in flight. Guards against a double-click
# starting two downloads of the same multi-GB model; ``set`` mutation
# from the request thread + the worker thread is safe under the GIL for
# these single ``add`` / ``discard`` calls.
_active_pulls: set[str] = set()


def _activity_keep_days(memory: Any) -> int:
    try:
        return max(0, int(getattr(memory, "activity_keep_days", 30)))
    except (TypeError, ValueError):
        return 30


def _activity_title_allowlist(agent: Any) -> list[str]:
    raw = getattr(agent, "activity_title_allowlist", None)
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(item) for item in raw]


def register(app, session, hub, _broadcast_context_window, live_session) -> None:
    """REST routes: sessions settings routes."""
    from app.web.rest import archive_routes, message_history_routes, provider_usage_routes

    provider_usage_routes.register(app, session)
    message_history_routes.register(app, session, hub)
    archive_routes.register(app, session)
    from app.web.rest import plugin_routes, pronunciation_routes, walkthrough_routes
    walkthrough_routes.register(app, session, hub)
    pronunciation_routes.register(app, session)
    plugin_routes.register(app, session, hub)

    @app.get("/api/sessions")
    def list_sessions() -> JSONResponse:
        rows = session.list_sessions()
        active = session.session_key
        return JSONResponse({
            "active": active,
            "sessions": rows,
        })

    @app.post("/api/sessions/new")
    def new_session() -> JSONResponse:
        new_id = session.new_session()
        hub.broadcast({"type": "session_changed", "session": session.session_key})
        _broadcast_context_window()
        return JSONResponse({"session_id": new_id, "session_key": session.session_key})

    @app.post("/api/sessions/switch")
    async def switch_session(payload: dict[str, str]) -> JSONResponse:
        session_id = (payload.get("session_id") or "").strip()
        if not session_id:
            raise HTTPException(400, "missing session_id")
        # ``session_id`` from list_sessions is the full key (``user:id``).
        # Strip the user prefix if present so switch_session stores just the id.
        if ":" in session_id:
            session_id = session_id.split(":", 1)[1]
        session.switch_session(session_id)
        hub.broadcast({"type": "session_changed", "session": session.session_key})
        _broadcast_context_window()
        return JSONResponse({"session_key": session.session_key})

    @app.get("/api/sessions/{session_id}/export")
    def export_transcript(session_id: str):
        return JSONResponse(session.export_chat_transcript(session_id),
                            headers={"Cache-Control": "no-store"})

    @app.delete("/api/sessions/{session_id}")
    def delete_session(session_id: str, memories: bool = False, diary: bool = False,
                       active_only: bool = False) -> JSONResponse:
        from app.core.session.message_history import HistoryConflict
        try:
            session.erase_stored_chat(session_id, memories=memories, diary=diary,
                                      active_only=active_only)
        except HistoryConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        clear_id = uuid4().hex
        hub.broadcast({"type": "history_cleared", "session": session_id, "clear_id": clear_id})
        return JSONResponse({"deleted": session_id, "clear_id": clear_id})

    @app.post("/api/sessions/clear")
    def clear_active(expected_session: str | None = None) -> JSONResponse:
        cleared = session.clear_conversation_memory(expected_session=expected_session)
        if cleared is None:
            raise HTTPException(409, "The active chat changed. Open the chat you want to clear.")
        clear_id = uuid4().hex
        hub.broadcast({"type": "history_cleared", "session": cleared, "clear_id": clear_id})
        return JSONResponse({"cleared": cleared, "clear_id": clear_id})

    @app.get("/api/sessions/{session_id}/messages")
    def session_messages(
        session_id: str,
        limit: int = 200,
        before_id: int | None = None,
        after_id: int | None = None,
    ) -> JSONResponse:
        """Return a session's messages, oldest-first.

        Default (``before_id`` omitted): the most-recent ``limit`` rows —
        the existing initial-load contract. When ``before_id`` is given,
        return up to ``limit`` rows *immediately older* than that id
        (keyset "load older" pagination for the chat UI). A short page
        (fewer than ``limit`` rows) signals there's no more history.
        """
        capped = max(1, min(limit, 1000))
        if before_id is not None and after_id is not None:
            raise HTTPException(400, "Choose one message cursor.")
        rows = session.get_session_messages(
            session_id, limit=capped, before_id=before_id,
            **({"after_id": after_id} if after_id is not None else {}),
        )

        def _json_or_none(raw: str | None) -> Any:
            # Reactions / gestures persist as JSON strings; decode so the
            # client can restore the reaction counters + gesture badges on
            # a history reload. Bad/empty JSON degrades to None silently.
            if not raw:
                return None
            try:
                return json.loads(raw)
            except (ValueError, TypeError):
                return None

        # ``id`` is included for the schema-v7 "mark as moment" action;
        # ``reactions`` / ``gestures`` (schema v15, K31/K32) are included so
        # the counters + badges survive a reload. Callers that don't need
        # them can ignore the fields.
        return JSONResponse([
            {
                "id": int(r.id),
                "role": r.role,
                **({"client_send_id": r.client_send_id} if getattr(r, "client_send_id", None)
                   else {}),
                "content": r.content,
                "created_at": r.created_at,
                "reactions": _json_or_none(r.reactions),
                "gestures": _json_or_none(r.gestures),
                "attachments": _json_or_none(r.attachments),
                "dialogue_act": getattr(r, "dialogue_act", None),
            }
            for r in rows
        ])

    # ── REST: health (Tauri sidecar bootstrap probe) ────────────────

    @app.get("/api/health")
    def get_health() -> JSONResponse:
        """Cheap liveness probe used by the Tauri shell.

        Polled by the macOS Tauri sidecar before opening the webview to
        know when the spawned Python backend has finished booting. Kept
        intentionally trivial so it can answer before the heavier
        services finish warming up.
        """
        return JSONResponse({"ok": True})

    @app.get("/api/ready")
    def get_readiness() -> JSONResponse:
        return JSONResponse({**session.runtime_readiness(), "build_id": BACKEND_BUILD})

    # ── REST: identity (first-run onboarding) ───────────────────────

    @app.get("/api/session-capabilities")
    def current_capabilities():
        from app.web.rest.session_capabilities import session_capabilities

        return session_capabilities(session)

    @app.get("/api/settings/identity")
    def get_identity() -> JSONResponse:
        """Return the configured display name + onboarding flag.

        ``needs_onboarding`` is true exactly when ``user_display_name``
        is empty/unset -- the React shell uses it to decide whether to
        show the first-run name modal.
        """
        return JSONResponse({
            "user_display_name": (
                session.settings.assistant.user_display_name or ""
            ),
            "needs_onboarding": bool(session.needs_onboarding),
        })

    @app.put("/api/settings/identity")
    def put_identity(payload: dict[str, Any]) -> JSONResponse:
        """Complete the name step once, including when two windows submit."""
        try:
            created = session.set_initial_user_display_name(payload.get("user_display_name"))
        except DisplayNameAlreadySet as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
        except ValueError as exc:
            return JSONResponse(
                {"error": str(exc)}, status_code=400,
            )
        except OSError:
            log.exception("Could not persist onboarding name")
            return JSONResponse({"error": "Couldn't save your name. Please try again."},
                                status_code=503)
        identity = {"user_display_name": session.user_display_name, "needs_onboarding": False}
        if created:
            hub.broadcast({"type": "identity_changed", **identity})
        return JSONResponse(identity)

    # ── REST: settings / models / voices / devices ──────────────────

    @app.get("/api/settings")
    def get_settings() -> JSONResponse:
        s = session.settings
        return JSONResponse({
            "settings_revision": settings_revision(),
            "memory": {"enabled": bool(getattr(getattr(s, "memory", None), "enabled", True))},
            "chat": {
                "model": session.effective_chat_model,
                "context_window": session.context_window_size,
                "temperature": float(s.ollama.temperature),
                "max_tokens": int(session.max_tokens),
            },
            "tts": {
                "provider": session.tts_provider,
                "voice": session.tts_voice,
                "enabled": bool(s.tts.enabled),
                # The device actually in use, not the one requested: a
                # CUDA request against a CPU-only torch wheel is refused
                # by the engine, and without surfacing that the user is
                # left wondering why a GPU engine stutters.
                "device": session.get_tts_device(),
                "providers": session.describe_tts_providers(),
            },
            "stt": {
                "model": session.stt_model,
                "language": s.stt.language,
            },
            "audio": {
                "vad_level_threshold": session.vad_level_threshold,
                "vad_silence_seconds": session.vad_silence_seconds,
                "barge_in_enabled": session.barge_in_enabled(),
                "earcons_enabled": bool(
                    getattr(s.audio, "earcons_enabled", True),
                ),
                "backchannel_audio_enabled": session.backchannel_audio_enabled(),
            },
            "proactive": {
                "silence_seconds": float(getattr(s.agent, "proactive_silence_seconds", 45.0)),
                "cooldown_seconds": float(getattr(s.agent, "proactive_cooldown_seconds", 120.0)),
                "typed_enabled": bool(getattr(s.agent, "proactive_typed_enabled", True)),
                "silence_seconds_typed": float(
                    getattr(s.agent, "proactive_silence_seconds_typed", 240.0),
                ),
                "cooldown_seconds_typed": float(
                    getattr(s.agent, "proactive_cooldown_seconds_typed", 600.0),
                ),
                "typed_when_away": bool(
                    getattr(s.agent, "proactive_typed_when_away", False),
                ),
            },
            "activity": {
                # Surfaced as a top-level block (not under ``proactive``)
                # because it's a distinct privacy-critical opt-in. The
                # frontend watches this flag to start/stop the collector.
                "awareness_enabled": bool(
                    getattr(s.agent, "activity_awareness_enabled", False),
                ),
                "title_allowlist": _activity_title_allowlist(s.agent),
                "keep_days": _activity_keep_days(getattr(s, "memory", None)),
            },
            "shared_moments": {
                "enabled": bool(getattr(s.agent, "shared_moments_enabled", True)),
                "llm_enabled": bool(
                    getattr(s.agent, "shared_moments_llm_enabled", True),
                ),
                "min_turn_gap": int(
                    getattr(s.agent, "shared_moments_min_turn_gap", 5),
                ),
                "cooldown_seconds": float(
                    getattr(s.agent, "shared_moments_cooldown_seconds", 300.0),
                ),
            },
            "anniversary": {
                "surfacing_enabled": bool(
                    getattr(s.agent, "anniversary_surfacing_enabled", True),
                ),
            },
            "relationship_axes": {
                "enabled": bool(
                    getattr(s.agent, "relationship_axes_enabled", True),
                ),
            },
            # Companion-feel knobs that previously lived only in
            # config.json: proactive room/gift nudges (world_notice_*),
            # the K16 ambient grounding-line mode, and the K31/K32
            # soft-physicality switches (touch / user reactions / persona
            # banner). Grouped under one block the Settings drawer + the
            # persona window both read from.
            "companion": {
                "sleep_enabled": bool(
                    getattr(s.agent, "sleep_enabled", True),
                ),
                "sleep_naps_enabled": bool(
                    getattr(s.agent, "sleep_naps_enabled", True),
                ),
                "world_notice_enabled": bool(
                    getattr(s.agent, "world_notice_enabled", True),
                ),
                "world_notice_interval_seconds": int(
                    getattr(
                        getattr(s, "memory", None),
                        "world_notice_interval_seconds",
                        300,
                    ),
                ),
                "world_notice_cooldown_seconds": int(
                    getattr(
                        getattr(s, "memory", None),
                        "world_notice_cooldown_seconds",
                        3600,
                    ),
                ),
                "world_notice_ttl_seconds": int(
                    getattr(
                        getattr(s, "memory", None),
                        "world_notice_ttl_seconds",
                        1800,
                    ),
                ),
                "grounding_line_mode": str(
                    getattr(s.agent, "grounding_line_mode", "off"),
                ),
                "touch_enabled": bool(
                    getattr(s.agent, "touch_enabled", True),
                ),
                "user_reactions_enabled": bool(
                    getattr(s.agent, "user_reactions_enabled", True),
                ),
                "persona_touch_banner_enabled": bool(
                    getattr(s.agent, "persona_touch_banner_enabled", True),
                ),
                "persona_touch_banner_duration_seconds": int(
                    getattr(
                        s.agent, "persona_touch_banner_duration_seconds", 20,
                    ),
                ),
                "persona_task_banner_enabled": bool(
                    getattr(s.agent, "persona_task_banner_enabled", True),
                ),
                # K60 tsundere expression mask dial.
                "expression_mask": str(
                    getattr(s.agent, "expression_mask", "off"),
                ),
                # J12 intimacy pacing: the consent ceiling + learned-half
                # master switch.
                "intimacy_ceiling": float(
                    getattr(s.agent, "intimacy_ceiling", 0.7),
                ),
                "intimacy_pacing_enabled": bool(
                    getattr(s.agent, "intimacy_pacing_enabled", True),
                ),
                "behavior_posture": str(
                    getattr(s.agent, "behavior_posture", "turn_based")
                    or "turn_based",
                ),
                "live_quiet": bool(getattr(s.agent, "live_quiet", False)),
                "live_unprompted_speech": bool(
                    getattr(s.agent, "live_unprompted_speech", True),
                ),
                "live_main_wake_max_per_hour": int(
                    getattr(s.agent, "live_main_wake_max_per_hour", 6),
                ),
                "live_min_gap_after_speech_ms": int(
                    getattr(s.agent, "live_min_gap_after_speech_ms", 8000),
                ),
                "live_mic_consented": bool(
                    getattr(s.agent, "live_mic_consented", False),
                ),
                "live_impulse_bus_enabled": bool(
                    getattr(s.agent, "live_impulse_bus_enabled", False),
                ),
                # L30 hypothesis layer. Only the two master switches are
                # writable: both worker ``enabled_provider``s re-read
                # ``settings.agent`` on every call, so a toggle takes
                # effect live. The numeric knobs (``hypothesis_max_open``,
                # the novelty bars, the intervals, the TTL) are captured
                # at worker construction and are deliberately absent --
                # a control for them would appear to work and change
                # nothing until a restart.
                "hypothesis_invention_enabled": bool(
                    getattr(s.agent, "hypothesis_invention_enabled", True),
                ),
                "concept_hypothesis_ask_enabled": bool(
                    getattr(s.agent, "concept_hypothesis_ask_enabled", True),
                ),
            },
            "endpointing": {
                "enabled": bool(getattr(s.endpointing, "enabled", True)),
                "use_partial_transcript": bool(
                    getattr(s.endpointing, "use_partial_transcript", True)
                ),
                "phrase_silence_seconds": float(
                    getattr(s.endpointing, "phrase_silence_seconds", 1.0)
                ),
                "turn_silence_seconds": float(
                    getattr(s.endpointing, "turn_silence_seconds", 3.0)
                ),
                "fast_close_silence_seconds": float(
                    getattr(s.endpointing, "fast_close_silence_seconds", 0.6)
                ),
                "hesitation_extend_to_turn": bool(
                    getattr(s.endpointing, "hesitation_extend_to_turn", True)
                ),
                "barge_in_min_speech_seconds": float(
                    getattr(s.endpointing, "barge_in_min_speech_seconds", 0.7)
                ),
            },
            "tools": {
                "enabled": bool(getattr(s.tools, "enabled", True)),
                "get_time": bool(getattr(s.tools, "get_time", True)),
                "recall": bool(getattr(s.tools, "recall", True)),
                "web_search": bool(getattr(s.tools, "web_search", True)),
                "world": bool(getattr(s.tools, "world", True)),
                "reminders": bool(getattr(s.tools, "reminders", True)),
                "calendar": bool(getattr(s.tools, "calendar", False)),
                "available": list(session.available_tool_names()),
            },
            # Web-search backend. The raw ``api_key`` is never echoed —
            # only ``has_api_key`` so the drawer can show a •••• filled
            # state. Writes to the key go through PUT
            # ``/api/settings/search-credentials``.
            "search": (session._search_public_snapshot()
                       if hasattr(type(session), "_search_public_snapshot")
                       else _search_public_snapshot(getattr(s, "search", None))),
            # H11 weather sync. Coarse location + units + the latest cached
            # snapshot; the raw (future) api_key is never echoed.
            "weather": session.weather_public_snapshot(),
            "logging": {
                # Mirror of LoggingSettings.ui_log_enabled and friends so
                # the Settings drawer's Debug-logging toggle has a single
                # source of truth. Only the UI-bridge knobs are exposed —
                # the file/level knobs stay backend-only because flipping
                # them mid-session would require re-initialising handlers.
                "private_text_enabled": getattr(s.logging, "private_text_enabled", False) is True,
                "ui_log_enabled": bool(getattr(s.logging, "ui_log_enabled", False)),
                "ui_log_categories": list(getattr(s.logging, "ui_log_categories", [])),
                "ui_log_max_batch": int(getattr(s.logging, "ui_log_max_batch", 50)),
                "ui_log_max_payload_bytes": int(
                    getattr(s.logging, "ui_log_max_payload_bytes", 2048),
                ),
            },
            "voice_active": bool(live_session.is_active),
            "session_key": session.session_key,
        })

    @app.patch("/api/settings")
    async def patch_settings(payload: dict[str, Any]) -> JSONResponse:
        from app.web.rest.settings_patch import validate_settings_patch

        validate_settings_patch(payload)
        if "provider" in payload.get("tts", {}):
            from app.tts import registry

            provider = str(payload["tts"]["provider"] or registry.DEFAULT_PROVIDER).strip().lower()
            if provider != session.tts_provider:
                usable, reason = registry.availability(provider)
                if not usable:
                    raise HTTPException(400, f"TTS provider unavailable: {reason}")
        if "memory" in payload:
            memory = payload["memory"]
            if not isinstance(memory, dict) or type(memory.get("enabled")) is not bool:
                raise HTTPException(400, "memory.enabled must be a boolean")
            session.set_memory_enabled(memory["enabled"])
        chat = payload.get("chat") or {}
        if "model" in chat:
            session.set_chat_model(str(chat["model"]))
            hub.broadcast({"type": "model_changed", "model": session.effective_chat_model})
            _broadcast_context_window()
        search_patch = payload.get("search") or {}
        if search_patch:
            try:
                snapshot = session.reconfigure_search(search_patch)
                hub.broadcast({
                    "type": "search_settings_changed",
                    "search": snapshot,
                })
            except Exception as exc:
                log.warning("reconfigure_search failed: %s", exc, exc_info=True)
                raise HTTPException(
                    400, f"search reconfigure failed: {exc}",
                )
        weather_patch = payload.get("weather") or {}
        if weather_patch:
            # H11: setting ``location_name`` geocodes it once (decoupled
            # geocoder) and caches lat/lon; a top-level ``sync_enabled`` is
            # mapped onto ``agent.weather_sync_enabled``. An immediate fetch
            # runs so the UI reflects the new location without waiting for
            # the next idle window. ``api_key`` is reserved for a future
            # keyed backend (Open-Meteo is keyless).
            try:
                snapshot = session.reconfigure_weather(weather_patch)
                hub.broadcast({
                    "type": "weather_settings_changed",
                    "weather": snapshot,
                })
            except Exception as exc:
                log.warning("reconfigure_weather failed: %s", exc, exc_info=True)
                raise HTTPException(
                    400, f"weather reconfigure failed: {exc}",
                )
        tts = payload.get("tts") or {}
        # Provider before voice, and device before voice: a voice is
        # per-provider, so applying the incoming voice to the outgoing
        # engine would write it against the wrong key and then be
        # discarded by the rebuild.
        if "provider" in tts:
            session.set_tts_provider(str(tts["provider"]))
        if "device" in tts:
            session.set_tts_device(str(tts["device"]))
        if "voice" in tts:
            session.set_tts_voice(str(tts["voice"]))
        if "enabled" in tts:
            # P28: goes through the session so switching off actually frees
            # the voice weights, and switching on can build a real engine
            # when the app booted with TTS disabled.
            session.set_tts_enabled(bool(tts["enabled"]))
        audio = payload.get("audio") or {}
        if "vad_level_threshold" in audio:
            session.set_vad_level_threshold(float(audio["vad_level_threshold"]))
        if "vad_silence_seconds" in audio:
            session.set_vad_silence_seconds(float(audio["vad_silence_seconds"]))
        if "barge_in_enabled" in audio:
            session.set_barge_in_enabled(bool(audio["barge_in_enabled"]))
        if "earcons_enabled" in audio:
            session.set_earcons_enabled(bool(audio["earcons_enabled"]))
        if "backchannel_audio_enabled" in audio:
            session.set_backchannel_audio_enabled(
                bool(audio["backchannel_audio_enabled"]),
            )
        agent_changes = {}
        proactive = payload.get("proactive") or {}
        if "silence_seconds" in proactive:
            try:
                value = max(10.0, float(proactive["silence_seconds"]))
            except (TypeError, ValueError):
                value = 45.0
            agent_changes["proactive_silence_seconds"] = value
        if "cooldown_seconds" in proactive:
            try:
                value = max(30.0, float(proactive["cooldown_seconds"]))
            except (TypeError, ValueError):
                value = 120.0
            session.set_proactive_runtime(cooldown_seconds=value)
            agent_changes["proactive_cooldown_seconds"] = value
        if "typed_enabled" in proactive:
            agent_changes["proactive_typed_enabled"] = bool(
                proactive["typed_enabled"]
            )
        if "silence_seconds_typed" in proactive:
            try:
                value = max(60.0, float(proactive["silence_seconds_typed"]))
            except (TypeError, ValueError):
                value = 240.0
            agent_changes["proactive_silence_seconds_typed"] = value
        if "cooldown_seconds_typed" in proactive:
            try:
                value = max(120.0, float(proactive["cooldown_seconds_typed"]))
            except (TypeError, ValueError):
                value = 600.0
            session.set_proactive_runtime(cooldown_seconds_typed=value)
            agent_changes["proactive_cooldown_seconds_typed"] = value
        if "typed_when_away" in proactive:
            agent_changes["proactive_typed_when_away"] = bool(
                proactive["typed_when_away"]
            )
        activity = payload.get("activity") or {}
        if activity:
            persist_activity: dict[str, Any] = {"agent": {}, "memory": {}}
            if "awareness_enabled" in activity:
                new_value = bool(activity["awareness_enabled"])
                session.settings.agent.activity_awareness_enabled = new_value
                persist_activity["agent"]["activity_awareness_enabled"] = new_value
                # Privacy hygiene: when the user disables the toggle, drop
                # any cached active-app string so a next-prompt build won't
                # surface a stale "<user> is in <App>" line.
                if not new_value:
                    try:
                        session.set_user_active_app(None)
                    except Exception:
                        log.debug(
                            "clearing user_active_app failed", exc_info=True,
                        )
            if "title_allowlist" in activity:
                from app.core.infra.agent_settings_parse import (
                    _parse_title_allowlist,
                )

                allowlist = _parse_title_allowlist(activity.get("title_allowlist"))
                session.settings.agent.activity_title_allowlist = allowlist
                persist_activity["agent"]["activity_title_allowlist"] = allowlist
            if "keep_days" in activity:
                try:
                    keep = max(0, int(activity["keep_days"]))
                except (TypeError, ValueError):
                    keep = 30
                session.settings.memory.activity_keep_days = keep
                persist_activity["memory"]["activity_keep_days"] = keep
            persist_activity = {k: v for k, v in persist_activity.items() if v}
            if persist_activity:
                persist_user_overrides(persist_activity)
        shared_moments_cfg = payload.get("shared_moments") or {}
        if "enabled" in shared_moments_cfg:
            agent_changes["shared_moments_enabled"] = bool(
                shared_moments_cfg["enabled"]
            )
        if "llm_enabled" in shared_moments_cfg:
            agent_changes["shared_moments_llm_enabled"] = bool(
                shared_moments_cfg["llm_enabled"]
            )
        if "min_turn_gap" in shared_moments_cfg:
            try:
                value = max(1, int(shared_moments_cfg["min_turn_gap"]))
            except (TypeError, ValueError):
                value = 5
            session.set_shared_moments_runtime(min_turn_gap=value)
            agent_changes["shared_moments_min_turn_gap"] = value
        if "cooldown_seconds" in shared_moments_cfg:
            try:
                value = max(
                    30.0, float(shared_moments_cfg["cooldown_seconds"]),
                )
            except (TypeError, ValueError):
                value = 300.0
            session.set_shared_moments_runtime(cooldown_seconds=value)
            agent_changes["shared_moments_cooldown_seconds"] = value
        anniversary_cfg = payload.get("anniversary") or {}
        if "surfacing_enabled" in anniversary_cfg:
            agent_changes["anniversary_surfacing_enabled"] = bool(
                anniversary_cfg["surfacing_enabled"]
            )
        axes_cfg = payload.get("relationship_axes") or {}
        if "enabled" in axes_cfg:
            agent_changes["relationship_axes_enabled"] = bool(
                axes_cfg["enabled"]
            )
        if agent_changes:
            persist_user_overrides({"agent": agent_changes})
            for key, value in agent_changes.items():
                setattr(session.settings.agent, key, value)
        tools = payload.get("tools") or {}
        if tools:
            tcfg = session.settings.tools
            keys = ("enabled", "get_time", "recall", "web_search", "world", "reminders", "calendar")
            changed = {key: bool(tools[key]) for key in keys if key in tools}
            if changed:
                persist_user_overrides({"tools": changed})
                for key, enabled in changed.items():
                    setattr(tcfg, key, enabled)
            try:
                session.rebuild_tool_registry()
            except Exception:
                log.debug("rebuild_tool_registry failed", exc_info=True)
        endpointing_cfg = payload.get("endpointing") or {}
        if endpointing_cfg:
            ecfg = session.settings.endpointing
            if "enabled" in endpointing_cfg:
                ecfg.enabled = bool(endpointing_cfg["enabled"])
            if "use_partial_transcript" in endpointing_cfg:
                ecfg.use_partial_transcript = bool(
                    endpointing_cfg["use_partial_transcript"]
                )
            if "hesitation_extend_to_turn" in endpointing_cfg:
                ecfg.hesitation_extend_to_turn = bool(
                    endpointing_cfg["hesitation_extend_to_turn"]
                )
            if "phrase_silence_seconds" in endpointing_cfg:
                try:
                    ecfg.phrase_silence_seconds = max(
                        0.2, float(endpointing_cfg["phrase_silence_seconds"])
                    )
                except (TypeError, ValueError):
                    pass
            if "turn_silence_seconds" in endpointing_cfg:
                try:
                    ecfg.turn_silence_seconds = max(
                        0.4, float(endpointing_cfg["turn_silence_seconds"])
                    )
                except (TypeError, ValueError):
                    pass
            if "fast_close_silence_seconds" in endpointing_cfg:
                try:
                    ecfg.fast_close_silence_seconds = max(
                        0.1, float(endpointing_cfg["fast_close_silence_seconds"])
                    )
                except (TypeError, ValueError):
                    pass
            if "barge_in_min_speech_seconds" in endpointing_cfg:
                try:
                    ecfg.barge_in_min_speech_seconds = max(
                        0.0, float(endpointing_cfg["barge_in_min_speech_seconds"])
                    )
                except (TypeError, ValueError):
                    pass
            persist_user_overrides({
                "endpointing": {key: getattr(ecfg, key) for key in endpointing_cfg},
            })
        logging_cfg = payload.get("logging") or {}
        if logging_cfg:
            # Only the UI-bridge knobs are mutable at runtime; the file
            # path / level switches stay frozen because re-initialising
            # the rotating handler mid-session is messy. Broadcast the
            # change so any other connected tab flips its toggle too.
            lcfg = session.settings.logging
            changed = False
            if "private_text_enabled" in logging_cfg:
                private = logging_cfg["private_text_enabled"]
                if not isinstance(private, bool):
                    raise HTTPException(400, "private_text_enabled must be a boolean")
                lcfg.private_text_enabled = private
                crash_logging.private_text_enabled = private
                changed = True
            if "ui_log_enabled" in logging_cfg:
                lcfg.ui_log_enabled = bool(logging_cfg["ui_log_enabled"])
                changed = True
            if "ui_log_categories" in logging_cfg:
                raw_cats = logging_cfg.get("ui_log_categories") or []
                if isinstance(raw_cats, (list, tuple)):
                    lcfg.ui_log_categories = [
                        str(token).strip().lower()
                        for token in raw_cats
                        if str(token).strip()
                    ]
                    changed = True
            if "ui_log_max_batch" in logging_cfg:
                try:
                    lcfg.ui_log_max_batch = max(
                        1, min(500, int(logging_cfg["ui_log_max_batch"])),
                    )
                    changed = True
                except (TypeError, ValueError):
                    pass
            if "ui_log_max_payload_bytes" in logging_cfg:
                try:
                    lcfg.ui_log_max_payload_bytes = max(
                        256,
                        min(64 * 1024, int(logging_cfg["ui_log_max_payload_bytes"])),
                    )
                    changed = True
                except (TypeError, ValueError):
                    pass
            if changed:
                persist_user_overrides({
                    "logging": {key: getattr(lcfg, key) for key in logging_cfg},
                })
                hub.broadcast({
                    "type": "logging_settings_changed",
                    "logging": {
                        "private_text_enabled": getattr(lcfg, "private_text_enabled", False)
                        is True,
                        "ui_log_enabled": bool(lcfg.ui_log_enabled),
                        "ui_log_categories": list(lcfg.ui_log_categories),
                        "ui_log_max_batch": int(lcfg.ui_log_max_batch),
                        "ui_log_max_payload_bytes": int(lcfg.ui_log_max_payload_bytes),
                    },
                })
        companion = payload.get("companion") or {}
        if companion:
            agent = session.settings.agent
            mem = session.settings.memory
            # Build the persistence patch as we go so each knob survives
            # a restart (matching avatar/identity durability). Empty
            # sub-dicts are pruned before writing.
            persist_patch: dict[str, Any] = {"agent": {}, "memory": {}}
            if "world_notice_enabled" in companion:
                v = bool(companion["world_notice_enabled"])
                agent.world_notice_enabled = v
                persist_patch["agent"]["world_notice_enabled"] = v
            # world_notice_* cadence lives on MemorySettings; clamp to the
            # same floors load_settings applies.
            for key, floor, default in (
                ("world_notice_interval_seconds", 30, 300),
                ("world_notice_cooldown_seconds", 0, 3600),
                ("world_notice_ttl_seconds", 60, 1800),
            ):
                if key in companion:
                    try:
                        v = max(floor, int(companion[key]))
                    except (TypeError, ValueError):
                        v = default
                    setattr(mem, key, v)
                    persist_patch["memory"][key] = v
            if "grounding_line_mode" in companion:
                mode = _parse_grounding_line_mode(companion["grounding_line_mode"])
                session.set_grounding_line_mode(mode)
                persist_patch["agent"]["grounding_line_mode"] = mode
            for flag in (
                "sleep_enabled",
                "sleep_naps_enabled",
                "touch_enabled",
                "user_reactions_enabled",
                "persona_touch_banner_enabled",
                "persona_task_banner_enabled",
                # L30: both hypothesis workers read these off
                # ``settings.agent`` on every tick, so setting them here
                # takes effect without a restart.
                "hypothesis_invention_enabled",
                "concept_hypothesis_ask_enabled",
            ):
                if flag in companion:
                    v = bool(companion[flag])
                    setattr(agent, flag, v)
                    persist_patch["agent"][flag] = v
            if "persona_touch_banner_duration_seconds" in companion:
                try:
                    v = max(
                        1,
                        min(
                            120,
                            int(companion["persona_touch_banner_duration_seconds"]),
                        ),
                    )
                except (TypeError, ValueError):
                    v = 20
                agent.persona_touch_banner_duration_seconds = v
                persist_patch["agent"]["persona_touch_banner_duration_seconds"] = v
            if "expression_mask" in companion:
                from app.core.affect.expression_mask import normalize_mode

                mode = normalize_mode(companion["expression_mask"])
                agent.expression_mask = mode
                persist_patch["agent"]["expression_mask"] = mode
            if "intimacy_ceiling" in companion:
                try:
                    v = max(0.0, min(1.0, float(companion["intimacy_ceiling"])))
                except (TypeError, ValueError):
                    v = 0.7
                agent.intimacy_ceiling = v
                persist_patch["agent"]["intimacy_ceiling"] = v
            if "intimacy_pacing_enabled" in companion:
                v = bool(companion["intimacy_pacing_enabled"])
                agent.intimacy_pacing_enabled = v
                persist_patch["agent"]["intimacy_pacing_enabled"] = v
            if "behavior_posture" in companion:
                session.set_behavior_posture(companion["behavior_posture"])
            if "live_quiet" in companion:
                session.set_live_quiet(bool(companion["live_quiet"]))
            if "live_unprompted_speech" in companion:
                session.set_live_unprompted_speech(
                    bool(companion["live_unprompted_speech"]),
                )
            if "live_main_wake_max_per_hour" in companion:
                session.set_live_main_wake_max_per_hour(
                    companion["live_main_wake_max_per_hour"],
                )
            if "live_min_gap_after_speech_ms" in companion:
                session.set_live_min_gap_after_speech_ms(
                    companion["live_min_gap_after_speech_ms"],
                )
            if "live_mic_consented" in companion:
                session.set_live_mic_consented(
                    bool(companion["live_mic_consented"]),
                )
            if "live_impulse_bus_enabled" in companion:
                session.set_live_impulse_bus_enabled(
                    bool(companion["live_impulse_bus_enabled"]),
                )
            persist_patch = {k: v for k, v in persist_patch.items() if v}
            live_only = any(
                key in companion
                for key in (
                    "behavior_posture",
                    "live_quiet",
                    "live_unprompted_speech",
                    "live_main_wake_max_per_hour",
                    "live_min_gap_after_speech_ms",
                    "live_mic_consented",
                    "live_impulse_bus_enabled",
                )
            )
            if persist_patch:
                persist_user_overrides(persist_patch)
            if persist_patch or live_only:
                # Broadcast so other windows (notably the persona overlay,
                # which reads the touch-banner flags) reconcile live.
                hub.broadcast({
                    "type": "companion_settings_changed",
                    "companion": {
                        "sleep_enabled": bool(
                            getattr(agent, "sleep_enabled", True),
                        ),
                        "sleep_naps_enabled": bool(
                            getattr(agent, "sleep_naps_enabled", True),
                        ),
                        "world_notice_enabled": bool(
                            getattr(agent, "world_notice_enabled", True),
                        ),
                        "world_notice_interval_seconds": int(
                            getattr(mem, "world_notice_interval_seconds", 300),
                        ),
                        "world_notice_cooldown_seconds": int(
                            getattr(mem, "world_notice_cooldown_seconds", 3600),
                        ),
                        "world_notice_ttl_seconds": int(
                            getattr(mem, "world_notice_ttl_seconds", 1800),
                        ),
                        "grounding_line_mode": str(
                            getattr(agent, "grounding_line_mode", "off"),
                        ),
                        "touch_enabled": bool(
                            getattr(agent, "touch_enabled", True),
                        ),
                        "user_reactions_enabled": bool(
                            getattr(agent, "user_reactions_enabled", True),
                        ),
                        "persona_touch_banner_enabled": bool(
                            getattr(agent, "persona_touch_banner_enabled", True),
                        ),
                        "persona_touch_banner_duration_seconds": int(
                            getattr(
                                agent,
                                "persona_touch_banner_duration_seconds",
                                20,
                            ),
                        ),
                        "persona_task_banner_enabled": bool(
                            getattr(agent, "persona_task_banner_enabled", True),
                        ),
                        "expression_mask": str(
                            getattr(agent, "expression_mask", "off"),
                        ),
                        "intimacy_ceiling": float(
                            getattr(agent, "intimacy_ceiling", 0.7),
                        ),
                        "intimacy_pacing_enabled": bool(
                            getattr(agent, "intimacy_pacing_enabled", True),
                        ),
                        "behavior_posture": str(
                            getattr(agent, "behavior_posture", "turn_based")
                            or "turn_based",
                        ),
                        "live_quiet": bool(getattr(agent, "live_quiet", False)),
                        "live_unprompted_speech": bool(
                            getattr(agent, "live_unprompted_speech", True),
                        ),
                        "live_main_wake_max_per_hour": int(
                            getattr(agent, "live_main_wake_max_per_hour", 6),
                        ),
                        "live_min_gap_after_speech_ms": int(
                            getattr(agent, "live_min_gap_after_speech_ms", 8000),
                        ),
                        "live_mic_consented": bool(
                            getattr(agent, "live_mic_consented", False),
                        ),
                        "live_impulse_bus_enabled": bool(
                            getattr(agent, "live_impulse_bus_enabled", False),
                        ),
                    },
                })
        return get_settings()

    @app.get("/api/models")
    def list_models(
        refresh: bool = False, provider: str | None = None,
    ) -> JSONResponse:
        # ``provider`` (optional) is a catalogue provider id: it lets
        # the drawer and the first-run picker preview another
        # provider's model list before committing to it. Empty /
        # missing -> active provider, cached.
        if provider:
            return JSONResponse(
                session.list_chat_models(provider=provider),
            )
        return JSONResponse(session.list_chat_models(refresh=refresh))

    @app.get("/api/models/required")
    def required_models() -> JSONResponse:
        """Report the locally-hosted models the current routes need.

        Used by the first-run model step to distinguish "configured"
        from "actually downloaded" — ``GET /api/models`` deliberately
        blurs that line for the settings dropdown.
        """
        return JSONResponse(session.required_models())

    @app.post("/api/models/pull", status_code=202)
    async def pull_model(payload: dict[str, Any]) -> JSONResponse:
        """Start downloading a model onto an Ollama provider.

        Returns 202 immediately: a multi-GB pull runs for minutes, far
        past any sane HTTP timeout. Progress is broadcast as
        ``model_pull_progress`` WS events, terminated by one carrying
        ``done`` or ``error``. Concurrent pulls of the same model are
        rejected with 409 so a double-click can't start two downloads.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        model = str(payload.get("model", "") or "").strip()
        if not model:
            raise HTTPException(400, "model is required")
        provider_id = str(payload.get("provider_id", "") or "").strip()
        if model in _active_pulls:
            raise HTTPException(409, f"already pulling {model}")

        def _broadcast(event: dict[str, Any]) -> None:
            hub.broadcast({"type": "model_pull_progress", **event})

        def _run() -> None:
            try:
                session.pull_model(
                    model, provider_id=provider_id, on_progress=_broadcast,
                )
            except Exception as exc:
                log.warning("model pull failed: %s", exc, exc_info=True)
                _broadcast({
                    "model": model,
                    "status": "error",
                    "error": str(exc)[:500],
                })
            else:
                _broadcast({
                    "model": model, "status": "done", "percent": 100.0,
                })
            finally:
                _active_pulls.discard(model)

        try:
            # Validate the target before claiming the slot, so a bad
            # provider id fails fast with a 4xx instead of an async
            # error event the caller has to wait for.
            session.validate_pull_target(model, provider_id=provider_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        _active_pulls.add(model)
        threading.Thread(
            target=_run, name=f"model-pull-{model}", daemon=True,
        ).start()
        # Explicit status: a JSONResponse carries its own code, which
        # would otherwise override the decorator's 202.
        return JSONResponse(
            {"status": "started", "model": model}, status_code=202,
        )

    # ── REST: LLM provider catalogue + routes ───────────────────────

    @app.get("/api/llm/presets")
    def get_llm_presets() -> JSONResponse:
        """Return the curated provider preset catalogue.

        Read-only. Includes ``base_url`` / recommended models / free-tier
        labels per preset so the UI can render self-documenting cards
        without re-encoding the same strings on the client.
        """
        return JSONResponse({"presets": session.provider_presets()})

    @app.put("/api/settings/search-credentials")
    async def put_search_credentials(payload: dict[str, Any]) -> JSONResponse:
        """Persist the web-search (LangSearch) API key, write-only.

        Body accepts ``{api_key, api_key_env}``. The raw key is routed
        into the OS keychain by ``reconfigure_search``; only the masked
        snapshot (``has_api_key``) comes back.
        """
        patch: dict[str, Any] = {}
        if "api_key" in payload:
            raw_key = str(payload.get("api_key", "") or "")
            if raw_key and any(c.isspace() for c in raw_key):
                raise HTTPException(
                    400, "api_key must not contain whitespace",
                )
            patch["api_key"] = raw_key.strip()
        if "api_key_env" in payload:
            patch["api_key_env"] = str(
                payload.get("api_key_env", "") or "",
            ).strip()
        if not patch:
            return JSONResponse(
                _search_public_snapshot(getattr(session.settings, "search", None))
            )
        try:
            snapshot = session.reconfigure_search(patch)
        except Exception as exc:
            log.warning(
                "search-credentials write failed: %s", exc, exc_info=True,
            )
            raise HTTPException(400, f"credentials write failed: {exc}")
        hub.broadcast({
            "type": "search_settings_changed",
            "search": snapshot,
        })
        return JSONResponse(snapshot)

    @app.post("/api/llm/test-connection")
    async def post_test_llm_connection(
        payload: dict[str, Any],
    ) -> JSONResponse:
        """Verify a candidate provider config without persisting it.

        Issues a real one-token chat completion against the supplied
        ``{provider, base_url, api_key, model, extra_headers}`` using a
        throwaway :class:`app.llm.chat_client.ChatClient`. The saved
        catalogue is **never** touched and the probe client is never
        cached — this is explicitly a dry run so the user can pre-flight
        Gemini before committing the key to disk.

        Returns 200 with a structured ``{success, ...}`` payload on
        both pass and fail so the UI can show a green check or a red
        banner with the provider's error message verbatim. The endpoint
        only returns 4xx when the request body itself is malformed.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        provider = str(payload.get("provider", "") or "").strip().lower()
        if provider not in {"ollama", "openai_compatible"}:
            raise HTTPException(
                400, "provider must be 'ollama' or 'openai_compatible'",
            )
        model = str(payload.get("model", "") or "").strip()
        if not model and provider == "openai_compatible":
            raise HTTPException(
                400, "model is required for openai_compatible",
            )
        base_url = str(payload.get("base_url", "") or "").strip()
        api_key = str(payload.get("api_key", "") or "").strip()
        raw_headers = payload.get("extra_headers") or {}
        if not isinstance(raw_headers, dict):
            raise HTTPException(400, "extra_headers must be an object")

        # Build a throwaway provider row + client. Goes through the same
        # factory the live routes use so the test path can't drift from
        # the real one.
        probe_provider = LlmProvider(
            id="__connection_test__",
            name="Connection test",
            kind=provider,
            base_url=base_url,
            api_key=api_key,
            extra_headers={
                str(k).strip(): str(v).strip()
                for k, v in raw_headers.items()
                if str(k).strip() and v is not None
            },
            reasoning_effort=str(
                payload.get("reasoning_effort", "") or ""
            ).strip().lower(),
            api_style=_norm_api_style(payload.get("api_style")),
        )
        try:
            probe = build_probe_client(probe_provider, model=model)
        except Exception as exc:
            log.info("test-connection client build failed: %s", exc)
            return JSONResponse({
                "success": False,
                "latency_ms": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "model_resolved": model,
                "error_code": "bad_response",
                "error_message": str(exc)[:500],
            })

        # One-token chat ping. ``num_predict=1`` works on both clients;
        # ``surface="connection_test"`` shows up in the truncation
        # warning gate so a future grep over logs can find these calls.
        ping_messages = [{"role": "user", "content": "ping"}]
        ping_options: dict[str, object] = {"num_predict": 1}
        import time as _time

        t0 = _time.monotonic()
        try:
            response = probe.chat_with_tools(
                ping_messages,
                options=ping_options,
                model=model or None,
                surface="connection_test",
            )
            latency_ms = int((_time.monotonic() - t0) * 1000.0)
            usage = getattr(probe, "last_usage", None)
            return JSONResponse({
                "success": True,
                "latency_ms": latency_ms,
                "prompt_tokens": int(
                    getattr(usage, "prompt_tokens", 0) or 0,
                ),
                "completion_tokens": int(
                    getattr(usage, "completion_tokens", 0) or 0,
                ),
                "model_resolved": model,
                "error_code": None,
                "error_message": None,
                # Always include the ping content (trimmed) for the UI's
                # debug surface, even though success is determined by
                # the HTTP-level outcome rather than content shape.
                "content_preview": (response.content or "")[:80],
            })
        except Exception as exc:
            latency_ms = int((_time.monotonic() - t0) * 1000.0)
            error_code, error_message = classify_probe_error(exc)
            log.info(
                "test-connection failed: provider=%s model=%s code=%s "
                "elapsed_ms=%d msg=%s",
                provider, model, error_code, latency_ms, error_message,
            )
            return JSONResponse({
                "success": False,
                "latency_ms": latency_ms,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "model_resolved": model,
                "error_code": error_code,
                "error_message": error_message,
            })

    # ── Provider catalogue + role-assignment REST surface ──────────
    #
    # The ``llm`` block is the only LLM config surface: these endpoints
    # own it. ``/api/llm/presets`` and ``/api/llm/test-connection`` above
    # are read-only / dry-run helpers that feed the same UI.

    @app.get("/api/llm/providers")
    def get_llm_providers() -> JSONResponse:
        """List the saved provider catalogue with credentials masked.

        Each entry is a snapshot of :class:`LlmProvider` with the raw
        ``api_key`` replaced by ``has_api_key: bool``.
        """
        return JSONResponse({"providers": session.list_providers()})

    @app.post("/api/llm/providers")
    async def post_llm_provider(payload: dict[str, Any]) -> JSONResponse:
        """Create a new provider catalogue entry.

        Body: ``{template_id?: str, draft: {...}}``. ``template_id``
        seeds the entry from one of ``_PROVIDER_PRESETS``; ``draft``
        can override any field. Returns 409 when the id is taken.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        template_id = payload.get("template_id") or None
        draft = payload.get("draft") or {}
        if not isinstance(draft, dict):
            raise HTTPException(400, "draft must be an object")
        try:
            entry = session.add_provider(
                template_id=str(template_id) if template_id else None,
                draft=draft,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        hub.broadcast({
            "type": "llm_settings_changed",
            "providers": session.list_providers(),
            "routes": session.list_routes(),
        })
        return JSONResponse(entry)

    @app.patch("/api/llm/providers/{provider_id}")
    async def patch_llm_provider(
        provider_id: str, payload: dict[str, Any],
    ) -> JSONResponse:
        """Edit non-credential fields on a saved provider."""
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        # Safety net: credentials only flow through PUT
        # /api/llm/providers/{id}/credentials so an accidental PATCH
        # field can't leak through this surface.
        safe = {k: v for k, v in payload.items() if k not in ("api_key", "api_key_env")}
        try:
            entry = session.update_provider(provider_id, safe)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        hub.broadcast({
            "type": "llm_settings_changed",
            "providers": session.list_providers(),
            "routes": session.list_routes(),
        })
        return JSONResponse(entry)

    @app.put("/api/llm/providers/{provider_id}/credentials")
    async def put_llm_provider_credentials(
        provider_id: str, payload: dict[str, Any],
    ) -> JSONResponse:
        """Replace the api_key / api_key_env on a saved provider.

        Write-only: the key never comes back out, only ``has_api_key``.
        Validates that the API key is whitespace-free so a stray
        copy-paste newline can't trip later requests.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        creds: dict[str, Any] = {}
        if "api_key" in payload:
            raw_key = str(payload.get("api_key", "") or "")
            if raw_key and any(c.isspace() for c in raw_key):
                raise HTTPException(
                    400, "api_key must not contain whitespace",
                )
            creds["api_key"] = raw_key.strip()
        if "api_key_env" in payload:
            creds["api_key_env"] = str(
                payload.get("api_key_env", "") or "",
            ).strip()
        if not creds:
            raise HTTPException(400, "no credential fields supplied")
        try:
            entry = session.update_provider_credentials(provider_id, creds)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        hub.broadcast({
            "type": "llm_settings_changed",
            "providers": session.list_providers(),
            "routes": session.list_routes(),
        })
        return JSONResponse(entry)

    @app.delete("/api/llm/providers/{provider_id}")
    async def delete_llm_provider(provider_id: str) -> JSONResponse:
        """Delete a saved provider. 409 when still referenced by a route."""
        try:
            session.remove_provider(provider_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        hub.broadcast({
            "type": "llm_settings_changed",
            "providers": session.list_providers(),
            "routes": session.list_routes(),
        })
        return JSONResponse({"ok": True, "deleted": provider_id})

    @app.post("/api/llm/providers/{provider_id}/test")
    async def post_llm_provider_test(
        provider_id: str, payload: dict[str, Any] | None = None,
    ) -> JSONResponse:
        """Run a one-token probe against a saved provider.

        Body (all optional): ``{model?: str, context_window?: int}``.
        Returns the same shape as the legacy /api/llm/test-connection
        endpoint so the UI can reuse the green/red banner.
        """
        body = payload if isinstance(payload, dict) else {}
        override_model = body.get("model")
        override_ctx_raw = body.get("context_window")
        try:
            override_ctx = (
                int(override_ctx_raw)
                if override_ctx_raw not in (None, "", 0)
                else None
            )
        except (TypeError, ValueError):
            override_ctx = None
        try:
            result = session.test_provider(
                provider_id,
                override_model=(
                    str(override_model).strip()
                    if override_model is not None
                    else None
                ),
                override_context_window=override_ctx,
            )
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        return JSONResponse(result)

    @app.get("/api/llm/lifecycle")
    def get_llm_lifecycle() -> JSONResponse:
        """Return non-secret LM Studio model readiness diagnostics."""
        return JSONResponse(session.lm_studio_status())

    @app.get("/api/llm/providers/{provider_id}/lifecycle")
    def get_llm_provider_lifecycle(provider_id: str) -> JSONResponse:
        """Return readiness for one provider's configured model routes."""
        return JSONResponse(session.lm_studio_status(provider_id))

    @app.post("/api/llm/providers/{provider_id}/prewarm", status_code=202)
    async def post_llm_provider_prewarm(provider_id: str) -> JSONResponse:
        """Schedule an LM Studio state check/load without waiting for it."""
        try:
            result = session.prewarm_lm_studio(provider_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return JSONResponse(result, status_code=202)

    @app.get("/api/llm/data-routes")
    def model_data_routes():
        from app.llm.route_privacy import loopback, origin

        return {
            "routes": session.model_data_routes(),
            "destinations": {
                p["id"]: {"origin": origin(p["base_url"]), "local": loopback(p["base_url"])}
                for p in session.list_providers() if p["kind"] == "ollama"
            },
        }

    @app.put("/api/llm/data-routes/{role}")
    async def set_model_data_route(role: str, payload: dict[str, Any]):
        try:
            rows = session.set_model_data_route(role, payload)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        hub.broadcast({"type": "llm_settings_changed", "providers": session.list_providers(),
                       "routes": session.list_routes()})
        return {"routes": rows}

    @app.get("/api/llm/routes")
    def get_llm_routes() -> JSONResponse:
        """List all role assignments."""
        return JSONResponse({"routes": session.list_routes()})

    @app.patch("/api/llm/routes/{role}")
    async def patch_llm_route(
        role: str, payload: dict[str, Any],
    ) -> JSONResponse:
        """Set ``llm.routes[role]`` from a partial draft.

        Keys absent from the draft keep their current value. Roles that
        have live clients behind them (``main_chat``, ``worker_default``,
        ``workflow``, ``live_policy``) are rebuilt in place, so the change takes effect
        on the next turn rather than at the next restart.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        try:
            updated = session.update_route(role, payload)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        hub.broadcast({
            "type": "llm_settings_changed",
            "providers": session.list_providers(),
            "routes": session.list_routes(),
        })
        hub.broadcast({
            "type": "model_changed",
            "model": session.effective_chat_model,
        })
        _broadcast_context_window()
        return JSONResponse(updated)

    @app.get("/api/voices")
    def list_voices() -> JSONResponse:
        return JSONResponse(session.list_tts_voices())

    @app.post("/api/logs/ui")
    async def post_ui_logs(payload: dict[str, Any]) -> JSONResponse:
        """Receive batched UI debug events and merge them into ``app.log``.

        Body shape: ``{"entries": [{"ts": ..., "source": ..., "kind": ...,
        "payload": ...}, ...]}``. Returns ``403`` when the feature flag
        is off so a stale client can't keep writing without consent; the
        frontend treats 403 as "stop trying until the toggle flips back".
        Entries with a ``source`` outside ``ui_log_categories`` are
        silently dropped; the batch is capped at ``ui_log_max_batch``.
        """
        lcfg = session.settings.logging
        if not bool(getattr(lcfg, "ui_log_enabled", False)):
            raise HTTPException(403, "ui debug logging disabled")
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        raw_entries = payload.get("entries")
        if not isinstance(raw_entries, list):
            raise HTTPException(400, "entries must be a list")

        allowed_sources = {
            str(token).strip().lower()
            for token in getattr(lcfg, "ui_log_categories", []) or []
            if str(token).strip()
        }
        max_batch = max(1, int(getattr(lcfg, "ui_log_max_batch", 50)))
        max_payload = max(256, int(getattr(lcfg, "ui_log_max_payload_bytes", 2048)))

        accepted = 0
        dropped = 0
        for raw in raw_entries[:max_batch]:
            if not isinstance(raw, dict):
                dropped += 1
                continue
            source = str(raw.get("source") or "").strip().lower()
            if not source:
                dropped += 1
                continue
            # The allow-list matches by prefix (``channel.expression`` is
            # accepted when ``channel`` is on the list) so callers can
            # tag fine-grained sources without us maintaining the full
            # vocabulary here.
            if allowed_sources and not any(
                source == token or source.startswith(token + ".")
                for token in allowed_sources
            ):
                dropped += 1
                continue
            ok = crash_logging.log_ui_event(raw, max_payload_bytes=max_payload)
            if ok:
                accepted += 1
            else:
                dropped += 1
        overflow = max(0, len(raw_entries) - max_batch)
        return JSONResponse({
            "accepted": accepted,
            "dropped": dropped + overflow,
        })

    @app.delete("/api/logs/diagnostic-files")
    def clear_diagnostic_files() -> JSONResponse:
        return JSONResponse({"cleared": crash_logging.clear_diagnostic_files()})

    @app.post("/api/logs/ui-crash")
    async def post_ui_crash(payload: dict[str, Any]) -> JSONResponse:
        """Record a React error-boundary crash. Always on (ungated).

        Unlike ``/api/logs/ui`` (the opt-in debug bridge, which 403s when
        ``ui_log_enabled`` is off), a UI crash is *always* logged at
        ERROR so the cause is captured the next time the white-screen
        happens — the user shouldn't have to have turned on debug logging
        beforehand. Body shape: ``{"message", "stack", "componentStack",
        "source", "url", "userAgent", "ts", "breadcrumbs", "context"}``,
        where the last two are optional and carry what the UI was doing
        beforehand plus the build/runtime/app state it was doing it in.
        Field sizes, breadcrumb count and context keys are all capped
        server-side by :func:`crash_logging.log_ui_crash`, which also
        de-minifies the stack against ``web/dist/assets``.
        """
        if not isinstance(payload, dict):
            raise HTTPException(400, "expected JSON object body")
        logged = crash_logging.log_ui_crash(payload)
        return JSONResponse({"logged": bool(logged)})

    @app.get("/api/metrics")
    def metrics() -> JSONResponse:
        s = session.settings
        return JSONResponse({
            "last": session.get_last_metrics(),
            "average": session.get_average_metrics(),
            "config": {
                "model": session.effective_chat_model,
                "context_window": session.context_window_size,
                "context_source": session.context_window_source,
                "max_prompt_tokens_pct": float(getattr(s.agent, "max_prompt_tokens_pct", 0.8)),
                "summary_idle_seconds": float(getattr(s.agent, "summary_idle_seconds", 15.0)),
                "summary_min_unsummarized_messages": int(
                    getattr(s.agent, "summary_min_unsummarized_messages", 6),
                ),
                "summary_target_tokens": int(getattr(s.agent, "summary_target_tokens", 600)),
            },
        })

    @app.get("/api/debug/last-prompt")
    def last_prompt() -> JSONResponse:
        """Return the fully assembled system prompt from the last turn.

        On-demand snapshot (not a live feed): the frontend Diagnostics
        panel fetches this to verify what actually went into
        ``messages[0]`` — persona, memory blocks, inner-life surfaces,
        tool context, etc. ``prompt`` is empty before the first turn.
        """
        return JSONResponse(session.get_last_system_prompt())

    # ── REST: long-term memories ────────────────────────────────────

