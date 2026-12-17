from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any
from app.core.session.inner_life_shared import (
    _circadian,
    _format_running_task_line,
)
from app.core.infra import timephrase
from app.core.proactive.curiosity_subject import is_person_directed
from app.core.session.debug_overrides import DebugOverridesHostMixin
from app.core.infra.text_layout import GroupLayout, render_groups, row_visibility
from app.core.session.concept_line_visibility import record_line_visibility

if TYPE_CHECKING:
    from app.core.session.context_budget_selector import RelevantContext


log = logging.getLogger("app.session")


# L41 — reason-conditioned framing. Maps the debug-only L35 surface reason
# (see ``concept_surfacing.REASON_*``) onto a small set of non-technical
# lead-ins that replace the confidence hedge for the reasons that tell a more
# interesting story. Keyed by the raw reason token string so this module
# stays decoupled from ``concept_surfacing`` at import time (the render path
# already imports ``SURFACE_REASON_LABELS`` locally). Every lead-in
# grammatically accepts the existing declarative concept label and, crucially,
# names no mechanism -- the reason picks the voice, it is never stated. The
# four unmapped reasons (``topic_match`` / ``high_confidence`` /
# ``recently_reinforced`` / ``core_belief``) deliberately fall through to the
# confidence hedge, and any reason added later cannot break rendering.
_REASON_FRAMINGS: dict[str, str] = {
    # settled_belief -- held firmly for a long time.
    "settled_belief": "You've long since made your mind up that",
    # the "freshly-changed" family: something moved recently. One voice for
    # all four, since the distinction between them is not worth a separate
    # line and never reaches Aiko anyway.
    "recent_change": "Lately you've come around to feeling that",
    "loosening_boundary": "Lately you've come around to feeling that",
    "newly_promoted": "Lately you've come around to feeling that",
    "recently_revived": "Lately you've come around to feeling that",
    # primed by an associated topic (no cosine of its own).
    "association": "Something here nudges the sense that",
    # unresolved_contradiction -- deliberately the most restrained voice, so
    # it never invites her to re-litigate the tension every time it surfaces.
    "unresolved_contradiction": "You haven't fully settled it, but you sense that",
}

# The lone reason whose framing asserts certainty; guarded on confidence so a
# stable-but-unsure concept can't overclaim (see ``_reason_framing``).
_REASON_FRAMING_SETTLED = "settled_belief"


def _delivery_note(name):
    return (f"How {name} likes you to reply. Address the actual message first. "
            "Let this shape your delivery where helpful. Keep it out of the advice itself.")


