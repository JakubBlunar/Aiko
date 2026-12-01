from __future__ import annotations

from typing import Any

from app.core.infra.agent_settings import AgentSettings


def clamp_live_main_wake_max_per_hour(raw: Any) -> int:
    try:
        return max(0, min(30, int(raw)))
    except (TypeError, ValueError):
        return 6


def clamp_live_min_gap_after_speech_ms(raw: Any) -> int:
    try:
        return max(0, min(60_000, int(raw)))
    except (TypeError, ValueError):
        return 8000


def _parse_behavior_posture(raw: Any) -> str:
    value = str(raw or "turn_based").strip().lower()
    if value in ("turn_based", "live_presence"):
        return value
    return "turn_based"


def _parse_title_allowlist(raw: Any) -> list[str]:
    """Positive app-name allowlist. Empty / garbage → no titles stored."""
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        name = str(item).strip()
        if len(name) >= 4 and name[-4:].lower() == ".exe":
            name = name[:-4].strip()
        if not name:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(name)
    return out


def parse_agent_settings(agent_raw: dict[str, Any]) -> "AgentSettings":
    from app.core.infra.settings import (
        _normalize_approval_mode,
        _parse_approval_overrides,
        _parse_grounding_line_mode,
        _parse_task_file_allowed_roots,
        _parse_vision_settings,
    )

    return AgentSettings(
            proactive_silence_seconds=max(
                10.0, float(agent_raw.get("proactive_silence_seconds", 45.0))
            ),
            proactive_cooldown_seconds=max(
                30.0, float(agent_raw.get("proactive_cooldown_seconds", 120.0))
            ),
            # Typed-mode floors: silence 60s (anything shorter reads as
            # nag-y at typed speed) and cooldown 120s. The defaults are
            # well above both floors; the clamps are belt-and-braces
            # for hand-edited config files.
            proactive_typed_enabled=bool(agent_raw.get("proactive_typed_enabled", True)),
            proactive_silence_seconds_typed=max(
                60.0, float(agent_raw.get("proactive_silence_seconds_typed", 240.0)),
            ),
            proactive_cooldown_seconds_typed=max(
                120.0, float(agent_raw.get("proactive_cooldown_seconds_typed", 600.0)),
            ),
            proactive_typed_tts_enabled=bool(
                agent_raw.get("proactive_typed_tts_enabled", False)
            ),
            proactive_typed_when_away=bool(
                agent_raw.get("proactive_typed_when_away", False),
            ),
            behavior_posture=_parse_behavior_posture(
                agent_raw.get("behavior_posture"),
            ),
            live_quiet=bool(agent_raw.get("live_quiet", False)),
            live_unprompted_speech=bool(
                agent_raw.get("live_unprompted_speech", True),
            ),
            live_main_wake_max_per_hour=clamp_live_main_wake_max_per_hour(
                agent_raw.get("live_main_wake_max_per_hour", 6),
            ),
            live_min_gap_after_speech_ms=clamp_live_min_gap_after_speech_ms(
                agent_raw.get("live_min_gap_after_speech_ms", 8000),
            ),
            live_mic_consented=bool(
                agent_raw.get("live_mic_consented", False),
            ),
            live_impulse_bus_enabled=bool(
                agent_raw.get("live_impulse_bus_enabled", False),
            ),
            live_policy_prompt_max_tokens=max(
                2000,
                min(
                    24000,
                    int(agent_raw.get("live_policy_prompt_max_tokens", 12000)),
                ),
            ),
            sleep_enabled=bool(agent_raw.get("sleep_enabled", True)),
            sleep_naps_enabled=bool(agent_raw.get("sleep_naps_enabled", True)),
            sleep_check_interval_seconds=max(
                15.0, float(agent_raw.get("sleep_check_interval_seconds", 60.0))
            ),
            sleep_wind_down_minutes=max(
                0.0, float(agent_raw.get("sleep_wind_down_minutes", 5.0))
            ),
            sleep_min_idle_minutes=max(
                0.0, float(agent_raw.get("sleep_min_idle_minutes", 15.0))
            ),
            sleep_min_awake_hours=max(
                0.0, float(agent_raw.get("sleep_min_awake_hours", 4.0))
            ),
            sleep_overnight_threshold=max(
                0.0,
                min(1.0, float(agent_raw.get("sleep_overnight_threshold", 0.58))),
            ),
            sleep_nap_energy_threshold=max(
                0.0,
                min(1.0, float(agent_raw.get("sleep_nap_energy_threshold", 0.22))),
            ),
            sleep_nap_max_hours=max(
                0.25, float(agent_raw.get("sleep_nap_max_hours", 2.0))
            ),
            sleep_overnight_wake_hour=max(
                0.0,
                min(23.0, float(agent_raw.get("sleep_overnight_wake_hour", 7.0))),
            ),
            sleep_overnight_wake_minute=max(
                0,
                min(59, int(agent_raw.get("sleep_overnight_wake_minute", 0))),
            ),
            sleep_overnight_min_hours=max(
                0.0, float(agent_raw.get("sleep_overnight_min_hours", 5.0))
            ),
            sleep_overnight_max_hours=max(
                1.0, float(agent_raw.get("sleep_overnight_max_hours", 10.0))
            ),
            sleep_wake_energy_threshold=max(
                0.0,
                min(1.0, float(agent_raw.get("sleep_wake_energy_threshold", 0.48))),
            ),
            sleep_max_woken_minutes=max(
                1.0, float(agent_raw.get("sleep_max_woken_minutes", 45.0))
            ),
            sleep_back_to_sleep_minutes=max(
                1.0, float(agent_raw.get("sleep_back_to_sleep_minutes", 20.0))
            ),
            world_notice_enabled=bool(
                agent_raw.get("world_notice_enabled", True),
            ),
            activity_awareness_enabled=bool(
                agent_raw.get("activity_awareness_enabled", False),
            ),
            activity_title_allowlist=_parse_title_allowlist(
                agent_raw.get("activity_title_allowlist"),
            ),
            weather_sync_enabled=bool(
                agent_raw.get("weather_sync_enabled", False),
            ),
            fact_checker_enabled=bool(
                agent_raw.get("fact_checker_enabled", True),
            ),
            fact_checker_per_hour_cap=max(
                0, int(agent_raw.get("fact_checker_per_hour_cap", 10))
            ),
            fact_checker_per_day_cap=max(
                0, int(agent_raw.get("fact_checker_per_day_cap", 50))
            ),
            schedule_learner_enabled=bool(
                agent_raw.get("schedule_learner_enabled", True),
            ),
            schedule_learner_min_samples=max(
                1, int(agent_raw.get("schedule_learner_min_samples", 5)),
            ),
            schedule_learner_window_days=max(
                1, int(agent_raw.get("schedule_learner_window_days", 30)),
            ),
            routine_detection_enabled=bool(
                agent_raw.get("routine_detection_enabled", True),
            ),
            idle_curiosity_enabled=bool(
                agent_raw.get("idle_curiosity_enabled", True),
            ),
            idle_curiosity_per_hour_cap=max(
                0, int(agent_raw.get("idle_curiosity_per_hour_cap", 2)),
            ),
            idle_curiosity_per_day_cap=max(
                0, int(agent_raw.get("idle_curiosity_per_day_cap", 6)),
            ),
            knowledge_enrichment_enabled=bool(
                agent_raw.get("knowledge_enrichment_enabled", True),
            ),
            knowledge_enrichment_per_hour_cap=max(
                0, int(agent_raw.get("knowledge_enrichment_per_hour_cap", 1)),
            ),
            knowledge_enrichment_per_day_cap=max(
                0, int(agent_raw.get("knowledge_enrichment_per_day_cap", 4)),
            ),
            knowledge_topic_extraction_enabled=bool(
                agent_raw.get("knowledge_topic_extraction_enabled", True),
            ),
            associative_wander_enabled=bool(
                agent_raw.get("associative_wander_enabled", True),
            ),
            interest_drift_enabled=bool(
                agent_raw.get("interest_drift_enabled", True),
            ),
            dormant_interest_enabled=bool(
                agent_raw.get("dormant_interest_enabled", True),
            ),
            curiosity_gradient_enabled=bool(
                agent_raw.get("curiosity_gradient_enabled", True),
            ),
            knowledge_map_reflection_enabled=bool(
                agent_raw.get("knowledge_map_reflection_enabled", True),
            ),
            knowledge_gap_notice_enabled=bool(
                agent_raw.get("knowledge_gap_notice_enabled", True),
            ),
            topic_temperature_enabled=bool(
                agent_raw.get("topic_temperature_enabled", True),
            ),
            topic_mood_origin_enabled=bool(
                agent_raw.get("topic_mood_origin_enabled", True),
            ),
            topic_confidence_enabled=bool(
                agent_raw.get("topic_confidence_enabled", True),
            ),
            earned_familiarity_enabled=bool(
                agent_raw.get("earned_familiarity_enabled", True),
            ),
            user_expertise_enabled=bool(
                agent_raw.get("user_expertise_enabled", True),
            ),
            affect_sampler_enabled=bool(
                agent_raw.get("affect_sampler_enabled", True),
            ),
            upcoming_horizon_enabled=bool(
                agent_raw.get("upcoming_horizon_enabled", True),
            ),
            calendar_anticipation_enabled=bool(
                agent_raw.get("calendar_anticipation_enabled", False),
            ),
            cluster_scoped_memory_hygiene_enabled=bool(
                agent_raw.get("cluster_scoped_memory_hygiene_enabled", True),
            ),
            knowledge_grounding_enabled=bool(
                agent_raw.get("knowledge_grounding_enabled", True),
            ),
            conflict_detector_enabled=bool(
                agent_raw.get("conflict_detector_enabled", True),
            ),
            conflict_detector_per_hour_cap=max(
                0, int(agent_raw.get("conflict_detector_per_hour_cap", 6)),
            ),
            conflict_detector_per_day_cap=max(
                0, int(agent_raw.get("conflict_detector_per_day_cap", 30)),
            ),
            concept_contradiction_per_hour_cap=max(
                0,
                int(agent_raw.get("concept_contradiction_per_hour_cap", 6)),
            ),
            concept_contradiction_per_day_cap=max(
                0,
                int(agent_raw.get("concept_contradiction_per_day_cap", 30)),
            ),
            concept_belief_revision_per_hour_cap=max(
                0,
                int(agent_raw.get("concept_belief_revision_per_hour_cap", 6)),
            ),
            concept_belief_revision_per_day_cap=max(
                0,
                int(agent_raw.get("concept_belief_revision_per_day_cap", 30)),
            ),
            concept_consolidation_per_hour_cap=max(
                0,
                int(agent_raw.get("concept_consolidation_per_hour_cap", 6)),
            ),
            concept_consolidation_per_day_cap=max(
                0,
                int(agent_raw.get("concept_consolidation_per_day_cap", 30)),
            ),
            concept_relabel_per_hour_cap=max(
                0, int(agent_raw.get("concept_relabel_per_hour_cap", 3)),
            ),
            concept_relabel_per_day_cap=max(
                0, int(agent_raw.get("concept_relabel_per_day_cap", 12)),
            ),
            memory_consolidation_enabled=bool(
                agent_raw.get("memory_consolidation_enabled", True),
            ),
            memory_consolidation_per_hour_cap=max(
                0, int(agent_raw.get("memory_consolidation_per_hour_cap", 6)),
            ),
            memory_consolidation_per_day_cap=max(
                0, int(agent_raw.get("memory_consolidation_per_day_cap", 30)),
            ),
            belief_tracking_enabled=bool(
                agent_raw.get("belief_tracking_enabled", True),
            ),
            belief_worker_enabled=bool(
                agent_raw.get("belief_worker_enabled", True),
            ),
            belief_interest_bias_enabled=bool(
                agent_raw.get("belief_interest_bias_enabled", True),
            ),
            belief_worker_per_hour_cap=max(
                0, int(agent_raw.get("belief_worker_per_hour_cap", 8)),
            ),
            belief_worker_per_day_cap=max(
                0, int(agent_raw.get("belief_worker_per_day_cap", 40)),
            ),
            belief_worker_scrub_transcript=bool(
                agent_raw.get("belief_worker_scrub_transcript", False),
            ),
            belief_trusted_block_enabled=bool(
                agent_raw.get("belief_trusted_block_enabled", True),
            ),
            belief_trusted_block_max=max(
                0, int(agent_raw.get("belief_trusted_block_max", 4)),
            ),
            promise_worker_enabled=bool(
                agent_raw.get("promise_worker_enabled", True),
            ),
            promise_worker_per_hour_cap=max(
                0, int(agent_raw.get("promise_worker_per_hour_cap", 10)),
            ),
            promise_worker_per_day_cap=max(
                0, int(agent_raw.get("promise_worker_per_day_cap", 60)),
            ),
            novelty_detection_enabled=bool(
                agent_raw.get("novelty_detection_enabled", True),
            ),
            topic_stagnation_enabled=bool(
                agent_raw.get("topic_stagnation_enabled", True),
            ),
            topic_tracking_enabled=bool(
                agent_raw.get("topic_tracking_enabled", True),
            ),
            topic_graph_enabled=bool(
                agent_raw.get("topic_graph_enabled", True),
            ),
            concepts_enabled=bool(
                agent_raw.get("concepts_enabled", False),
            ),
            ritual_synthesis_enabled=bool(
                agent_raw.get("ritual_synthesis_enabled", True),
            ),
            shared_value_synthesis_enabled=bool(
                agent_raw.get("shared_value_synthesis_enabled", True),
            ),
            narrative_synthesis_enabled=bool(
                agent_raw.get("narrative_synthesis_enabled", True),
            ),
            shared_arc_synthesis_enabled=bool(
                agent_raw.get("shared_arc_synthesis_enabled", True),
            ),
            aspiration_synthesis_enabled=bool(
                agent_raw.get("aspiration_synthesis_enabled", True),
            ),
            aspiration_momentum_enabled=bool(
                agent_raw.get("aspiration_momentum_enabled", True),
            ),
            boundary_synthesis_enabled=bool(
                agent_raw.get("boundary_synthesis_enabled", True),
            ),
            boundary_evidence_broadening_enabled=bool(
                agent_raw.get("boundary_evidence_broadening_enabled", True),
            ),
            communication_style_synthesis_enabled=bool(
                agent_raw.get("communication_style_synthesis_enabled", True),
            ),
            tension_synthesis_enabled=bool(
                agent_raw.get("tension_synthesis_enabled", True),
            ),
            generalization_synthesis_enabled=bool(
                agent_raw.get("generalization_synthesis_enabled", True),
            ),
            generalization_stacking_enabled=bool(
                agent_raw.get("generalization_stacking_enabled", True),
            ),
            taste_synthesis_enabled=bool(
                agent_raw.get("taste_synthesis_enabled", True),
            ),
            pursuit_synthesis_enabled=bool(
                agent_raw.get("pursuit_synthesis_enabled", True),
            ),
            pursuit_seeds_enabled=bool(
                agent_raw.get("pursuit_seeds_enabled", True),
            ),
            taste_steer_enabled=bool(
                agent_raw.get("taste_steer_enabled", True),
            ),
            pursuit_lean_enabled=bool(
                agent_raw.get("pursuit_lean_enabled", True),
            ),
            pursuit_share_wants_enabled=bool(
                agent_raw.get("pursuit_share_wants_enabled", True),
            ),
            surfacing_conduct_enabled=bool(
                agent_raw.get("surfacing_conduct_enabled", True),
            ),
            surfacing_conduct_notice_enabled=bool(
                agent_raw.get("surfacing_conduct_notice_enabled", True),
            ),
            concept_learning_reflection_enabled=bool(
                agent_raw.get("concept_learning_reflection_enabled", True),
            ),
            evolution_diary_enabled=bool(
                agent_raw.get("evolution_diary_enabled", True),
            ),
            concept_self_correction_enabled=bool(
                agent_raw.get("concept_self_correction_enabled", True),
            ),
            tension_cue_enabled=bool(
                agent_raw.get("tension_cue_enabled", True),
            ),
            tension_cue_cooldown_days=float(
                agent_raw.get("tension_cue_cooldown_days", 6.0),
            ),
            concept_synthesis_enabled=bool(
                agent_raw.get("concept_synthesis_enabled", True),
            ),
            topic_graph_persistent_enabled=bool(
                agent_raw.get("topic_graph_persistent_enabled", True),
            ),
            topic_graph_rebuild_interval_seconds=max(
                60.0,
                float(agent_raw.get(
                    "topic_graph_rebuild_interval_seconds", 86_400.0,
                )),
            ),
            topic_graph_refit_pending_threshold=max(
                1,
                int(agent_raw.get(
                    "topic_graph_refit_pending_threshold", 25,
                )),
            ),
            topic_label_enabled=bool(
                agent_raw.get("topic_label_enabled", True),
            ),
            topic_label_interval_seconds=max(
                60.0,
                float(agent_raw.get("topic_label_interval_seconds", 1800.0)),
            ),
            topic_label_max_per_run=max(
                1,
                int(agent_raw.get("topic_label_max_per_run", 4)),
            ),
            topic_label_max_tokens=max(
                8,
                int(agent_raw.get("topic_label_max_tokens", 32)),
            ),
            topic_digest_enabled=bool(
                agent_raw.get("topic_digest_enabled", True),
            ),
            topic_digest_interval_seconds=max(
                60.0,
                float(agent_raw.get("topic_digest_interval_seconds", 3600.0)),
            ),
            topic_digest_max_per_run=max(
                1,
                int(agent_raw.get("topic_digest_max_per_run", 3)),
            ),
            topic_digest_max_tokens=max(
                512,
                int(agent_raw.get("topic_digest_max_tokens", 768)),
            ),
            topic_digest_min_cluster_size=max(
                2,
                int(agent_raw.get("topic_digest_min_cluster_size", 6)),
            ),
            topic_digest_reap_orphans=bool(
                agent_raw.get("topic_digest_reap_orphans", True),
            ),
            topic_digest_surface_in_rag=bool(
                agent_raw.get("topic_digest_surface_in_rag", True),
            ),
            rag_cluster_diversity_enabled=bool(
                agent_raw.get("rag_cluster_diversity_enabled", True),
            ),
            rag_max_per_cluster=max(
                1,
                int(agent_raw.get("rag_max_per_cluster", 3)),
            ),
            rag_topic_expansion_enabled=bool(
                agent_raw.get("rag_topic_expansion_enabled", True),
            ),
            rag_expand_max=max(
                0,
                int(agent_raw.get("rag_expand_max", 2)),
            ),
            rag_expand_trigger_score=float(
                agent_raw.get("rag_expand_trigger_score", 0.55),
            ),
            rag_expand_min_sim=float(
                agent_raw.get("rag_expand_min_sim", 0.45),
            ),
            rag_digest_sibling_cap=max(
                0,
                int(agent_raw.get("rag_digest_sibling_cap", 1)),
            ),
            rag_direct_recall_enabled=bool(
                agent_raw.get("rag_direct_recall_enabled", True),
            ),
            rag_direct_recall_max_messages=max(
                0,
                int(agent_raw.get("rag_direct_recall_max_messages", 6)),
            ),
            coactivation_block_enabled=bool(
                agent_raw.get("coactivation_block_enabled", True),
            ),
            coactivation_block_max_modes=max(
                1,
                int(agent_raw.get("coactivation_block_max_modes", 4)),
            ),
            curiosity_seed_enabled=bool(
                agent_raw.get("curiosity_seed_enabled", True),
            ),
            curiosity_seed_max_active=max(
                1, int(agent_raw.get("curiosity_seed_max_active", 6)),
            ),
            curiosity_seed_max_per_run=max(
                1, int(agent_raw.get("curiosity_seed_max_per_run", 2)),
            ),
            curiosity_seed_min_novelty=max(
                0.0,
                min(1.0, float(agent_raw.get("curiosity_seed_min_novelty", 0.85))),
            ),
            curiosity_seed_resolve_threshold=max(
                0.0,
                min(
                    1.0,
                    float(agent_raw.get(
                        "curiosity_seed_resolve_threshold", 0.50,
                    )),
                ),
            ),
            pre_thought_enabled=bool(
                agent_raw.get("pre_thought_enabled", True),
            ),
            pre_thought_max_active=max(
                1, int(agent_raw.get("pre_thought_max_active", 12)),
            ),
            pre_thought_candidates=max(
                1, int(agent_raw.get("pre_thought_candidates", 4)),
            ),
            pre_thought_max_per_run=max(
                1, int(agent_raw.get("pre_thought_max_per_run", 2)),
            ),
            pre_thought_min_novelty=max(
                0.0,
                min(1.0, float(agent_raw.get("pre_thought_min_novelty", 0.85))),
            ),
            pre_thought_per_hour_cap=max(
                0, int(agent_raw.get("pre_thought_per_hour_cap", 6)),
            ),
            pre_thought_per_day_cap=max(
                0, int(agent_raw.get("pre_thought_per_day_cap", 40)),
            ),
            second_thought_enabled=bool(
                agent_raw.get("second_thought_enabled", False),
            ),
            second_thought_max_tokens=max(
                32, int(agent_raw.get("second_thought_max_tokens", 160)),
            ),
            second_thought_min_gap_seconds=max(
                0, int(agent_raw.get("second_thought_min_gap_seconds", 180)),
            ),
            second_thought_min_user_chars=max(
                0, int(agent_raw.get("second_thought_min_user_chars", 80)),
            ),
            second_thought_min_reply_chars=max(
                0, int(agent_raw.get("second_thought_min_reply_chars", 120)),
            ),
            thread_resummary_enabled=bool(
                agent_raw.get("thread_resummary_enabled", True),
            ),
            thread_resummary_min_messages=max(
                1, int(agent_raw.get("thread_resummary_min_messages", 12)),
            ),
            thread_resummary_message_interval=max(
                1, int(agent_raw.get("thread_resummary_message_interval", 50)),
            ),
            thread_resummary_max_age_hours=max(
                0.0, float(agent_raw.get("thread_resummary_max_age_hours", 24.0)),
            ),
            thread_resummary_per_hour_cap=max(
                0, int(agent_raw.get("thread_resummary_per_hour_cap", 6)),
            ),
            thread_resummary_per_day_cap=max(
                0, int(agent_raw.get("thread_resummary_per_day_cap", 24)),
            ),
            topic_graph_filter_threshold=max(
                0.0,
                min(
                    1.0,
                    float(agent_raw.get(
                        "topic_graph_filter_threshold", 0.65,
                    )),
                ),
            ),
            wants_ledger_enabled=bool(
                agent_raw.get("wants_ledger_enabled", True),
            ),
            wants_growth_per_day=max(
                0.0, float(agent_raw.get("wants_growth_per_day", 0.25)),
            ),
            wants_imperative_threshold=max(
                0.0,
                min(
                    1.0,
                    float(agent_raw.get("wants_imperative_threshold", 0.7)),
                ),
            ),
            wants_cap=max(1, int(agent_raw.get("wants_cap", 8))),
            wants_per_source_cap=max(
                0, int(agent_raw.get("wants_per_source_cap", 4)),
            ),
            wants_substance_ordering=bool(
                agent_raw.get("wants_substance_ordering", True),
            ),
            wants_max_age_days=max(
                1.0, float(agent_raw.get("wants_max_age_days", 14.0)),
            ),
            wants_reentry_cooldown_days=max(
                0.0,
                float(agent_raw.get("wants_reentry_cooldown_days", 5.0)),
            ),
            wants_brush_off_decay=max(
                0.0, float(agent_raw.get("wants_brush_off_decay", 0.6)),
            ),
            wants_brush_off_floor=max(
                0.0, float(agent_raw.get("wants_brush_off_floor", 0.2)),
            ),
            wants_worker_interval_seconds=max(
                30.0,
                float(agent_raw.get("wants_worker_interval_seconds", 3600.0)),
            ),
            initiative_turns_enabled=bool(
                agent_raw.get("initiative_turns_enabled", True),
            ),
            initiative_base_period=max(
                3, int(agent_raw.get("initiative_base_period", 8)),
            ),
            initiative_warmup_turns=max(
                0, int(agent_raw.get("initiative_warmup_turns", 3)),
            ),
            initiative_substantial_chars=max(
                1,
                int(agent_raw.get("initiative_substantial_chars", 240)),
            ),
            initiative_respect_direct_question=bool(
                agent_raw.get("initiative_respect_direct_question", True),
            ),
            thread_ownership_enabled=bool(
                agent_raw.get("thread_ownership_enabled", True),
            ),
            thread_engaged_chars=max(
                1, int(agent_raw.get("thread_engaged_chars", 80)),
            ),
            thread_min_topical_similarity=min(
                1.0,
                max(
                    0.0,
                    float(
                        agent_raw.get("thread_min_topical_similarity", 0.30)
                    ),
                ),
            ),
            # K89. The guard rail clamps at 2: a config file must not be
            # able to buy a third nudge, which is the failure mode this
            # whole feature is one step away from.
            thread_max_returns=min(
                2, max(1, int(agent_raw.get("thread_max_returns", 2))),
            ),
            thread_stake_decay=min(
                1.0,
                max(0.01, float(agent_raw.get("thread_stake_decay", 0.35))),
            ),
            thread_min_stake=min(
                1.0, max(0.0, float(agent_raw.get("thread_min_stake", 0.25))),
            ),
            thread_max_age_minutes=max(
                0.0, float(agent_raw.get("thread_max_age_minutes", 45.0)),
            ),
            thread_cooling_margin=min(
                1.0,
                max(0.0, float(agent_raw.get("thread_cooling_margin", 0.05))),
            ),
            # K92 phase 2. The arc window is clamped to 20 -- past that
            # the veto outlives every protected span in the corpus, which
            # is the untimed behaviour H39 was filed against, so a config
            # file must not be able to reinstate it by typing 999.
            stance_block_enabled=bool(
                agent_raw.get("stance_block_enabled", True),
            ),
            stance_phase3_enabled=bool(
                agent_raw.get("stance_phase3_enabled", True)
            ),
            stance_protected_arc_turns=min(
                20, max(0, int(agent_raw.get("stance_protected_arc_turns", 4))),
            ),
            stance_brevity_word_floor=max(
                1, int(agent_raw.get("stance_brevity_word_floor", 40)),
            ),
            stance_brevity_run=max(
                1, int(agent_raw.get("stance_brevity_run", 2)),
            ),
            stance_sequencing_enabled=bool(
                agent_raw.get("stance_sequencing_enabled", True),
            ),
            topic_appetite_enabled=bool(
                agent_raw.get("topic_appetite_enabled", True),
            ),
            appetite_short_reply_chars=max(
                1, int(agent_raw.get("appetite_short_reply_chars", 160)),
            ),
            appetite_short_share_threshold=min(
                1.0,
                max(
                    0.0,
                    float(
                        agent_raw.get("appetite_short_share_threshold", 0.6)
                    ),
                ),
            ),
            appetite_window=max(
                2, int(agent_raw.get("appetite_window", 6)),
            ),
            appetite_min_want_pressure=max(
                0.0,
                float(agent_raw.get("appetite_min_want_pressure", 0.35)),
            ),
            appetite_min_axes=min(
                1.0,
                max(
                    -1.0,
                    float(agent_raw.get("appetite_min_axes", 0.15)),
                ),
            ),
            emotion_episodes_enabled=bool(
                agent_raw.get("emotion_episodes_enabled", True),
            ),
            calibrated_jealousy_enabled=bool(agent_raw.get("calibrated_jealousy_enabled", False)),
            emotion_episode_cap=max(
                1, int(agent_raw.get("emotion_episode_cap", 3)),
            ),
            emotion_lonely_threshold_hours=max(
                0.5,
                float(
                    agent_raw.get("emotion_lonely_threshold_hours", 5.0)
                ),
            ),
            emotion_high_band=min(
                1.0,
                max(
                    0.0,
                    float(agent_raw.get("emotion_high_band", 0.5)),
                ),
            ),
            tease_economy_enabled=bool(
                agent_raw.get("tease_economy_enabled", True),
            ),
            tease_collect_cooldown_hours=max(
                0.0,
                float(
                    agent_raw.get("tease_collect_cooldown_hours", 12.0)
                ),
            ),
            tease_min_humor=min(
                1.0,
                max(
                    -1.0, float(agent_raw.get("tease_min_humor", 0.2)),
                ),
            ),
            tease_min_age_hours=max(
                0.0, float(agent_raw.get("tease_min_age_hours", 1.0)),
            ),
            expression_mask=(
                str(agent_raw.get("expression_mask", "off")).strip().lower()
                if str(
                    agent_raw.get("expression_mask", "off")
                ).strip().lower()
                in ("off", "tsundere_light", "tsundere_full")
                else "off"
            ),
            mask_slip_cooldown_days=max(
                0.0,
                float(agent_raw.get("mask_slip_cooldown_days", 2.0)),
            ),
            grounding_line_mode=_parse_grounding_line_mode(
                agent_raw.get("grounding_line_mode", "off"),
            ),
            history_age_prefix_enabled=bool(
                agent_raw.get("history_age_prefix_enabled", True),
            ),
            continuity_max_messages=max(
                0,
                int(agent_raw.get("continuity_max_messages", 6)),
            ),
            cue_register_rotation_enabled=bool(
                agent_raw.get("cue_register_rotation_enabled", True),
            ),
            goals_enabled=bool(
                agent_raw.get("goals_enabled", True),
            ),
            goal_worker_bootstrap_enabled=bool(
                agent_raw.get("goal_worker_bootstrap_enabled", True),
            ),
            goal_worker_per_hour_cap=max(
                0, int(agent_raw.get("goal_worker_per_hour_cap", 3)),
            ),
            goal_worker_per_day_cap=max(
                0, int(agent_raw.get("goal_worker_per_day_cap", 12)),
            ),
            shared_moments_enabled=bool(
                agent_raw.get("shared_moments_enabled", True),
            ),
            shared_moments_llm_enabled=bool(
                agent_raw.get("shared_moments_llm_enabled", True),
            ),
            shared_moments_min_turn_gap=max(
                1, int(agent_raw.get("shared_moments_min_turn_gap", 5)),
            ),
            shared_moments_cooldown_seconds=max(
                30.0,
                float(agent_raw.get("shared_moments_cooldown_seconds", 300.0)),
            ),
            anniversary_surfacing_enabled=bool(
                agent_raw.get("anniversary_surfacing_enabled", True),
            ),
            relationship_axes_enabled=bool(
                agent_raw.get("relationship_axes_enabled", True),
            ),
            milestone_celebration_enabled=bool(
                agent_raw.get("milestone_celebration_enabled", True),
            ),
            reconnection_enabled=bool(
                agent_raw.get("reconnection_enabled", True),
            ),
            reconnection_base_gap_hours=max(
                1.0, float(agent_raw.get("reconnection_base_gap_hours", 24.0)),
            ),
            session_clock_enabled=bool(
                agent_raw.get("session_clock_enabled", True),
            ),
            session_clock_long_minutes=max(
                1.0, float(agent_raw.get("session_clock_long_minutes", 60.0)),
            ),
            session_clock_very_long_minutes=max(
                1.0,
                float(
                    agent_raw.get("session_clock_very_long_minutes", 150.0)
                ),
            ),
            session_clock_break_minutes=max(
                1.0, float(agent_raw.get("session_clock_break_minutes", 30.0)),
            ),
            session_clock_gap_min_minutes=max(
                0.0, float(agent_raw.get("session_clock_gap_min_minutes", 10.0)),
            ),
            session_clock_gap_max_minutes=max(
                0.0, float(agent_raw.get("session_clock_gap_max_minutes", 30.0)),
            ),
            appreciation_beats_enabled=bool(
                agent_raw.get("appreciation_beats_enabled", True),
            ),
            appreciation_min_closeness=max(
                -1.0, min(1.0, float(
                    agent_raw.get("appreciation_min_closeness", 0.25),
                )),
            ),
            appreciation_cooldown_hours=max(
                1.0, float(agent_raw.get("appreciation_cooldown_hours", 72.0)),
            ),
            appreciation_max_anchor_age_days=max(
                1.0,
                float(agent_raw.get("appreciation_max_anchor_age_days", 21.0)),
            ),
            reciprocal_vulnerability_enabled=bool(
                agent_raw.get("reciprocal_vulnerability_enabled", True),
            ),
            reciprocal_vulnerability_cooldown_hours=max(
                1.0,
                float(
                    agent_raw.get(
                        "reciprocal_vulnerability_cooldown_hours", 96.0,
                    )
                ),
            ),
            reciprocal_vulnerability_min_trust=max(
                -1.0, min(1.0, float(
                    agent_raw.get("reciprocal_vulnerability_min_trust", 0.2),
                )),
            ),
            conflict_repair_enabled=bool(
                agent_raw.get("conflict_repair_enabled", True),
            ),
            conflict_repair_watch_turns=max(
                1, int(agent_raw.get("conflict_repair_watch_turns", 5)),
            ),
            conflict_repair_recovery_epsilon=max(
                0.0, float(
                    agent_raw.get("conflict_repair_recovery_epsilon", 0.05),
                ),
            ),
            conflict_repair_min_recovery_rise=max(
                0.0, float(
                    agent_raw.get("conflict_repair_min_recovery_rise", 0.10),
                ),
            ),
            conflict_repair_cooldown_hours=max(
                0.0, float(
                    agent_raw.get("conflict_repair_cooldown_hours", 12.0),
                ),
            ),
            summary_idle_seconds=max(2.0, float(agent_raw.get("summary_idle_seconds", 15.0))),
            summary_min_unsummarized_messages=max(
                2, int(agent_raw.get("summary_min_unsummarized_messages", 6))
            ),
            summary_target_tokens=max(120, int(agent_raw.get("summary_target_tokens", 600))),
            max_prompt_tokens_pct=max(
                0.3, min(0.95, float(agent_raw.get("max_prompt_tokens_pct", 0.8)))
            ),
            scheduler_idle_seconds=max(2.0, float(agent_raw.get("scheduler_idle_seconds", 20.0))),
            scheduler_speaking_window_grace_ms=max(
                0, int(agent_raw.get("scheduler_speaking_window_grace_ms", 200))
            ),
            scheduler_max_job_seconds=max(
                1.0, float(agent_raw.get("scheduler_max_job_seconds", 8.0))
            ),
            reflection_min_seconds_between=max(
                0.0, float(agent_raw.get("reflection_min_seconds_between", 8.0))
            ),
            reflection_emotional_delta_threshold=max(
                0.0, float(agent_raw.get("reflection_emotional_delta_threshold", 0.05))
            ),
            user_profile_min_turns=max(1, int(agent_raw.get("user_profile_min_turns", 6))),
            agenda_groom_every_n_turns=max(1, int(agent_raw.get("agenda_groom_every_n_turns", 8))),
            arc_update_every_n_turns=max(1, int(agent_raw.get("arc_update_every_n_turns", 1))),
            prepared_nudge_ttl_seconds=max(
                30.0, float(agent_raw.get("prepared_nudge_ttl_seconds", 600.0))
            ),
            filler_enabled=bool(agent_raw.get("filler_enabled", True)),
            filler_first_token_ms=max(150, int(agent_raw.get("filler_first_token_ms", 800))),
            tool_pass_gate_enabled=bool(agent_raw.get("tool_pass_gate_enabled", True)),
            skill_router_enabled=bool(agent_raw.get("skill_router_enabled", False)),
            brain_core_skills=tuple(
                str(s).strip()
                for s in (
                    agent_raw.get("brain_core_skills")
                    if isinstance(agent_raw.get("brain_core_skills"), list)
                    else ["time", "recall", "world"]
                )
                if str(s).strip()
            )
            or ("time", "recall", "world"),
            workflow_skill_router_enabled=bool(
                agent_raw.get("workflow_skill_router_enabled", False)
            ),
            consolidator_enabled=bool(agent_raw.get("consolidator_enabled", True)),
            consolidator_min_hours_between=max(
                0.5, float(agent_raw.get("consolidator_min_hours_between", 18.0))
            ),
            consolidator_chunk_size=max(8, int(agent_raw.get("consolidator_chunk_size", 40))),
            consolidator_similarity_threshold=max(
                0.5, min(0.99, float(agent_raw.get("consolidator_similarity_threshold", 0.84)))
            ),
            consolidator_min_cluster_size=max(
                2, int(agent_raw.get("consolidator_min_cluster_size", 2))
            ),
            consolidator_use_llm_merge=bool(agent_raw.get("consolidator_use_llm_merge", True)),
            relationship_pulse_enabled=bool(agent_raw.get("relationship_pulse_enabled", True)),
            relationship_pulse_min_hours=max(
                24.0, float(agent_raw.get("relationship_pulse_min_hours", 168.0))
            ),
            relationship_pulse_min_turns=max(
                5, int(agent_raw.get("relationship_pulse_min_turns", 30))
            ),
            relationship_pulse_max_tokens=max(
                80, int(agent_raw.get("relationship_pulse_max_tokens", 256))
            ),
            cadence_enabled=bool(agent_raw.get("cadence_enabled", True)),
            earcon_auto_sprinkle=bool(
                agent_raw.get("earcon_auto_sprinkle", True),
            ),
            backchannel_audio_enabled=bool(
                agent_raw.get("backchannel_audio_enabled", True),
            ),
            tts_runtime_temp_enabled=bool(
                agent_raw.get("tts_runtime_temp_enabled", False),
            ),
            tts_runtime_speed_enabled=bool(
                agent_raw.get("tts_runtime_speed_enabled", False),
            ),
            style_tracker_enabled=bool(
                agent_raw.get("style_tracker_enabled", True),
            ),
            style_tracker_window=max(
                2, int(agent_raw.get("style_tracker_window", 12)),
            ),
            style_tracker_warmup=max(
                2, int(agent_raw.get("style_tracker_warmup", 6)),
            ),
            style_tracker_opener_count_threshold=max(
                2,
                int(
                    agent_raw.get(
                        "style_tracker_opener_count_threshold", 4,
                    )
                ),
            ),
            style_tracker_opener_topk_share=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get(
                            "style_tracker_opener_topk_share", 0.60,
                        )
                    ),
                ),
            ),
            style_tracker_question_rate_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get(
                            "style_tracker_question_rate_threshold", 0.75,
                        )
                    ),
                ),
            ),
            style_tracker_avg_questions_threshold=max(
                0.0,
                float(
                    agent_raw.get(
                        "style_tracker_avg_questions_threshold", 1.5,
                    )
                ),
            ),
            style_tracker_length_avg_threshold=max(
                1.0,
                float(
                    agent_raw.get(
                        "style_tracker_length_avg_threshold", 50.0,
                    )
                ),
            ),
            style_tracker_anaphoric_count_threshold=max(
                2,
                int(
                    agent_raw.get(
                        "style_tracker_anaphoric_count_threshold", 4,
                    )
                ),
            ),
            style_tracker_anaphoric_rate_threshold=min(
                1.0,
                max(
                    0.0,
                    float(
                        agent_raw.get(
                            "style_tracker_anaphoric_rate_threshold", 0.33,
                        )
                    ),
                ),
            ),
            style_tracker_cue_cooldown_turns=max(
                0,
                int(
                    agent_raw.get("style_tracker_cue_cooldown_turns", 5)
                ),
            ),
            speech_texture_enabled=bool(
                agent_raw.get("speech_texture_enabled", True),
            ),
            speech_texture_spoken=bool(
                agent_raw.get("speech_texture_spoken", True),
            ),
            handling_notes_budget_chars=max(
                500,
                min(
                    40000,
                    int(agent_raw.get("handling_notes_budget_chars", 5000)),
                ),
            ),
            question_balance_enabled=bool(
                agent_raw.get("question_balance_enabled", True),
            ),
            question_balance_ratio_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get("question_balance_ratio_threshold", 0.55)
                    ),
                ),
            ),
            question_balance_window=max(
                2, int(agent_raw.get("question_balance_window", 10)),
            ),
            question_balance_suppress_turns=max(
                0, int(agent_raw.get("question_balance_suppress_turns", 2)),
            ),
            tease_rhythm_enabled=bool(
                agent_raw.get("tease_rhythm_enabled", True),
            ),
            tease_rhythm_window=max(
                2, int(agent_raw.get("tease_rhythm_window", 6)),
            ),
            tease_rhythm_consecutive_cap=max(
                1, int(agent_raw.get("tease_rhythm_consecutive_cap", 3)),
            ),
            tease_rhythm_green_light_humor=max(
                -1.0,
                min(
                    1.0,
                    float(
                        agent_raw.get("tease_rhythm_green_light_humor", 0.2)
                    ),
                ),
            ),
            tease_rhythm_cooldown_turns=max(
                0, int(agent_raw.get("tease_rhythm_cooldown_turns", 3)),
            ),
            style_signal_enabled=bool(
                agent_raw.get("style_signal_enabled", True),
            ),
            style_signal_window=max(
                2, int(agent_raw.get("style_signal_window", 30)),
            ),
            style_signal_warmup_min=max(
                2, int(agent_raw.get("style_signal_warmup_min", 8)),
            ),
            # Floored at 1.0: below one standard error the block would
            # narrate ordinary sampling noise as a change in how he
            # writes, which is worse than the constant it replaced.
            style_signal_sensitivity=max(
                1.0,
                min(
                    10.0,
                    float(
                        agent_raw.get("style_signal_sensitivity", 3.0)
                    ),
                ),
            ),
            engagement_tracker_enabled=bool(
                agent_raw.get("engagement_tracker_enabled", True),
            ),
            engagement_window=max(
                2, int(agent_raw.get("engagement_window", 12)),
            ),
            engagement_warmup_min=max(
                2, int(agent_raw.get("engagement_warmup_min", 6)),
            ),
            surfacing_ledger_enabled=bool(
                agent_raw.get("surfacing_ledger_enabled", True),
            ),
            surfacing_echo_min_overlap_concept=max(
                1, int(agent_raw.get("surfacing_echo_min_overlap_concept", 1)),
            ),
            cue_accounting_enabled=bool(
                agent_raw.get("cue_accounting_enabled", True),
            ),
            cue_topic_ranking=bool(
                agent_raw.get("cue_topic_ranking", True),
            ),
            # Unclamped on purpose: negative is the documented "rank but
            # do not admit on cosine" setting, and above 1.0 is a valid
            # way to disable the arm without losing the configured value.
            cue_topic_min_cosine=float(
                agent_raw.get("cue_topic_min_cosine", 0.55),
            ),
            cue_topic_stoplist=bool(
                agent_raw.get("cue_topic_stoplist", True),
            ),
            prompt_block_accounting_enabled=bool(
                agent_raw.get("prompt_block_accounting_enabled", True),
            ),
            engagement_latency_z_strong_drop=max(
                0.1,
                float(
                    agent_raw.get("engagement_latency_z_strong_drop", 1.5),
                ),
            ),
            engagement_length_z_strong_drop=min(
                -0.1,
                float(
                    agent_raw.get("engagement_length_z_strong_drop", -1.0),
                ),
            ),
            engagement_closeness_delta_max=max(
                0.0,
                min(
                    0.08,
                    float(
                        agent_raw.get(
                            "engagement_closeness_delta_max", 0.04,
                        )
                    ),
                ),
            ),
            engagement_absence_curiosity_enabled=bool(
                agent_raw.get(
                    "engagement_absence_curiosity_enabled", True,
                ),
            ),
            engagement_absence_curiosity_min_seconds=max(
                60.0,
                float(
                    agent_raw.get(
                        "engagement_absence_curiosity_min_seconds",
                        1800.0,
                    )
                ),
            ),
            engagement_proactive_gate=bool(
                agent_raw.get("engagement_proactive_gate", True),
            ),
            mood_shell_enabled=bool(
                agent_raw.get("mood_shell_enabled", True),
            ),
            mood_shell_axis_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get("mood_shell_axis_threshold", 0.5),
                    ),
                ),
            ),
            clarification_repair_enabled=bool(
                agent_raw.get("clarification_repair_enabled", True),
            ),
            rupture_repair_enabled=bool(
                agent_raw.get("rupture_repair_enabled", True),
            ),
            rupture_valence_drop_threshold=max(
                0.0,
                min(
                    2.0,
                    float(
                        agent_raw.get(
                            "rupture_valence_drop_threshold", 0.12,
                        )
                    ),
                ),
            ),
            contagion_enabled=bool(
                agent_raw.get("contagion_enabled", True),
            ),
            contagion_strength=max(
                0.0,
                min(1.0, float(agent_raw.get("contagion_strength", 0.15))),
            ),
            contagion_max_per_turn=max(
                0.0,
                min(0.5, float(agent_raw.get("contagion_max_per_turn", 0.05))),
            ),
            misattunement_detection_enabled=bool(
                agent_raw.get("misattunement_detection_enabled", True),
            ),
            implicit_need_enabled=bool(
                agent_raw.get("implicit_need_enabled", True),
            ),
            misattunement_shrink_min_prev_words=max(
                0,
                int(
                    agent_raw.get(
                        "misattunement_shrink_min_prev_words", 30,
                    )
                ),
            ),
            misattunement_shrink_max_user_words=max(
                0,
                int(
                    agent_raw.get(
                        "misattunement_shrink_max_user_words", 8,
                    )
                ),
            ),
            misattunement_pivot_max_user_words=max(
                0,
                int(
                    agent_raw.get(
                        "misattunement_pivot_max_user_words", 8,
                    )
                ),
            ),
            misattunement_cooldown_turns=max(
                0,
                int(
                    agent_raw.get(
                        "misattunement_cooldown_turns", 3,
                    )
                ),
            ),
            self_noticing_enabled=bool(
                agent_raw.get("self_noticing_enabled", True),
            ),
            self_noticing_agreement_streak_enabled=bool(
                agent_raw.get(
                    "self_noticing_agreement_streak_enabled", True,
                ),
            ),
            self_noticing_flat_affect_enabled=bool(
                agent_raw.get(
                    "self_noticing_flat_affect_enabled", True,
                ),
            ),
            self_noticing_repeated_thought_enabled=bool(
                agent_raw.get(
                    "self_noticing_repeated_thought_enabled", True,
                ),
            ),
            self_noticing_window=max(
                1,
                int(agent_raw.get("self_noticing_window", 6)),
            ),
            self_noticing_warmup=max(
                1,
                int(agent_raw.get("self_noticing_warmup", 4)),
            ),
            self_noticing_agreement_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get(
                            "self_noticing_agreement_threshold", 0.80,
                        )
                    ),
                ),
            ),
            self_noticing_max_pushback=max(
                0,
                int(agent_raw.get("self_noticing_max_pushback", 0)),
            ),
            self_noticing_flat_valence_range=max(
                0.0,
                float(
                    agent_raw.get(
                        "self_noticing_flat_valence_range", 0.10,
                    )
                ),
            ),
            self_noticing_flat_arousal_range=max(
                0.0,
                float(
                    agent_raw.get(
                        "self_noticing_flat_arousal_range", 0.10,
                    )
                ),
            ),
            self_noticing_repeated_cosine_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get(
                            "self_noticing_repeated_cosine_threshold", 0.85,
                        )
                    ),
                ),
            ),
            self_noticing_cooldown_turns=max(
                0,
                int(agent_raw.get("self_noticing_cooldown_turns", 5)),
            ),
            day_color_enabled=bool(
                agent_raw.get("day_color_enabled", True),
            ),
            day_color_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get("day_color_check_interval_seconds", 3600)
                ),
            ),
            vitality_enabled=bool(
                agent_raw.get("vitality_enabled", True),
            ),
            vitality_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get("vitality_check_interval_seconds", 900)
                ),
            ),
            vitality_rhythm_enabled=bool(
                agent_raw.get("vitality_rhythm_enabled", True),
            ),
            mood_drift_enabled=bool(
                agent_raw.get("mood_drift_enabled", True),
            ),
            mood_drift_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get("mood_drift_check_interval_seconds", 3600)
                ),
            ),
            mood_drift_cooldown_days=max(
                0.0,
                float(agent_raw.get("mood_drift_cooldown_days", 4.0)),
            ),
            vulnerability_budget_enabled=bool(
                agent_raw.get("vulnerability_budget_enabled", True),
            ),
            vulnerability_budget_min_capacity=max(
                1, int(agent_raw.get("vulnerability_budget_min_capacity", 1)),
            ),
            vulnerability_budget_max_capacity=max(
                1, int(agent_raw.get("vulnerability_budget_max_capacity", 12)),
            ),
            vulnerability_budget_regen_per_hour=max(
                0.01,
                float(
                    agent_raw.get("vulnerability_budget_regen_per_hour", 0.5)
                ),
            ),
            vulnerability_budget_tier1_cost=max(
                0, int(agent_raw.get("vulnerability_budget_tier1_cost", 1)),
            ),
            vulnerability_budget_tier2_cost=max(
                0, int(agent_raw.get("vulnerability_budget_tier2_cost", 3)),
            ),
            vulnerability_budget_tier3_cost=max(
                0, int(agent_raw.get("vulnerability_budget_tier3_cost", 6)),
            ),
            affection_style_enabled=bool(
                agent_raw.get("affection_style_enabled", True),
            ),
            affection_style_learning_rate=max(
                0.0,
                float(agent_raw.get("affection_style_learning_rate", 0.04)),
            ),
            affection_style_reaction_weight=max(
                0.0,
                float(agent_raw.get("affection_style_reaction_weight", 0.06)),
            ),
            affection_style_floor=max(
                0.0,
                min(0.2, float(agent_raw.get("affection_style_floor", 0.05))),
            ),
            affection_style_decay_half_life_days=max(
                0.0,
                float(
                    agent_raw.get("affection_style_decay_half_life_days", 30.0)
                ),
            ),
            affection_style_bias_strength=max(
                0.0,
                float(agent_raw.get("affection_style_bias_strength", 0.5)),
            ),
            affection_style_bias_floor=max(
                0.0,
                float(agent_raw.get("affection_style_bias_floor", 0.6)),
            ),
            affection_style_bias_ceil=max(
                1.0,
                float(agent_raw.get("affection_style_bias_ceil", 1.5)),
            ),
            affection_style_decay_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "affection_style_decay_interval_seconds", 21600
                    )
                ),
            ),
            humor_style_enabled=bool(
                agent_raw.get("humor_style_enabled", True),
            ),
            humor_style_learning_rate=max(
                0.0,
                float(agent_raw.get("humor_style_learning_rate", 0.04)),
            ),
            humor_style_reaction_weight=max(
                0.0,
                float(agent_raw.get("humor_style_reaction_weight", 0.06)),
            ),
            humor_style_floor=max(
                0.0,
                min(0.2, float(agent_raw.get("humor_style_floor", 0.05))),
            ),
            humor_style_decay_half_life_days=max(
                0.0,
                float(
                    agent_raw.get("humor_style_decay_half_life_days", 30.0)
                ),
            ),
            humor_style_hint_min_rel=max(
                1.0,
                float(agent_raw.get("humor_style_hint_min_rel", 1.25)),
            ),
            humor_style_decay_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "humor_style_decay_interval_seconds", 21600
                    )
                ),
            ),
            intimacy_ceiling=max(
                0.0,
                min(1.0, float(agent_raw.get("intimacy_ceiling", 0.7))),
            ),
            intimacy_pacing_enabled=bool(
                agent_raw.get("intimacy_pacing_enabled", True),
            ),
            intimacy_pacing_learning_rate=max(
                0.0,
                min(
                    1.0,
                    float(agent_raw.get("intimacy_pacing_learning_rate", 0.15)),
                ),
            ),
            intimacy_pacing_decay_half_life_days=max(
                0.0,
                float(
                    agent_raw.get("intimacy_pacing_decay_half_life_days", 14.0)
                ),
            ),
            intimacy_pacing_follow_strength=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get("intimacy_pacing_follow_strength", 0.5)
                    ),
                ),
            ),
            touch_enabled=bool(
                agent_raw.get("touch_enabled", True),
            ),
            touch_per_kind_overrides=(
                dict(agent_raw.get("touch_per_kind_overrides", {}))
                if isinstance(
                    agent_raw.get("touch_per_kind_overrides"), dict,
                )
                else {}
            ),
            persona_regression_enabled=bool(
                agent_raw.get("persona_regression_enabled", True),
            ),
            persona_regression_fixture_path=str(
                agent_raw.get(
                    "persona_regression_fixture_path",
                    "data/persona/golden_turns.jsonl",
                ),
            ),
            persona_regression_auto_enabled=bool(
                agent_raw.get("persona_regression_auto_enabled", False),
            ),
            persona_regression_interval_seconds=max(
                3600,
                int(
                    agent_raw.get(
                        "persona_regression_interval_seconds", 86400,
                    )
                ),
            ),
            tasks_enabled=bool(agent_raw.get("tasks_enabled", True)),
            tasks_per_user_cap=max(
                1, int(agent_raw.get("tasks_per_user_cap", 8))
            ),
            tasks_resume_on_boot=bool(
                agent_raw.get("tasks_resume_on_boot", True)
            ),
            tasks_running_block_enabled=bool(
                agent_raw.get("tasks_running_block_enabled", True)
            ),
            brain_loop_deferred_grace_ms=max(
                10,
                min(
                    5000,
                    int(agent_raw.get("brain_loop_deferred_grace_ms", 100)),
                ),
            ),
            task_cue_max_age_seconds=max(
                60,
                min(
                    86400,
                    int(
                        agent_raw.get("task_cue_max_age_seconds", 1800)
                    ),
                ),
            ),
            task_cue_max_aggregated=max(
                1,
                min(
                    20,
                    int(agent_raw.get("task_cue_max_aggregated", 5)),
                ),
            ),
            task_reply_on_complete_enabled=bool(
                agent_raw.get("task_reply_on_complete_enabled", True)
            ),
            task_report_decision_enabled=bool(
                agent_raw.get("task_report_decision_enabled", True)
            ),
            task_report_decision_floor_mode=(
                str(
                    agent_raw.get("task_report_decision_floor_mode", "shadow")
                ).strip().lower()
                if str(
                    agent_raw.get("task_report_decision_floor_mode", "shadow")
                ).strip().lower()
                in ("shadow", "enforce")
                else "shadow"
            ),
            task_report_angle_enabled=bool(
                agent_raw.get("task_report_angle_enabled", True)
            ),
            task_file_allowed_roots=_parse_task_file_allowed_roots(
                agent_raw.get("task_file_allowed_roots", ())
            ),
            mcp_clients_enabled=bool(agent_raw.get("mcp_clients_enabled", True)),
            workflow_enabled=bool(agent_raw.get("workflow_enabled", True)),
            workflow_max_iterations=max(
                1, min(128, int(agent_raw.get("workflow_max_iterations", 32)))
            ),
            workflow_max_children=max(
                1, min(128, int(agent_raw.get("workflow_max_children", 48)))
            ),
            workflow_max_concurrent=max(
                1, min(8, int(agent_raw.get("workflow_max_concurrent", 2)))
            ),
            workflow_planner_history_budget_chars=max(
                500,
                min(
                    20000,
                    int(
                        agent_raw.get(
                            "workflow_planner_history_budget_chars", 4000
                        )
                    ),
                ),
            ),
            workflow_reply_budget_chars=max(
                1000,
                min(
                    40000,
                    int(agent_raw.get("workflow_reply_budget_chars", 6000)),
                ),
            ),
            workflow_child_wait_timeout_seconds=max(
                5,
                min(
                    600,
                    int(
                        agent_raw.get(
                            "workflow_child_wait_timeout_seconds", 120
                        )
                    ),
                ),
            ),
            workflow_planner_max_tokens=max(
                64,
                min(
                    2048,
                    int(agent_raw.get("workflow_planner_max_tokens", 512)),
                ),
            ),
            workflow_max_consecutive_failures=max(
                1,
                min(
                    20,
                    int(agent_raw.get("workflow_max_consecutive_failures", 2)),
                ),
            ),
            workflow_max_wall_seconds=max(
                0,
                min(
                    3600,
                    int(agent_raw.get("workflow_max_wall_seconds", 1800)),
                ),
            ),
            workflow_loop_detection_enabled=bool(
                agent_raw.get("workflow_loop_detection_enabled", True)
            ),
            workflow_loop_window=max(
                2,
                min(20, int(agent_raw.get("workflow_loop_window", 4))),
            ),
            workflow_loop_repeat_threshold=max(
                2,
                min(
                    20,
                    int(agent_raw.get("workflow_loop_repeat_threshold", 3)),
                ),
            ),
            workflow_capability_gap_log_max=max(
                1,
                min(
                    500,
                    int(agent_raw.get("workflow_capability_gap_log_max", 50)),
                ),
            ),
            task_approval_mode=_normalize_approval_mode(
                agent_raw.get("task_approval_mode", "ask")
            ),
            task_approval_overrides=_parse_approval_overrides(
                agent_raw.get("task_approval_overrides", {})
            ),
            vision=_parse_vision_settings(
                agent_raw.get("vision", {})
            ),
            worker_llm_gate_enabled=bool(
                agent_raw.get("worker_llm_gate_enabled", True)
            ),
            worker_llm_max_concurrency=max(
                1, min(8, int(agent_raw.get("worker_llm_max_concurrency", 1)))
            ),
            worker_llm_priority_overrides=(
                {
                    str(k): str(v)
                    for k, v in agent_raw.get(
                        "worker_llm_priority_overrides", {}
                    ).items()
                }
                if isinstance(
                    agent_raw.get("worker_llm_priority_overrides"), dict
                )
                else {}
            ),
            user_reactions_enabled=bool(
                agent_raw.get("user_reactions_enabled", True),
            ),
            user_reactions_axes_enabled=bool(
                agent_raw.get("user_reactions_axes_enabled", True),
            ),
            user_reactions_daily_axis_cap=max(
                0.0,
                float(
                    agent_raw.get("user_reactions_daily_axis_cap", 0.15),
                ),
            ),
            persona_touch_banner_enabled=bool(
                agent_raw.get("persona_touch_banner_enabled", True),
            ),
            persona_touch_banner_duration_seconds=max(
                1,
                min(
                    120,
                    int(
                        agent_raw.get(
                            "persona_touch_banner_duration_seconds", 20,
                        )
                    ),
                ),
            ),
            persona_task_banner_enabled=bool(
                agent_raw.get("persona_task_banner_enabled", True),
            ),
            task_heartbeat_check_interval_seconds=max(
                5,
                min(
                    3600,
                    int(
                        agent_raw.get(
                            "task_heartbeat_check_interval_seconds", 30
                        )
                    ),
                ),
            ),
            task_stalled_seconds=max(
                60,
                min(
                    86400,
                    int(agent_raw.get("task_stalled_seconds", 300)),
                ),
            ),
            task_stalled_action=(
                str(agent_raw.get("task_stalled_action", "warn")).strip().lower()
                if str(agent_raw.get("task_stalled_action", "warn")).strip().lower()
                in ("warn", "fail")
                else "warn"
            ),
            task_cascade_cancel_children=bool(
                agent_raw.get("task_cascade_cancel_children", True),
            ),
            task_cleanup_retention_days=max(
                1,
                min(
                    3650,
                    int(agent_raw.get("task_cleanup_retention_days", 30)),
                ),
            ),
            task_cleanup_interval_seconds=max(
                600,
                min(
                    604800,
                    int(
                        agent_raw.get("task_cleanup_interval_seconds", 21600)
                    ),
                ),
            ),
            opinion_injection_enabled=bool(
                agent_raw.get("opinion_injection_enabled", True),
            ),
            opinion_injection_require_definite=bool(
                agent_raw.get("opinion_injection_require_definite", False),
            ),
            candor_gate_enabled=bool(agent_raw.get("candor_gate_enabled", False)),
            boundary_clash_enabled=bool(
                agent_raw.get("boundary_clash_enabled", True),
            ),
            decline_enabled=bool(agent_raw.get("decline_enabled", False)),
            stance_persistence_enabled=bool(
                agent_raw.get("stance_persistence_enabled", True),
            ),
            long_arc_callback_enabled=bool(
                agent_raw.get("long_arc_callback_enabled", True),
            ),
            turning_over_enabled=bool(
                agent_raw.get("turning_over_enabled", True),
            ),
            away_activities_enabled=bool(
                agent_raw.get("away_activities_enabled", True),
            ),
            day_intention_enabled=bool(
                agent_raw.get("day_intention_enabled", True),
            ),
            sleep_return_enabled=bool(
                agent_raw.get("sleep_return_enabled", True),
            ),
            world_intentional_hold_seconds=max(
                0.0,
                float(agent_raw.get("world_intentional_hold_seconds", 1800.0)),
            ),
            conversation_situation_enabled=bool(
                agent_raw.get("conversation_situation_enabled", True),
            ),
            conversation_judgment_shadow_enabled=bool(
                agent_raw.get("conversation_judgment_shadow_enabled", True),
            ),
            conversation_situation_every_n_user_turns=max(
                1,
                int(agent_raw.get("conversation_situation_every_n_user_turns", 2)),
            ),
            conversation_situation_stale_seconds=max(
                300.0,
                float(agent_raw.get("conversation_situation_stale_seconds", 21600.0)),
            ),
            circadian_settle_enabled=bool(
                agent_raw.get("circadian_settle_enabled", True),
            ),
            idle_seed_enabled=bool(
                agent_raw.get("idle_seed_enabled", True),
            ),
            hobby_worker_enabled=bool(
                agent_raw.get("hobby_worker_enabled", True),
            ),
            room_evolution_enabled=bool(
                agent_raw.get("room_evolution_enabled", True),
            ),
            garden_visits_enabled=bool(
                agent_raw.get("garden_visits_enabled", True),
            ),
            outings_enabled=bool(
                agent_raw.get("outings_enabled", True),
            ),
            diary_worker_enabled=bool(
                agent_raw.get("diary_worker_enabled", True),
            ),
            forward_curiosity_enabled=bool(
                agent_raw.get("forward_curiosity_enabled", True),
            ),
            concept_hypothesis_ask_enabled=bool(
                agent_raw.get("concept_hypothesis_ask_enabled", True),
            ),
            hypothesis_invention_enabled=bool(
                agent_raw.get("hypothesis_invention_enabled", True),
            ),
            concept_introspection_enabled=bool(
                agent_raw.get("concept_introspection_enabled", False),
            ),
            follow_up_enabled=bool(
                agent_raw.get("follow_up_enabled", True),
            ),
            growth_witness_enabled=bool(
                agent_raw.get("growth_witness_enabled", True),
            ),
            growth_witness_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "growth_witness_check_interval_seconds", 21600
                    )
                ),
            ),
            growth_witness_cooldown_days=max(
                0.0,
                float(agent_raw.get("growth_witness_cooldown_days", 14.0)),
            ),
            self_callback_enabled=bool(
                agent_raw.get("self_callback_enabled", True),
            ),
            self_callback_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "self_callback_check_interval_seconds", 21600
                    )
                ),
            ),
            self_callback_llm_enabled=bool(
                agent_raw.get("self_callback_llm_enabled", True),
            ),
            wellbeing_concern_enabled=bool(
                agent_raw.get("wellbeing_concern_enabled", True),
            ),
            wellbeing_concern_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "wellbeing_concern_check_interval_seconds", 21600
                    )
                ),
            ),
            shared_ritual_enabled=bool(
                agent_raw.get("shared_ritual_enabled", True),
            ),
            shared_ritual_check_interval_seconds=max(
                60,
                int(
                    agent_raw.get(
                        "shared_ritual_check_interval_seconds", 86400
                    )
                ),
            ),
            promise_followthrough_enabled=bool(
                agent_raw.get("promise_followthrough_enabled", True),
            ),
            self_correction_enabled=bool(
                agent_raw.get("self_correction_enabled", True),
            ),
            dropped_topic_enabled=bool(
                agent_raw.get("dropped_topic_enabled", True),
            ),
            user_correction_enabled=bool(
                agent_raw.get("user_correction_enabled", True),
            ),
            user_correction_per_hour_cap=max(
                0, int(agent_raw.get("user_correction_per_hour_cap", 12)),
            ),
            user_correction_per_day_cap=max(
                0, int(agent_raw.get("user_correction_per_day_cap", 60)),
            ),
            fact_reversal_enabled=bool(
                agent_raw.get("fact_reversal_enabled", True),
            ),
            mood_inertia_enabled=bool(
                agent_raw.get("mood_inertia_enabled", True),
            ),
            confidence_time_decay_enabled=bool(
                agent_raw.get("confidence_time_decay_enabled", True),
            ),
            memory_provenance_enabled=bool(
                agent_raw.get("memory_provenance_enabled", True),
            ),
            concept_reason_framing_enabled=bool(
                agent_raw.get("concept_reason_framing_enabled", True),
            ),
            callback_detector_enabled=bool(
                agent_raw.get("callback_detector_enabled", True),
            ),
            calibration_detection_enabled=bool(
                agent_raw.get("calibration_detection_enabled", True),
            ),
            sensory_anchor_enabled=bool(
                agent_raw.get("sensory_anchor_enabled", True),
            ),
            resume_opener_min_hours=max(0.0, float(agent_raw.get("resume_opener_min_hours", 4.0))),
            resume_opener_ttl_seconds=max(
                60.0, float(agent_raw.get("resume_opener_ttl_seconds", 1800.0))
            ),
            dream_worker_enabled=bool(agent_raw.get("dream_worker_enabled", True)),
            dream_hot_cluster_enabled=bool(
                agent_raw.get("dream_hot_cluster_enabled", True),
            ),
            dream_hot_cluster_recency_days=max(
                0.0, float(agent_raw.get("dream_hot_cluster_recency_days", 3.0)),
            ),
            dream_worker_min_hours_since_last=max(
                0.0, float(agent_raw.get("dream_worker_min_hours_since_last", 6.0)),
            ),
            catchphrase_miner_enabled=bool(agent_raw.get("catchphrase_miner_enabled", True)),
            catchphrase_miner_min_seconds_between=max(
                30.0, float(agent_raw.get("catchphrase_miner_min_seconds_between", 600.0)),
            ),
            catchphrase_miner_min_new_user_turns=max(
                1, int(agent_raw.get("catchphrase_miner_min_new_user_turns", 6)),
            ),
            catchphrase_miner_min_total_count=max(
                2, int(agent_raw.get("catchphrase_miner_min_total_count", 3)),
            ),
            inside_joke_birth_enabled=bool(
                agent_raw.get("inside_joke_birth_enabled", True),
            ),
            inside_joke_birth_cooldown_hours=max(
                0.0,
                float(agent_raw.get("inside_joke_birth_cooldown_hours", 24.0)),
            ),
            inside_joke_birth_min_words=max(
                2, int(agent_raw.get("inside_joke_birth_min_words", 3)),
            ),
            voice_adoption_enabled=bool(
                agent_raw.get("voice_adoption_enabled", True),
            ),
            voice_adoption_interval_seconds=max(
                60,
                int(agent_raw.get("voice_adoption_interval_seconds", 86400)),
            ),
            curiosity_worker_enabled=bool(
                agent_raw.get("curiosity_worker_enabled", True),
            ),
            curiosity_worker_min_turns_between=max(
                1, int(agent_raw.get("curiosity_worker_min_turns_between", 3)),
            ),
            curiosity_worker_min_seconds_between=max(
                0.0, float(agent_raw.get("curiosity_worker_min_seconds_between", 60.0)),
            ),
            curiosity_worker_max_user_word_count=max(
                1, int(agent_raw.get("curiosity_worker_max_user_word_count", 8)),
            ),
            curiosity_worker_cluster_anchor_enabled=bool(
                agent_raw.get("curiosity_worker_cluster_anchor_enabled", True),
            ),
            curiosity_worker_quiet_days=max(
                0.0, float(agent_raw.get("curiosity_worker_quiet_days", 7.0)),
            ),
            curiosity_subject_quota=min(
                1.0,
                max(0.0, float(agent_raw.get("curiosity_subject_quota", 0.4))),
            ),
            taste_steer_widen_enabled=bool(
                agent_raw.get("taste_steer_widen_enabled", True),
            ),
            gap_resolver_enabled=bool(
                agent_raw.get("gap_resolver_enabled", True),
            ),
            gap_resolver_interval_seconds=max(
                30,
                int(agent_raw.get("gap_resolver_interval_seconds", 600)),
            ),
            gap_resolver_threshold=max(
                0.0,
                min(
                    1.0,
                    float(agent_raw.get("gap_resolver_threshold", 0.55)),
                ),
            ),
            gap_resolver_per_tick=max(
                1, int(agent_raw.get("gap_resolver_per_tick", 5)),
            ),
            gap_user_answer_resolve_threshold=max(
                0.0,
                min(
                    1.0,
                    float(
                        agent_raw.get(
                            "gap_user_answer_resolve_threshold", 0.50,
                        )
                    ),
                ),
            ),
    )

