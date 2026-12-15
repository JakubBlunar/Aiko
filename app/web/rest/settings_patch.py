"""Writable fields for the generic settings route. Validate before invoking any setter."""
from __future__ import annotations

import math
from typing import Any

from fastapi import HTTPException


# The read snapshot also contains status, credentials metadata and catalogues.
# Only the commands below have a setter on PATCH /api/settings.
_FIELDS = {
    "memory": "enabled",
    "chat": "model",
    "tts": "provider device voice enabled",
    "audio": "vad_level_threshold vad_silence_seconds barge_in_enabled earcons_enabled "
             "backchannel_audio_enabled",
    "search": "provider api_key_env langsearch_summary langsearch_freshness langsearch_count "
              "fallback_to_duckduckgo timeout_seconds query_reformulation_enabled "
              "brain_tool_enabled save_brain_searches wikidata_enabled art_enabled "
              "art_images_enabled musicbrainz_contact brain_timeout_seconds",
    "weather": "round_coordinates sync_enabled provider geocoder units refresh_interval_minutes "
               "api_key api_key_env location_name latitude longitude",
    "proactive": "silence_seconds cooldown_seconds typed_enabled silence_seconds_typed "
                 "cooldown_seconds_typed typed_when_away",
    "activity": "awareness_enabled title_allowlist keep_days",
    "shared_moments": "enabled llm_enabled min_turn_gap cooldown_seconds",
    "anniversary": "surfacing_enabled",
    "relationship_axes": "enabled",
    "tools": "enabled get_time recall web_search world reminders calendar",
    "endpointing": "enabled use_partial_transcript hesitation_extend_to_turn phrase_silence_seconds "
                   "turn_silence_seconds fast_close_silence_seconds barge_in_min_speech_seconds",
    "logging": "private_text_enabled ui_log_enabled ui_log_categories ui_log_max_batch "
               "ui_log_max_payload_bytes",
    "companion": "world_notice_enabled world_notice_interval_seconds world_notice_cooldown_seconds "
                 "world_notice_ttl_seconds grounding_line_mode sleep_enabled sleep_naps_enabled "
                 "touch_enabled user_reactions_enabled persona_touch_banner_enabled "
                 "persona_task_banner_enabled hypothesis_invention_enabled "
                 "concept_hypothesis_ask_enabled "
                 "persona_touch_banner_duration_seconds expression_mask intimacy_ceiling "
                 "intimacy_pacing_enabled behavior_posture live_quiet live_unprompted_speech "
                 "live_main_wake_max_per_hour live_min_gap_after_speech_ms live_mic_consented "
                 "live_impulse_bus_enabled",
}
_WRITABLE = {section: frozenset(fields.split()) for section, fields in _FIELDS.items()}
_INTEGERS = set("""
    langsearch_count refresh_interval_minutes keep_days min_turn_gap ui_log_max_batch
    ui_log_max_payload_bytes world_notice_interval_seconds world_notice_cooldown_seconds
    world_notice_ttl_seconds persona_touch_banner_duration_seconds live_main_wake_max_per_hour
    live_min_gap_after_speech_ms
""".split())
_NUMBERS = set("""
    vad_level_threshold vad_silence_seconds timeout_seconds brain_timeout_seconds latitude longitude
    silence_seconds cooldown_seconds silence_seconds_typed cooldown_seconds_typed
    phrase_silence_seconds
    turn_silence_seconds fast_close_silence_seconds barge_in_min_speech_seconds intimacy_ceiling
""".split())


def validate_settings_patch(payload: dict[str, Any]) -> None:
    for section, fields in payload.items():
        if section not in _WRITABLE:
            raise HTTPException(400, f"Unknown settings section: {section}")
        if not isinstance(fields, dict):
            raise HTTPException(400, f"{section} must be an object")
        for key, value in fields.items():
            path = f"{section}.{key}"
            if key not in _WRITABLE[section]:
                raise HTTPException(400, f"Setting is not writable here: {path}")
            if key in _NUMBERS or key in _INTEGERS:
                try:
                    number = int(value) if key in _INTEGERS else float(value)
                    if isinstance(value, bool) or not math.isfinite(number):
                        raise ValueError
                except (TypeError, ValueError, OverflowError) as exc:
                    raise HTTPException(400, f"{path} requires a number") from exc
            elif key in ("ui_log_categories", "title_allowlist"):
                if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
                    raise HTTPException(400, f"{path} requires a list of strings")
            elif isinstance(value, (dict, list)):
                raise HTTPException(400, f"{path} requires a scalar value")
    if "musicbrainz_contact" in payload.get("search", {}):
        from app.llm.search.musicbrainz import valid_contact

        contact = payload["search"]["musicbrainz_contact"]
        if contact != "" and not valid_contact(contact):
            raise HTTPException(400, "Provide a public HTTPS contact page or email address.")
    for section, key in (("memory", "enabled"), ("logging", "private_text_enabled"),
                         ("search", "wikidata_enabled"), ("search", "art_enabled"),
                         ("search", "art_images_enabled"), ("weather", "round_coordinates")):
        fields = payload.get(section, {})
        if key in fields and type(fields[key]) is not bool:
            raise HTTPException(400, f"{section}.{key} must be a boolean")
    for section, key in (("chat", "model"), ("tts", "voice")):
        fields = payload.get(section, {})
        if key in fields and (not isinstance(fields[key], str) or not fields[key].strip()):
            raise HTTPException(400, f"{section}.{key} requires a nonempty name")
    tts = payload.get("tts", {})
    if "device" in tts and str(tts["device"] or "auto").strip().lower() not in {
        "auto", "cpu", "cuda",
    }:
        raise HTTPException(400, "Unknown TTS device")
    weather = payload.get("weather", {})
    if ("latitude" in weather) != ("longitude" in weather):
        raise HTTPException(400, "Provide both weather.latitude and weather.longitude")
    if "latitude" in weather and not (
        -90 <= float(weather["latitude"]) <= 90 and -180 <= float(weather["longitude"]) <= 180
    ):
        raise HTTPException(400, "Weather coordinates are out of range")
    search = payload.get("search", {})
    if "provider" in search and str(search["provider"]).strip().lower() not in {
        "duckduckgo", "langsearch",
    }:
        raise HTTPException(400, "Unknown search provider")