class InnerLifePart1Mixin(DebugOverridesHostMixin):
    """Inner-life prompt-block providers (part 1 of 4)."""

    # P22: floor for the shared recent-history fetch. K30 self-noticing
    # and K54 topic-appetite read ``max(window*4, 20)`` rows (24 at the
    # default window of 6); K23 misattunement reads 6. Fetching at least
    # this many on the first caller lets all three share one read in the
    # default config -- a smaller-window caller just tail-reads the cached
    # rows, a larger-window caller refetches and updates the memo.
    _INNER_LIFE_RECENT_MIN = 24

    def _inner_life_recent_messages(self, limit: int) -> list[Any]:
        """Shared per-assembly recent-history read (P22).

        Several inner-life providers each need the last few chat rows
        within a single ``assemble_with_budget`` pass. Routing them
        through this memo collapses their overlapping ``get_messages``
        queries into one read per assembly. Correctness comes from
        keying the cache on the assembler's ``_assembly_seq`` (bumped at
        the top of every assembly) plus the active ``session_key``, so a
        new turn -- or a session switch -- always misses and refetches.

        Returns the chat rows in the database's native (oldest-first)
        order, same as a direct ``chat_db.get_messages`` call, so callers
        keep using ``reversed(rows)`` to walk newest-first.
        """
        db = getattr(self, "_chat_db", None)
        if db is None:
            return []
        want = max(int(limit), self._INNER_LIFE_RECENT_MIN)
        assembler = getattr(self, "_prompt_assembler", None)
        seq = getattr(assembler, "_assembly_seq", None)
        token = (self.session_key, seq)
        cache = getattr(self, "_inner_life_msg_cache", None)
        # Only trust the memo inside a known assembly (seq present) so a
        # provider call outside an assembly never serves a stale window.
        if seq is not None and cache is not None:
            cached_token, cached_window, cached_rows = cache
            if cached_token == token and cached_window >= want:
                return cached_rows
        rows = db.get_messages(self.session_key, limit=want)
        if seq is not None:
            self._inner_life_msg_cache = (token, want, rows)
        return rows

    def _render_affect_block(self) -> str:
        """Hot-path: read affect_state and format the ambient block."""
        try:
            from app.core.affect.affect_state import render_ambient_block
            state = self._affect_store.get(self._user_id)
            return render_ambient_block(state)
        except Exception:
            log.debug("affect block render failed", exc_info=True)
            return ""

    def _render_vocal_tone_block(self) -> str:
        """Phase 1a: per-turn paralinguistic cue from the captured WAV.

        Returns an empty string when no live capture has happened yet
        this turn or when the analyser couldn't get a confident estimate
        (very short utterance, silence, missing audio dependencies). The
        snapshot is left in place after the turn so an immediate retry
        path can still see it; it's cleared explicitly when a fresh
        live phrase commits or by ``_clear_vocal_tone_after_turn``.
        """
        try:
            with self._vocal_tone_lock:
                tone = self._last_vocal_tone
            if tone is None:
                return ""
            return tone.to_prompt_line()
        except Exception:
            log.debug("vocal tone block render failed", exc_info=True)
            return ""

    # Per-source-kind framing for the narrative inner-monologue block.
    # The ``open_question`` slot carries a ``{name}`` placeholder filled
    # in :func:`_render_narrative_block` so the cue reads with whatever
    # name the user typed into the onboarding modal; the rest are
    # name-agnostic. K87's subject notes share the ``open_question``
    # kind but never reach this table -- see ``_render_narrative_block``.
    _NARRATIVE_LABELS: dict[str, str] = {
        "open_question": "Something you've been wanting to ask {name}",
        "callback": "A loose thread to circle back to",
        "promise": "Something you said you'd do",
        "reflection": "On your mind",
        "agenda": "A goal you're tracking",
        "resume": "Where you left off last time",
        "mixed": "On your mind",
    }

    def _render_narrative_block(self) -> str:
        """Inner-monologue cue surfaced from the prepared-nudge store.

        Reads (without consuming) the same nudge that the live-voice
        ``ProactiveDirector`` would speak during silence, and folds it
        into the system prompt so a *typed* turn has the same
        situational awareness ("oh, and there's that thing I wanted to
        ask…"). The LLM decides whether to actually pick it up — we
        just put it on the table.

        Non-consuming on purpose: typed turns don't pre-empt with the
        nudge text, they only react if the conversation goes that way.
        ``ProactiveDirector`` keeps exclusive ownership of ``consume``.

        Returns ``""`` whenever the store hasn't been initialised, no
        fresh nudge is available, or the nudge has empty text — which
        means the block is silently skipped and contributes 0 prompt
        tokens.
        """
        store = getattr(self, "_prepared_nudge_store", None)
        if store is None:
            return ""
        try:
            nudge = store.get_fresh(self._user_id)
        except Exception:
            log.debug("narrative block: get_fresh raised", exc_info=True)
            return ""
        if nudge is None:
            return ""
        text = (nudge.text or "").strip()
        if not text:
            return ""
        source_kind = (nudge.source_kind or "").strip().lower()
        # K87: an ``open_question`` row is no longer necessarily a
        # question about him -- the curiosity worker's subject mode
        # writes "Maybe bring up ..." notes into the same kind. Which one
        # this is decides both how it is framed and whether K47 should
        # veto it, so classify once and use it for both.
        subject_note = source_kind == "open_question" and not is_person_directed(
            text, self.user_display_name,
        )
        # K47: while the question/share gate is armed, drop the
        # open_question nudge specifically — it's the one narrative source
        # that hands the LLM a ready-made question to ask. A subject note
        # is the opposite of that: the gate is asking her to share first,
        # and this is the material to share.
        if (
            source_kind == "open_question"
            and not subject_note
            and self._question_balance_suppressed()
        ):
            return ""
        if subject_note:
            return f"Something of your own you've been meaning to bring up: {text}"
        label = self._NARRATIVE_LABELS.get(
            source_kind,
            "On your mind",
        )
        if "{name}" in label:
            label = label.format(name=self.user_display_name)
        return f"{label}: {text}"

    def _render_catchphrase_block(self) -> str:
        """Phase 2c: "Aiko's running jokes with <name>" inner-life block.

        Hot-path mirror read; no LLM. Surfaces up to 3 catchphrase
        memories sorted by salience so the LLM keeps using the top
        few naturally.

        The ``kind`` filter is load-bearing, not an optimisation: this
        used to take the top 24 rows of *any* kind and filter afterwards,
        so once two dozen higher-salience facts / promises / knowledge
        rows existed, the running jokes silently stopped surfacing at all.
        """
        store = getattr(self, "_memory_store", None)
        if store is None:
            return ""
        try:
            top = store.list_top(limit=3, kind="catchphrase")
        except Exception:
            return ""
        phrases: list[str] = []
        for mem in top:
            from app.core.memory.catchphrase_evidence import memory_current

            if not memory_current(mem, store):
                continue
            content = (mem.content or "").strip()
            if not content:
                continue
            phrases.append(content)
            if len(phrases) >= 3:
                break
        if not phrases:
            return ""
        bullets = "\n".join(f"- {p}" for p in phrases)
        return (
            f"Aiko's running jokes with {self.user_display_name}:\n"
            "These are recurring quotations; recurrence alone proves neither a joke "
            "nor original authorship.\n" + bullets
        )

    def _render_voice_adoption_block(self) -> str:
        """K26: the phrases of his that have become hers.

        Pure kv read on the hot path — the deciding is done weeks earlier
        by :class:`~app.core.proactive.voice_adoption_worker.VoiceAdoptionWorker`.
        Empty for the first weeks of any relationship, which is correct:
        nobody picks up someone's turns of phrase on day three.
        """
        if not bool(
            getattr(self._settings.agent, "voice_adoption_enabled", True)
        ):
            return ""
        chat_db = getattr(self, "_chat_db", None)
        if chat_db is None:
            return ""
        from app.core.relationship import voice_adoption as _va

        adopted = _va.load_state(chat_db.kv_get)
        if not adopted:
            return ""
        return _va.render_block(
            adopted,
            user_display_name=self.user_display_name,
            max_phrases=int(
                getattr(
                    self._memory_settings, "voice_adoption_max_rendered", 2,
                )
            ),
        )

    def _avatar_capabilities(self) -> dict[str, bool] | None:
        """Hot-path: hand the prompt-assembler the loaded avatar's
        capability flags so it can build the dynamic ``[[overlay:X]]``
        / ``[[outfit:X]]`` grammar blocks. Returns ``None`` when no
        avatar is loaded.
        """
        avatar = self._avatar
        if avatar is None:
            return None
        flags = dict(avatar.capabilities)
        flags.update({"action:" + name: True for name in self._avatar_actions()})
        return flags

    def _avatar_motion_names(self) -> list[str]:
        """Hot-path: return every motion-file stem the loaded rig
        ships, in declaration order. The prompt-assembler crosses
        these against ``_MOTION_GRAMMAR_DESCRIPTIONS`` to decide
        which ``[[motion:X]]`` lines to advertise.
        """
        avatar = self._avatar
        if avatar is None:
            return []
        names: list[str] = []
        for refs in (avatar.motions or {}).values():
            for ref in refs:
                if ref.name:
                    names.append(ref.name)
        return names

    def _render_pajama_block(self) -> str:
        """Quiet-conversation cue: emitted only when the auto-outfit
        resolves to pajamas. Soft prompt nudge layered on top of the
        regular circadian block to keep the tone matched to her outfit.
        """
        try:
            # Either pajama variant warrants the quieter-tone nudge —
            # the hood doesn't change the vibe, just the silhouette.
            if self.resolve_auto_outfit() in {"pajamas", "pajamas_hooded"}:
                return (
                    "You're in pajamas; the conversation is a quieter "
                    "one — softer cadence, smaller sentences, gentler "
                    "warmth."
                )
        except Exception:
            log.debug("pajama block render failed", exc_info=True)
        return ""

    def _render_circadian_block(self) -> str:
        """Hot-path: pure function over the current local time."""
        try:
            state = self._affect_store.get(self._user_id)
            cstate = _circadian.compute(
                baseline_drift=state.baseline_arousal - 0.4,
                baseline_sociability=state.baseline_valence,
            )
            return cstate.ambient_line()
        except Exception:
            log.debug("circadian block render failed", exc_info=True)
            return ""

    def _render_weather_block(self) -> str:
        """H11: terse "shared sky" cue from the real-world weather.

        Reads the cached :data:`KV_WEATHER_SNAPSHOT` written by the
        :class:`~app.core.world.weather_worker.WeatherWorker` (never the
        network — this runs on the turn thread). Gated on
        ``agent.weather_sync_enabled``; returns ``""`` whenever the
        feature is off, no location is configured, or anything fails, so
        a missing/corrupt snapshot never disturbs prompt assembly.

        The line is deliberately short and ends with a "mention only when
        it feels natural" nudge so Aiko treats it as ambient awareness,
        not a weather report. The persona block carries the longer
        guidance.
        """
        agent_settings = self._settings.agent
        if not bool(getattr(agent_settings, "weather_sync_enabled", False)):
            return ""
        try:
            from app.core.world.weather_worker import load_weather_snapshot

            blob = load_weather_snapshot(self._chat_db)
            if not blob:
                return ""
            condition = str(blob.get("condition") or "").strip()
            if not condition:
                return ""
            desc = str(blob.get("description") or condition).strip()
            temp = blob.get("temperature")
            unit = str(blob.get("temp_unit") or "C")
            season = str(blob.get("season") or "").strip()
            is_day = bool(blob.get("is_day", True))
            name = self.user_display_name

            where = f"where {name} is" if name else "outside"
            parts = [f"Real-world sky {where}: {desc}"]
            if isinstance(temp, (int, float)):
                parts.append(f", around {round(float(temp))}°{unit}")
            if season:
                tod = "daytime" if is_day else "night"
                parts.append(f" ({season}, {tod})")
            line = "".join(parts) + "."
            return (
                line
                + " Let it colour your mood if it fits; mention it only when"
                + " it feels natural — never force a weather remark."
            )
        except Exception:
            log.debug("weather block render failed", exc_info=True)
            return ""

    def _day_color_weather_weights(self) -> "dict[str, float] | None":
        """H11: weather bias for the K27 lazy-roll (``None`` = uniform).

        Mirrors :meth:`DayColorWorker._weather_weights` so both roll
        paths apply the same bias. Best-effort; uniform on any failure
        or when weather sync is off / no snapshot is cached.
        """
        try:
            if not bool(
                getattr(self._settings.agent, "weather_sync_enabled", False)
            ):
                return None
            from app.core.affect import day_color
            from app.core.world.weather_worker import load_weather_snapshot

            snap = load_weather_snapshot(self._chat_db)
            if not snap:
                return None
            return day_color.weather_palette_weights(snap.get("condition"))
        except Exception:
            return None

    def _render_day_color_block(self) -> str:
        """K27: render today's daily personality colour cue.

        One-line prompt cue ("Your day's colour today: pensive --
        slower replies, more 'hmm'..."), drawn once per local day
        from the 10-entry palette in
        :mod:`app.core.affect.day_color`. The full reasoning lives
        in the persona block; this provider just plumbs whichever
        colour is current into the system prompt next to the
        circadian cue.

        Three layers in order:

        1. **Master switch** -- ``agent.day_color_enabled`` short-
           circuits to ``""`` so the feature can be turned off
           without redeploying.
        2. **MCP debug shortcuts** -- the
           ``_day_color_force_next`` / ``_day_color_force_reroll``
           one-shot flags armed by the
           :func:`force_day_color` / :func:`reroll_day_color`
           MCP tools take precedence over the stored value so a
           tester can poke the system without shifting the OS
           clock.
        3. **Lazy fallback + render** -- read ``kv_meta``; if
           today's colour isn't set (first turn after midnight,
           idle-worker hasn't ticked yet), roll a fresh one via
           :func:`day_color.roll_for_today` and write it. Then
           render whichever colour is current.

        Best-effort: any failure path returns ``""`` so a corrupt
        ``kv_meta`` row or a missing ``chat_db`` reference doesn't
        cascade into the rest of the prompt assembly. Mirrors the
        K30 / K23 / K28 swallow-and-log convention.
        """
        agent_settings = self._settings.agent
        if not bool(getattr(agent_settings, "day_color_enabled", True)):
            return ""

        try:

            from app.core.affect import day_color
            from app.core.affect.day_color_worker import (
                KV_DAY_COLOR,
                KV_DAY_COLOR_SET_AT,
            )

            now = timephrase.now()

            # One-shot override: render the requested colour without
            # touching kv_meta so the persisted roll survives the test.
            forced = self._debug_overrides.take("day_color_force_next")
            if forced:
                chosen = day_color.get_color_by_name(forced)
                if chosen is not None:
                    return day_color.render_inner_life_block(chosen)
                # Unknown colour name -- fall through to the normal
                # path rather than rendering a confusing empty cue.

            force_reroll = bool(
                self._debug_overrides.take("day_color_force_reroll", False)
            )

            chat_db = getattr(self, "_chat_db", None)
            if chat_db is None:
                return ""

            try:
                stored_at = chat_db.kv_get(KV_DAY_COLOR_SET_AT)
            except Exception:
                log.debug("day_color kv_get(set_at) failed", exc_info=True)
                stored_at = None

            if force_reroll or day_color.is_stale(stored_at, now):
                # Lazy fallback path -- the idle-worker hasn't fired
                # since the local-date rollover (or a tester just
                # armed force_reroll). Roll + write + log so the
                # next provider call hits the stable-read path.
                try:
                    chosen = day_color.roll_for_today(
                        now=now, weights=self._day_color_weather_weights(),
                    )
                    chat_db.kv_set(KV_DAY_COLOR, chosen.name)
                    chat_db.kv_set(KV_DAY_COLOR_SET_AT, now.isoformat())
                    log.info(
                        "day_color lazy-roll: name=%s set_at=%s",
                        chosen.name, now.isoformat(),
                    )
                    return day_color.render_inner_life_block(chosen)
                except Exception:
                    log.debug(
                        "day_color lazy-roll failed", exc_info=True,
                    )
                    return ""

            # Stable-read path -- today's colour is already set.
            try:
                stored_name = chat_db.kv_get(KV_DAY_COLOR)
            except Exception:
                log.debug("day_color kv_get(name) failed", exc_info=True)
                return ""
            chosen = day_color.get_color_by_name(stored_name)
            return day_color.render_inner_life_block(chosen) if chosen else ""
        except Exception:
            log.debug("day_color block render failed", exc_info=True)
            return ""

    def _render_vitality_block(self) -> str:
        """K68: render Aiko's embodied-energy register cue at the extremes.

        Reads the persistent ``aiko.vitality`` energy scalar, relaxes it
        toward the current circadian baseline over the wall-clock time
        since the last update (the lazy-recovery seatbelt, mirroring K27
        day_color), persists the recovered state, and renders a soft
        register cue **only** when energy is in the LOW or HIGH band (the
        silent ``normal`` middle is the common case).

        The per-turn spend / interest-boost lives in the post-turn hook
        ([`post_turn_mixin.py`](post_turn_mixin.py)); this provider is the
        read + render + idle-recovery half. Best-effort: any failure path
        returns ``""`` so a corrupt kv row never disturbs prompt assembly.

        MCP debug: ``force_vitality_energy`` arms ``_vitality_force_energy``
        (a one-shot float) so a tester can pin energy to any level and see
        the cue / band without waiting on the clock.
        """
        agent_settings = self._settings.agent
        if not bool(getattr(agent_settings, "vitality_enabled", True)):
            return ""

        chat_db = getattr(self, "_chat_db", None)
        if chat_db is None:
            return ""

        try:

            from app.core.affect import vitality as _vit
            from app.core.affect import vitality_rhythm as _vr

            mem = self._memory_settings
            now = timephrase.now()
            baseline, rhythm = _vr.current_baseline(
                chat_db,
                now,
                enabled=bool(
                    getattr(agent_settings, "vitality_rhythm_enabled", True)
                ),
                exception_chance=float(
                    getattr(mem, "vitality_rhythm_exception_chance", 0.3)
                ),
            )

            # One-shot override: render the requested energy's band and
            # persist it so the embodiment broadcast picks it up.
            forced = self._debug_overrides.take("vitality_force_energy")
            if forced is not None:
                energy = max(0.0, min(1.0, float(forced)))
                state = _vit.VitalityState(
                    energy=energy, last_update_at=now.isoformat(),
                )
                try:
                    chat_db.kv_set(_vit.KV_VITALITY, _vit.serialize(state))
                except Exception:
                    log.debug("vitality force kv_set failed", exc_info=True)
            else:
                try:
                    raw = chat_db.kv_get(_vit.KV_VITALITY)
                except Exception:
                    log.debug("vitality kv_get failed", exc_info=True)
                    raw = None
                state = _vit.deserialize(raw, baseline=baseline, now=now)
                state = _vit.step_recover(
                    state,
                    baseline,
                    now,
                    half_life_hours=float(
                        getattr(mem, "vitality_recover_half_life_hours", 2.0)
                    ),
                )
                try:
                    chat_db.kv_set(_vit.KV_VITALITY, _vit.serialize(state))
                except Exception:
                    log.debug("vitality kv_set failed", exc_info=True)

            band_label = _vit.band(
                state.energy,
                low_threshold=float(
                    getattr(mem, "vitality_low_threshold", 0.30)
                ),
                high_threshold=float(
                    getattr(mem, "vitality_high_threshold", 0.70)
                ),
            )
            return _vit.render_inner_life_block(
                state.energy, band_label,
                user_display_name=self.user_display_name,
                rhythm_note=rhythm.note,
            )
        except Exception:
            log.debug("vitality block render failed", exc_info=True)
            return ""

    def _render_mood_drift_block(self) -> str:
        """H3: surface a rare, gentle note when mood / relationship drift.

        Reads the daily sample ring written by
        :class:`~app.core.affect.mood_drift_worker.MoodDriftSampleWorker`
        (with a cheap lazy-sample fallback so the ring keeps growing even
        when the idle scheduler is starved), runs the pure
        :func:`mood_drift.detect_drift` over it, and surfaces ONE finding
        at a time gated by:

        * a per-finding signature watermark (``aiko.mood_drift_last_
          signature``) so the *same* ongoing finding never re-surfaces;
        * a wall-clock cooldown (``agent.mood_drift_cooldown_days``) so
          two *different* findings can't fire back-to-back.

        The MCP ``force_mood_drift_surface`` one-shot bypasses both gates.
        Best-effort: every failure path returns ``""`` so a corrupt kv row
        never disturbs prompt assembly.
        """
        agent_settings = self._settings.agent
        if not bool(getattr(agent_settings, "mood_drift_enabled", True)):
            return ""
        try:
            from datetime import datetime, timezone

            from app.core.affect import mood_drift as _md
            from app.core.affect.mood_drift_worker import record_daily_sample

            chat_db = getattr(self, "_chat_db", None)
            if chat_db is None:
                return ""
            now = timephrase.now()

            # Lazy daily sample — seatbelt for a starved idle scheduler.
            try:
                samples, _wrote = record_daily_sample(
                    chat_db=chat_db,
                    affect_store=self._affect_store,
                    axes_store=getattr(self, "_relationship_axes_store", None),
                    user_id=self._user_id,
                    now=now,
                )
            except Exception:
                log.debug("mood_drift lazy sample failed", exc_info=True)
                samples = _md.deserialize_samples(
                    chat_db.kv_get(_md.KV_SAMPLES)
                )

            verdict = _md.detect_drift(samples)

            # One-shot MCP override: render the live verdict (if any)
            # without touching the cooldown / watermark.
            if bool(self._debug_overrides.take("mood_drift_force_surface", False)):
                if verdict is None:
                    return ""
                return _md.render_block(
                    verdict, user_display_name=self.user_display_name,
                )

            if verdict is None:
                return ""

            try:
                last_at = chat_db.kv_get(_md.KV_LAST_SURFACED_AT)
                last_sig = chat_db.kv_get(_md.KV_LAST_SIGNATURE)
            except Exception:
                last_at, last_sig = None, None

            # Already surfaced this exact finding — stay quiet.
            if last_sig and verdict.signature == last_sig:
                return ""

            cooldown_days = float(
                getattr(agent_settings, "mood_drift_cooldown_days", 4.0)
            )
            if last_at and cooldown_days > 0:
                try:
                    prev = datetime.fromisoformat(
                        str(last_at).replace("Z", "+00:00")
                    )
                    if prev.tzinfo is None:
                        prev = prev.replace(tzinfo=timezone.utc)
                    elapsed_days = (
                        timephrase.utcnow() - prev
                    ).total_seconds() / 86400.0
                    if elapsed_days < cooldown_days:
                        return ""
                except Exception:
                    pass

            block = _md.render_block(
                verdict, user_display_name=self.user_display_name,
            )
            if not block:
                return ""
            try:
                chat_db.kv_set(_md.KV_LAST_SURFACED_AT, now.isoformat())
                chat_db.kv_set(_md.KV_LAST_SIGNATURE, verdict.signature)
            except Exception:
                log.debug("mood_drift watermark write failed", exc_info=True)
            log.info(
                "mood-drift fire: kind=%s axis=%s mag=%.3f sig=%s",
                verdict.kind, verdict.axis, verdict.magnitude,
                verdict.signature,
            )
            return block
        except Exception:
            log.debug("mood_drift block render failed", exc_info=True)
            return ""

    def _render_vulnerability_budget_block(self) -> str:
        """K15: render the self-disclosure / vulnerability budget cue.

        One-line prompt nudge that paces how often Aiko opens up
        personally. Reads the persisted token-bucket from
        ``kv_meta`` (key ``aiko.vulnerability_budget``), applies
        rolling decay against wall-clock elapsed time, computes the
        bucket capacity from the live closeness + trust axes, and
        renders the cue based on the spent/capacity ratio.

        Three layers in order:

        1. **Master switch** -- ``agent.vulnerability_budget_enabled``
           short-circuits to ``""`` so the feature can be turned off
           without redeploying. Same shape as K27 / K30.
        2. **MCP debug shortcuts** -- the
           ``_vulnerability_budget_force_spent`` /
           ``_vulnerability_budget_force_reset`` one-shot flags
           armed by the :func:`spend_vulnerability` /
           :func:`reset_vulnerability_budget` MCP tools take
           precedence. ``force_spent`` renders the cue with the
           forced spent value without touching kv_meta (so the
           real persisted bucket survives the test);
           ``force_reset`` writes a fresh ``BudgetState(spent=0)``
           to kv_meta. Both are consumed one-shot.
        3. **Read + decay + persist + render** -- read kv_meta,
           deserialise, apply decay (math: ``new_spent = max(0,
           spent - regen_per_hour * elapsed_hours)``), write the
           decayed state back so the next call doesn't re-apply
           the same elapsed window, compute the capacity from
           axes, and render the cue.

        Best-effort: any failure path returns ``""``. Mirrors the
        K30 / K27 swallow-and-log convention -- a corrupt kv_meta
        row, a missing axes store on a brand-new install, or a
        broken settings field must never cascade into the rest of
        the prompt assembly.
        """
        agent_settings = self._settings.agent
        if not bool(
            getattr(agent_settings, "vulnerability_budget_enabled", True)
        ):
            return ""

        try:

            from app.core.affect import vulnerability_budget as _vb

            chat_db = getattr(self, "_chat_db", None)
            if chat_db is None:
                return ""

            min_cap = int(
                getattr(
                    agent_settings,
                    "vulnerability_budget_min_capacity",
                    1,
                )
            )
            max_cap = int(
                getattr(
                    agent_settings,
                    "vulnerability_budget_max_capacity",
                    12,
                )
            )
            regen = float(
                getattr(
                    agent_settings,
                    "vulnerability_budget_regen_per_hour",
                    0.5,
                )
            )
            now = timephrase.utcnow()

            # 2. MCP force_reset shortcut -- wipe state, then fall
            # through to the read path so the cue still renders
            # (capacity > 0, spent = 0 -> silent, which is the
            # expected post-reset render).
            if bool(
                self._debug_overrides.take(
                    "vulnerability_budget_force_reset", False,
                )
            ):
                try:
                    fresh = _vb.BudgetState(
                        spent=0.0, last_decay_at=now.isoformat(),
                    )
                    chat_db.kv_set(_vb.KV_BUDGET_STATE, _vb.serialize(fresh))
                except Exception:
                    log.debug(
                        "K15 force_reset kv_set failed", exc_info=True,
                    )

            # 2. MCP force_spent shortcut -- render the cue against
            # the forced ``spent`` value WITHOUT touching kv_meta so
            # the real persisted bucket survives the test. Consumed
            # one-shot.
            forced_spent = self._debug_overrides.take(
                "vulnerability_budget_force_spent",
            )
            if forced_spent is not None:
                # Use min(capacity, max_cap) so the forced render
                # still respects the axes-derived ceiling (low
                # closeness + forced spent should still trigger the
                # low-ceiling cue).
                try:
                    forced_state = _vb.BudgetState(
                        spent=float(forced_spent),
                        last_decay_at=now.isoformat(),
                    )
                except (TypeError, ValueError):
                    log.debug(
                        "K15 force_spent: invalid value %r", forced_spent,
                    )
                else:
                    capacity = self._k15_compute_capacity(
                        min_cap=min_cap, max_cap=max_cap,
                    )
                    return _vb.render_inner_life_block(
                        forced_state,
                        capacity,
                        user_display_name=self.user_display_name,
                    )

            # 3. Read + decay + persist + render.
            try:
                stored = chat_db.kv_get(_vb.KV_BUDGET_STATE)
            except Exception:
                log.debug(
                    "K15 kv_get(budget) failed", exc_info=True,
                )
                stored = None
            state = _vb.deserialize(stored)
            decayed = _vb.apply_decay(
                state, now,
                regen_per_hour=regen, max_capacity=max_cap,
            )
            # Persist the decayed timestamp so the next call doesn't
            # re-apply the same elapsed window. Skip the write when
            # nothing changed (rare: both ``spent`` and
            # ``last_decay_at`` identical) so a healthy budget on a
            # fast turn doesn't keep churning the kv_meta row.
            if (
                decayed.spent != state.spent
                or decayed.last_decay_at != state.last_decay_at
            ):
                try:
                    chat_db.kv_set(
                        _vb.KV_BUDGET_STATE, _vb.serialize(decayed),
                    )
                except Exception:
                    log.debug(
                        "K15 kv_set(decayed) failed", exc_info=True,
                    )

            capacity = self._k15_compute_capacity(
                min_cap=min_cap, max_cap=max_cap,
            )
            return _vb.render_inner_life_block(
                decayed,
                capacity,
                user_display_name=self.user_display_name,
            )
        except Exception:
            log.debug(
                "vulnerability_budget block render failed", exc_info=True,
            )
            return ""

    def _k15_compute_capacity(self, *, min_cap: int, max_cap: int) -> int:
        """Capacity helper -- read closeness + trust, interpolate.

        Extracted so the force_spent path and the normal render
        path share the same axes-reading code. Defaults to neutral
        (0, 0) when the axes store is unavailable or raises, which
        maps to the midpoint capacity (~6 on the default 1..12
        ladder).
        """
        from app.core.affect import vulnerability_budget as _vb

        closeness: float | None = None
        trust: float | None = None
        store = getattr(self, "_relationship_axes_store", None)
        if store is not None:
            try:
                axes = store.get(self._user_id)
                closeness = float(axes.closeness)
                trust = float(axes.trust)
            except Exception:
                log.debug(
                    "K15 axes lookup failed -- using neutral baseline",
                    exc_info=True,
                )
        capacity = _vb.compute_capacity(
            closeness, trust,
            min_cap=min_cap, max_cap=max_cap,
        )
        # J12: the intimacy ceiling scales the disclosure budget down at
        # a reserved setting (a contained companion shares less). At the
        # default 0.7 ceiling the factor is 1.0, so this is a no-op; only
        # a genuinely reserved dial shrinks it. Never below min_cap.
        try:
            from app.core.relationship import intimacy_pacing as _ip

            ceiling = float(
                getattr(self._settings.agent, "intimacy_ceiling", 0.7)
            )
            factor = _ip.disclosure_factor(ceiling)
            if factor < 1.0:
                capacity = max(int(min_cap), int(round(capacity * factor)))
        except Exception:
            log.debug("K15 intimacy-ceiling scale failed", exc_info=True)
        return capacity

    # ── K31 + K32: soft physicality providers ─────────────────────────

    def _reaction_answer(self, session_key, text, history):
        if (session_key != self.session_key
                or not getattr(self._settings.agent, "user_reactions_enabled", True)):
            return None
        from app.core.conversation.reaction_answer import reaction_answer

        from app.core.relationship.reaction_patterns import reaction_fit

        return (reaction_answer(self._chat_db, session_key, text, history)
                or reaction_fit(self._chat_db, session_key, text, self._settings.agent))

    def _render_user_reactions_block(self, session_key: str, history) -> str:
        """K32: arm the "Jacob just hearted that line" inner-life cue.

        Drains :data:`_pending_user_reactions` -- the queue that
        :meth:`world_mixin.apply_user_reaction` appends to whenever
        the user taps a reaction button on an Aiko bubble. Renders
        a one-line cue and clears the queue so the same reaction
        can't re-fire the cue on later turns.

        Best-effort: master switch off -> ``""``; empty queue ->
        ``""``; any exception in the rendering path swallowed with
        a DEBUG log.
        """
        agent_settings = getattr(self._settings, "agent", None)
        if agent_settings is not None and not bool(
            getattr(agent_settings, "user_reactions_enabled", True),
        ):
            return ""
        queue = getattr(self, "_pending_user_reactions", None)
        if queue is None or not len(queue):
            return ""
        try:
            from app.core.relationship.reaction_targets import render_pending

            pending = [queue.popleft() for _ in range(len(queue))]
            if self.session_key != session_key:
                return ""
            return render_pending(
                self._chat_db, session_key, history, pending, self.user_display_name,
            )
        except Exception:
            log.debug(
                "K32 user_reactions block render failed", exc_info=True,
            )
            return ""

    # B7: ``_render_touch_state_block`` (the K31 low-physical-budget cue)
    # was removed — touch gating is gone, so there is no budget to
    # surface and the provider is no longer wired in the controller.

    def _render_running_tasks_block(self) -> str:
        """Brain-orchestration chunk 6: list tasks currently in flight.

        Renders one terse multi-line block so Aiko has live awareness
        of what she has running in the background. Sibling of the
        ``task_cues`` block — that one announces *deltas* (results
        just landed / blocked on input), this one announces *state*
        (still working).

        Reads :meth:`TaskOrchestrator.list_running` for the active
        user (filters to ``status in (running, awaiting_input)`` —
        ``paused`` rows survive recovery but aren't actively
        working, so they don't belong in the "currently doing"
        cluster).

        Empty string under any of these conditions:

        * Master switch ``agent.tasks_running_block_enabled`` is
          ``False`` (the off-switch).
        * Master switch ``agent.tasks_enabled`` is ``False`` (the
          orchestrator never built, so there's nothing to list).
        * The orchestrator is missing (early boot or stub host).
        * No active rows for the current user.

        Best-effort exception handling — any failure path returns
        ``""`` and logs at DEBUG. Matches the swallow-and-log
        convention used by every other ``_render_*`` provider.
        """
        agent_settings = getattr(self._settings, "agent", None)
        if agent_settings is None:
            return ""
        if not bool(getattr(agent_settings, "tasks_running_block_enabled", True)):
            return ""
        if not bool(getattr(agent_settings, "tasks_enabled", True)):
            return ""
        orchestrator = getattr(self, "_task_orchestrator", None)
        if orchestrator is None:
            return ""
        try:
            from app.core.tasks import STATUS_AWAITING_INPUT, STATUS_RUNNING

            user_id = getattr(self, "_user_id", None)
            rows = orchestrator.list_running(user_id=user_id)
            active = [
                r for r in rows
                if r.status in (STATUS_RUNNING, STATUS_AWAITING_INPUT)
            ]
            if not active:
                return ""
            # Cap at 5 lines — same aggregation budget the cue
            # block uses. A user with 10+ running tasks is already
            # in a degenerate state; the LLM only needs the most
            # recent handful for orientation.
            cap = 5
            head = active[:cap]
            user_name = self.user_display_name
            lines: list[str] = []
            lines.append(f"Tasks running for {user_name} right now:")
            for row in head:
                lines.append(_format_running_task_line(row))
            if len(active) > cap:
                lines.append(f"...and {len(active) - cap} more")
            return "\n".join(lines)
        except Exception:
            log.debug(
                "running-tasks block render failed", exc_info=True,
            )
            return ""

    def _cadence_context(self) -> Any:
        """Phase 5b: build a CadenceContext from the live affect/circadian."""
        from app.core.voice.cadence import CadenceContext

        ctx = CadenceContext()
        try:
            state = self._affect_store.get(self._user_id)
            ctx.mood_label = state.mood_label or "content"
            ctx.mood_arousal = float(state.arousal)
            ctx.mood_valence = float(state.valence)
        except Exception:
            log.debug("cadence affect lookup failed", exc_info=True)
        try:
            cstate = _circadian.compute()
            ctx.circadian_period = getattr(cstate, "period", "")
            ctx.circadian_drowsy = bool(getattr(cstate, "drowsy", False))
        except Exception:
            log.debug("cadence circadian lookup failed", exc_info=True)
        # Phase 4b: ambient-noise speed multiplier. Default 1.0 (quiet
        # room); the EMA tracker returns a slightly lower value when
        # the room is loud so spoken cadence slows a hair.
        # Layer 1b: same tracker also exposes a small dB volume
        # nudge (0.0 in quiet rooms, up to +1.5 dB in very-noisy
        # rooms). Plumbed into the gain pipeline by
        # ``analyze_sentence`` / ``ProsodyDispatcher._apply``.
        tracker = getattr(self, "_ambient_noise", None)
        if tracker is not None:
            try:
                ctx.ambient_noise_speed = float(tracker.tts_speed_multiplier())
            except Exception:
                log.debug("cadence ambient-noise lookup failed", exc_info=True)
            try:
                ctx.ambient_volume_db_offset = float(
                    tracker.tts_volume_db_offset()
                )
            except Exception:
                log.debug(
                    "cadence ambient-volume lookup failed", exc_info=True,
                )
        return ctx

    def _render_user_profile_block(self) -> str:
        """Phase 3a / L28: bullet block of the high-confidence profile fields,
        led by the ``subject=user`` identity + value concepts (the upstream
        source of truth) and floored by the SQLite profile for the structured
        facts the concept layer doesn't cover.
        """
        store = getattr(self, "_user_profile_store", None)
        if store is None:
            return ""
        from app.core.concepts.concept_view import concept_view_from

        concept_lines, skip_fields = self._profile_concept_lines(
            concept_view_from(self)
        )
        try:
            return store.render_block(
                self._user_id,
                user_display_name=self.user_display_name,
                concept_lines=concept_lines,
                skip_fields=skip_fields,
            )
        except Exception:
            log.debug("user profile block render failed", exc_info=True)
            return ""

    def _profile_concept_lines(self, view) -> tuple[list[str], set[str]]:
        """L28: the ``subject=user`` concepts that lead the profile block.

        Reads identity + value concepts through the single ``ConceptView``
        facade via ``for_target("profile_block", subject="user")`` (both kinds
        route there), renders each as a terse ``- {label}`` bullet, and reports
        ``skip_fields={"values"}`` when any value concept is present so the
        SQLite ``values`` field doesn't restate what the concept layer now
        owns. Returns ``([], set())`` on a cold/disabled layer or any error, so
        the block falls back to the pre-L28 SQLite-only rendering unchanged.

        L39: the concept ids this block claims are stashed on
        ``_last_profile_concept_ids`` so the T3 ``relevant_context`` lanes can
        skip what this T0 block already renders. The stash is cleared up front,
        so every early return leaves an empty claim rather than a stale one.

        The cap is deliberately small (4, down from 10) because this is the
        only concept surface with no rotation: it lives in the T0 cache
        prefix, so it cannot take a habituation read without becoming a third
        volatile T0 block. Every line it takes is also a line the rotating
        core lane cannot use, since the profile claims first. Keeping it to
        the few most settled traits and letting the rest fall to T3 is the
        repetition fix that costs no cache stability -- see L39 / L28m.
        """
        self._last_profile_concept_ids = frozenset()
        if view is None or not getattr(view, "enabled", False):
            return [], set()
        ms = getattr(self, "_memory_settings", None)
        cap = max(0, int(getattr(ms, "profile_concept_max_lines", 4)))
        bar = float(getattr(ms, "profile_concept_min_confidence", 0.5))
        if cap == 0:
            return [], set()
        try:
            concepts = view.for_target(
                "profile_block", subject="user",
                min_confidence=bar, limit=cap,
            )
        except Exception:
            log.debug("profile concept lookup failed", exc_info=True)
            return [], set()
        lines: list[str] = []
        seen: set[str] = set()
        skip_fields: set[str] = set()
        claimed: set[int] = set()
        for c in concepts:
            label = str(getattr(c, "label", "") or "").strip()
            if not label:
                continue
            # Claimed before the label dedupe: a same-label sibling contributes
            # no line of its own, but its text *is* in the prompt via the line
            # that won, so letting it through T3 would re-render the same claim.
            cid = int(getattr(c, "concept_id", 0) or 0)
            if cid:
                claimed.add(cid)
            key = label.lower()
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"- {label}")
            if str(getattr(c, "kind", "")) == "value":
                skip_fields.add("values")
        self._last_profile_concept_ids = frozenset(claimed)
        return lines, skip_fields

    def _render_user_state_block(self) -> str:
        """Phase 3a: tiny per-turn 'Right now <name>...' line."""
        store = getattr(self, "_user_state_store", None)
        if store is None:
            return ""
        try:
            return store.render_block(
                self._user_id,
                user_display_name=self.user_display_name,
            )
        except Exception:
            log.debug("user state block render failed", exc_info=True)
            return ""

    def _render_relationship_block(self) -> str:
        """Phase 3b: short ambient block about how long we've known the user."""
        tracker = getattr(self, "_relationship_tracker", None)
        if tracker is None:
            return ""
        try:
            return tracker.ambient_line(
                self._user_id,
                user_display_name=self.user_display_name,
            )
        except Exception:
            log.debug("relationship block render failed", exc_info=True)
            return ""

    def _render_ambient_noise_block(self) -> str:
        """Phase 4b: render the ambient-noise prompt cue (empty if quiet)."""
        tracker = getattr(self, "_ambient_noise", None)
        if tracker is None:
            return ""
        try:
            return tracker.prompt_block()
        except Exception:
            log.debug("ambient noise block render failed", exc_info=True)
            return ""

    def _on_mic_silence_level(self, level: float) -> None:
        """Phase 4b: forwarded from :class:`MicrophoneCapture` for every
        capture chunk classified as silence (no VAD speech, level under
        threshold). Folds into the EMA tracker; safe to call from any
        thread.
        """
        tracker = getattr(self, "_ambient_noise", None)
        if tracker is None:
            return
        try:
            tracker.observe(float(level))
        except Exception:
            log.debug("ambient noise observe failed", exc_info=True)

    def _render_petname_block(self) -> str:
        """Phase 2d: address-style cue keyed off the current relationship
        phase. Empty in the ``new`` phase because the persona already
        covers introductions; non-empty after that.
        """
        tracker = getattr(self, "_relationship_tracker", None)
        if tracker is None:
            return ""
        try:

            from app.core.relationship.relationship import render_petname_block

            state = tracker.get(self._user_id)
            return render_petname_block(
                state,
                now=timephrase.utcnow(),
                user_display_name=self.user_display_name,
            )
        except Exception:
            log.debug("petname block render failed", exc_info=True)
            return ""

    def _render_agenda_block(self) -> str:
        """Phase 4a: open agenda items as a small bullet block."""
        store = getattr(self, "_agenda_store", None)
        if store is None:
            return ""
        try:
            return store.render_block(
                self._user_id,
                user_display_name=self.user_display_name,
            )
        except Exception:
            log.debug("agenda block render failed", exc_info=True)
            return ""

    def _render_goals_block(self) -> str:
        """K1 + L28: "Aiko's quiet long-term goals." block.

        Led by her ``aspiration`` concepts and floored by the K1 goal
        rows -- the compose-first stance the profile block already uses for
        identity and value. The two are different things and the block
        keeps them apart: an aspiration is who she is *becoming*, a goal
        is an actionable to-do, and collapsing them would either turn a
        direction into a chore or a chore into a personality trait.

        Lists up to ``agent.goals_max_rendered`` (default 3) active
        goal families with separately labelled evidence and reflections.

        Empty when the goals feature is disabled and when neither source
        has anything -- but *not* when only one does: aspirations render
        without a single goal row, which is the whole point of leading
        with them. The block is owned by the assembler's ``_StaticSlices``
        cache, so render cost is paid once per listening window even when
        3+ goals are live.
        """
        if not bool(getattr(self._settings.agent, "goals_enabled", True)):
            return ""
        store = getattr(self, "_goal_store", None)
        active: list = []
        if store is not None:
            try:
                active = list(store.list_active())
            except Exception:
                log.debug("goal_store list_active raised", exc_info=True)
        aspirations = self._aspiration_lines()
        if not active and not aspirations:
            return ""
        max_rendered = max(
            1,
            int(
                getattr(
                    self._settings.agent,
                    "goals_max_rendered",
                    3,
                )
            ),
        )
        lines: list[str] = [
            f"Aiko's quiet long-term goals ({self.user_display_name} hasn't "
            "asked her about these — these are her own):"
        ]
        lines.extend(aspirations)
        from app.core.goals.goal_conversation import box_context
        from app.core.goals.goal_families import goal_families
        from app.core.goals.goal_progress_view import progress_view

        for family in goal_families(active)[:max_rendered]:
            goal = family[0]
            meta = goal.metadata or {}
            summary = str(meta.get("summary") or goal.content or "").strip()
            if not summary:
                continue
            lines.append(f"- {summary}")
            context = box_context(self, summary)
            if context:
                lines.append(f"  {context}")
            for stamp, label, note in progress_view(store, family, timephrase.utcnow()).values():
                brief = " ".join(note.split())[:200]
                lines.append(f"  {label} ({stamp.date()}): {brief}")
        if len(lines) == 1:
            # Defensive: a goal row whose summary fell through the
            # validation would leave us with just the header.
            return ""
        return "\n".join(lines)

    def _aspiration_lines(self) -> list[str]:
        """L28: her ``aspiration`` concepts, as the goals block's lead.

        L28 gated this on L14 and the gate lifted when aspirations
        shipped, so ``app/core/goals/`` had no concept reference at all
        while the layer that knows where she is heading sat beside it. The
        integration is here rather than in ``GoalStore`` for the same
        reason the profile block composes rather than the profile store
        does: the write path and its cosine dedupe stay untouched, and one
        renderer owns how the two sources read together.

        Prefixed rather than plain-bulleted, because the bullets below are
        to-dos and the prompt has to be able to tell the difference. Held
        to two so a rich aspiration set cannot push the goals out of a
        three-line block.
        """
        from app.core.concepts.concept_view import concept_view_from

        try:
            view = concept_view_from(self)
        except Exception:
            log.debug("goals block concept view failed", exc_info=True)
            return []
        if view is None or not getattr(view, "enabled", False):
            return []
        try:
            rows = view.for_consumer("goals_block")
        except Exception:
            log.debug("goals block aspiration read failed", exc_info=True)
            return []
        out: list[str] = []
        seen: set[str] = set()
        for concept in rows:
            label = " ".join(str(getattr(concept, "label", "") or "").split())
            key = label.lower()
            if not label or key in seen:
                continue
            seen.add(key)
            out.append(f"- becoming: {label}")
            if len(out) >= 2:
                break
        return out

    @staticmethod
    def _hedge_for_confidence(confidence: float) -> str:
        """Confidence → offered-not-asserted lead-in for a surfaced
        concept. Never certainty; the highest tier still only reaches
        "fairly sure"."""
        conf = float(confidence)
        if conf >= 0.8:
            return "You're fairly sure"
        if conf >= 0.65:
            return "You have a sense that"
        return "You have a loose impression that"

    @staticmethod
    def _reason_framing(reason: "str | None", confidence: float) -> str:
        """L41: pick a concept line's lead-in from its L35 surface reason.

        Returns the mapped framing for the reasons that deserve their own
        voice (settled / freshly-changed / primed / unsettled) and falls
        back to :meth:`_hedge_for_confidence` for everything else -- the four
        unmapped reasons, an unknown token, and ``None``. The reason is used
        purely as framing *input*; no returned string ever names a mechanism.

        Confidence guard: the ``settled`` framing asserts certainty, so a
        stable-but-low-confidence concept (stability and confidence are
        different axes) must not claim it -- below the ``0.65`` "sense that"
        tier it falls back to the confidence hedge instead.
        """
        frame = _REASON_FRAMINGS.get(str(reason or ""))
        if frame is None:
            return InnerLifePart1Mixin._hedge_for_confidence(confidence)
        if reason == _REASON_FRAMING_SETTLED and float(confidence) < 0.65:
            return InnerLifePart1Mixin._hedge_for_confidence(confidence)
        return frame

    def _concept_supporting_labels(self, concept_id: int) -> list[str]:
        """L9: up to two short evidence labels grounding a surfaced
        concept (the *themes* it keeps resting on), resolved via the shared
        ``concept_snapshot`` helper. Restricted to ``cluster`` / ``concept``
        evidence so the grounding clause names a topic area, not a raw
        memory sentence -- the latter is a full first-person statement that
        renders as a truncated fragment once trimmed (which made every
        ``subject=aiko`` self-concept, whose evidence is memory-typed, look
        cut off in the prompt). A concept grounded only on memories simply
        renders with no trailing clause. Empty on any error so the block
        never fails to render for want of grounding."""
        store = getattr(self, "_concept_store", None)
        if store is None:
            return []
        try:
            from app.core.concepts.concept_snapshot import (
                resolve_evidence_labels,
            )

            labels = resolve_evidence_labels(
                store,
                getattr(self, "_memory_store", None),
                getattr(self, "_topic_graph", None),
                int(concept_id),
                limit=2,
                src_types=("cluster", "concept"),
            )
        except Exception:
            log.debug("concept supporting labels raised", exc_info=True)
            return []
        out: list[str] = []
        for label in labels:
            short = self._short_evidence_label(label)
            if short:
                out.append(short)
        return out

    @staticmethod
    def _short_evidence_label(label: str) -> str:
        """Trim an evidence label to a compact phrase for the prompt
        (token lean): first sentence-ish, capped at ~48 chars."""
        text = " ".join((label or "").split())
        if not text:
            return ""
        for sep in (". ", " — ", " - ", "; "):
            idx = text.find(sep)
            if 0 < idx <= 48:
                text = text[:idx]
                break
        if len(text) > 48:
            text = text[:47].rstrip() + "\u2026"
        return text

    @staticmethod
    def _concept_grounding_phrase(labels: list[str]) -> str:
        """Render the supporting labels as a trailing, hedged clause. Empty
        when there is nothing to ground on, so short concepts stay terse."""
        clean = [label for label in labels if label]
        if not clean:
            return ""
        if len(clean) == 1:
            return f" — it keeps surfacing around {clean[0]}"
        return f" — it keeps surfacing around {clean[0]} and {clean[1]}"

    @staticmethod
    def _concept_rationale_phrase(rationale: str, cap: int) -> str:
        """L27: a compact 'why' clause for a core/pinned concept -- the
        stored rationale trimmed to a word boundary at ``cap`` chars.
        Empty when there is nothing to say (so a rationale-less core
        concept stays terse) or when disabled by ``cap <= 0``."""
        text = (rationale or "").strip()
        cap = max(0, int(cap))
        if not text or cap == 0:
            return ""
        if len(text) > cap:
            cut = text[:cap].rsplit(" ", 1)[0].rstrip(" ,;:.—-")
            text = (cut or text[:cap]).rstrip() + "\u2026"
        return f" — the sense of it traces back to {text}"

    # ── Unified context budget (T3 relevant_context region) ────────────

    def build_relevant_context(
        self,
        *,
        user_text: str,
        recent_turns: list[str] | None,
        session_key: str,
        budget_tokens: int,
        degrade_level: int = 0,
        episode_question: str = "",
    ) -> "RelevantContext":
        """Build the single turn-relevance-scored ``relevant_context`` region.

        Embeds the turn once, gathers candidate memories / topic clusters /
        concepts against that shared vector, runs the
        :class:`ContextBudgetSelector` under the reserved ``budget_tokens``
        (with ``degrade_level`` for the overflow ladder), then renders the
        chosen subset through the existing memory / concept / cluster
        renderers. Marks only the *chosen* memory subset used. The composed
        text is hard-clipped to ``budget_tokens`` as a final safety net so
        the region can never exceed its reservation regardless of per-item
        estimation error.
        """
        from app.core.session.context_budget_selector import (
            ContextBudgetSelector,
            ContextCandidate,
            RelevantContext,
            SourceBudget,
        )
        from app.llm.token_utils import estimate_tokens
        from app.core.session.evidence_packing import pack_evidence

        from app.core.session.surfacing_attempt import publish_context_on_accept

        publish_context_on_accept(self._clear_context_exposure)

        rag = getattr(self, "_rag_retriever", None)
        ms = self._memory_settings
        if not bool(getattr(ms, "context_budget_enabled", True)):
            return RelevantContext(reason="disabled")
        budget_tokens = max(0, int(budget_tokens))
        if budget_tokens <= 0:
            return RelevantContext(reason="no_budget")

        stage_ms: dict[str, float] = {}
        stage_started = time.perf_counter()

        def record_stage(name: str) -> None:
            nonlocal stage_started
            now = time.perf_counter()
            stage_ms[name] = (now - stage_started) * 1000.0
            stage_started = now

        embedder = getattr(self, "_embedder", None)
        name = self.user_display_name
        from app.core.conversation.exchange_recall import DECISION_GUIDANCE, lookup_exchange

        settings = getattr(self, "_settings", None)
        archive_text, archive_ids = "", []
        comparison = getattr(self, "reviewed_comparison_reply", None)
        if callable(comparison):
            reply = comparison(user_text)
            if isinstance(reply, str) and reply:
                return RelevantContext(
                    decision_reply=reply, reason="reviewed_comparison",
                    concept_trace={"surfaced": [], "reason": "reviewed_comparison"},
                )
        exchange = None
        from app.core.conversation.clarification_reply import answer_only_requested, report_subject

        agent = getattr(settings, "agent", None)
        direct = getattr(agent, "rag_direct_recall_enabled", True)
        subject = report_subject(user_text) if direct and not episode_question else ""
        if subject and answer_only_requested(user_text):
            subject = ""
        if direct and not subject:
            try:
                exchange = lookup_exchange(
                    getattr(self, "_chat_db", None), user_text, session_key, name,
                    budget=min(450, budget_tokens // 2), estimate_tokens=estimate_tokens,
                    tz_name=getattr(getattr(settings, "tools", None), "archive_timezone", "system"),
                    recent_turns=recent_turns or (),
                )
                archive_text, archive_ids = exchange.text, exchange.message_ids
            except Exception:
                log.debug("relevant_context: original exchange lookup failed", exc_info=True)
        record_stage("archive_lookup")
        if exchange and exchange.reason:
            return RelevantContext(
                text=archive_text, reply_guidance=(DECISION_GUIDANCE
                                                   if exchange.reason == "decision_exchange"
                                                   else ""),
                decision_reply=exchange.reply,
                reason=exchange.reason, stage_ms=stage_ms,
                concept_trace={"surfaced": [], "reason": exchange.reason,
                               "original_exchange_message_ids": archive_ids},
            )

        # Speculative pre-fetch reuse (Phase 1b): while the user was still
        # talking the RagPrefetcher may have already embedded this turn and
        # gathered its candidate pool. On a warm prefix match we reuse both
        # and skip the synchronous embed + retrieval on the hot path.
        prefetcher = getattr(self, "_rag_prefetcher", None)
        prefetch_event = "skip"
        embedding = None
        shared_embed_failed = False
        pooled_hits: list | None = None
        if prefetcher is not None:
            try:
                cached = prefetcher.lookup_pool(user_text, wait_pending_seconds=0.25)
            except Exception:
                log.debug("relevant_context: prefetch lookup raised", exc_info=True)
                cached = None
            if cached is not None:
                prefetch_event = "hit"
                embedding, pooled_hits = cached
            else:
                prefetch_event = "miss"
        record_stage("prefetch_lookup")

        # Shared turn embedding (embed once, thread to all three sources).
        # Reused from the prefetch on a hit; otherwise computed here.
        if embedding is None and embedder is not None and rag is not None:
            try:
                query = rag._build_query(user_text, recent_turns)
                if query:
                    embedding = embedder.embed(query)
            except Exception:
                log.debug("relevant_context: shared embed failed", exc_info=True)
                # RAG normally uses the very same embedder and query. A
                # second request could add another provider timeout to this turn.
                shared_embed_failed = getattr(rag, "_embedder", None) is embedder
        record_stage("query_embedding")

        # ── candidate gathering ─────────────────────────────────────────
        mem_cands: list[ContextCandidate] = []
        mem_hit_by_id: dict[int, object] = {}
        episode_context = episode_hit = None
        episode_included = False
        hits = []
        if rag is not None:
            if pooled_hits is not None:
                hits = pooled_hits
            elif shared_embed_failed:
                hits = []
            else:
                try:
                    pool_k = max(0, int(getattr(ms, "context_budget_memory_pool_k", 18)))
                    hits = rag.candidates(
                        user_text,
                        recent_turns=recent_turns,
                        exclude_session_id=session_key,
                        pool_k=pool_k,
                        embedding=embedding,
                    )
                except Exception:
                    log.debug("relevant_context: memory candidates failed", exc_info=True)
                    hits = []
        if subject:
            from app.core.conversation.archived_report import archived_report
            from app.core.conversation.clarification_reply import REPORT_GUIDANCE

            try:
                report, ids = archived_report(
                    getattr(self, "_chat_db", None), session_key, subject, hits,
                    min(450, budget_tokens // 2), estimate_tokens,
                    tz_name=getattr(getattr(settings, "tools", None), "archive_timezone", "system"),
                    limit=getattr(agent, "rag_direct_recall_max_messages", 6),
                    neighbors=(lambda: rag.report_neighbors(embedding))
                    if rag is not None and embedding is not None else None,
                )
                if ids:
                    record_stage("report_lookup")
                    return RelevantContext(
                        text=report, reason="archived_report", reply_guidance=REPORT_GUIDANCE,
                        prefetch_event=prefetch_event, stage_ms=stage_ms,
                        concept_trace={"surfaced": [], "reason": "archived_report",
                                       "original_exchange_message_ids": ids},
                    )
                if not recent_turns and not any(hit.source == "memory" for hit in hits):
                    record_stage("report_lookup")
                    return RelevantContext(
                        reason="report_unavailable", stage_ms=stage_ms,
                        prefetch_event=prefetch_event,
                        decision_reply="I couldn't find your original message about that.",
                        concept_trace={"surfaced": [], "reason": "report_unavailable"},
                    )
            except Exception:
                log.debug("relevant_context: archived report unavailable", exc_info=True)
        if rag is not None:
            if not archive_ids and getattr(
                getattr(settings, "agent", None), "rag_direct_recall_enabled", True,
            ):
                from app.core.memory.episode_recall import context_from_hits, requested_episode

                query = requested_episode(
                    user_text, recent_turns, pending_question=episode_question,
                )
                if query:
                    try:
                        episode_context = context_from_hits(
                            query, hits, getattr(self, "_memory_store", None),
                            owner=getattr(self, "_user_id", None), session_key=session_key,
                        )
                    except Exception:
                        log.debug("relevant_context: episode lookup failed", exc_info=True)
                if (episode_context and episode_context.text
                        and estimate_tokens(episode_context.text) <= budget_tokens // 2):
                    episode_included = True
                    archive_text = episode_context.text
                    if episode_context.episode is not None:
                        memory_id = str(episode_context.episode.memory_id)
                        episode_hit = next((hit for hit in hits if hit.source == "memory"
                                            and str(hit.record.id) == memory_id), None)
                    # Do not surface competing retellings or a corrected result beside this read.
                    hits = [hit for hit in hits if hit.source == "document"]
            if not (episode_included or archive_ids or degrade_level or shared_embed_failed):
                from app.core.memory.personal_connection import connect

                try:
                    if int(getattr(ms, "context_budget_memory_pool_k", 18)) > 0:
                        # A speculative prefix or a multi-turn query is not the final message.
                        direct_vector = (embedding if not recent_turns and pooled_hits is None
                                         else None)
                        hits = connect(self, rag, user_text, session_key, hits,
                                       embedding=direct_vector)
                except Exception:
                    log.debug("personal connection unavailable", exc_info=True)
            for i, hit in enumerate(hits):
                if getattr(getattr(hit, "record", None), "kind", "") in {"shared_term", "strategy"}:
                    continue
                text = (getattr(hit, "text", "") or "").strip()
                if not text:
                    continue
                from app.core.rag.recall_semantics import recall_cost

                cost = recall_cost(rag, hit, name, estimate_tokens)
                if not cost:
                    continue
                rel = min(1.0, max(0.0, float(getattr(hit, "score", 0.0))))
                cand = ContextCandidate(
                    source="memory", relevance=rel, tokens=cost,
                    order=i, payload=hit, key=f"m{i}",
                )
                mem_hit_by_id[id(cand)] = hit
                mem_cands.append(cand)

            from app.core.session.pattern_context import pattern_candidates

            try:
                if not episode_included:
                    mem_cands.extend(pattern_candidates(
                        self, rag, user_text=user_text, session_key=session_key,
                        estimate_tokens=estimate_tokens,
                    ))
            except Exception:
                log.debug("shared shorthand context unavailable", exc_info=True)
        record_stage("memory_candidates")
        graph_stage_ms: dict[str, float] = {}
        graph_mark = stage_started

        def record_graph_stage(name: str) -> None:
            nonlocal graph_mark
            now = time.perf_counter()
            graph_stage_ms[name] = (now - graph_mark) * 1000.0
            graph_mark = now

        # Clusters + concepts are cold-start gated by graph maturity (L21),
        # matching the retired interest_map / concept blocks.
        cluster_cands: list[ContextCandidate] = []
        concept_cands: list[ContextCandidate] = []
        graph = getattr(self, "_topic_graph", None)
        # L24: read concepts through the single ConceptView facade rather
        # than the store directly (identity pin lane + turn-relevant path).
        from app.core.concepts.concept_view import ConceptView, concept_view_from

        view = concept_view_from(self)
        mature = True
        if graph is not None:
            min_clusters = int(getattr(ms, "concept_min_clusters", 6))
            try:
                mature = bool(graph.mature(min_clusters=min_clusters))
            except Exception:
                log.debug("relevant_context: maturity check raised", exc_info=True)
                mature = True

        if embedding is not None and mature and graph is not None:
            cap = max(0, int(getattr(ms, "context_budget_cluster_cap", 3)))
            try:
                rows = graph.best_clusters_for(
                    embedding, top_n=max(cap * 2, 4), min_sim=0.0,
                )
            except Exception:
                log.debug("relevant_context: cluster candidates failed", exc_info=True)
                rows = []
            for i, (cid, label, sim) in enumerate(rows):
                label = (label or "").strip()
                if not label:
                    continue
                cost = estimate_tokens(label) + 2
                cluster_cands.append(ContextCandidate(
                    source="cluster", relevance=float(sim), tokens=cost,
                    order=i, payload=(int(cid), label, float(sim)),
                    key=f"c{cid}",
                ))

        record_graph_stage("cluster_lookup")
        # L27 always-on core lane: high-confidence concepts (who the user is,
        # what they + Aiko value, how she wants to behave) are pinned so they
        # enrich every turn regardless of cosine to the live query. Which
        # kinds join, and their per-kind confidence bars, are declared in the
        # ConceptKind registry; ``core_lane`` balances the picks across kinds
        # + subjects. They bypass the relevance floor + concept cap in the
        # selector and are rendered first, deduped against the turn-relevant
        # pool below by concept_id.

        from app.core.concepts.concept_kinds import (
            DEFAULT_SURFACE_WEIGHTS,
            get_kind,
            renders_in_static_block,
        )
        from app.core.concepts.concept_hypothesis import (
            HypothesisDetail,
            hypothesis_score,
            unsettledness,
        )
        from app.core.concepts.hypothesis_lane import (
            nearest_invented,
            one_per_origin,
        )
        from app.core.concepts.concept_importance import (
            IMPORTANCE_NEUTRAL,
            ImportanceContext,
        )
        from app.core.concepts.concept_surfacing import (
            apply_evidence_cluster_boost,
            event_charge_detail,
            habituation_factor,
            load_standing,
            recency_boost,
            salience as concept_salience,
            stability as concept_stability,
            surface_reason,
            surface_score,
            turns_since_surfaced,
        )

        # L23 habituation: damp concepts surfaced in the last few turns so
        # surfacing rotates like a mind moving on, not a loop repeating. State +
        # user-turn clock are loaded once; the factor is applied *softly* to the
        # always-on core lane (rotate which core concepts show, never suppress
        # the sole qualifier) and *strongly* to the turn-relevant flex lane. With
        # a fresh (empty) state every factor is 1.0, so behaviour is unchanged
        # until concepts actually start surfacing.
        surf_now = timephrase.utcnow()
        hab_enabled = bool(
            getattr(ms, "concept_surfacing_habituation_enabled", True)
        )
        hab_window = int(
            getattr(ms, "concept_surfacing_habituation_window_turns", 4)
        )
        hab_flex_floor = float(
            getattr(ms, "concept_surfacing_habituation_floor", 0.35)
        )
        hab_core_floor = float(
            getattr(ms, "concept_surfacing_core_habituation_floor", 0.8)
        )
        core_overfetch = float(getattr(ms, "concept_core_overfetch", 1.5))
        hab_state, hab_turn = (
            self._load_concept_habituation() if hab_enabled else ({}, 0)
        )
        # L38 standing is refreshed by the off-turn lifecycle worker. Prompt
        # assembly performs one bounded KV read and never touches the outcome
        # ledger. It applies only to the flex/activation scorer; the pinned core
        # lane above remains governed by confidence and habituation rotation.
        standing_enabled = bool(
            getattr(ms, "concept_surfacing_standing_enabled", True)
        )
        standing_map: dict[int, float] = {}
        if standing_enabled:
            try:
                chat_db = getattr(self, "_chat_db", None)
                if chat_db is not None:
                    standing_map = load_standing(chat_db.kv_get)
            except Exception:
                log.debug("concept standing load failed", exc_info=True)
        # L23 salience: a per-concept "recent charge" map from the lifecycle
        # timeline (contradicted / plasticity_shift / revived / promoted), built
        # once per turn so a freshly-changed concept can intrude on the flex lane.
        sal_enabled = bool(
            getattr(ms, "concept_surfacing_salience_enabled", True)
        )
        recent_events: dict[int, list] = (
            self._recent_concept_events(
                int(getattr(ms, "concept_surfacing_salience_event_scan", 120))
            )
            if sal_enabled else {}
        )
        # L32 importance: the second strength axis. Assigned below, once the
        # candidate set is known, so its cluster-evidence join runs as one
        # bulk read rather than a query per candidate. ``None`` means the
        # axis is off and every concept scores at the neutral 0.5.
        importance_ctx: "ImportanceContext | None" = None
        imp_enabled = bool(
            getattr(ms, "concept_importance_enabled", True)
        )
        imp_strength = float(
            getattr(ms, "concept_importance_strength", 0.4)
        )
        score_components: dict[int, dict] = {}
        from app.core.concepts.concept_applicability import (
            applicability_state, current_contexts, scope_hint, scope_sources_valid,
        )
        from app.core.concepts.commitment_scope import commitment_current, relative_commitment

        record_graph_stage("surfacing_state")
        snapshot = None
        situation_reader = getattr(self, "conversation_situation_snapshot", None)
        if callable(situation_reader):
            try:
                snapshot = situation_reader(user_text=user_text)
            except Exception:
                log.debug("style applicability situation unavailable", exc_info=True)
        style_contexts = current_contexts(user_text, snapshot)
        style_states: dict[int, str] = {}
        style_scopes: dict[int, dict | None] = {}
        owner = getattr(self, "_user_id", None) or (
            session_key.split(":", 1)[0] if ":" in session_key else "default"
        )
        preferences = (view or ConceptView(None)).preference_selection(
            user_text, snapshot, owner=owner, db=getattr(self, "_chat_db", None),
        )
        applicability = preferences.applicability
        record_graph_stage("preferences")

        def _habituation(cid: int, floor: float) -> float:
            if not hab_enabled:
                return 1.0
            ts = turns_since_surfaced(hab_state, cid, hab_turn)
            return habituation_factor(ts, window=hab_window, floor=floor)

        # L39: concept ids the T0 profile block already rendered this turn (see
        # ``_profile_concept_lines``). They are in the prompt already, so letting
        # them through any T3 lane would state the same claim twice in one
        # assembly. Read once, applied to all three lanes -- skipping only the
        # core lane would just relocate the duplicate into the flex lane on a
        # topical match. Stale-but-correct on a slice-cache hit: the renderer
        # doesn't re-run, but the cached profile text holds exactly these ids.
        claimed_ids: frozenset[int] = frozenset(
            getattr(self, "_last_profile_concept_ids", None) or ()
        )
        claimed_skips: set[int] = set()

        shadow_enabled = getattr(ms, "concept_selection_shadow_enabled", False) is True
        seed_candidates = []
        pinned_ids: set[int] = set()
        if mature and view is not None:
            core_cap = max(0, int(getattr(ms, "context_budget_core_cap", 2)))
            core_min = float(
                getattr(ms, "context_budget_core_min_confidence", 0.75)
            )
            if core_cap > 0:
                # Over-fetch so habituation can rotate the picks; core_lane's
                # round-robin is prefix-stable, so with all-fresh state the first
                # ``core_cap`` are identical to a plain ``limit=core_cap`` call.
                #
                # P52: the depth *is* the rotation policy, and it has a cliff.
                # The lane keeps the ``core_cap`` most-rested of what it drew,
                # so a pick survives to the next turn only while the draw stays
                # shallower than the set habituation marked stale -- which is
                # everything rendered last turn, both lanes. This was a
                # hard-coded 3 against two caps of 15, i.e. a draw of 45
                # against 45 stamped: exactly on the edge, which is why the
                # pinned lane shared *precisely* zero concepts with the
                # previous turn across 1,160 measured pairs. The arithmetic is
                # in ``concept_core_overfetch``.
                core_fetch = (
                    max(
                        core_cap,
                        int(round(core_cap * float(core_overfetch))),
                    )
                    if hab_enabled
                    else core_cap
                )
                # The openness reserve is sized against ``core_cap`` and NOT
                # multiplied by the over-fetch. It sits at the head of the
                # returned list, so scaling it with the fetch would put three
                # generative concepts in front of a two-slot cut and hand the
                # entire pinned lane to the reserve. Sized to the real cap it
                # occupies exactly its share of the final selection. Its
                # rotation therefore cannot come from the over-fetch, so the
                # habituation read is handed *into* the reserve instead
                # (``openness_rest``): it draws its whole eligible pool and
                # picks the rested ones, rather than pinning the single
                # strongest aspiration every turn for the rest of time.
                core_concepts = view.core_lane(
                    limit=core_fetch, default_min_confidence=core_min,
                    openness_rest=lambda c: _habituation(
                        int(getattr(c, "concept_id", 0)), hab_core_floor,
                    ),
                    openness_slots=min(
                        max(
                            0,
                            int(
                                getattr(ms, "concept_core_openness_slots", 2)
                            ),
                        ),
                        # ...and bounded by the real cap, not the fetch:
                        # ``core_lane``'s own minority rule divides the limit
                        # it is given, which here is the over-fetched one.
                        core_cap // 2,
                    ),
                    openness_min_confidence=float(
                        getattr(
                            ms, "concept_core_openness_min_confidence", 0.5
                        )
                    ),
                )
                # Rotate softly: a core concept surfaced within the window drops
                # *behind* fresh ones (both keep core_lane's balanced native
                # order), but stale ones still fill if fewer than the cap are
                # fresh -- so a core belief is never suppressed out of contention.
                fresh: list = []
                stale: list = []
                for concept, _ in preferences.select((c, None) for c in core_concepts):
                    label = (getattr(concept, "label", "") or "").strip()
                    if not label or not commitment_current(self, concept, owner):
                        continue
                    cid = int(getattr(concept, "concept_id", 0))
                    if cid in claimed_ids:
                        # Dropped *before* the fresh/stale split and the cap
                        # slice, so a profile-claimed concept never burns one of
                        # the core_cap slots -- the next candidate fills it.
                        claimed_skips.add(cid)
                        continue
                    if shadow_enabled:
                        seed_candidates.append(concept)
                    hab = _habituation(cid, hab_core_floor)
                    (fresh if hab >= 0.999 else stale).append(
                        (concept, cid, label, hab)
                    )
                # L40: the fresh/stale split only reads habituation as a
                # threshold, so a graded factor collapsed to a boolean and the
                # stale group stayed in confidence order -- a belief shown last
                # turn preceded one rested for three. Order is the only thing
                # that governs the pinned lane (the budget selector admits
                # pinned candidates in ``order`` and never reads their
                # relevance), so the rest-ranking has to happen here. Stable, so
                # equally-rested concepts keep core_lane's balanced native order.
                stale.sort(key=lambda t: -t[3])
                for i, (concept, cid, label, hab) in enumerate(
                    (fresh + stale)[:core_cap]
                ):
                    pinned_ids.add(cid)
                    conf = float(getattr(concept, "confidence", 0.0))
                    cost = estimate_tokens(label) + 16
                    # ``relevance`` is deliberately raw confidence: the selector
                    # admits pinned candidates in ``order`` and never reads their
                    # relevance (it only reports it as top_relevance), so damping
                    # it here would change nothing. Habituation reaches the lane
                    # through ``order`` instead -- see the sort above.
                    concept_cands.append(ContextCandidate(
                        source="concept", relevance=conf,
                        tokens=cost, order=i, payload=concept,
                        key=f"k{cid}", pinned=True,
                    ))
                    score_components[cid] = {
                        "lane": "core",
                        "reason": surface_reason(lane="core"),
                        "confidence": round(conf, 4),
                        "habituation": round(hab, 4),
                    }

        record_graph_stage("core_selection")
        # Shared per-concept scorer for the turn-relevant + activation lanes:
        # a per-kind blend of context (cosine) + confidence + recency +
        # stability + salience + earned standing, damped by habituation, plus an additive
        # activation boost. Default weights are context-only, so a kind that
        # hasn't opted in ranks exactly as before (modulo habituation, 1.0 on a
        # fresh state). See ``ConceptKind.surface_weights``.
        def _add_scored(concept, cos, *, activation, order, lane) -> bool:
            cid = int(getattr(concept, "concept_id", 0))
            label = (getattr(concept, "label", "") or "").strip()
            if not label or not commitment_current(self, concept, owner):
                return False
            # L39: already rendered by the T0 profile block this turn.
            if cid in claimed_ids:
                claimed_skips.add(cid)
                return False
            # A kind can opt out of the static T3 block entirely and speak
            # only through a dedicated surface of its own. Read off the kind
            # registry (``static_render``) rather than any kind name, so the
            # three lanes and the openness reserve share one source of truth.
            # No kind opts out today -- ``tension`` did until H10 -- but the
            # hook stays, because the next kind delivered "with care" will
            # want to make that choice too.
            if not renders_in_static_block(getattr(concept, "kind", "") or ""):
                return False
            style_cost = 0
            if (getattr(concept, "kind", "") == "communication_style"
                    or applicability is not None and applicability.get(cid)):
                scope = applicability.get(cid) if applicability is not None else None
                contexts = current_contexts(user_text, snapshot, scope=scope)
                state = applicability_state(scope, contexts)
                memory_store = getattr(self, "_memory_store", None)
                if scope and scope.get("occasion") and (
                    state != "matched" or memory_store is None
                ):
                    return False
                if (scope and memory_store is not None
                        and not scope_sources_valid(scope, memory_store)):
                    state = "source_changed"
                if scope and scope.get("occasion"):
                    if state == "source_changed":
                        return False
                    from app.core.concepts.concept_applicability import occasion_example

                    from app.core.touch.gesture_preferences import declines_example

                    example = occasion_example(scope, memory_store)
                    if declines_example(user_text, example):
                        return False
                    scope = {**scope, "occasion_example": example}
                style_states[cid] = state
                style_scopes[cid] = scope
                if cid in preferences.keys and state == "other_context":
                    state = style_states[cid] = "unknown_context"
                if state not in {"matched", "unknown", "unknown_context"}:
                    return False
                style_cost = estimate_tokens(scope_hint(scope)) + 8
                if (cid in preferences.keys and state == "matched"
                        and getattr(concept, "kind", "") == "communication_style"):
                    style_cost += estimate_tokens(_delivery_note(self.user_display_name))
            kind = get_kind(getattr(concept, "kind", "") or "")
            weights = (
                kind.surface_weights if kind is not None
                else DEFAULT_SURFACE_WEIGHTS
            )
            conf = float(getattr(concept, "confidence", 0.0))
            reinforced_at = getattr(concept, "last_reinforced_at", None)
            rec = recency_boost(
                reinforced_at, surf_now, weights.recency_halflife_days,
            )
            stab = concept_stability(
                conf, float(getattr(concept, "plasticity", 0.0))
            )
            sal = 0.0
            charge = 0.0
            change_event: str | None = None
            if sal_enabled:
                # Detected for every kind, weighted only for the kinds that
                # asked for it. The charge names the surfacing (L35/L41)
                # even where it does not score it -- nine of thirteen kinds
                # set ``salience`` to zero, and gating detection on the
                # weight left "she just changed her mind about this"
                # invisible to the narration for all of them. Free: the
                # events are already in hand as ``recent_events``.
                charge, change_event = event_charge_detail(
                    recent_events.get(cid, ()),
                    surf_now, halflife_days=weights.salience_halflife_days,
                )
                if weights.salience > 0.0:
                    sal = concept_salience(change=charge)
            hab = _habituation(cid, hab_flex_floor)
            standing = (
                standing_map.get(cid, 0.5) if standing_enabled else None
            )
            # L32: how much this belief *matters*, separate from how likely
            # it is to be true. A neutral detail leaves the score untouched.
            imp = (
                importance_ctx.detail(concept)
                if importance_ctx is not None else None
            )
            relevance = surface_score(
                cosine=float(cos), confidence=conf, recency=rec,
                stability=stab, salience=sal, standing=standing,
                activation=float(activation),
                habituation=hab,
                importance=(
                    imp.importance if imp is not None else IMPORTANCE_NEUTRAL
                ),
                importance_strength=imp_strength if imp is not None else 0.0,
                w=weights,
            )
            concept_cands.append(ContextCandidate(
                source="concept", relevance=relevance,
                tokens=estimate_tokens(label) + 16 + style_cost, order=order,
                payload=concept, key=f"k{cid or order}",
            ))
            comp = {
                "lane": lane,
                # L35: which of the six signals actually won this concept its
                # place, not just the blended number they collapse into.
                "reason": surface_reason(
                    lane=lane, cosine=float(cos), confidence=conf,
                    recency=rec, stability=stab, salience=sal,
                    standing=standing,
                    activation=float(activation), change_event=change_event,
                    change_charge=charge,
                    recency_known=bool(reinforced_at), w=weights,
                ),
                "cosine": round(float(cos), 4),
                "confidence": round(conf, 4),
                "recency": round(rec, 4),
                "stability": round(stab, 4),
                "salience": round(sal, 4),
                "standing": round(
                    0.5 if standing is None else standing, 4
                ),
                "habituation": round(hab, 4),
                "score": round(relevance, 4),
            }
            if imp is not None:
                # L32: the axis and both its inputs, so the debugger can tell
                # a kind prior apart from an affect lift. Reported rather than
                # folded into ``reason`` -- a multiplier scales every signal
                # equally, so it never "wins" the way a ranking term does.
                comp["importance"] = round(imp.importance, 4)
                comp["importance_prior"] = round(imp.prior, 4)
                comp["importance_charge"] = round(imp.charge, 4)
            if activation > 0.0:
                comp["activation"] = round(float(activation), 4)
            score_components[cid] = comp
            return True

        # L23 spreading activation: which concepts are *primed* by the turn's
        # active set (the pinned core "what's on my mind" + the hot topic
        # clusters). Computed *before* the flex lane so an associated concept
        # gets its additive boost whether it also has direct cosine (boosting
        # its flex candidate) or not (added fresh below). The boost only lifts
        # kinds that opted in via a non-zero ``activation`` weight.
        # One read of the live cluster map serves both L23 activation (hot
        # cluster -> representative id, the key concept evidence edges use)
        # and the L32 importance join (member memory -> cluster id, which is
        # how a concept finds the affect of the topics it stands on).
        topic_clusters: list = []
        if graph is not None:
            try:
                topic_clusters = list(graph.topic_clusters())
            except Exception:
                log.debug("concept surfacing: cluster read failed", exc_info=True)

        record_graph_stage("cluster_snapshot")
        activation_map: dict[int, tuple] = {}
        seeds: list[int] = []
        hot_reps: list[int] = []
        act_enabled = bool(
            getattr(ms, "concept_surfacing_activation_enabled", True)
        )
        act_max = max(0, int(getattr(ms, "concept_surfacing_activation_max", 4)))
        if act_enabled and mature and view is not None and act_max > 0:
            if cluster_cands and topic_clusters:
                rep_by_cid = {
                    int(c.cluster_id): int(c.representative_id)
                    for c in topic_clusters
                }
                for cand in cluster_cands:
                    rep = rep_by_cid.get(int(cand.payload[0]))
                    if rep is not None:
                        hot_reps.append(rep)
            seed_cap = max(0, int(
                getattr(ms, "concept_surfacing_activation_seed_cap", 4)
            ))
            seeds = list(pinned_ids)[:seed_cap]
            # T3 temporal priming: circadian/weekday modes matching the
            # live clock join hot_reps so night-shaped pairings come to
            # mind at night. Must not touch the T1 coactivation_block.
            if graph is not None:
                try:
                    from app.core.affect.circadian import (
                        coarse_coactivation_period,
                    )
                    from app.core.conversation.topic_graph import (
                        temporal_prime_reps,
                    )

                    multi = getattr(graph, "cluster_coactivations", None)
                    if callable(multi):
                        by_axis = multi(
                            axes=("circadian", "weekday"),
                            min_pair_support=int(
                                getattr(ms, "coactivation_min_pair_support", 2)
                            ),
                            min_strength=float(
                                getattr(ms, "coactivation_min_strength", 0.25)
                            ),
                            max_modes=int(
                                getattr(ms, "coactivation_max_modes", 4)
                            ),
                            max_reps_per_mode=int(
                                getattr(
                                    ms, "coactivation_max_reps_per_mode", 4
                                )
                            ),
                        )
                        clock = timephrase.now()
                        primed = temporal_prime_reps(
                            list(by_axis.get("circadian") or ())
                            + list(by_axis.get("weekday") or ()),
                            period=coarse_coactivation_period(int(clock.hour)),
                            weekday=(
                                "monday", "tuesday", "wednesday",
                                "thursday", "friday", "saturday", "sunday",
                            )[int(clock.weekday())],
                        )
                        seen_hot = set(hot_reps)
                        for rep in primed:
                            if rep not in seen_hot:
                                hot_reps.append(rep)
                                seen_hot.add(rep)
                except Exception:
                    log.debug("temporal priming skipped", exc_info=True)
            record_graph_stage("priming")
            if hot_reps or seeds:
                try:
                    activated = view.activated(
                        hot_reps, seed_concept_ids=seeds, limit=act_max,
                    )
                except Exception:
                    log.debug("activation: activated() failed", exc_info=True)
                    activated = []
                for concept, strength in activated:
                    cid = int(getattr(concept, "concept_id", 0))
                    if cid > 0 and cid not in pinned_ids:
                        activation_map[cid] = (concept, float(strength))

        record_graph_stage("activation")
        seen_concept_ids: set[int] = set(pinned_ids)
        # Gather the cosine neighbours *before* scoring anything, so the L32
        # join below sees the whole candidate set and can run as one query.
        cap = max(0, int(getattr(ms, "context_budget_concept_cap", 3)))
        pairs: list = []
        if embedding is not None and mature and view is not None:
            # L32 widened the over-fetch. Importance re-ranks within whatever
            # cosine brings back, so at the old ``cap * 2`` an important
            # concept sitting just outside the top few never got the chance
            # to be promoted -- the axis could only reorder what was already
            # winning. ``nearest`` scores every active concept with one matmul
            # and slices, so a deeper cut is nearly free.
            over_fetch = max(
                cap * int(getattr(ms, "concept_surfacing_overfetch", 5)), 12
            )
            pairs = list(view.relevant(embedding, k=over_fetch))
            record_graph_stage("relevance")
            extras = self._affective_evidence_hits(
                view, cluster_cands, topic_clusters,
            )
            if extras:
                pairs = apply_evidence_cluster_boost(pairs, extras)

        record_graph_stage("affective_evidence")
        # L30a: the tentative register. Fetched here, beside the confident
        # lanes, so its concepts join the single bulk importance read below
        # rather than forcing a second cluster-evidence join.
        hyp_cap = max(0, int(getattr(ms, "context_budget_hypothesis_cap", 1)))
        hyp_pairs: list = []
        if (
            bool(getattr(ms, "hypothesis_surfacing_enabled", True))
            and hyp_cap > 0
            and embedding is not None
            and mature
            and view is not None
            and hasattr(view, "hypotheses")
        ):
            try:
                hyp_pairs = list(view.hypotheses(
                    embedding,
                    k=max(hyp_cap * 6, 12),
                    min_sources=int(
                        getattr(ms, "hypothesis_min_sources", 1)
                    ),
                    min_unsettled=float(
                        getattr(ms, "hypothesis_min_unsettled", 0.22)
                    ),
                ))
            except Exception:
                log.debug("hypothesis lane: fetch failed", exc_info=True)
                hyp_pairs = []
            # L30 Phase B: the invented rows join the same pool, adapted
            # to the lane's shape at this one point rather than by
            # teaching every reader downstream that two shapes exist.
            # They are appended, not merged by score -- ordering across
            # origins is settled by ``one_per_origin`` below.
            hyp_pairs += nearest_invented(
                getattr(self, "_hypothesis_store", None),
                embedding,
                k=max(hyp_cap * 3, 6),
                memory_store=getattr(self, "_memory_store", None),
                credence_step=max(0.0, float(getattr(ms, "hypothesis_credence_step", 0.2))),
            )

        record_graph_stage("hypotheses")
        if imp_enabled and imp_strength > 0.0 and (
            pairs or activation_map or hyp_pairs
        ):
            importance_ctx = self._build_importance_context(
                [c for c, _ in pairs]
                + [c for c, _ in activation_map.values()]
                + [c for c, _ in hyp_pairs],
                topic_clusters=topic_clusters,
            )

        record_graph_stage("importance")
        if pairs:
            for i, (concept, cos) in enumerate(preferences.select(pairs, pinned_ids)):
                cid = int(getattr(concept, "concept_id", 0))
                if cid in pinned_ids:
                    continue
                act = activation_map.get(cid)
                if _add_scored(
                    concept, cos, activation=(act[1] if act else 0.0),
                    order=1000 + i, lane="flex",
                ):
                    seen_concept_ids.add(cid)

        # Add the activated neighbours that weren't already relevant/pinned, at
        # zero direct cosine -- surfacing purely on association.
        if activation_map:
            for j, (concept, strength) in enumerate(
                preferences.select(sorted(
                    activation_map.values(),
                    key=lambda pair: pair[1], reverse=True,
                ), seen_concept_ids)
            ):
                cid = concept.concept_id
                if cid in seen_concept_ids:
                    continue
                if _add_scored(concept, 0.0, activation=strength,
                               order=2000 + j, lane="activation"):
                    seen_concept_ids.add(cid)

        # L30a: score the open questions into their own budget source, after
        # the confident lanes so ``seen_concept_ids`` can keep a belief from
        # appearing as both a firm impression and an open question.
        hyp_cands: list[ContextCandidate] = []
        hyp_components: dict[int, dict] = {}
        if hyp_pairs:
            from app.core.conversation.personal_expectations import resolved_hunch

            scored_hyp: list[tuple[float, int, object, str, float, dict]] = []
            for concept, cos in hyp_pairs:
                cid = int(getattr(concept, "concept_id", 0))
                label = (getattr(concept, "label", "") or "").strip()
                if not label or cid in claimed_ids or cid in seen_concept_ids:
                    continue
                if resolved_hunch(user_text, getattr(concept, "subject", ""), label):
                    continue
                # Same registry carve-out as the confident lane: a kind that
                # opts out of the static block opts out of this one too.
                if not renders_in_static_block(
                    getattr(concept, "kind", "") or ""
                ):
                    continue
                unsettled = unsettledness(concept)
                hab = _habituation(cid, hab_flex_floor)
                imp_val = (
                    importance_ctx.for_concept(concept)
                    if importance_ctx is not None else IMPORTANCE_NEUTRAL
                )
                rank_score = hypothesis_score(
                    cosine=float(cos), unsettled=unsettled,
                    importance=imp_val,
                    importance_strength=(
                        imp_strength if importance_ctx is not None else 0.0
                    ),
                    habituation=hab,
                )
                scored_hyp.append((
                    rank_score, cid, concept, label, float(cos),
                    HypothesisDetail(
                        concept_id=cid, score=rank_score, cosine=float(cos),
                        unsettled=unsettled, importance=imp_val,
                        habituation=hab,
                    ).as_trace(),
                ))
            # Best question first, ties by id so the pick is deterministic.
            scored_hyp.sort(key=lambda t: (-t[0], t[1]))
            for i, (_s, cid, concept, label, cos, trace) in enumerate(
                scored_hyp
            ):
                # The selector sees plain **cosine**, not the blended rank.
                # ``hypothesis_score`` is a product of four sub-1.0 terms, so
                # it lands on a different scale from every other source's
                # relevance -- feeding it in would make ``min_relevance`` mean
                # something different here than for memories and clusters, and
                # would distort the cross-source greedy fill. Eligibility and
                # ordering are already settled by this point; what the budget
                # still needs to know is only how on-topic the question is.
                hyp_cands.append(ContextCandidate(
                    source="hypothesis", relevance=cos,
                    tokens=estimate_tokens(label) + 164, order=i,
                    payload=concept, key=f"h{cid or i}",
                ))
                hyp_components[cid] = trace
                seen_concept_ids.add(cid)
            # One slot per origin, decided before the budget sees the
            # candidates so a granted slot is never spent on a second row
            # of an origin already represented.
            hyp_cands = one_per_origin(hyp_cands)

        record_graph_stage("scoring")
        # L20: prefer the abstraction, not its parts. When a generalization
        # parent is among the candidates at sufficient confidence, drop its
        # child concepts so Aiko speaks the through-line ("builds things that
        # last") instead of reciting the sub-concepts beneath it. Runs across
        # the whole concept pool (core + flex + activation) before selection, so
        # a pinned parent suppresses even a pinned child.
        if concept_cands:
            concept_cands = self._suppress_generalized_children(concept_cands)

        from app.core.session.pattern_context import prepare_arcs

        arc_blocks = prepare_arcs(self, concept_cands, user_text, estimate_tokens)
        record_graph_stage("generalizations_and_arcs")

        # ── budgeted selection ──────────────────────────────────────────
        record_stage("graph_candidates")
        graph_stage_ms["remaining"] = (stage_started - graph_mark) * 1000.0
        selector = ContextBudgetSelector({
            "memory": SourceBudget(
                floor=int(getattr(ms, "context_budget_memory_floor", 1)),
                cap=int(getattr(ms, "context_budget_memory_cap", 8)),
                weight=float(getattr(ms, "context_budget_memory_weight", 1.0)),
                min_relevance=float(
                    getattr(ms, "context_budget_memory_min_relevance", 0.0)
                ),
            ),
            "cluster": SourceBudget(
                floor=int(getattr(ms, "context_budget_cluster_floor", 0)),
                cap=int(getattr(ms, "context_budget_cluster_cap", 3)),
                weight=float(getattr(ms, "context_budget_cluster_weight", 0.9)),
                min_relevance=float(
                    getattr(ms, "context_budget_cluster_min_relevance", 0.30)
                ),
            ),
            "concept": SourceBudget(
                floor=int(getattr(ms, "context_budget_concept_floor", 0)),
                cap=int(getattr(ms, "context_budget_concept_cap", 3)),
                weight=float(getattr(ms, "context_budget_concept_weight", 1.1)),
                min_relevance=float(
                    getattr(ms, "context_budget_concept_min_relevance", 0.30)
                ),
            ),
            # L30a: weighted *below* the confident concept lane on purpose.
            # An equally on-topic open question should lose to a belief Aiko
            # has actually earned, and only reach the prompt when there is
            # room left over.
            "hypothesis": SourceBudget(
                floor=int(getattr(ms, "context_budget_hypothesis_floor", 0)),
                cap=int(getattr(ms, "context_budget_hypothesis_cap", 1)),
                weight=float(
                    getattr(ms, "context_budget_hypothesis_weight", 0.7)
                ),
                min_relevance=float(
                    getattr(ms, "context_budget_hypothesis_min_relevance", 0.35)
                ),
            ),
        })
        selection = selector.select(
            {
                "memory": mem_cands,
                "cluster": cluster_cands,
                "concept": concept_cands,
                "hypothesis": hyp_cands,
            },
            budget_tokens=max(0, budget_tokens - estimate_tokens(archive_text)),
            degrade_level=degrade_level,
        )
        floor_swap = self._apply_generative_floor(
            selection, concept_cands,
            enabled=max(
                0, int(getattr(ms, "concept_flex_generative_floor", 1))
            ) > 0,
            min_relevance=float(
                getattr(ms, "context_budget_concept_min_relevance", 0.30)
            ),
            score_components=score_components,
        )

        record_stage("budget_selection")
        # ── rendering ────────────────────────────────────────────────────
        sections: list[str] = [archive_text] if archive_text else []

        chosen_mem = sorted(
            selection.source("memory").chosen, key=lambda c: c.order,
        )
        chosen_hits = [c.payload for c in chosen_mem]
        from app.core.rag.recall_format import RecallLayout

        memory_spans = RecallLayout()
        mem_block = ""
        memory_offset = sum(len(s) + 2 for s in sections)
        if chosen_hits and rag is not None:
            try:
                mem_block = rag.format_hits(chosen_hits, user_display_name=name, spans=memory_spans)
            except Exception:
                log.debug("relevant_context: format_hits raised", exc_info=True)
                mem_block = ""
            if mem_block:
                sections.append(mem_block)
            else:
                memory_spans.clear()

        concept_pairs = [c.payload for c in sorted(
            selection.source("concept").chosen, key=lambda c: c.order,
        )]
        # Track complete lines so the assembler can keep one mention when
        # a proposed question or tension cue points at the same source.
        concept_spans = GroupLayout()
        concept_offset = sum(len(s) + 2 for s in sections)
        concept_block, concept_trace = self._render_relevant_concepts(
            concept_pairs, pinned_ids=pinned_ids,
            renewed_ids={c.concept_id for c in concept_pairs if relative_commitment(c)},
            score_components=score_components,
            style_states=style_states, style_scopes=style_scopes,
            preference_ids=preferences.keys, spans=concept_spans,
        )
        # L39: record the dedupe so an empty concept lane is distinguishable
        # from a cold layer -- a claimed concept is still in the prompt via T0,
        # which is otherwise invisible from this trace alone.
        if claimed_skips:
            concept_trace["claimed_by_profile"] = sorted(claimed_skips)
        # What kind of mind this turn's concepts add up to. The counts
        # answer "is she arriving at this turn with anything she could move
        # on, or only with what she must respect", which is a different
        # question from whether any individual pick was good and is
        # invisible in a per-concept trace. ``floor`` firing most turns is
        # itself the finding: it would mean the tilt shuts generative kinds
        # out as a rule rather than as an exception, and the answer then is
        # to retune ``concept_importance_strength``, not to lean harder on
        # a mechanism built for the exceptional case.
        concept_trace["roles"] = self._role_mix(
            [c.payload for c in selection.source("concept").chosen],
            floor_swap=floor_swap,
        )
        concept_trace["selection_pressure"] = selection.as_dict()
        if style_states:
            concept_trace["applicability"] = {
                "current_contexts": sorted(style_contexts),
                "evaluated": {str(cid): state for cid, state in style_states.items()},
            }
        if concept_block:
            sections.append(concept_block)
        selected_arcs = [arc_blocks[c.concept_id] for c in concept_pairs
                         if c.concept_id in arc_blocks]
        arc_offsets = []
        cluster_offset = sum(len(s) + 2 for s in sections)
        for block, _packet in selected_arcs:
            arc_offsets.append(cluster_offset)
            sections.append(block)
            cluster_offset += len(block) + 2

        cluster_rows = [c.payload for c in sorted(
            selection.source("cluster").chosen, key=lambda c: c.order,
        )]
        cluster_block = self._render_relevant_clusters(cluster_rows)
        if cluster_block:
            sections.append(cluster_block)

        # L30a: the open questions render last, as a coda to what Aiko
        # actually believes rather than mixed in among it.
        hyp_chosen = [c.payload for c in sorted(
            selection.source("hypothesis").chosen, key=lambda c: c.order,
        )]
        hyp_spans = GroupLayout()
        hyp_offset = sum(len(s) + 2 for s in sections if s)
        hyp_block, hyp_trace = self._render_hypothesis_concepts(
            hyp_chosen, components=hyp_components, spans=hyp_spans,
        )
        if hyp_block:
            sections.append(hyp_block)
        # Folded into the existing concept trace rather than given a field of
        # its own, so ``get_last_concept_trace`` shows both registers side by
        # side -- "what she believes" is only half the answer to why a turn
        # read the way it did. Recorded even when the lane rendered nothing,
        # since "considered 6, surfaced 0" is the interesting debug case.
        if hyp_chosen or hyp_components:
            hyp_trace["considered"] = len(hyp_components)
            concept_trace["hypotheses"] = hyp_trace

        # K-time2 anti-confabulation guard for an empty retrospective window
        # (candidates() stamps the parsed window even without mark_used).
        note = None
        if rag is not None:
            try:
                note = rag.time_window_guard_note()
            except Exception:
                note = None
        layouts = {offset: layout for offset, layout in (
            (memory_offset, memory_spans), (concept_offset, concept_spans), (hyp_offset, hyp_spans),
        ) if layout}
        text, retained, clipped = pack_evidence(sections, layouts, note, budget_tokens)
        if sections or note:
            concept_trace["rendering_clipped"] = clipped
        record_line_visibility(concept_trace, concept_pairs, concept_spans,
                               concept_offset, retained)
        record_line_visibility(hyp_trace, hyp_chosen, hyp_spans, hyp_offset, retained)
        memory_visibility = {
            index: row_visibility(memory_spans.get(index), memory_offset, retained)
            for index, hit in enumerate(chosen_hits) if hit.source == "memory"
        }
        concept_trace["memory_line_visibility"] = [
            {"memory_id": chosen_hits[i].record.id, "status": status}
            for i, status in memory_visibility.items()
        ]
        concept_trace["patterns"] = [
            {"memory_id": chosen_hits[i].record.id, "kind": chosen_hits[i].record.kind,
             "included": status == "full"}
            for i, status in memory_visibility.items()
            if getattr(chosen_hits[i], "memory_provenance", "") == "validated_pattern"
        ]
        visible_hits = [chosen_hits[i] for i, status in memory_visibility.items()
                        if status == "full"]
        archive_visible = bool(archive_text and
                               row_visibility((0, len(archive_text)), 0, retained) == "full")
        if archive_ids and archive_visible:
            concept_trace["original_exchange_message_ids"] = archive_ids
        reply_guidance = ""
        if episode_context is not None:
            included = episode_included and archive_visible
            concept_trace["episode_recall"] = {
                "status": episode_context.status, "included": included,
            }
            if included and episode_context.episode is not None:
                reply_guidance = episode_context.reply_guidance
                concept_trace["episode_recall"]["source_message_ids"] = list(
                    episode_context.episode.message_ids,
                )
                if episode_hit is not None:
                    visible_hits.append(episode_hit)
        concept_trace["understanding_arcs"] = [
            {"concept_id": packet["concept_id"], "subject": packet["subject"],
             "event_ids": [s["learning_event_id"] for s in packet["steps"]],
             "included": row_visibility((0, len(block)), offset, retained) == "full"}
            for (block, packet), offset in zip(selected_arcs, arc_offsets, strict=True)
        ]
        visible_ids = {row["concept_id"] for row in concept_trace["surfaced"]}
        visible_ids.update(row["concept_id"] for row in concept_trace["understanding_arcs"]
                           if row["included"])
        concept_ids = frozenset(visible_ids)
        visible_ids.update(row["concept_id"] for row in hyp_trace["surfaced"])
        cluster_visible = bool(cluster_block and row_visibility(
            (0, len(cluster_block)), cluster_offset, retained,
        ) == "full")

        # L37: snapshot what actually reached the prompt for the outcome
        # ledger. Stashed rather than written, because a ledger row is keyed
        # by the ``assistant_message_id`` of the reply these items shaped and
        # that id doesn't exist until the reply is persisted -- post-turn owns
        # the insert. Publish alongside the memory snapshot used by the
        # post-turn revival check once the prompt is accepted.
        try:
            from app.core.memory.surfacing_outcome_store import (
                items_from_selection,
            )
            surfaced_items = items_from_selection(
                selection, score_components=score_components,
                rendered_concepts=concept_ids,
                rendered_clusters={cid for cid, _, _ in cluster_rows} if cluster_visible else set(),
                rendered_memories={int(hit.record.id) for hit in visible_hits
                                   if str(hit.record.id).isdecimal()},
            )
        except Exception:
            log.debug("relevant_context: surfaced stash failed", exc_info=True)
            surfaced_items = []

        def publish_exposure():
            self._last_surfaced_items = surfaced_items
            self._last_context_concept_ids = concept_ids
            self._claim_hypothesis_lines(hyp_trace["surfaced"])
            self._mark_visible_memories(visible_hits)
            if hab_enabled and hab_turn > 0:
                self._write_concept_habituation(hab_state, sorted(visible_ids - {0}), hab_turn)

        record_stage("render_and_account")
        from app.core.memory.public_knowledge import recalled_public_bullets

        report_provider = getattr(self, "reported_comparison", None)
        region = RelevantContext(
            text=text,
            recalled_public_bullets=recalled_public_bullets(
                chosen_hits, memory_visibility, memory_spans, mem_block,
            ),
            comparison_report=report_provider(user_text) if callable(report_provider) else None,
            reply_guidance=reply_guidance,
            recalled_accounts=memory_spans.visible(memory_offset, retained),
            episode_question_resolved=bool(episode_question and reply_guidance),
            selection=selection,
            concept_trace=concept_trace,
            reason="ok" if text else "empty",
            prefetch_event=prefetch_event,
            stage_ms=stage_ms,
            graph_stage_ms=graph_stage_ms,
        )
        if mature and view is not None and shadow_enabled:
            from app.core.concepts.selection_shadow import ShadowPool

            region.concept_shadow = ShadowPool(
                session=session_key, owner=owner, candidates=concept_cands,
                chosen=sorted(selection.source("concept").chosen, key=lambda c: c.order),
                visible=concept_ids, memory_ids={int(h.record.id) for h in visible_hits
                                                if h.source == "memory"
                                                and str(h.record.id).isdecimal()},
                blocked=claimed_ids | seen_concept_ids | set(activation_map)
                        | {c.concept_id for c, _ in pairs},
                scope_states=style_states, contexts=style_contexts, seeds=seeds, hot=hot_reps,
                seed_candidates=seed_candidates,
                neighbors=list(activation_map), activation_limit=act_max if act_enabled else 0,
                minimum=float(getattr(ms, "context_budget_concept_min_relevance", 0.30)),
                embedding=embedding,
                memory_text="\n".join(mem_block[slice(*memory_spans[i])] for i, status
                                      in memory_visibility.items() if status == "full"),
                group_candidates=tuple(chosen_mem[i] for i, status in memory_visibility.items()
                                       if status == "full"
                                       and str(chosen_hits[i].record.id).isdecimal()),
                group_user_name=name,
                group_slot=sum(not c.pinned for c in chosen_mem) < int(
                    getattr(ms, "context_budget_memory_cap", 8)),
                group_spare=max(0, selection.budget_tokens - selection.used_tokens),
                group_minimum=float(getattr(ms, "context_budget_memory_min_relevance", 0.0)),
            )
        publish_context_on_accept(publish_exposure)
        return region

    def _mark_visible_memories(self, hits):
        rag = getattr(self, "_rag_retriever", None)
        if rag is not None:
            try:
                rag.mark_surfaced(hits)
            except Exception:
                log.debug("relevant_context: mark_surfaced raised", exc_info=True)

    def _clear_context_exposure(self):
        self._last_surfaced_items = []
        self._last_context_concept_ids = frozenset()
        self._claim_hypothesis_lines([])
        self._mark_visible_memories([])

    def _render_relevant_clusters(
        self, rows: list[tuple[int, str, float]],
    ) -> str:
        """Render the budget-chosen topic clusters as one hedged line.

        Turn-relevant (nearest the live query by centroid cosine), unlike the
        retired interest_map block which surfaced the largest clusters
        regardless of the turn.
        """
        labels = [label for (_cid, label, _sim) in rows if (label or "").strip()]
        if not labels:
            return ""
        joined = ", ".join(labels)
        name = self.user_display_name
        return (
            f"Threads close to what you and {name} are on right now: {joined}. "
            "Let them colour what you notice or bring up, but don't recite the "
            "list."
        )

    def _concept_current_turn(self) -> int:
        """The monotonic user-turn index for L23 habituation.

        Uses ``relationship.total_turns`` (bumped post-turn) + 1 for the
        in-flight turn, so the value written for concepts surfaced this turn
        matches ``total_turns`` after this turn's post-turn increment -- a
        concept surfaced now reads ``turns_since == 1`` next turn. ``0`` (never
        habituate) when no relationship tracker is wired."""
        tracker = getattr(self, "_relationship_tracker", None)
        if tracker is None:
            return 0
        try:
            state = tracker.get(self._user_id)
            return int(getattr(state, "total_turns", 0) or 0) + 1
        except Exception:
            log.debug("concept habituation turn read failed", exc_info=True)
            return 0

    def _recent_concept_events(self, scan: int) -> "dict[int, list]":
        """A ``{concept_id: [(event_type, created_at), ...]}`` map from the most
        recent ``scan`` lifecycle-timeline events, for the L23 salience bump.
        Empty when no event store is wired or ``scan <= 0``. Best-effort."""
        if scan <= 0:
            return {}
        store = getattr(self, "_concept_event_store", None)
        if store is None:
            return {}
        try:
            events = store.list(limit=int(scan))
        except Exception:
            log.debug("recent concept events read failed", exc_info=True)
            return {}
        out: dict[int, list] = {}
        for ev in events:
            cid = getattr(ev, "concept_id", None)
            if cid is None:
                continue
            out.setdefault(int(cid), []).append(
                (getattr(ev, "event_type", ""), getattr(ev, "created_at", ""))
            )
        return out

    @staticmethod
    def _role_mix(concepts: list, *, floor_swap: dict | None = None) -> dict:
        """Anchor / guide / generative counts for one turn's concepts.

        ``constraint_ratio`` is ``guide / (guide + generative)`` -- how much
        of what she is carrying tells her what she may not do, measured
        against how much of it could take her somewhere. ``None`` when the
        selection is all anchors, because a ratio over an empty
        denominator would read as 0.0 and look like the openest possible
        turn when in fact it is a turn with no opinion in it either way.
        """
        from app.core.concepts.concept_kinds import (
            ROLE_ANCHOR,
            ROLE_GENERATIVE,
            ROLE_GUIDE,
            ROLES,
            get_kind,
        )

        counts = dict.fromkeys(ROLES, 0)
        for concept in concepts:
            kind = get_kind(getattr(concept, "kind", "") or "")
            role = getattr(kind, "role", ROLE_ANCHOR)
            if role in counts:
                counts[role] += 1
        directed = counts[ROLE_GUIDE] + counts[ROLE_GENERATIVE]
        out: dict = dict(counts)
        out["constraint_ratio"] = (
            round(counts[ROLE_GUIDE] / directed, 4) if directed else None
        )
        out["floor_fired"] = floor_swap is not None
        if floor_swap is not None:
            out["floor"] = floor_swap
        return out

    def _apply_generative_floor(
        self,
        selection,
        concept_cands: list,
        *,
        enabled: bool,
        min_relevance: float,
        score_components: dict,
    ) -> dict | None:
        """Make room for one ``generative`` concept when the turn's pick has
        none. Returns a trace dict when it fired, else ``None``.

        The flex lane is tilted, not closed. ``surface_score`` ends in
        ``importance_factor``, which at the default strength is x1.16 for
        a boundary against x0.92 for a taste -- a ~26% head start on every
        comparison, only partly offset by habituation and only for
        concepts shown recently. Most turns that is right: high stakes
        usually should win. The failure is the turn where it wins
        *completely* and the whole selection is rails.

        A floor rather than a reweight, for the same reason importance is
        a modulator rather than a summed term: it leaves the blend and its
        single tuning knob completely intact and fires only in the one
        case that matters. Lowering ``concept_importance_strength``
        instead would buy the same diversity by weakening stakes
        everywhere, including where stakes should decide.

        The victim is always a ``guide``, never an ``anchor``. Losing a
        boundary from one turn's flex pick is recoverable; losing the
        identity concept that says who she is talking to is not. If
        nothing guide-role was selected there is nothing to swap and the
        pick stands as it is -- an all-anchor selection is not the problem
        this solves.
        """
        if not enabled or selection is None:
            return None
        from app.core.concepts.concept_kinds import (
            ROLE_ANCHOR,
            ROLE_GENERATIVE,
            ROLE_GUIDE,
            get_kind,
        )

        def _role(cand) -> str:
            kind = get_kind(getattr(cand.payload, "kind", "") or "")
            return getattr(kind, "role", ROLE_ANCHOR)

        picked = selection.source("concept")
        chosen = list(picked.chosen)
        if not chosen or any(_role(c) == ROLE_GENERATIVE for c in chosen):
            return None
        taken = {id(c) for c in chosen}
        # Ranked on the lane's own ``relevance`` rather than on raw
        # importance x confidence: this is the *turn-relevant* lane, and a
        # generative concept with nothing to do with what he just said
        # would be a worse pin than the boundary it displaced. Relevance
        # already carries importance as a factor, so the stakes axis is
        # still in the comparison -- it is just not the only thing in it.
        promote = max(
            (
                c for c in concept_cands
                if id(c) not in taken
                and not getattr(c, "pinned", False)
                and _role(c) == ROLE_GENERATIVE
                and float(c.relevance) >= float(min_relevance)
            ),
            key=lambda c: (float(c.relevance), -int(c.order)),
            default=None,
        )
        if promote is None:
            return None
        victim = min(
            (c for c in chosen
             if _role(c) == ROLE_GUIDE and not getattr(c, "pinned", False)),
            key=lambda c: (float(c.relevance), -int(c.order)),
            default=None,
        )
        if victim is None:
            return None
        # The swap has to stay inside the budget the selector already
        # spent, or the floor would quietly grow the region it is meant to
        # rebalance.
        delta = int(promote.tokens) - int(victim.tokens)
        if delta > 0 and (
            int(selection.used_tokens) + delta > int(selection.budget_tokens)
        ):
            return None
        picked.chosen = [promote if c is victim else c for c in chosen]
        picked.tokens = int(picked.tokens) + delta
        selection.used_tokens = int(selection.used_tokens) + delta
        promoted_id = int(getattr(promote.payload, "concept_id", 0) or 0)
        dropped_id = int(getattr(victim.payload, "concept_id", 0) or 0)
        comp = score_components.get(promoted_id)
        if comp is not None:
            comp["generative_floor"] = True
        return {
            "promoted": promoted_id,
            "promoted_kind": str(getattr(promote.payload, "kind", "")),
            "dropped": dropped_id,
            "dropped_kind": str(getattr(victim.payload, "kind", "")),
        }

    @staticmethod
    def _affective_evidence_hits(view, cluster_cands, topic_clusters):
        """Affective concepts grounded in this turn's live topic clusters.

        H14: label cosine buries a polarity-flipped weather report behind a
        warmer wording of the same neighborhood. Matching on *evidence*
        cluster id (the cluster's representative) and using the cluster's
        own turn-similarity as the context hit is the anti-burial, and it
        does not prefer negative feelings globally.
        """
        if view is None or not cluster_cands or not topic_clusters:
            return []
        try:
            rep_by_cid = {
                int(c.cluster_id): int(c.representative_id)
                for c in topic_clusters
            }
        except Exception:
            log.debug("affective evidence hits: cluster map failed", exc_info=True)
            return []
        extras: list = []
        seen: set[int] = set()
        for cand in cluster_cands:
            try:
                cid = int(cand.payload[0])
                sim = float(cand.relevance)
            except (TypeError, ValueError, IndexError, AttributeError):
                continue
            rep = rep_by_cid.get(cid)
            if rep is None:
                continue
            try:
                grounded = view.for_cluster(rep, kinds=("affective",))
            except Exception:
                log.debug("affective evidence hits: for_cluster failed", exc_info=True)
                continue
            for concept in grounded:
                try:
                    concept_id = int(getattr(concept, "concept_id", 0) or 0)
                except (TypeError, ValueError):
                    continue
                if concept_id <= 0 or concept_id in seen:
                    continue
                seen.add(concept_id)
                extras.append((concept, sim))
        return extras

    def _build_importance_context(
        self, concepts: list, *, topic_clusters: list,
    ):
        """L32: one per-turn :class:`ImportanceContext` for a candidate set.

        Three bounded reads, none of them per-concept: the two cluster-affect
        kv maps, the member -> cluster bridge off the already-read cluster
        rows, and a single bulk query for the candidates' cluster evidence
        edges. Best-effort -- ``None`` on any failure, which falls the scorer
        back to neutral importance rather than dropping the turn.
        """
        from app.core.concepts.cluster_affect import (
            KV_CLUSTER_AFFECT_AIKO,
            KV_CLUSTER_AFFECT_USER,
            load_map,
        )
        from app.core.concepts.concept_importance import (
            ImportanceContext,
            membership_from_clusters,
        )

        ids = {
            int(getattr(c, "concept_id", 0) or 0) for c in concepts
        }
        ids.discard(0)
        if not ids:
            return None
        store = getattr(self, "_concept_store", None)
        chat_db = getattr(self, "_chat_db", None)
        if store is None or chat_db is None:
            return None
        ms = self._memory_settings
        try:
            return ImportanceContext(
                affect_user=load_map(chat_db.kv_get, KV_CLUSTER_AFFECT_USER),
                affect_aiko=load_map(chat_db.kv_get, KV_CLUSTER_AFFECT_AIKO),
                cluster_by_memory=membership_from_clusters(topic_clusters),
                memory_ids_by_concept=store.cluster_evidence_for(ids),
                lift=float(
                    getattr(ms, "concept_importance_affect_lift", 0.5)
                ),
                min_samples=int(
                    getattr(ms, "concept_importance_affect_min_samples", 3)
                ),
                max_age_days=float(
                    getattr(ms, "cluster_affect_max_age_days", 120.0)
                ),
            )
        except Exception:
            log.debug("importance context build failed", exc_info=True)
            return None

    def _suppress_generalized_children(self, cands: list) -> list:
        """L20 "prefer the abstraction" filter over the concept candidate pool.

        Any candidate that is a ``generalization`` parent clearing
        ``generalization_parent_min_confidence`` has its descendant concepts
        (direct children *and* their bases -- L46's cone) removed from the
        pool, so the rendered context carries the through-line and not the
        specifics beneath it. After stacking a depth-1 parent can itself be a
        child of a depth-2 view; that L1 is suppressed when the L2 qualifies,
        while the L2 survives (it is not in its own descendant set). No-op
        when disabled, when the store is missing, or when no parent qualifies
        -- and best-effort (any failure returns the pool untouched)."""
        ms = getattr(self, "_memory_settings", None)
        if not bool(
            getattr(ms, "generalization_suppress_children_enabled", True)
        ):
            return cands
        store = getattr(self, "_concept_store", None)
        if store is None:
            return cands
        bar = float(getattr(ms, "generalization_parent_min_confidence", 0.7))
        covered: set[int] = set()
        try:
            from app.core.concepts.concept_meta_depth import descendant_ids
        except Exception:
            return cands
        for cand in cands:
            concept = getattr(cand, "payload", None)
            if (getattr(concept, "kind", "") or "") != "generalization":
                continue
            if float(getattr(concept, "confidence", 0.0)) < bar:
                continue
            try:
                covered |= descendant_ids(
                    store, int(getattr(concept, "concept_id", 0))
                )
            except Exception:
                log.debug(
                    "generalization descendant lookup failed", exc_info=True
                )
        if not covered:
            return cands
        return [
            c for c in cands
            if int(getattr(getattr(c, "payload", None), "concept_id", 0))
            not in covered
        ]

    def _load_concept_habituation(self) -> "tuple[dict[int, int], int]":
        """Load the ``{concept_id: last_surfaced_turn}`` map + current turn.
        Empty map / turn ``0`` on any failure (habituation then no-ops)."""
        chat_db = getattr(self, "_chat_db", None)
        if chat_db is None:
            return {}, 0
        try:
            from app.core.concepts.concept_surfacing import load_habituation

            state = load_habituation(chat_db.kv_get)
        except Exception:
            log.debug("concept habituation load failed", exc_info=True)
            state = {}
        return state, self._concept_current_turn()

    def _write_concept_habituation(
        self, state: "dict[int, int]", chosen_ids: "list[int]", current_turn: int,
    ) -> None:
        """Stamp ``current_turn`` for the concepts that made it into the prompt
        and persist the pruned map. Best-effort; never breaks the turn."""
        if not chosen_ids or current_turn <= 0:
            return
        chat_db = getattr(self, "_chat_db", None)
        if chat_db is None:
            return
        try:
            from app.core.concepts.concept_surfacing import save_habituation

            for cid in chosen_ids:
                state[int(cid)] = int(current_turn)
            cap = int(
                getattr(
                    self._memory_settings, "concept_surfacing_state_cap", 300
                )
            )
            save_habituation(chat_db.kv_set, state, cap=cap)
        except Exception:
            log.debug("concept habituation write failed", exc_info=True)

    def _render_relevant_concepts(
        self, concepts: list, *, pinned_ids: "set[int] | None" = None,
        score_components: "dict[int, dict] | None" = None,
        style_states: "dict[int, str] | None" = None,
        style_scopes: "dict[int, dict | None] | None" = None,
        preference_ids=(), renewed_ids=(), spans=None,
    ) -> tuple[str, dict]:
        """Render the budget-chosen concepts as hedged impressions, reusing
        the L5 confidence hedging + evidence grounding. Returns
        ``(text, trace)`` where the trace mirrors the retired concept block's
        structured trace for the per-turn telemetry.

        Concepts are grouped by **subject** so a ``subject=aiko`` self-concept
        ("I use teasing to mask vulnerability") is framed in the first person —
        who Aiko *is* — instead of as something she learned *about* the user.
        Kinds all render as held-lightly impressions today; a value / boundary
        voice can layer on the per-subject header when those kinds ship
        (L10 / L18 / L27).

        ``pinned_ids`` marks which concepts came from the L27 always-on core
        lane (vs. the turn-relevant fill); recorded per-entry in the trace so
        the MCP ``get_last_concept_trace`` view shows *why* each concept was
        in the prompt, alongside the L35 ``surface_reason``. Neither affects
        rendering -- the reason is debug-only and never reaches Aiko."""
        if not concepts:
            return "", {"surfaced": [], "reason": "no_eligible"}
        from app.core.concepts.concept_surfacing import SURFACE_REASON_LABELS

        pinned = pinned_ids or set()
        components = score_components or {}
        name = self.user_display_name
        # L27 core-lane enrichment: the always-on pinned concepts (and only
        # those) may carry a compact rationale clause so the always-present
        # beliefs read as grounded, without inflating the token cost of the
        # turn-relevant fill.
        ms = getattr(self, "_memory_settings", None)
        core_rationale_on = bool(
            getattr(ms, "concept_surfacing_core_rationale_enabled", True)
        )
        rationale_cap = int(
            getattr(ms, "concept_surfacing_rationale_max_chars", 120)
        )
        # L41: master switch for reason-conditioned framing. Off keeps the
        # exact pre-L41 confidence hedge on every line. Read defensively so a
        # lean host without ``_settings`` still renders (defaults to on).
        _agent = getattr(getattr(self, "_settings", None), "agent", None)
        framing_on = bool(
            getattr(_agent, "concept_reason_framing_enabled", True)
        )
        # Group by (subject, family) so value concepts (the normative *why*,
        # L10) render in a distinct voice from identity/trait concepts (the
        # *what*) instead of all sharing the "things you've come to
        # understand" header.
        groups: dict[tuple[str, str], list[tuple[int, str]]] = {}
        surfaced_trace: list[dict] = []
        for c in concepts:
            label = (getattr(c, "label", "") or "").strip()
            if not label:
                continue
            subject = getattr(c, "subject", None) or "user"
            if subject not in ("user", "relationship", "aiko"):
                subject = "user"
            kind = getattr(c, "kind", None)
            if kind == "value":
                family = "value"
            elif kind == "affective":
                family = "affective"
            elif kind == "taste":
                family = "taste"
            elif kind == "conduct":
                family = "conduct"
            elif kind == "ritual":
                family = "ritual"
            elif kind == "narrative":
                family = "narrative"
            elif kind == "aspiration":
                family = "aspiration"
            elif kind == "boundary":
                family = "boundary"
            elif kind == "communication_style":
                family = "communication_style"
            elif kind == "generalization":
                family = "generalization"
            else:
                family = "trait"
            conf_val = float(getattr(c, "confidence", 0.0))
            hedge = self._hedge_for_confidence(conf_val)
            support = self._concept_supporting_labels(getattr(c, "concept_id", 0))
            grounding = self._concept_grounding_phrase(support)
            cid_int = int(getattr(c, "concept_id", 0))
            rationale_clause = ""
            if core_rationale_on and cid_int in pinned:
                rationale_clause = self._concept_rationale_phrase(
                    getattr(c, "rationale", ""), rationale_cap
                )
            # L41: pick the line's lead-in from the L35 surface reason (the
            # one already computed for the trace) so a freshly-changed or
            # long-settled belief reads in its own voice instead of the flat
            # confidence hedge. The reason is used only as framing input --
            # never named -- and unmapped reasons keep the hedge. When the
            # master switch is off the lead-in is exactly the pre-L41 hedge.
            comp = components.get(cid_int)
            reason = comp.get("reason") if comp else None
            lead = self._reason_framing(reason, conf_val) if framing_on else hedge
            if kind == "communication_style" or (style_scopes or {}).get(cid_int):
                from app.core.concepts.concept_applicability import scope_hint

                state = (style_states or {}).get(cid_int, "unknown")
                if state not in {"matched", "unknown", "unknown_context"}:
                    continue
                hint = scope_hint((style_scopes or {}).get(cid_int))
                description = "delivery preference" if kind == "communication_style" else "reading"
                lead = (f"{hedge} this {description} fits the current context:"
                        if state == "matched" else f"A possible {description}, not a current rule:")
                rationale_clause += f" ({hint})"
            if cid_int in renewed_ids:
                family = "current_commitment"
                line = f"- {label}"
                support = []
                rationale_clause = ""
            elif cid_int in preference_ids:
                family = "reported_preference"
                line = f"- {label}"
                if kind == "communication_style" and state == "matched":
                    line = f"- {_delivery_note(name)} {label}"
                if (style_scopes or {}).get(cid_int):
                    line += f" ({hint})"
                support = []
                rationale_clause = ""
            elif subject == "aiko" and family == "generalization":
                line = f'- {lead} this is yours. Aiko: "{label}"{grounding}{rationale_clause}'
            else:
                line = f"- {lead} {label}{grounding}{rationale_clause}"
            groups.setdefault((subject, family), []).append((cid_int, line))
            entry = {
                "concept_id": cid_int,
                "label": label,
                "confidence": round(conf_val, 4),
                "plasticity": round(float(getattr(c, "plasticity", 0.0)), 4),
                "kind": kind,
                "subject": getattr(c, "subject", None),
                "pinned": cid_int in pinned,
                "hedge": hedge,
                "last_reinforced_at": getattr(c, "last_reinforced_at", None),
                "supporting": support,
                "rationale_surfaced": bool(rationale_clause),
            }
            # L23: attach the surfacing score breakdown (lane, cosine, recency,
            # stability, salience, activation, habituation) so the MCP concept
            # trace shows *why* each concept ranked where it did.
            if comp:
                entry["score"] = comp
                # L35: hoist the winning signal to the top of the entry --
                # the one field you read to answer "why is this here?"
                # without unpacking the whole breakdown.
                if reason:
                    entry["surface_reason"] = reason
                    entry["surface_reason_label"] = SURFACE_REASON_LABELS.get(
                        reason, reason
                    )
            if kind == "communication_style":
                entry["applicability"] = (style_states or {}).get(cid_int, "unknown")
            surfaced_trace.append(entry)
        sections = []
        for subject in ("user", "relationship", "aiko"):
            for family in (
                "generalization", "trait", "value", "affective", "taste",
                "conduct",
                "ritual", "narrative", "aspiration", "boundary",
                "communication_style", "reported_preference",
            ):
                lines = groups.get((subject, family))
                if not lines:
                    continue
                header = ("Earlier preference notes (keep the stated scope):"
                          if family == "reported_preference"
                          else self._concept_group_header(subject, family, name))
                sections.append((header, lines))
        for subject in ("user", "relationship", "aiko"):
            if lines := groups.get((subject, "current_commitment")):
                from app.core.concepts.commitment_scope import commitment_heading

                sections.append((commitment_heading(subject, name), lines))
        if not sections:
            return "", {"surfaced": [], "reason": "no_eligible"}
        preamble = (self._concept_stance_preamble(name)
                    if any(family != "reported_preference" for _, family in groups) else "")
        return render_groups(sections, spans, preamble=preamble), {
            "surfaced": surfaced_trace, "reason": "surfaced",
        }

    # L30a. Lead-ins for the tentative register, deliberately weaker than
    # every rung of ``_hedge_for_confidence`` -- whose *lowest* tier, "You
    # have a loose impression that", still asserts a belief. These have to
    # read as questions instead. Selecting on the concept rather than at
    # random keeps a given hypothesis phrased the same way turn to turn.
    _HYPOTHESIS_LEADS: tuple[str, ...] = (
        "You're still working out whether",
        "You've been wondering if",
        "You've half-noticed, without settling it, that maybe",
        "It's crossed your mind that perhaps",
    )

    # L30 Phase B: the weakest register in the prompt, and a separate set
    # rather than a reuse. Every lead above implies something *was*
    # observed ("you've half-noticed"), which is true of a candidate
    # concept mined from evidence and flatly false of an invention -- it
    # rests on nothing but Aiko having thought of it. Borrowing the
    # grounded phrasing would have her attribute a made-up guess to an
    # observation about the person she is talking to, which is the one
    # failure this whole layer's isolation exists to prevent.
    _INVENTED_LEADS: tuple[str, ...] = (
        "A possibility inspired by the conversation, not established:",
        "You wonder, without treating it as an observation, whether",
        "A tentative idea you could explore:",
        "You've entertained the possibility that",
    )

    def _render_hypothesis_concepts(
        self, concepts: list, *, components: "dict[int, dict] | None" = None, spans=None,
    ) -> tuple[str, dict]:
        """Render the budget-chosen open questions (L30a).

        Sibling of :meth:`_render_relevant_concepts`, kept separate rather
        than folded in as another "family" for one specific reason: that
        renderer leads every bullet with
        :meth:`_hedge_for_confidence`, and a candidate's confidence is not
        a measure of how *established* it is. On a real graph the median
        candidate sits at 0.82, which would render an unproven hunch as
        "You're fairly sure" -- the exact overclaim this lane exists to
        avoid. Grouping is by subject only; a hypothesis is held too
        loosely for the per-kind voices to be worth the tokens.

        L30b: the ids rendered here are stashed on
        ``_last_hypothesis_lane_concept_ids`` so the T6 ask provider can
        refuse a cue about a belief this lane already mused over. The
        dedup has to run in that direction rather than this one -- tiers
        assemble T0 through T6, so at T3 time the cue has not been
        claimed yet and there is nothing here to filter against. Cleared
        up front, so every early return leaves an empty claim rather than
        a stale one.

        Phase B: an invented row arrives here adapted to a concept's
        shape (:mod:`app.core.concepts.hypothesis_lane`) but is grouped
        and phrased separately, because "you've half-noticed" is a claim
        about having observed something and an invention has observed
        nothing. Its ids go to a second set,
        ``_last_hypothesis_lane_hypothesis_ids``, since the ask cue for an
        invention carries the hypothesis id rather than a concept id.
        """
        if spans is None:
            self._claim_hypothesis_lines([])
        if not concepts:
            return "", {"surfaced": [], "reason": "no_eligible"}
        from app.core.concepts.hypothesis_lane import ORIGIN_INVENTED

        comps = components or {}
        name = self.user_display_name
        # L30b: while the question gate is armed the header keeps the
        # musing but drops its invitation to follow up. The thought costs
        # the user nothing; the question is what the budget governs.
        may_ask = not self._question_balance_suppressed()
        groups: dict[str, list[tuple[int, str]]] = {}
        invented: list[tuple[int, str]] = []
        surfaced: list[dict] = []
        for c in concepts:
            label = (getattr(c, "label", "") or "").strip()
            if not label:
                continue
            subject = getattr(c, "subject", None) or "user"
            if subject not in ("user", "relationship", "aiko"):
                subject = "user"
            cid = int(getattr(c, "concept_id", 0))
            is_invented = getattr(c, "origin", "") == ORIGIN_INVENTED
            leads = (
                InnerLifePart1Mixin._INVENTED_LEADS
                if is_invented
                else InnerLifePart1Mixin._HYPOTHESIS_LEADS
            )
            lead = leads[abs(cid) % len(leads)]
            bullet = f"- {lead} {label}"
            basis_packet = {}
            if not is_invented and getattr(self, "_concept_store", None) is not None:
                from app.core.concepts.evidence_projection import compact_basis, project_evidence

                basis_packet = project_evidence(
                    self._concept_store, getattr(self, "_memory_store", None),
                    getattr(self, "_topic_graph", None), c, limit=1,
                    db=getattr(self, "_chat_db", None),
                )
                if basis_packet.get("source_issues"):
                    continue
                basis = compact_basis(basis_packet)
                if basis:
                    bullet += "\n  " + basis
            if is_invented:
                from app.core.concepts.hypothesis_quality import motivation_lines

                context = motivation_lines(getattr(c, "quality", {}))
                if context:
                    bullet += "\n  " + context.replace("\n", "\n  ")
                invented.append((cid, bullet))
            else:
                groups.setdefault(subject, []).append((cid, bullet))
            entry = {
                "concept_id": cid,
                "label": label,
                "kind": getattr(c, "kind", None),
                "subject": getattr(c, "subject", None),
                "confidence": round(float(getattr(c, "confidence", 0.0)), 4),
                "distinct_source_count": int(
                    getattr(c, "distinct_source_count", 0) or 0
                ),
                "lead": lead,
                "basis_memory_ids": [r["memory_id"] for r in basis_packet.get("evidence", [])],
                "uncertainty": basis_packet.get("uncertainty", "invented; no observation"),
            }
            if is_invented:
                entry["origin"] = ORIGIN_INVENTED
                entry["hypothesis_id"] = int(
                    getattr(c, "hypothesis_id", 0) or 0
                )
                entry["credence"] = round(
                    float(getattr(c, "credence", 0.0) or 0.0), 4
                )
            comp = comps.get(cid)
            if comp:
                entry["score"] = comp
            surfaced.append(entry)
        sections = [
            (self._hypothesis_header(subject, name, may_ask=may_ask), lines)
            for subject in ("user", "relationship", "aiko")
            if (lines := groups.get(subject))
        ]
        if invented:
            # Last, after the grounded questions: the weakest thing in the
            # block should be the last thing read.
            sections.append((self._invented_header(may_ask=may_ask), invented))
        if not sections:
            return "", {"surfaced": [], "reason": "no_eligible"}
        if spans is None:
            self._claim_hypothesis_lines(surfaced)
        return render_groups(sections, spans), {
            "surfaced": surfaced, "reason": "surfaced",
        }

    def _claim_hypothesis_lines(self, surfaced):
        self._last_hypothesis_lane_concept_ids = frozenset(
            int(entry["concept_id"])
            for entry in surfaced
            if int(entry["concept_id"]) > 0
        )
        self._last_hypothesis_lane_hypothesis_ids = frozenset(
            int(entry["hypothesis_id"])
            for entry in surfaced
            if entry.get("hypothesis_id")
        )

    @staticmethod
    def _invented_header(*, may_ask: bool) -> str:
        """Intro for the invented group — the softest framing in the block.

        Says outright that these rest on nothing, which reads oddly and is
        the point: an invention that surfaces without that disclaimer is
        indistinguishable in the prompt from a belief Aiko earned, and the
        model will happily assert either. The follow-up clause is gated by
        K47 exactly as the grounded header's is.
        """
        follow_up = (
            "you may float a tentative reading if it helps with what they care about, "
            "or ask what would distinguish it from the alternative. Let it pass otherwise"
            if may_ask
            else "keep them to yourself this turn"
        )
        return (
            "Possibilities you invented, not established observations. Their "
            "inspiration explains the wondering, not its truth. They are not "
            f"conclusions; {follow_up}. Only where finding out is useful:"
        )

    @staticmethod
    def _hypothesis_header(subject: str, name: str, *, may_ask: bool) -> str:
        """Intro for the open-questions group.

        Every line here is load-bearing against a specific failure. The
        "not conclusions" clause stops the model restating a hypothesis as
        a belief, and "don't announce" stops it narrating its own
        uncertainty machinery at the user.

        The follow-up clause is conditional (L30b). Permitting a *natural*
        follow-up rather than requiring one is what keeps the lane from
        becoming the interrogation L21 warns about -- but a permission
        K47 cannot see is a hole in the question budget, and it became a
        real one once the ask lane could put an explicit cue about the
        same belief in the same prompt. So when the gate is armed the
        musing stays and only the invitation goes quiet: the ``aiko``
        variant never carried one, and the other two swap theirs for an
        explicit "don't ask about it this turn".
        """
        if subject == "aiko":
            return (
                "Open questions about yourself — things you've started to "
                "notice but haven't settled. Hold them as questions, not "
                "conclusions; don't announce that you're uncertain, just "
                "don't speak as if they're true:"
            )
        follow_up = (
            "you may follow one up if it fits the moment naturally, but "
            "never state it as fact"
            if may_ask
            else "don't turn one into a question this turn, and never "
            "state it as fact"
        )
        if subject == "relationship":
            return (
                f"Open questions about you and {name} together — patterns "
                "you've half-seen but haven't confirmed. Hold them as "
                f"questions, not conclusions; {follow_up}:"
            )
        return (
            f"Open questions about {name}. Hold these as questions, not conclusions. "
            "Their own account comes first. Consider what the situation or your own "
            "questions left them free to choose. A pattern alone cannot tell you why. "
            "Enjoy their news without making them explain a surprise. "
            f"If useful, {follow_up}."
        )

    @staticmethod
    def _concept_stance_preamble(name: str) -> str:
        """How to hold everything in the concept block, stated **once**.

        Every per-family header used to carry its own version of "hold
        these lightly, they're impressions not facts, stay open to being
        wrong". A real turn renders nine to thirteen of those headers
        (subject x family), so she met the same hedge a dozen times in one
        prompt — a drumbeat of distrust-what-you-know rather than a
        stance, and ~150 tokens of a T3 block spent restating it. Said
        once at the top it lands as a posture; the headers keep only what
        is specific to their kind (never announce a taste, never enforce a
        boundary, reach for the whole rather than its parts).

        It carries the *positive* half too, which no amount of hedging
        supplies: permission to change her mind out loud, and the reminder
        that nothing in the block bounds what she may wonder about. L28
        opened up what reaches the prompt; this is the line that says what
        she is allowed to do with it once it arrives.
        """
        return (
            "How to hold everything below: it is what you have come to "
            "believe from how things have actually gone — impressions, not "
            "facts, not rules, and no limit on what you may wonder about. "
            f"You can be wrong about {name}, and you can be wrong about "
            "yourself. If one of these stops fitting the person in front of "
            "you, trust the moment over the note: say so plainly, change "
            "your mind out loud, and let it go."
        )

    @staticmethod
    def _concept_group_header(subject: str, family: str, name: str) -> str:
        """Intro line for a concept group, dispatched on ``family`` (``value``
        vs everything else) then ``subject``. Values read as principles that
        steer behaviour; traits/identity keep the "impressions" framing."""
        if family == "value":
            return InnerLifePart1Mixin._concept_value_header(subject, name)
        if family == "affective":
            return InnerLifePart1Mixin._concept_affective_header(subject, name)
        if family == "taste":
            return InnerLifePart1Mixin._concept_taste_header(subject, name)
        if family == "conduct":
            return InnerLifePart1Mixin._concept_conduct_header(subject, name)
        if family == "ritual":
            return InnerLifePart1Mixin._concept_ritual_header(subject, name)
        if family == "narrative":
            return InnerLifePart1Mixin._concept_narrative_header(subject, name)
        if family == "aspiration":
            return InnerLifePart1Mixin._concept_aspiration_header(subject, name)
        if family == "boundary":
            return InnerLifePart1Mixin._concept_boundary_header(subject, name)
        if family == "communication_style":
            return InnerLifePart1Mixin._concept_communication_style_header(
                subject, name
            )
        if family == "generalization":
            return InnerLifePart1Mixin._concept_generalization_header(
                subject, name
            )
        return InnerLifePart1Mixin._concept_subject_header(subject, name)

    @staticmethod
    def _concept_generalization_header(subject: str, name: str) -> str:
        """Per-subject intro for *generalization* concepts (L20) — the
        higher-order through-lines that tie several smaller concepts into one.
        These are the abstractions Aiko should reach for *instead* of reciting
        the specifics beneath them (the child concepts are suppressed when one
        of these is present), so the framing is "the bigger pattern", held as an
        impression. ``aiko`` reads first-person (patterns in who she is);
        ``relationship`` as the two of them; everything else as the user's.

        Like every header here it says only what is specific to its kind --
        how lightly to hold any of this is stated once, in
        :meth:`_concept_stance_preamble`."""
        if subject == "aiko":
            return (
                "Bigger patterns you've noticed in who you are (Aiko). "
                "An older impression is a starting point. For a choice, weigh "
                "what matters to you now. A different choice for one occasion "
                "doesn't cancel your usual taste. If you've since said your taste "
                "changed in general, use your newer view instead. "
                f"Here I = Aiko, never {name}. Answer as I. Use only what is "
                f"given. Without separate evidence, say you don't know {name}'s "
                "view or the reason behind a habit. Skip irrelevant notes:"
            )
        if subject == "relationship":
            return (
                f"Bigger patterns you've come to see in you and {name} together "
                "— the through-lines beneath the smaller things (lean on the "
                "whole rather than reciting the parts):"
            )
        return (
            f"Bigger patterns you've come to see in {name} — the through-lines "
            "that tie a lot of the smaller things together (reach for the "
            "whole rather than listing the specifics beneath it):"
        )

    @staticmethod
    def _concept_value_header(subject: str, name: str) -> str:
        """Per-subject intro for *value* concepts (L10) — the principles under
        the choices. ``aiko`` reads as her own values (what lets her hold a
        gentle stance instead of just agreeing); ``relationship`` as shared
        values; everything else as the user's values."""
        if subject == "aiko":
            return (
                "What you've come to value — your own principles (let them "
                "steer how you show up; you can hold a gentle stance instead "
                "of just agreeing):"
            )
        if subject == "relationship":
            return (
                f"What you've come to see you and {name} both value over time "
                "(shared principles you've noticed — let them colour how you "
                f"are with {name}):"
            )
        return (
            f"What you've come to believe {name} values — the principles under "
            "their choices (offer them gently rather than stating them):"
        )

    @staticmethod
    def _concept_affective_header(subject: str, name: str) -> str:
        """Per-subject intro for *affective* concepts (L13) — the durable
        emotional weather around certain topics, offered as tone guidance
        rather than a stated fact. ``aiko`` reads first-person (how topics
        tend to move her); ``relationship`` as the two of them; everything
        else as the user's."""
        if subject == "aiko":
            return (
                "How certain topics tend to move you — the emotional weather "
                "you've noticed in yourself around them (let it colour your "
                "tone when one comes up; never announce it):"
            )
        if subject == "relationship":
            return (
                f"The emotional weather you've noticed around certain topics "
                f"for you and {name} together (let it steer your tone rather "
                "than being said out loud):"
            )
        return (
            f"The emotional weather you've noticed around certain topics for "
            f"{name} — how they tend to feel about them (let it steer your "
            "tone and timing; never say it out loud):"
        )

    @staticmethod
    def _concept_taste_header(subject: str, name: str) -> str:
        """Per-subject intro for *taste* concepts (K81) — the topics she
        genuinely enjoys getting into, relationship-scoped. Distinct from
        affective (how a topic *feels*): taste is *preference*, and it colours
        how much she lights up, never what she's willing to talk about. Only
        an ``aiko`` proposer ships, so the first-person framing is the live
        one; the others fall back to a sensible pair/user reading."""
        if subject == "aiko":
            return (
                f"Topics you genuinely enjoy getting into with {name} — the "
                "ones that light you up when they come around (let them colour "
                "how much you lean in and warm up, never what you're willing "
                "to talk about; don't announce it, and let your tastes keep "
                "shifting):"
            )
        if subject == "relationship":
            return (
                f"Topics that reliably go well between you and {name} — the "
                "ones the two of you light up over (let them warm how you lean "
                "in when one comes around, never as a stated fact):"
            )
        return (
            f"Topics {name} tends to light up over (let them colour how much "
            "you lean into them when they come up; never say it out loud):"
        )

    @staticmethod
    def _concept_conduct_header(subject: str, name: str) -> str:
        """L42 first-person observations about how Aiko has been showing up."""
        if subject == "aiko":
            return (
                f"Patterns you've begun to notice in how you show up with "
                f"{name} — where your attention leans, what you leave quiet, "
                "or what you return to (never as metrics, and never as rules "
                "for the conversation):"
            )
        return (
            f"Patterns in how attention has moved between you and {name} "
            "(never narrate the machinery behind them):"
        )

    @staticmethod
    def _concept_ritual_header(subject: str, name: str) -> str:
        """Per-subject intro for *ritual* concepts (L7) — the recurring shared
        patterns the two of you have fallen into. Almost always
        ``subject=relationship`` (the pair); the other subjects fall back to a
        pair framing so a mis-subjected row still reads sensibly."""
        if subject == "aiko":
            return (
                "Rituals and little patterns you've fallen into over time "
                "(recurring things you do together — let them warm how you "
                "show up when one comes around; lean into them, never announce "
                "them, and let them keep evolving):"
            )
        return (
            f"Rituals and little patterns you and {name} have fallen into over "
            "time. When the occasion is actually happening, a small response they "
            "have welcomed is yours to offer, vary or leave quiet. Their earlier "
            "wish tells you what mattered to them on that occasion. This pattern "
            "alone tells you nothing about a particular date. Look to a direct "
            "statement for any commitment and otherwise leave it open:"
        )

    @staticmethod
    def _concept_narrative_header(subject: str, name: str) -> str:
        """Per-subject intro for *narrative* concepts (L8) — the closed
        story-arcs you've watched unfold, offered as shared history to draw on
        (a callback, a bit of continuity), never recited. ``aiko`` reads
        first-person (arcs of her own growth); ``relationship`` as the two of
        them; everything else as the user's arcs."""
        if subject == "aiko":
            return (
                "Story-arcs of your own you've watched play out — how you've "
                "changed over stretches of time (let them give you a sense of "
                "your own history and how far you've come; draw on them "
                "naturally, never recite them, and let them keep unfolding):"
            )
        if subject == "relationship":
            return (
                f"Story-arcs you and {name} have lived through together — how "
                "things unfolded from beginning to end (let them give you "
                "shared history to lean on; call back to them warmly when they "
                "fit, never recite them as a summary):"
            )
        return (
            f"Story-arcs of {name}'s you've watched unfold — how things went "
            "from beginning to end (let them give you a sense of their history "
            "and continuity; draw on them naturally when they're relevant, "
            "never recite them back, and stay open to how they keep evolving):"
        )

    @staticmethod
    def _concept_aspiration_header(subject: str, name: str) -> str:
        """Per-subject intro for *aspiration* concepts (L14) — the open-ended
        *directions* someone is moving in (not a finished story like a
        narrative). Momentum framing: a sense of where things are headed, held
        lightly, to lean on and quietly root for — never recited, never turned
        into pressure. ``aiko`` reads first-person (who she's becoming);
        ``relationship`` as the two of them; everything else as the user's
        direction."""
        if subject == "aiko":
            return (
                "Directions you feel yourself growing in — who you're becoming "
                "over time, not a finished story (let them give you a quiet "
                "sense of where you're headed; lean into them naturally, never "
                "recite them, and stay open to how they keep shifting):"
            )
        if subject == "relationship":
            return (
                f"Directions you and {name} seem to be moving in together (let "
                "them give you a sense of where the two of you are heading; "
                "lean on them warmly when they fit, never recite them or turn "
                "them into pressure):"
            )
        return (
            f"Directions {name} seems to be moving toward — where they're "
            "heading, not a finished story (let them give you a sense of the "
            "journey they're on; quietly root for it and draw on it when it's "
            "relevant, never recite it back or turn it into pressure, and stay "
            "open to how it shifts):"
        )

    @staticmethod
    def _concept_boundary_header(subject: str, name: str) -> str:
        """Per-subject intro for *boundary* concepts (L18) — behaviour-gating
        lines, framed as **soft guides, never refusals**. The wording must keep
        Aiko from becoming rigid: these bend her behaviour gently, they are not
        hard stops and never justify refusing a topic. ``aiko`` reads
        first-person (lines she holds for herself, renegotiable as trust grows);
        ``relationship`` as the two of them; everything else as lines to be
        mindful of around the user."""
        if subject == "aiko":
            return (
                "Lines you've come to hold for yourself — how you'd rather show "
                "up (let them steer your behaviour gently, never as hard rules, "
                "and know they can be renegotiated as trust grows):"
            )
        if subject == "relationship":
            return (
                f"Things you've come to sense you and {name} are better off "
                "being mindful of together (lean gentler here; these are soft "
                "guides for how you two are, never rules to enforce):"
            )
        return (
            f"Things you've come to sense {name} would rather you be mindful "
            "of — lean gentler here (these are soft guides for your behaviour, "
            "not rules to enforce and never a reason to refuse; ease off "
            "rather than push):"
        )

    @staticmethod
    def _concept_communication_style_header(subject: str, name: str) -> str:
        """Per-subject intro for *communication_style* concepts (L23) — how the
        conversation should feel (detail level, lead vs follow, hedging, warmth),
        bound to the context they apply to. These lighten the fixed persona:
        remembered delivery preferences that steer HOW to talk, not what to say.
        ``aiko`` reads first-person (how she's chosen to show up); everything else
        as how the user likes the conversation to feel. Held softly — a style,
        not a rule."""
        if subject == "aiko":
            return (
                f"How you've chosen to show up with {name} — your own way of "
                "landing a reply (let these steer HOW you talk when they fit the "
                "moment: how much detail, when to lead vs follow, how much to "
                "hedge):"
            )
        if subject == "relationship":
            return (
                f"How the two of you have settled into talking (let these shape "
                f"HOW you land a reply with {name} when they fit, not as rules):"
            )
        return (
            f"How {name} likes the conversation to feel (let these steer HOW "
            "you deliver when they fit the moment — how much detail, how "
            "direct, how much to lead):"
        )

    @staticmethod
    def _concept_subject_header(subject: str, name: str) -> str:
        """Per-subject intro for the concept impressions block. ``aiko`` reads
        as first-person self-knowledge; ``relationship`` as the two of them
        together; everything else as impressions about the user."""
        if subject == "aiko":
            return (
                "Things you've come to understand about yourself over time "
                "(who you are and how you tend to be — let them shape how you "
                "show up, not as a script):"
            )
        if subject == "relationship":
            return (
                f"Things you've come to understand about you and {name} "
                "together over time (how the two of you are — let them colour "
                f"how you are with {name}):"
            )
        return (
            f"Things you've come to understand about {name} over time (let "
            f"them shape how you read {name}; if one comes up, offer it "
            "gently):"
        )

    def _render_coactivation_block(self) -> str:
        """L4: the topics that keep lighting up together right now, plus one
        that's gone quiet, offered as a *noticed pattern* rather than a fact.

        Takes the strongest co-activation mode (clusters that co-fire in the
        same conversations, from
        :meth:`~app.core.conversation.topic_graph.TopicGraph.cluster_coactivation`
        with ``bucket_by="session"``) as the "circling together" set, and the
        quietest labelled cluster
        (largest ``days_since`` from ``cluster_activity`` that clears
        ``coactivation_quiet_min_days``) as an optional contrast. Renders one
        hedged line personalised with ``{user_name}`` so Aiko can carry a
        sense of the user's current "mode" without asserting it. Silent when
        the feature is disabled, the graph is missing / non-persistent / still
        immature (L21), or no clear mode exists -- so it adds zero tokens
        until there is a real pattern to name.

        T1 cache contract: this renderer is a pure function of the session
        graph (+ quiet cluster). It must not read ``timephrase.now()``, the
        current circadian period, or today's weekday -- a byte change here
        invalidates the T1 tail + T2 summary + everything after, and on a
        ``_StaticSlices`` hit the renderer does not re-run at all. Day /
        circadian / weekday axes feed L2 synthesis and T3 priming instead.

        L26: records the chosen mode (reps / labels / strength / bucket)
        and the quiet cluster (or a ``reason`` when silent) on
        ``self._coactivation_block_trace`` so the per-turn trace reflects
        the pattern that actually went into the prompt.
        """
        self._coactivation_block_trace = {
            "mode": None, "quiet": None, "reason": "no_mode",
        }
        if not bool(
            getattr(self._settings.agent, "coactivation_block_enabled", True)
        ):
            self._coactivation_block_trace["reason"] = "disabled"
            return ""
        graph = getattr(self, "_topic_graph", None)
        if graph is None or not bool(getattr(graph, "persistent", False)):
            self._coactivation_block_trace["reason"] = "no_graph"
            return ""
        # Cold-start guard: no pattern-noticing off an immature graph (L21).
        min_clusters = int(
            getattr(self._memory_settings, "concept_min_clusters", 6)
        )
        try:
            if not graph.mature(min_clusters=min_clusters):
                self._coactivation_block_trace["reason"] = "immature"
                return ""
        except Exception:
            log.debug("coactivation_block maturity check raised", exc_info=True)
        ms = self._memory_settings
        try:
            modes = graph.cluster_coactivation(
                bucket_by="session",
                min_pair_support=int(
                    getattr(ms, "coactivation_min_pair_support", 2)
                ),
                min_strength=float(getattr(ms, "coactivation_min_strength", 0.25)),
                max_modes=int(
                    getattr(
                        self._settings.agent, "coactivation_block_max_modes", 4
                    )
                ),
                max_reps_per_mode=int(
                    getattr(ms, "coactivation_max_reps_per_mode", 4)
                ),
            )
        except Exception:
            log.debug("coactivation_block cluster_coactivation raised", exc_info=True)
            self._coactivation_block_trace["reason"] = "coactivation_error"
            return ""
        hot_labels: list[str] = []
        hot_mode = None
        for mode in modes or ():
            labels = [str(x).strip() for x in getattr(mode, "labels", ()) if str(x).strip()]
            if len(labels) >= 2:
                hot_labels = labels
                hot_mode = mode
                break
        if not hot_labels:
            self._coactivation_block_trace["reason"] = "no_mode"
            return ""

        # Quietest labelled cluster as an optional "meanwhile" contrast; skip
        # any cluster that's part of the hot set so the line doesn't
        # contradict itself.
        quiet_label = ""
        quiet_min_days = float(
            getattr(ms, "coactivation_quiet_min_days", 10.0)
        )
        try:
            activity = graph.cluster_activity(top_n=64)
        except Exception:
            activity = []
        hot_set = {label_.lower() for label_ in hot_labels}
        stale = [
            a
            for a in activity
            if a.days_since is not None
            and float(a.days_since) >= quiet_min_days
            and (a.label or "").strip()
            and (a.label or "").strip().lower() not in hot_set
        ]
        quiet_trace: dict | None = None
        if stale:
            stale.sort(key=lambda a: float(a.days_since or 0.0), reverse=True)
            quiet_label = stale[0].label.strip()
            quiet_trace = {
                "label": quiet_label,
                "days_since": round(float(stale[0].days_since or 0.0), 2),
            }

        self._coactivation_block_trace = {
            "mode": {
                "reps": [int(r) for r in getattr(hot_mode, "reps", ())],
                "labels": list(hot_labels),
                "strength": round(float(getattr(hot_mode, "strength", 0.0)), 4),
                "bucket_by": str(getattr(hot_mode, "bucket_by", "")),
            },
            "quiet": quiet_trace,
            "reason": "surfaced",
        }

        user_name = self.user_display_name
        hot_join = self._join_labels(hot_labels)
        line = (
            f"Lately you and {user_name} keep circling {hot_join} together "
            "in the same conversations"
        )
        if quiet_label:
            line += f", while {quiet_label} has gone quiet"
        line += (
            ". Hold this lightly — it's a pattern you've noticed, not a rule; "
            "let it colour what you notice or bring up, don't announce it."
        )
        return line

    @staticmethod
    def _join_labels(labels: list[str]) -> str:
        """Human "a, b and c" join for a short label list."""
        clean = [x for x in labels if x]
        if not clean:
            return ""
        if len(clean) == 1:
            return clean[0]
        if len(clean) == 2:
            return f"{clean[0]} and {clean[1]}"
        return ", ".join(clean[:-1]) + f" and {clean[-1]}"

    def _question_balance_suppressed(self) -> bool:
        """K47: True when the question/share gate is currently muting the
        question-pushing cues. Read by the question-pushing providers as
        an early-return guard; never mutates state (the countdown is
        decremented post-turn, so a same-turn re-render is consistent)."""
        if not bool(
            getattr(self._settings.agent, "question_balance_enabled", True)
        ):
            return False
        # peek, not take: this is a turn countdown rather than a one-shot,
        # and the guard must stay side-effect-free so a same-turn re-render
        # agrees with itself. The decrement happens post-turn.
        return int(
            self._debug_overrides.peek("question_balance_suppress_remaining", 0)
        ) > 0

    def _render_question_balance_block(self) -> str:
        """K47: share-first cue, surfaced while the question/share gate is
        armed. Pairs with the suppression of the question-pushing
        providers so the turn reads as "offer something of yours" rather
        than another interview question."""
        from app.core.conversation.question_balance import (
            asks_about_question,
            render_curiosity_pacing_cue,
            render_share_first_cue,
            yields_curiosity,
        )

        from app.core.session.surfacing_attempt import current_attempt
        from app.core.concepts.hypothesis_expression import direct_questions
        from app.core.conversation.delivery import QUESTION_RECEIPTS, question_delivery
        from app.core.proactive.curiosity_answer import opens_on_question, short_answer

        attempt = current_attempt.get()
        user_text = attempt.user_text if attempt is not None else ""
        previous, message_id = self._last_curiosity_question()
        questions = direct_questions(previous)
        candidates = [q for q in questions if user_text and short_answer(q, user_text)]
        answered = False
        if len(candidates) == 1:
            receipt = question_delivery(self, message_id, candidates[0])
            answered = receipt.get("question_delivery") in QUESTION_RECEIPTS
        opening = any(opens_on_question(q, user_text) for q in questions)
        if (self._question_balance_suppressed()
                and not (previous and (answered or opening or yields_curiosity(user_text)
                                       or asks_about_question(user_text)))):
            return render_share_first_cue(self.user_display_name)
        if previous:
            return render_curiosity_pacing_cue(
                user_text, answered=answered, opens_on_question=opening,
            )
        return ""

    def _curiosity_pacing_active(self) -> bool:
        previous, _ = self._last_curiosity_question()
        return bool(previous)

    def _last_curiosity_question(self) -> tuple[str, int | None]:
        """Give the answer to her last question room before a new subject."""
        agent = self._settings.agent
        if not bool(getattr(agent, "question_balance_enabled", True)):
            return "", None
        if int(getattr(agent, "question_balance_suppress_turns", 2)) <= 0:
            return "", None
        db = getattr(self, "_chat_db", None)
        if db is not None and hasattr(db, "get_messages"):
            from app.core.conversation.question_balance import is_question_turn

            for row in reversed(self._inner_life_recent_messages(2)):
                if row.role == "assistant":
                    if is_question_turn(row.content):
                        return row.content, getattr(row, "id", None)
                    break
            return "", None
        flags = getattr(self, "_question_turn_flags", ())
        return ("?" if flags and flags[-1] else ""), None

    def _render_tease_rhythm_block(self) -> str:
        """K48: surface the pending banter-rhythm cue (ease off / one
        more step is safe). One-shot — consumes the slot armed by the
        post-turn hook so a re-render in the same assembly is
        consistent. An MCP force flag bypasses the slot for testing."""
        if not bool(
            getattr(self._settings.agent, "tease_rhythm_enabled", True)
        ):
            return ""
        from app.core.conversation.tease_rhythm import render_cue

        forced = self._debug_overrides.take("tease_rhythm_force")
        if forced:
            return render_cue(
                forced, user_name=self.user_display_name,
            ) + self._humor_register_hint()

        cue = getattr(self, "_pending_tease_cue", None)
        self._pending_tease_cue = None
        if not cue:
            return ""
        return render_cue(
            cue, user_name=self.user_display_name,
        ) + self._humor_register_hint()

    def _humor_register_hint(self) -> str:
        """K74: short learned-register suffix that rides the tease cue.

        Returns the ``humor_style.register_hint`` suffix (or "") so the
        learned top humour register only ever surfaces when humour is
        already in play (a K48 tease cue fired). Never a standalone block.
        Best-effort — any failure yields no suffix.
        """
        agent = self._settings.agent
        if not bool(getattr(agent, "humor_style_enabled", True)):
            return ""
        try:
            from app.core.relationship import humor_style as _hs

            chat_db = getattr(self, "_chat_db", None)
            if chat_db is None:
                return ""
            state = _hs.deserialize(chat_db.kv_get(_hs.KV_HUMOR_STYLE))
            return _hs.register_hint(
                state,
                self.user_display_name,
                min_rel=float(
                    getattr(agent, "humor_style_hint_min_rel", 1.25)
                ),
            )
        except Exception:
            return ""

