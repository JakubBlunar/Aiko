from __future__ import annotations

from dataclasses import dataclass, field, replace
import hashlib
import json
import logging
import os
import threading
from copy import deepcopy
from pathlib import Path
from typing import Any
from app.core.infra.settings_basic import VisionSettings
from app.core.infra.agent_settings import AgentSettings
from app.core.infra.agent_settings_parse import parse_agent_settings
from app.core.infra.memory_settings import MemorySettings, parse_memory_settings


log = logging.getLogger("app.settings")


@dataclass(slots=True)
class OllamaSettings:
    """Transport template for a single Ollama-speaking client.

    **Not a config block.** There is no ``ollama`` section in
    ``default.json`` any more — the user-facing source of truth is the
    ``llm`` block (providers + routes + embedding). This dataclass is
    derived from an :class:`LlmProvider` (plus the route that is about
    to be served) and handed to :class:`app.llm.ollama_client.OllamaClient`
    as its transport/default bundle. See :func:`transport_for_provider`.
    """

    base_url: str
    chat_model: str = ""
    temperature: float = 0.6
    # Default ``num_ctx`` for calls that don't pass one explicitly.
    # Sourced from the *route* being served, never from a global
    # default: leaving it unset makes Ollama load the model with its
    # own advertised maximum (256k on recent Qwen builds), which
    # spills the KV cache out of VRAM.
    context_window: int | None = None
    timeout: int = 300  # HTTP timeout in seconds
    # Extra ``num_predict`` budget the client adds automatically whenever
    # a call is made with ``think=True``. The historical caps every
    # worker passes as ``num_predict`` were sized for the ANSWER ONLY
    # (the text/JSON we parse) — with a reasoning model the trace shares
    # that same budget and would starve the answer. Rather than re-tune
    # every worker's cap, the client treats ``num_predict`` as the answer
    # budget and adds this headroom on top for the hidden trace.
    #
    # 2048 was measured to be far too small. qwen3.6:27b reasons for
    # ~9.5k chars (~2.4k tokens) on a routine extraction over a 4k-char
    # transcript, so the trace consumed the entire cap and the answer was
    # never emitted at all: 96 worker calls across 10 surfaces came back
    # with `done_reason="length"` and an *empty* ``message.content``. When
    # the caller's parser reads an empty answer as "found nothing" (the
    # promise worker did), the whole feature silently reports success
    # forever. 8192 clears the observed traces with room to spare; the
    # cost is a ceiling, not a spend, since generation stops at the stop
    # token. Set to 0 to disable the auto-bump (then ``num_predict`` is
    # the hard total again, thinking included).
    think_num_predict_headroom: int = 8192


@dataclass(slots=True)
class LlmEmbedding:
    """Embedding configuration — ``llm.embedding``.

    Deliberately *not* an entry in ``llm.routes``: a route resolves to a
    :class:`app.llm.chat_client.ChatClient`, and the embedder is not a
    chat client (it POSTs straight to ``/api/embeddings``). It still
    references the shared provider catalogue by ``provider_id`` so the
    endpoint and timeout are configured in exactly one place.
    """

    provider_id: str = "local_ollama"
    model: str = "qwen3-embedding:0.6b"
    # Context window the embedding model is loaded with (passed as
    # ``options.num_ctx`` on every /api/embeddings call). ``None``
    # leaves Ollama's model default -- which for ``qwen3-embedding`` is
    # a 32k window that allocates a large KV buffer and bloats the
    # resident model to ~5.8 GB. Aiko only ever embeds short texts
    # (document chunks cap at ~1k chars / ~250 tokens, memories are
    # shorter), so a small window like ``2048`` is ample and shrinks the
    # footprint dramatically. Texts longer than the window are truncated
    # by Ollama, so keep it comfortably above the largest chunk.
    num_ctx: int | None = 2048
    # GPU offload for the embedding model. ``None`` leaves Ollama's own
    # placement untouched; ``0`` forces the embedder onto CPU, freeing
    # the ~5.5 GB the small embed model otherwise pins in VRAM for the
    # chat/worker model. The embedder is used almost entirely by
    # latency-tolerant background workers, so CPU is a fine trade for
    # the freed headroom. A positive value pins that many layers to GPU.
    num_gpu: int | None = None


@dataclass(slots=True)
class LmStudioPrewarmSettings:
    """Opt-in native model lifecycle for an LM Studio provider."""

    enabled: bool = False
    roles: list[str] = field(
        default_factory=lambda: ["worker_default", "live_policy"]
    )
    connect_timeout_seconds: float = 5.0
    load_timeout_seconds: float = 900.0
    required: bool = False
    max_parallel_loads: int = 1


@dataclass(slots=True)
class LlmProvider:
    """One entry in the provider catalogue.

    Catalogue-mode: credentials live here (one per provider), and
    :class:`LlmRoute` rows pick which catalogue entry serves which
    role. Multiple roles pointing at the same provider share one
    underlying :class:`ChatClient` instance (the cache key is
    ``(kind, base_url, resolved_api_key)``).

    Migrated one-shot from the pre-consolidation ``chat_llm`` + ``ollama``
    blocks by :func:`_migrate_legacy_llm`. See ``docs/llm-providers.md``
    for the user-facing model.
    """

    id: str  # stable identifier (``"local_ollama"``, ``"openai"``, ``"custom_3"``…)
    name: str  # human-friendly label for the UI
    kind: str  # ``"ollama"`` | ``"openai_compatible"``
    base_url: str
    api_key: str = ""
    api_key_env: str = ""  # explicit env-var fallback; empty = inferred per host
    extra_headers: dict[str, str] = field(default_factory=dict)
    timeout_seconds: int = 300
    keep_alive: str = "30m"  # Ollama-only; ignored by openai_compatible
    # Optional provider dialect. Empty keeps generic OpenAI-compatible
    # behaviour; ``lm_studio`` enables its native model-state/load lifecycle.
    dialect: str = ""
    prewarm: LmStudioPrewarmSettings = field(default_factory=LmStudioPrewarmSettings)
    # Provider-level reasoning-effort default: free-text because
    # providers disagree on the vocabulary (``minimal`` / ``none`` /
    # ``low`` / ``medium`` / ``high`` / ``xhigh``). Empty = let the
    # client keep its built-in default. A route's own
    # ``reasoning_effort`` overrides this when set.
    reasoning_effort: str = ""
    # See ``OllamaSettings.think_num_predict_headroom``. Lives on the
    # provider because it is a property of the model host, not of a
    # single role.
    think_num_predict_headroom: int = 8192
    # Which OpenAI-compatible surface to speak (openai_compatible only).
    # ``"auto"`` (default) keeps the historical behaviour: the client
    # decides per-model by name (OpenAI GPT-5.x / o-series -> Responses
    # API, everything else -> /v1/chat/completions). ``"responses"``
    # forces every request through ``POST /v1/responses`` (needed for
    # providers like xAI Grok whose reasoning + caching live on that
    # surface). ``"chat_completions"`` forces the legacy endpoint.
    # Ignored by the Ollama kind.
    api_style: str = "auto"
    # Whether the provider may retain the request + response as
    # application state. Sent on ``POST /v1/responses`` only, where the
    # field is known-supported and OpenAI's own default is ``true``.
    # We default to **false**: our prompts carry the persona, retrieved
    # memories, RAG chunks from uploaded documents and the recent
    # transcript, and a 30-day server-side copy browsable from a
    # dashboard is not a default worth inheriting silently. Set it
    # ``true`` per provider when you want the Logs tab for debugging.
    # Independent of abuse-monitoring retention, which no request flag
    # controls. Note two provider rows that share a client-cache slot
    # (same kind + base_url + resolved key) also share this value — the
    # first one built wins, as with ``api_style``.
    store: bool = False


@dataclass(slots=True)
class LlmRoute:
    """One row in the role-assignment table.

    Each role (``"main_chat"``, ``"worker_default"``, future
    ``"heavy_workers"``…) picks a provider from the catalogue and
    specifies the per-role model + budget. ``context_window`` /
    ``temperature`` of ``None`` mean "let the client decide" — the
    OpenAI-compat lookup table, or Ollama's ``/api/show``.

    Leaving ``context_window`` unset on a local Ollama route is rarely
    what you want: ``/api/show`` reports the model's *advertised
    maximum* (256k on recent Qwen builds) and Ollama sizes the KV cache
    from the first call after a cold start, so an unset window spills
    the model out of VRAM. ``default.json`` pins every shipped route.
    """

    provider_id: str  # references ``LlmProvider.id``
    model: str
    context_window: int | None = None
    max_tokens: int = 512
    temperature: float | None = None
    # Per-route reasoning-effort override. Empty = inherit the
    # provider-level value, then the client default.
    reasoning_effort: str = ""
    # Optional lane identity for models that cannot coexist in VRAM.
    # With an empty group Ollama shares capacity per endpoint. Other
    # providers use the model id. Matching groups share capacity within
    # the same provider kind and endpoint even when the model tags differ.
    contention_group: str = ""


@dataclass(slots=True)
class LlmSettings:
    """Top-level container for the provider catalogue + role table.

    The single source of truth for everything LLM-shaped: which
    endpoints exist (``providers``), which model + budget serves each
    role (``routes``), and how text is embedded (``embedding``).
    Lives on :class:`AppSettings`. When ``providers`` is empty at boot
    (a pre-consolidation ``user.json``), :func:`_migrate_legacy_llm`
    synthesises the catalogue from the old ``chat_llm`` + ``ollama``
    blocks and :func:`_migrate_legacy_llm_config` persists the result.
    """

    providers: list[LlmProvider] = field(default_factory=list)
    routes: dict[str, LlmRoute] = field(default_factory=dict)
    embedding: LlmEmbedding = field(default_factory=LlmEmbedding)
    approved_origins: dict[str, str] = field(default_factory=dict)


# Canonical role names. New roles can be added (Phase 3:
# ``"heavy_workers"``) without a schema migration; these are the two
# guaranteed-present roles after legacy migration.
LLM_ROLE_MAIN_CHAT = "main_chat"
LLM_ROLE_WORKER_DEFAULT = "worker_default"
# Background nested-workflow planner + skills. Mirrors
# ``worker_default`` by default (same provider/model/context) so it
# shares the single local worker Ollama instance -- zero extra VRAM.
# Only diverges when a user deliberately repoints it at a remote /
# bigger-context provider where VRAM is not the constraint.
LLM_ROLE_WORKFLOW = "workflow"
# Live presence policy (Pass 6). Default is a small local model so it
# can sit beside ``main_chat`` / ``worker_default`` when VRAM allows.
# Distinct resource key => pass-through gate; same model as workers
# joins that lane at ``LIVE_POLICY`` priority.
LLM_ROLE_LIVE_POLICY = "live_policy"

_DEFAULT_LIVE_POLICY_MODEL = "qwen3.5:4b"
_DEFAULT_LIVE_POLICY_CONTEXT = 40960
# Compact JSON plus a short ``arguments.reasoning``. Pass 6 shipped 64
# and the 4B routinely hit ``done_reason=length`` mid-sentence.
_DEFAULT_LIVE_POLICY_MAX_TOKENS = 512
_LEGACY_LIVE_POLICY_MAX_TOKENS = 64


def default_live_policy_route(provider_id: str = "") -> LlmRoute:
    """Shipped Live-policy assignment: small local model, JSON + reasoning."""
    return LlmRoute(
        provider_id=(provider_id or "").strip() or _LOCAL_OLLAMA_ID,
        model=_DEFAULT_LIVE_POLICY_MODEL,
        context_window=_DEFAULT_LIVE_POLICY_CONTEXT,
        max_tokens=_DEFAULT_LIVE_POLICY_MAX_TOKENS,
        temperature=0.0,
    )


# Fallback endpoint when the catalogue has no Ollama entry at all
# (e.g. a hand-edited config that only lists a remote provider).
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"

# Catalogue id of the local-Ollama entry shipped in ``default.json``
# and synthesised by the legacy migration.
_LOCAL_OLLAMA_ID = "local_ollama"


def find_provider(llm: LlmSettings, provider_id: str) -> LlmProvider | None:
    """Look up a catalogue entry by id. ``None`` when absent."""
    wanted = (provider_id or "").strip()
    if not wanted:
        return None
    for provider in llm.providers:
        if provider.id == wanted:
            return provider
    return None


def local_ollama_provider(llm: LlmSettings) -> LlmProvider:
    """Return the catalogue's local-Ollama entry, synthesising one if absent.

    Used by the pieces that inherently speak Ollama and have no route of
    their own to follow — the embedder's fallback and the ``/api/tags``
    model probes. Never raises: a config with no Ollama provider gets a
    throwaway entry pointing at the default port.
    """
    for provider in llm.providers:
        if provider.kind == "ollama":
            return provider
    return LlmProvider(
        id=_LOCAL_OLLAMA_ID,
        name="Local Ollama",
        kind="ollama",
        base_url=DEFAULT_OLLAMA_BASE_URL,
    )


def transport_for_provider(
    provider: LlmProvider, *, route: LlmRoute | None = None,
) -> OllamaSettings:
    """Build the :class:`OllamaSettings` transport bundle for a client.

    ``route`` supplies the per-role defaults the client falls back on
    when a caller doesn't pass explicit options — most importantly
    ``num_ctx``, which must come from the route rather than a global
    default (see :class:`LlmRoute`).
    """
    return OllamaSettings(
        base_url=(provider.base_url or "").strip() or DEFAULT_OLLAMA_BASE_URL,
        chat_model=(route.model if route else "") or "",
        temperature=(
            route.temperature
            if route is not None and route.temperature is not None
            else 0.6
        ),
        context_window=(route.context_window if route else None),
        timeout=max(1, int(provider.timeout_seconds or 300)),
        think_num_predict_headroom=max(
            0, int(getattr(provider, "think_num_predict_headroom", 8192)),
        ),
    )


@dataclass(slots=True)
class AudioSettings:
    """Server-side audio knobs.

    The browser / Tauri client now owns mic capture and TTS playback, so
    device pickers and PTT bindings moved off the server. What remains
    are the parameters the server actually uses on the audio it
    receives: ``sample_rate`` / ``channels`` describe the format the
    STT / VAD pipeline expects (the client resamples to this rate),
    ``vad_*`` knobs drive endpointing on the decoded stream, and
    ``barge_in_enabled`` / ``earcons_enabled`` are user-facing toggles.

    A one-shot migration in :func:`load_settings` strips the legacy
    ``microphone_device``, ``output_device`` and ``live_ptt_*`` keys
    from ``user.json`` if they're still there, so an upgrade doesn't
    crash on stale config.
    """

    sample_rate: int
    channels: int
    enable_microphone: bool
    vad_level_threshold: float
    vad_silence_seconds: float
    barge_in_enabled: bool = True
    earcons_enabled: bool = True


@dataclass(slots=True)
class AssistantSettings:
    name: str
    remember_history: bool
    user_id: str = "default"  # Scopes memory per user
    user_display_name: str = ""  # Empty signals first-run onboarding required
    tts_length_scale: float = 1.0  # TTS speed: 0.65–1.35, higher = slower


@dataclass(slots=True)
class SttSettings:
    model: str
    language: str | None

    # Compute device handed to RealtimeSTT / faster-whisper. RealtimeSTT's own
    # default is a hard ``"cuda"``, which makes recorder init *fail outright* on
    # a machine (or container) without a usable GPU. ``"auto"`` resolves to
    # ``cuda`` when torch reports a CUDA device and ``cpu`` otherwise, so the
    # same config works on a GPU workstation and in the CPU-only Docker image.
    # Force a value ("cuda" / "cpu") to opt out of the probe.
    # See app/stt/realtime_stt_service.py::_resolve_device.
    device: str = "auto"

    # Quantisation hint passed through to CTranslate2. ``"default"`` lets
    # faster-whisper pick per device (float16 on GPU, int8 on CPU). Set
    # explicitly to trade accuracy for speed/memory: "int8" is much lighter and
    # noticeably faster on CPU, "float16" is the usual GPU choice.
    compute_type: str = "default"

    # P27: master switch, mirroring ``tts.enabled``. False means the
    # recorder is never loaded, so the ~0.9 GB Whisper footprint (weights
    # plus RealtimeSTT's transcription child process) is never paid. Voice
    # input is simply unavailable; text chat is unaffected. When true the
    # model still loads lazily -- on the voice-enable prewarm, or on the
    # first audio frame -- so this is about "never", not "when".
    enabled: bool = True


@dataclass(slots=True)
class TtsProviderSettings:
    """Per-engine choices that only make sense for one engine at a time.

    Voice is per-provider because a voice is not portable between them: a
    pocket-tts voice is a ``.safetensors`` speaker embedding, while
    Chatterbox clones from a reference ``.wav`` per call. A single
    ``tts.voice`` field forced one to be wrong, and switching engine then
    silently reset it -- so a round trip pocket-tts -> chatterbox ->
    pocket-tts lost the setting.

    Device is per-provider because the right answer differs by engine
    rather than by machine. pocket-tts is CPU-only. Nano is comfortably
    real-time on CPU and spending VRAM on it buys nothing. Turbo cannot
    reach real time without a GPU. One global ``tts.device`` would be
    wrong for at least one of them.
    """

    voice: str = ""
    #: ``auto`` resolves to the provider's own preference; see
    #: ``app/tts/registry.py``. Only ``cuda`` and ``cpu`` are otherwise
    #: accepted.
    device: str = "auto"
    #: CPU threads for the engine, 0 for "decide for me". Not a
    #: performance footgun to leave alone: measured on a 9950X3D, Nano
    #: synthesises at RTF 0.78 on 8 threads and 0.93 on 16, so torch's
    #: default of one thread per core is both slower *and* takes the whole
    #: CPU. Ignored by engines that do not run on CPU.
    threads: int = 0
    #: Sampling knobs passed to the engine's own ``generate()``, e.g.
    #: ``{"temperature": 0.5}``. Empty means the engine's shipped
    #: defaults, which is what every voice used before this existed.
    #:
    #: Per-engine and not portable, because the *defaults* these override
    #: are not: Nano ships ``min_p=0.0`` where the full model ships
    #: ``0.05``, and ``exaggeration``/``cfg_weight`` are ``0.0`` on Nano
    #: against ``0.5`` on full. The same number means a different
    #: intervention on each. Unknown keys are dropped by the sidecar
    #: against the installed ``generate()`` signature, so a knob that
    #: moved between releases is inert rather than fatal.
    #:
    #: An override here outranks the voice's own tuning (a ``generate``
    #: block in its ``manifest.json``): this is the lever for a bare wav
    #: with no manifest, and for trying a value without rebuilding a
    #: reference to hold it.
    generate: dict[str, float] = field(default_factory=dict)
    #: Per-engine override for ``tts.loudness_target_dbfs``. ``None``
    #: means "use this engine's own default", which is not the same for
    #: every engine and deliberately so.
    #:
    #: Level matching was applied to both engines on the reasoning that
    #: pocket-tts drifts by 8.4 dB too, which is true and was still the
    #: wrong call: it is the voice every other setting was tuned against
    #: by ear, and normalising it was reported as "she stopped being
    #: lively". Measured afterwards, 1.6 dB of the spread tracks the
    #: intended energy of the line -- the model reads the text, so a loud
    #: sentence is partly loud *because* it is excited -- so matching
    #: removes some delivery along with the drift. Small, and audible on
    #: a voice you know well. Chatterbox keeps it: there the drift is
    #: larger relative to the expression, and the consistency was the
    #: reported improvement.
    #:
    #: Set a dBFS figure here to turn it on for an engine whose default
    #: is off, or ``0.0`` to turn it off for one whose default is on.
    loudness_target_dbfs: float | None = None


@dataclass(slots=True)
class TtsSettings:
    provider: str
    voice: str
    enabled: bool
    pocket_tts_voice: str = "alba"
    pocket_tts_temp: float = 0.7
    pocket_tts_custom_voices_dir: str = ""
    # How many 80 ms Mimi frames to keep decoding after the model signals
    # end-of-sequence. Pocket-TTS's own default is a per-utterance guess
    # (1 frame over four words, 3 at or under) plus an unconditional +2,
    # so every clip carried 240 ms -- 400 ms for short ones -- of audio
    # generated with nothing left to say. Measured with the RNG pinned so
    # the only difference is the tail: that audio runs 14-42% of the body's
    # RMS, which is not decay, it is audible, and it is the stray syllable
    # heard at the end of spoken chunks. Per-frame it is the *second* frame
    # onward that is spurious (frame 1 is the real phoneme release, and
    # frame 2 often matches it in level), hence a default of 1. Set to
    # ``None`` to restore the library's behaviour.
    pocket_tts_frames_after_eos: int | None = 1
    # Change speech rate with a pitch-preserving time-stretch (WSOLA) on
    # the PCM, instead of the varispeed trick of declaring a scaled
    # sample rate to the client. Varispeed moves pitch with duration at
    # ~1.6 semitones per 10% of rate, which is the sole reason
    # ``agent.tts_runtime_speed_enabled`` has been off: her whole
    # affect-driven pacing channel was unusable, not unimplemented.
    # Set False to get the old behaviour back for an A/B listen; the
    # stretch costs ~0.2% of audio duration, so it is not a performance
    # switch. See ``app/audio/timestretch.py``.
    pitch_preserving_speed: bool = True
    # Match every clip to this gated speech level (dBFS) before applying
    # affect gain, so consecutive sentences sit at one volume. Each
    # sentence is a separate synthesis and engines do not level their own
    # output: measured over a twelve-sentence turn, gated level varied by
    # 8.3 dB on Chatterbox Nano and 8.4 dB on pocket-tts, which sounds
    # like her microphone moving between sentences. -26 dBFS is where
    # pocket-tts already averages, so this changes consistency without
    # changing loudness. Set 0.0 to disable and hear the engine raw.
    # See ``app/audio/loudness.py``.
    loudness_target_dbfs: float = -26.0
    # Ceiling on the per-clip brightness correction, in dB of shelf gain.
    # Engines that clone from a reference clip shelve each sentence toward
    # that clip's spectral tilt, which flattens the timbre drift between
    # sentences (the same sentence regenerated moved 4.2 dB) and closes
    # the high-frequency deficit that reads as muffled. Bounded because
    # content changes brightness legitimately -- an excited opener really
    # is brighter -- so this absorbs the noise without flattening her.
    # Set 0.0 to disable. Only Chatterbox uses it; pocket-tts has no
    # reference clip and is not audibly drifting. See
    # ``app/audio/timbre.py``.
    timbre_match_limit_db: float = 4.0
    # Ceiling on the per-clip tempo correction, as a fraction. Third of
    # the per-clip drifts, after level and brightness: regenerating the
    # same sentence moved the delivered tempo by 10-21%, and across every
    # clip measured the spread was 28% -- which is why one sentence in a
    # reply lands "much slower" than the one before it while the pacing
    # settings are identical for both. Engines that can measure their
    # reference's tempo stretch each sentence toward it. Bounded because
    # real speech varies its pace by sentence (her own reference parts
    # span 5.71-8.52 syl/s), so this absorbs the noise without flattening
    # the expression. 0.15 is the measured knee: it takes the delivered
    # spread from 28.2% to 10.2%, where 0.10 leaves the tails uncorrected
    # and 0.20 buys only two more points. Set 0.0 to disable. See
    # ``app/audio/speech_rate.py``.
    speech_rate_match_limit: float = 0.15
    # How far ahead of the speaker the emit loop ships PCM, in
    # milliseconds. 600 ms (twelve 50 ms slices) covers a phone-over-
    # Tailscale hop; 250 ms is the old localhost-only cushion and is
    # the floor. The client starts on the first slice either way --
    # this only keeps more audio queued so a jitter spike does not
    # punch a hole in the sentence (heard as slow, hesitant speech,
    # plus leftover tails landing on the next clip).
    pcm_pre_roll_ms: int = 600
    # Per-engine voice and device, keyed by provider name. Absent keys
    # are fine and resolve to defaults, so a config written before this
    # existed keeps working -- see :meth:`for_provider`.
    providers: dict[str, TtsProviderSettings] = field(default_factory=dict)

    def for_provider(self, name: str) -> TtsProviderSettings:
        """Settings for one engine, falling back to the legacy flat fields.

        The back-compat arm matters: ``pocket_tts_voice`` has been the
        real voice setting since before there was more than one engine,
        and it is what sits in the shipped ``config/default.json``.
        Reading the new nested block first and that second means existing
        installs keep her voice without anyone editing a config file,
        while a per-provider entry can override once written.
        """
        key = (name or "").strip().lower()
        entry = self.providers.get(key)
        return TtsProviderSettings(
            voice=(entry.voice if entry else "") or self._legacy_voice(key),
            device=(entry.device if entry else "") or "auto",
            threads=(entry.threads if entry else 0),
            generate=dict(entry.generate) if entry else {},
            # ``None`` rather than the flat field: the engine decides its
            # own default, and cannot tell "unset" from "set to the
            # global value" if this resolves it here.
            loudness_target_dbfs=(
                entry.loudness_target_dbfs if entry else None
            ),
        )

    def _legacy_voice(self, key: str) -> str:
        """The pre-per-provider voice field, where it still means something.

        Only for pocket-tts. The flat ``voice`` / ``pocket_tts_voice``
        fields hold a ``.safetensors`` speaker embedding, which is
        meaningless to an engine that clones from a reference clip --
        handing it over would fail deep inside a tensor load rather than
        at the setting. Cloning engines get no legacy default and pick
        their own (her committed reference wav); see
        ``ChatterboxTtsService``.
        """
        if key == "pocket-tts":
            return self.pocket_tts_voice or self.voice or ""
        return ""


@dataclass(slots=True)
class LoggingSettings:
    level: str = "INFO"
    module_levels: dict[str, str] = field(default_factory=dict)
    file_enabled: bool = True
    file_path: str = "data/app.log"
    file_max_bytes: int = 5 * 1024 * 1024
    file_backup_count: int = 5
    # P44 prompt-cache telemetry — one JSONL record per turn describing
    # where the prompt's cacheable prefix broke and how far the token
    # estimate drifted from the provider's real count. Kept out of
    # ``app.log`` (a per-turn line would bloat it) and OFF by default,
    # since the only consumer is ``scripts/prefix_break_report.py``.
    # Turn it on for a measuring session, read the file, turn it off.
    # At roughly 300 bytes per turn the 2 MB default holds ~7k turns.
    prompt_cache_log_enabled: bool = False
    prompt_cache_log_path: str = "data/prompt-cache.jsonl"
    prompt_cache_log_max_bytes: int = 2 * 1024 * 1024
    prompt_cache_log_backup_count: int = 2
    # UI debug log bridge — when ``ui_log_enabled`` is true the browser
    # POSTs structured events (WS dispatch, avatar channel decisions,
    # settings changes) to ``/api/logs/ui`` which interleaves them into
    # ``data/app.log`` with a ``[ui]`` prefix. Off by default; flip via
    # the Settings drawer "Debug logging" toggle when reproducing a bug.
    # ``ui_log_categories`` is the allow-list the endpoint enforces on
    # incoming ``source`` values so a misbehaving client can't spam
    # arbitrary lines; ``ui_log_max_batch`` caps the entries per request;
    # ``ui_log_max_payload_bytes`` truncates oversized payloads before
    # they hit the rotating log.
    private_text_enabled: bool = False
    ui_log_enabled: bool = False
    ui_log_categories: list[str] = field(
        default_factory=lambda: ["ws", "channel", "settings", "voice", "audio"],
    )
    ui_log_max_batch: int = 50
    ui_log_max_payload_bytes: int = 2048


@dataclass(slots=True)
class EndpointingSettings:
    """Tiered live-mic endpointing knobs.

    See :mod:`app.stt.endpointing` for the semantics. With defaults, a
    finished sentence ("…thanks.") closes ~0.6 s after the last spoken
    chunk, an ambiguous pause closes at ~3 s, and a hesitation marker
    ("…and uh") resets the silence counter once per pause so the user has
    a fresh ~3 s window to find the next word.

    ``barge_in_min_speech_seconds`` is the minimum amount of speech a
    capture must contain before it is allowed to interrupt Aiko's TTS
    (only consulted when ``audio.barge_in_enabled`` is on).
    """

    enabled: bool = True
    use_partial_transcript: bool = True
    phrase_silence_seconds: float = 1.0
    turn_silence_seconds: float = 3.0
    fast_close_silence_seconds: float = 0.6
    hesitation_extend_to_turn: bool = True
    barge_in_min_speech_seconds: float = 0.7
    hesitation_markers: list[str] = field(default_factory=list)
    sentence_final_markers: list[str] = field(default_factory=list)


# Allow-list for ``AvatarSettings.auto_outfit``. Single source of truth
# shared by the settings loader, the web ``PATCH /api/avatar`` validator,
# and ``SessionController.update_avatar_settings`` so adding a new
# outfit only requires one edit here. Update the matching TS literal
# (``AvatarSettingsKnobs.auto_outfit``) in ``web/src/types.ts`` when
# this changes.
OUTFIT_MODES: frozenset[str] = frozenset({
    "auto",
    "day",
    "pajamas",
    "pajamas_hooded",
})


# Phase 4 (expression overhaul): allowed values for the
# ``eye_color`` accessory enum. Toggle-style accessories (lollipop,
# eyeglasses, head_sunglasses, crossed_arms) accept plain booleans;
# ``eye_color`` is the one accessory with multiple discrete states
# so it gets a dedicated allow-list. Keep this in lock-step with the
# matching TS type literal in ``web/src/types.ts``
# (``EyeColorState``).
EYE_COLOR_STATES: frozenset[str] = frozenset({
    "default",
    "both_purple",
    "left_purple",
    "right_purple",
})


# Known accessory keys we accept in ``AvatarSettings.accessory_state``.
# Each entry is ``(key, value_kind)`` where ``value_kind`` is
# ``"bool"`` for on/off toggles or ``"enum"`` for fixed-vocabulary
# strings. Unknown keys are silently dropped at load time so a
# downgrade doesn't accidentally promote stale junk into the
# accessory namespace; new accessories land here first.
ACCESSORY_KEYS: dict[str, str] = {
    "lollipop": "bool",
    "eyeglasses": "bool",
    "head_sunglasses": "bool",
    "crossed_arms": "bool",
    "eye_color": "enum",
}


def _load_accessory_state(raw: Any) -> dict[str, str | bool]:
    """Validate and normalise the ``accessory_state`` payload.

    Boolean accessories accept any truthy / falsy value (``true`` /
    ``false`` / ``1`` / ``0`` / ``"on"`` / ``"off"`` etc.). Enum
    accessories are checked against :data:`EYE_COLOR_STATES`; an
    unrecognised value falls back to the enum's canonical default
    (``"default"`` for ``eye_color``). Unknown keys are dropped.
    """
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str | bool] = {}
    for key, kind in ACCESSORY_KEYS.items():
        if key not in raw:
            continue
        value = raw[key]
        if kind == "bool":
            if isinstance(value, bool):
                out[key] = value
            elif isinstance(value, (int, float)):
                out[key] = bool(value)
            elif isinstance(value, str):
                lowered = value.strip().lower()
                out[key] = lowered in {"1", "true", "yes", "on"}
            else:
                continue
        elif kind == "enum":
            if key == "eye_color":
                token = str(value).strip().lower() if value is not None else ""
                out[key] = token if token in EYE_COLOR_STATES else "default"
    return out


# ── Identity (first-run onboarding) ─────────────────────────────────────

# Sentinel used when no display name is configured yet. We intentionally
# keep this generic so a stray render before onboarding completes never
# leaks a developer-specific name. Onboarding gates the UI so users
# normally never see it.
USER_DISPLAY_NAME_FALLBACK = "friend"


def resolve_user_display_name(settings: "AppSettings") -> str:
    """Return the configured user display name, or a safe fallback.

    Single source of truth for the human user's name. All renderers,
    transcript formatters, and worker LLM prompts route through this so
    a rename via onboarding / settings ripples everywhere without each
    call site doing its own ``or "friend"`` dance.
    """
    name = (getattr(settings.assistant, "user_display_name", "") or "").strip()
    return name or USER_DISPLAY_NAME_FALLBACK


def is_onboarding_needed(settings: "AppSettings") -> bool:
    """True when no user_display_name has been configured yet.

    Drives the first-run modal in the frontend.
    """
    return not (getattr(settings.assistant, "user_display_name", "") or "").strip()


@dataclass(slots=True)
class AvatarSettings:
    """Single bundled Live2D avatar (Alexia) + user-tunable knobs.

    The avatar files themselves are gitignored at ``root_dir``.
    ``scale_multiplier``, ``auto_outfit`` and ``expressiveness`` are
    the fields the UI lets the user change at runtime.
    """

    root_dir: str = "data/personas/active/Alexia"
    entry_filename: str = "Alexia.model3.json"
    scale_multiplier: float = 1.0
    # See ``OUTFIT_MODES`` above for the accepted values.
    #   "auto"            -> circadian-driven (pajamas at night when supported)
    #   "day"             -> always day clothes (baseline)
    #   "pajamas"         -> always pajamas (no sleeping cap)
    #   "pajamas_hooded"  -> always pajamas with sleeping cap
    auto_outfit: str = "auto"
    # Body-language intensity multiplier consumed by the renderer's
    # AmbientBodyChannel and ExpressionChannel. ``0.0`` mutes every
    # mood-driven amplitude (breath sway, body tilts, expression
    # strength, sass burst, …); ``1.0`` is the authored default;
    # ``1.5`` exaggerates within safe rig limits. Clamped on load.
    expressiveness: float = 1.0
    # K45 mood inertia: when true, ExpressionChannel damps non-mouth
    # expression params proportionally to the gap between the fresh
    # reaction tag's implied affect and the smoothed mood — so the
    # face carries the residue too. Mouth params (lipsync ids +
    # mouth-overlay grin) are NEVER damped: lipsync and the grin
    # taper keep owning the mouth while she talks.
    mood_inertia_damping: bool = True
    # Phase 4 (expression overhaul): persistent accessory toggles.
    # Each key is an accessory capability name from the loaded rig
    # (``lollipop`` / ``eyeglasses`` / ``head_sunglasses`` /
    # ``eye_color`` / ``crossed_arms`` for Alexia). Boolean values
    # are toggles; string values pick from a fixed enum
    # (``eye_color``: ``default`` / ``both_purple`` / ``left_purple``
    # / ``right_purple``). Missing keys default to off — additive in
    # the schema so a rollback to a pre-Phase-4 build silently drops
    # the field without breaking persisted configs.
    accessory_state: dict[str, str | bool] = field(default_factory=dict)


@dataclass(slots=True)
class McpServerSettings:
    """The embedded debug server the app *exposes* (not ``mcp_clients``).

    ``host`` is loopback because these tools drive the live session with no
    authentication whatsoever -- anything that can reach the port can read
    memories and steer the next turn. The one legitimate reason to widen it
    is a container, where loopback means "unreachable even from the machine
    running Docker"; ``AIKO_MCP_HOST`` exists for exactly that and is opt-in
    per deployment. See docs/docker.md.
    """

    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 6274


@dataclass(slots=True)
class ExternalMcpServer:
    """One configured EXTERNAL MCP server the app connects to as a client.

    Distinct from :class:`McpServerSettings` (which is the embedded MCP
    server the app *exposes* for debugging). These rows describe servers
    the app launches/connects to in order to *consume* their tools, which
    are surfaced only to the background-worker (workflow planner) lane.

    ``transport``:
      * ``"stdio"`` — launch ``command`` + ``args`` as a child process and
        speak MCP over its stdin/stdout (the common case: ``npx -y
        @modelcontextprotocol/server-filesystem <dir>``).
      * ``"sse"`` — connect to an already-running server at ``url``.

    ``env`` values support ``${ENV:NAME}`` indirection, resolved from the
    process environment at launch (so a token can live in an env var
    instead of in ``config/user.json``).

    Two complementary tool filters (applied in
    :meth:`ExternalMcpManager._refresh_tools`):
      * ``expose_tools`` — optional *allow-list*: when non-empty, ONLY
        these tool names are registered for the planner. Empty = expose
        every tool the server advertises.
      * ``disabled_tools`` — optional *deny-list*: tool names to drop
        even when they pass the allow-list. Convenient for hiding a few
        unwanted tools (e.g. a browser server's debug group) without
        enumerating every tool you want to keep. Applied after the
        allow-list, so a name in both is dropped.
    """

    id: str
    name: str
    transport: str = "stdio"
    command: str = ""
    args: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    url: str = ""
    enabled: bool = True
    autostart: bool = True
    timeout_seconds: float = 30.0
    expose_tools: tuple[str, ...] = ()
    disabled_tools: tuple[str, ...] = ()


@dataclass(slots=True)
class ExternalMcpSettings:
    """Catalogue of external MCP servers to connect to as a client."""

    servers: list[ExternalMcpServer] = field(default_factory=list)


@dataclass(slots=True)
class PluginEntry:
    """Per-plugin config override, keyed by plugin id in ``PluginsSettings``.

    ``enabled`` (when set) overrides the bundle's manifest ``enabled``.
    ``config`` is an opaque per-plugin dict used for ``requires.config``
    gating (a key must be truthy for the plugin to activate) and, later,
    for code-contract configuration.
    """

    enabled: bool | None = None
    config: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class PluginsSettings:
    """Declarative MCP plugin bundles.

    A plugin folder (``plugin.json`` + ``SKILL.md``) self-registers its
    MCP server launch spec and planner guidance with no code change. The
    loader ( :mod:`app.plugins.loader` ) scans the bundled ``plugins/``
    directory, the user ``data/plugins/`` directory, and any extra
    ``paths`` here, in that precedence order. ``entries`` carries per-plugin
    enable overrides + config.
    """

    enabled: bool = True
    paths: list[str] = field(default_factory=list)
    entries: dict[str, PluginEntry] = field(default_factory=dict)


@dataclass(slots=True)
class WebServerSettings:
    """FastAPI/WebSocket layer that serves the React UI."""

    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 6275


@dataclass(slots=True)
class ToolsSettings:
    """Lean v1 tool-calling configuration.

    Tools are dispatched in :class:`app.core.session.turn_runner.TurnRunner` via a
    pre-stream ``chat_with_tools`` pass. Each switch below toggles a single
    tool; setting ``enabled=False`` disables the whole tool registry.
    """

    enabled: bool = True
    get_time: bool = True
    recall: bool = True
    conversation_history: bool = True
    daily_overviews: bool = True
    archive_timezone: str = "system"
    # F10d cluster-scoped recall (``recall_topic``): browse a whole topic
    # cluster of the memory graph rather than the few closest snippets.
    # Needs the topic graph wired (no-ops to an empty result otherwise).
    recall_topic: bool = True
    # L5 concept recall (``recall_concept``): pull up one higher-order
    # concept Aiko has abstracted about the user, bundled with its
    # supporting evidence memories + topic-cluster labels in a single
    # call. Needs the concept store wired into the retriever (no-ops to
    # an empty result otherwise).
    recall_concept: bool = True
    # L19 self-history (``recall_self_history``): walk her own beliefs as a
    # timeline of eras -- what she formed, replaced, dropped, or has held
    # all along -- so "have you changed?" is answered from the record
    # instead of improvised. Needs the concept + learning-event stores
    # wired; returns ``thin_record`` rather than nothing when the trail is
    # too sparse to narrate.
    recall_self_history: bool = True
    # L30 Phase B open guesses (``recall_hypotheses``): list what she is
    # still unsure about -- the hunches she derived and has not confirmed,
    # and the ones she invented outright -- with the two origins kept
    # distinct so an invention is never presented as an observation. Needs
    # the concept store wired; the invented half also needs the
    # ``hypotheses`` table, and is simply absent without it.
    recall_hypotheses: bool = True
    web_search: bool = True
    # Aiko's room: small set of tools that let her look around / move /
    # consume cookies. See :mod:`app.llm.tools.world`.
    world: bool = True
    # K1 long-term goals: ``add_goal`` / ``update_goal_progress`` /
    # ``archive_goal`` / ``list_goals``. Independent from
    # ``agent.goals_enabled``: flipping the master switch ``False`` skips
    # store + worker + prompt block but leaves the tool registry path
    # untouched (the tools themselves no-op because the store is unset).
    # See :mod:`app.llm.tools.goals`.
    goals: bool = True
    calendar: bool = False
    reminders: bool = True
    # Nested goal workflows (``start_workflow`` / ``check_my_work`` /
    # ``cancel_work``). The brain-facing control surface for the
    # background ``GoalWorkflowHandler``. Gated independently from
    # ``agent.workflow_enabled`` (which owns the handler itself) so the
    # tools can be hidden during prompt experiments. See
    # :mod:`app.llm.tools.workflow_tools`.
    workflow: bool = True
    # NB: ``calculate`` used to live here as a core builtin; it now ships
    # as the bundled ``calculator`` plugin (``plugins/calculator/``),
    # toggled via ``plugins.entries.calculator.enabled`` instead of a
    # ``tools.*`` flag.
    # H11: synchronous weather tools (``get_weather`` / ``get_forecast``).
    # Lets Aiko answer "what's the forecast?" for the configured home
    # location or any named city (geocoded at call time). Independent of
    # the passive ambient ``agent.weather_sync_enabled`` feed -- the tools
    # work even with the ambient overlay off. See :mod:`app.llm.tools.weather`.
    weather: bool = True
    # C7 live desktop pull (``get_activity``). Forced sample on the
    # existing ingest + redact path; timeout returns the last stored
    # session. Independent of ``agent.activity_awareness_enabled`` for
    # registration -- the tool itself reports when awareness is off.
    activity: bool = True


@dataclass(slots=True)
class SearchSettings:
    """Web-search backend configuration.

    Aiko's background workers (F1 fact-checker, G3 curiosity, F9
    knowledge) and the goal-workflow ``web_search`` lane share one
    pluggable provider built from this block (see
    :func:`app.llm.search.build_search_provider`). DuckDuckGo is the
    keyless default; LangSearch is used when ``provider == "langsearch"``
    and an API key resolves (explicit ``api_key`` or the ``api_key_env``
    environment variable). ``api_key`` is masked in the REST snapshot
    (``has_api_key``) and only written via the dedicated credential path.
    """

    provider: str = "duckduckgo"  # ``"duckduckgo"`` | ``"langsearch"``
    api_key: str = ""  # write-only; masked in REST as ``has_api_key``
    api_key_env: str = "LANGSEARCH_API_KEY"
    # LangSearch request knobs (ignored by the DuckDuckGo path).
    langsearch_summary: bool = True
    langsearch_freshness: str = "noLimit"
    langsearch_count: int = 10
    fallback_to_duckduckgo: bool = True
    timeout_seconds: float = 12.0
    # Configurable account pacing. This is the minimum spacing between consecutive
    # LangSearch requests process-wide (across every background worker +
    # the brain's web_search tool), so a burst of queued topics can't trip
    # the limit. Set to 0 to disable the throttle.
    langsearch_min_interval_seconds: float = 1.1
    # F6: rewrite a personal claim into a neutral, name-free topic query
    # with the local worker model before searching (post-filtered by the
    # deterministic scrubber). Master switch for the whole reformulation
    # step; when off the workers fall back to the deterministic scrub.
    query_reformulation_enabled: bool = True
    # D3 brain-lane search: the synchronous ``web_search`` tool on the
    # conversational turn, as opposed to the background workers above.
    # It gets its own switch because the trade-off is different -- a user
    # is waiting through the round-trip -- and its own shorter timeout,
    # since ``timeout_seconds`` above is sized for a worker nobody is
    # watching. The brain lane also never falls back to the DuckDuckGo
    # scrape: that fallback is precisely what made the tool too slow for
    # the fast lane the first time round. Registration additionally
    # requires ``tools.web_search``.
    brain_tool_enabled: bool = True
    save_brain_searches: bool = True
    wikidata_enabled: bool = False
    art_enabled: bool = False
    art_images_enabled: bool = False
    musicbrainz_contact: str = ""
    brain_timeout_seconds: float = 6.0


@dataclass(slots=True)
class WeatherSettings:
    """H11 real-world co-location: weather + season sync configuration.

    Drives both the passive ambient feed (the
    :class:`~app.core.world.weather_worker.WeatherWorker` fetches the
    home sky on a cadence -> prompt cue + persona overlay + optional K27
    nudge / seasonal decor) and the on-demand brain tools
    (:mod:`app.llm.tools.weather`). The master on/off switch is
    ``agent.weather_sync_enabled`` (ambient feed) / ``tools.weather``
    (brain tools); this block holds the location + backend knobs.

    Home uses the geocoded city or manually supplied coordinates. Optional
    rounding applies at lookup time so changing precision keeps the local point.
    Ambient sync is off by default.
    See :func:`app.llm.weather.build_weather_provider`. The weather and
    geocoding backends are deliberately independent (``provider`` vs
    ``geocoder``) so swapping one never breaks the other.
    """

    provider: str = "open_meteo"  # weather backend (lat/lon only)
    geocoder: str = "open_meteo"  # place-name -> lat/lon (decoupled)
    # Human label of the configured home location (city granularity).
    location_name: str = ""
    # Cached coordinates resolved from ``location_name`` once at save time.
    # ``None`` means "not yet resolved" -> the ambient feed stays silent.
    latitude: float | None = None
    longitude: float | None = None
    round_coordinates: bool = False  # Round home lookups while keeping the resolved point locally.
    # ``"metric"`` (Celsius / km-h) or ``"imperial"`` (Fahrenheit / mph).
    units: str = "metric"
    # Minutes between ambient fetches. Clamped to >= 15 so the keyless
    # Open-Meteo endpoint is never hammered; raising it makes the shared
    # sky update less often (lower API traffic), lowering it refreshes
    # sooner. The brain tools are on-demand and ignore this.
    refresh_interval_minutes: int = 30
    # For a future keyed backend; masked in REST as ``has_api_key``.
    api_key: str = ""
    api_key_env: str = "WEATHER_API_KEY"
    timeout_seconds: float = 10.0


@dataclass(slots=True)
class AppSettings:
    assistant: AssistantSettings
    # Derived transport defaults for the main-chat route, kept here so
    # the handful of call sites that need an ``OllamaSettings`` bundle
    # without a route in hand (client cache, probes) have one. Rebuilt
    # from ``llm`` on every load — editing it does nothing.
    ollama: OllamaSettings
    audio: AudioSettings
    stt: SttSettings
    tts: TtsSettings
    logging: LoggingSettings = field(default_factory=LoggingSettings)
    agent: AgentSettings = field(default_factory=AgentSettings)
    mcp_server: McpServerSettings = field(default_factory=McpServerSettings)
    # External MCP servers the app connects to as a client (their tools
    # are surfaced only to the background-worker lane). Distinct from
    # ``mcp_server`` (the embedded debug server the app exposes).
    mcp_clients: ExternalMcpSettings = field(default_factory=ExternalMcpSettings)
    # Declarative MCP plugin bundles discovered from ``plugins/`` (repo) +
    # ``data/plugins/`` (user) + ``plugins.paths``. Each bundle synthesises
    # an ``mcp_clients`` server row + planner guidance at boot.
    plugins: PluginsSettings = field(default_factory=PluginsSettings)
    web_server: WebServerSettings = field(default_factory=WebServerSettings)
    memory: MemorySettings = field(default_factory=MemorySettings)
    # The single source of truth for LLM routing: provider catalogue,
    # per-role routes and the embedding config. ``ollama`` above is a
    # transport template derived from it, not a parsed config block.
    llm: LlmSettings = field(default_factory=LlmSettings)
    tools: ToolsSettings = field(default_factory=ToolsSettings)
    search: SearchSettings = field(default_factory=SearchSettings)
    # H11 real-world co-location (weather + season sync).
    weather: WeatherSettings = field(default_factory=WeatherSettings)
    endpointing: EndpointingSettings = field(default_factory=EndpointingSettings)
    avatar: AvatarSettings = field(default_factory=AvatarSettings)


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "default.json"


def _resolve_user_config_path() -> Path:
    """Where runtime-persisted overrides are read from and written to.

    ``AIKO_USER_CONFIG`` relocates the file. The container sets it to a
    path inside the data volume: everything the user configures after
    install (their name, the model the first-run wizard picked, API
    keys with no keychain behind them) is written here, and the repo
    location lives in the image's writable layer, which is discarded
    the moment the container is recreated.
    """
    override = (os.environ.get("AIKO_USER_CONFIG") or "").strip()
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parents[3] / "config" / "user.json"


USER_CONFIG_PATH = _resolve_user_config_path()


def _required(section: dict[str, Any], key: str) -> Any:
    if key not in section:
        raise KeyError(f"Missing config key: {key}")
    return section[key]


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


# Cache signature is a content hash of the file bytes. Earlier keys
# (``st_mtime`` then ``(st_mtime_ns, st_size)``) both collided when the
# same path was rewritten with the *same size* inside one coarse mtime
# tick -- e.g. round-trip tests that swap between equal-length values
# (``ollama`` / ``gemini`` / ``openai`` are all 6 chars), which on
# Windows share a last-write-time because NTFS updates it lazily. The
# stale parse then leaked through. Hashing the raw bytes is portable and
# collision-free for our purposes, and still lets us skip the more
# expensive JSON parse on a genuine cache hit (config files are small,
# so the read+hash is cheap relative to ``json.loads``).
_config_cache: dict[str, tuple[bytes, dict[str, Any]]] = {}
_user_override_lock = threading.RLock()


def _read_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    key = str(path)
    data = path.read_bytes()
    sig = hashlib.blake2b(data, digest_size=16).digest()
    cached = _config_cache.get(key)
    if cached is not None and cached[0] == sig:
        return cached[1]
    raw = json.loads(data.decode("utf-8"))
    result = raw if isinstance(raw, dict) else {}
    _config_cache[key] = (sig, result)
    return result


def _read_merged_overrides(*paths: Path) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for path in paths:
        try:
            current = _read_config(path)
        except Exception:
            continue
        merged = _deep_merge(merged, current)
    return merged


def read_user_overrides(*, path: Path | None = None) -> dict[str, Any]:
    """Return the deserialised contents of ``user.json``.

    Convenience wrapper around the cached ``_read_config`` so callers
    that need to look up a single user-only key (e.g. the last-active
    session id, which doesn't have a slot on the ``AppSettings``
    dataclass) don't have to import the private helper.
    Missing file → empty dict.
    """
    target = path or USER_CONFIG_PATH
    try:
        return _read_config(target)
    except Exception:
        return {}


def settings_revision(*, path: Path | None = None) -> int:
    """The last committed user configuration write. Legacy files start at zero."""
    with _user_override_lock:
        value = read_user_overrides(path=path).get("settings_revision")
        return value if type(value) is int and value >= 0 else 0


def _write_user_overrides(target: Path, contents: dict[str, Any]) -> None:
    """Caller owns the write lock across its read, merge and atomic replacement."""
    updated = {**contents, "settings_revision": settings_revision(path=target) + 1}
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8", newline="\n")
    temporary.replace(target)
    _config_cache.pop(str(target), None)


def persist_user_overrides(
    patch: dict[str, Any], *, path: Path | None = None,
) -> None:
    with _user_override_lock:
        _persist_user_overrides_locked(patch, path=path)


def _persist_user_overrides_locked(
    patch: dict[str, Any], *, path: Path | None = None
) -> None:
    """Deep-merge ``patch`` into ``user.json`` and write it back atomically.

    Used by callers that mutate user-tunable knobs at runtime (avatar
    scale, outfit, etc.) and need the change to survive an app restart.
    The next ``load_settings`` call sees the new values because we
    invalidate the in-process cache for the touched path.

    The file is created on first write; existing keys outside ``patch``
    are preserved by the deep-merge (so persisting an avatar tweak does
    not clobber the tts/audio overrides the user set in another tab).
    """
    target = path or USER_CONFIG_PATH
    if not isinstance(patch, dict) or not patch:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = _read_config(target)
    except Exception:
        existing = {}
    merged = _deep_merge(existing, patch)
    _write_user_overrides(target, merged)


def replace_user_override(keys: tuple[str, ...], value: Any, *, path: Path | None = None) -> None:
    """Replace one owned override branch, allowing removal/reset without deep-merge residue."""
    if not keys or any(not isinstance(key, str) or not key for key in keys):
        raise ValueError("Provide an owned override path")
    target = path or USER_CONFIG_PATH
    with _user_override_lock:
        existing = deepcopy(_read_config(target)) if target.exists() else {}
        branch = existing
        for key in keys[:-1]:
            if not isinstance(branch.get(key), dict):
                branch[key] = {}
            branch = branch[key]
        if value is None:
            branch.pop(keys[-1], None)
        else:
            branch[keys[-1]] = deepcopy(value)
        _write_user_overrides(target, existing)


def _normalize_tts_length_scale(value: Any) -> float:
    try:
        f = float(value if value is not None else 1.0)
        return max(0.65, min(f, 1.35))
    except (TypeError, ValueError):
        return 1.0


def _parse_loudness_target(value: Any) -> float:
    """dBFS target for clip normalisation. ``0.0`` disables it.

    Clamped to a range that is a level rather than a mistake. A positive
    figure is not a quiet target, it is a misunderstanding of dBFS, and
    honouring it would ask for gain above full scale on every clip; below
    -40 is quieter than most rooms' noise floor. Either way, falling back
    to the default beats shipping a voice nobody can hear.
    """
    try:
        target = float(value)
    except (TypeError, ValueError):
        return -26.0
    if target == 0.0:
        return 0.0
    if not (-40.0 <= target <= -6.0):
        log.warning(
            "tts.loudness_target_dbfs=%s is outside -40..-6 dBFS; "
            "using the default of -26.0",
            value,
        )
        return -26.0
    return target


def _parse_timbre_limit(value: Any) -> float:
    """Ceiling on the brightness correction, in dB. ``0.0`` disables it.

    Capped at 12 dB because past a few dB the shelf stops correcting the
    engine's noise and starts rewriting her voice; a figure that large is
    a misunderstanding of the knob rather than a preference.
    """
    try:
        limit = abs(float(value))
    except (TypeError, ValueError):
        return 4.0
    if limit == 0.0:
        return 0.0
    if limit > 12.0:
        log.warning(
            "tts.timbre_match_limit_db=%s is more shelf than correction; "
            "using the default of 4.0",
            value,
        )
        return 4.0
    return limit


def _parse_speech_rate_limit(value: Any) -> float:
    """Ceiling on the tempo correction, as a fraction. ``0.0`` disables it.

    Capped at 0.25 because beyond a quarter the stretch stops removing
    the model's noise and starts overriding the pacing of the sentence,
    and WSOLA artefacts become audible on top of that.
    """
    try:
        limit = abs(float(value))
    except (TypeError, ValueError):
        return 0.15
    if limit == 0.0:
        return 0.0
    if limit > 0.25:
        log.warning(
            "tts.speech_rate_match_limit=%s would override her pacing "
            "rather than steady it; using the default of 0.15",
            value,
        )
        return 0.15
    return limit


def _parse_tts_providers(value: Any) -> dict[str, TtsProviderSettings]:
    """Parse ``tts.providers``, tolerating anything.

    Unknown provider names are kept rather than dropped: an entry for an
    engine that is not installed yet is a perfectly reasonable thing to
    have written, and silently discarding it would lose the voice a user
    configured before running the installer.

    A bad ``device`` falls back to ``auto`` instead of raising. The
    registry has the final say on whether a device is usable for a given
    engine anyway, so validating twice would only add a way to fail at
    startup over a typo.
    """
    if not isinstance(value, dict):
        return {}
    out: dict[str, TtsProviderSettings] = {}
    for name, raw in value.items():
        key = str(name).strip().lower()
        if not key or not isinstance(raw, dict):
            continue
        device = str(raw.get("device", "auto") or "auto").strip().lower()
        try:
            threads = max(0, int(raw.get("threads", 0) or 0))
        except (TypeError, ValueError):
            threads = 0
        out[key] = TtsProviderSettings(
            voice=str(raw.get("voice", "") or "").strip(),
            device=device if device in {"auto", "cpu", "cuda"} else "auto",
            threads=threads,
            generate=_parse_generate_kwargs(raw.get("generate")),
            loudness_target_dbfs=_parse_provider_loudness(
                raw.get("loudness_target_dbfs"),
            ),
        )
    return out


def _parse_provider_loudness(value: Any) -> float | None:
    """Per-engine level target, or ``None`` when the key is absent.

    The absent case has to stay distinguishable from ``0.0``: absent
    means "whatever this engine decided", ``0.0`` means "off, and I mean
    it", and the engines do not share a default. Reusing
    :func:`_parse_loudness_target` would collapse the two, because it
    resolves a bad value to -26.0.
    """
    if value is None:
        return None
    return _parse_loudness_target(value)


def _parse_generate_kwargs(value: Any) -> dict[str, float]:
    """Numeric sampling knobs for an engine's ``generate()``.

    Deliberately not validated against a list of knob names. The set
    differs by engine and moves between releases -- the sidecar filters
    against the *installed* signature, which is the only check that can
    be right -- so a whitelist here could only ever reject something that
    works. Non-numeric values are dropped, since every knob these engines
    expose is a number and a string would fail inside the model.
    """
    if not isinstance(value, dict):
        return {}
    out: dict[str, float] = {}
    for name, raw in value.items():
        key = str(name).strip()
        if not key or isinstance(raw, bool):
            continue
        try:
            out[key] = float(raw)
        except (TypeError, ValueError):
            log.warning("ignoring non-numeric tts generate knob %s=%r", key, raw)
    return out


def _parse_frames_after_eos(value: Any) -> int | None:
    """Clamp ``tts.pocket_tts_frames_after_eos`` to a sane frame count.

    ``None`` (or the string ``"default"``) hands control back to
    Pocket-TTS's own guess. Anything else is clamped to ``[0, 8]``: 0
    cuts the phoneme release, and past 8 the tail is longer than the
    150 ms of silence appended after it, so the knob has stopped
    meaning anything.
    """
    if value is None:
        return None
    if isinstance(value, str) and value.strip().lower() in {"default", "auto", ""}:
        return None
    try:
        return max(0, min(int(value), 8))
    except (TypeError, ValueError):
        return 1


def _parse_pcm_pre_roll_ms(value: Any) -> int:
    """Clamp ``tts.pcm_pre_roll_ms`` to a useful send-ahead.

    Floor 250 ms is the old localhost cushion; ceiling 1500 ms is three
    times a typical Tailscale+Wi-Fi spike and past that the barge-in
    pre-roll is just a longer leftover if cancel is lost.
    """
    try:
        ms = int(round(float(value)))
    except (TypeError, ValueError):
        return 600
    return max(250, min(1500, ms))


_GROUNDING_LINE_MODES: frozenset[str] = frozenset({"off", "replace", "split"})


def _parse_grounding_line_mode(value: Any) -> str:
    """Clamp ``agent.grounding_line_mode`` to the K16 mode set.

    Accepts ``"off"`` / ``"replace"`` / ``"split"`` (case-insensitive,
    whitespace-stripped). Anything else falls back to ``"off"`` with a
    debug log so a typo in the config never wedges the prompt. See the
    full mode table on
    :attr:`AgentSettings.grounding_line_mode`.
    """
    raw = str(value if value is not None else "off").strip().lower()
    if raw in _GROUNDING_LINE_MODES:
        return raw
    log.debug(
        "settings: invalid agent.grounding_line_mode=%r; falling back to 'off'",
        value,
    )
    return "off"


def _parse_task_file_allowed_roots(value: Any) -> tuple[dict[str, Any], ...]:
    """Normalise ``agent.task_file_allowed_roots`` into a tuple of dicts.

    Each entry must be a dict with at least ``label`` (non-empty
    string) + ``path`` (non-empty string). Optional ``read_only``
    defaults to ``True`` (phase 1 is read-only; the flag is plumbed
    for phase 2). Malformed entries are dropped with a debug log so
    a stray dict in user config never crashes the parser — boot-time
    validation in :func:`app.core.tasks.sandbox.validate_roots` is
    what surfaces the WARNING for bad paths. We deliberately *don't*
    validate ``label`` characters here (the sandbox does that
    consistently across boot + runtime config updates).

    Returns a tuple so the dataclass field is hashable, matching the
    convention used elsewhere in :class:`AgentSettings`.
    """
    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        log.debug(
            "settings: agent.task_file_allowed_roots ignored "
            "(not a list/tuple): %r",
            type(value).__name__,
        )
        return ()
    out: list[dict[str, Any]] = []
    for entry in value:
        if not isinstance(entry, dict):
            log.debug(
                "settings: agent.task_file_allowed_roots entry skipped "
                "(not a dict): %r",
                entry,
            )
            continue
        label = entry.get("label", "")
        path = entry.get("path", "")
        if not isinstance(label, str) or not label.strip():
            log.debug(
                "settings: agent.task_file_allowed_roots entry skipped "
                "(missing/empty label): %r",
                entry,
            )
            continue
        if not isinstance(path, str) or not path.strip():
            log.debug(
                "settings: agent.task_file_allowed_roots entry skipped "
                "(missing/empty path): %r",
                entry,
            )
            continue
        out.append(
            {
                "label": label.strip(),
                "path": path.strip(),
                "read_only": bool(entry.get("read_only", True)),
            }
        )
    return tuple(out)


def _parse_extension_list(value: Any) -> tuple[str, ...]:
    """Normalise an extension allow-list into a tuple of ``.ext`` strings.

    Accepts any iterable of strings. Strings are lowercased, stripped,
    and prefixed with ``.`` if missing. An empty string or non-string
    is silently dropped. Returns a tuple so the dataclass field stays
    hashable. An empty input tuple is the documented sentinel for
    "allow everything that passes the magic-byte text check".
    """
    if value is None:
        return ()
    if isinstance(value, str):
        # A bare string is ambiguous; treat as a single extension to
        # be forgiving toward config typos.
        value = [value]
    if not isinstance(value, (list, tuple)):
        log.debug(
            "settings: extension list ignored (not iterable): %r",
            type(value).__name__,
        )
        return ()
    out: list[str] = []
    seen: set[str] = set()
    for entry in value:
        if not isinstance(entry, str):
            continue
        ext = entry.strip().lower()
        if not ext:
            continue
        if not ext.startswith("."):
            ext = "." + ext
        if ext in seen:
            continue
        seen.add(ext)
        out.append(ext)
    return tuple(out)


_APPROVAL_MODES: frozenset[str] = frozenset({"ask", "auto"})


def _normalize_approval_mode(value: Any, *, default: str = "ask") -> str:
    """Clamp an approval mode to ``ask`` / ``auto`` (fallback ``ask``)."""
    raw = str(value if value is not None else default).strip().lower()
    if raw in _APPROVAL_MODES:
        return raw
    log.debug(
        "settings: invalid approval mode=%r; falling back to %r",
        value,
        default,
    )
    return default


def _parse_approval_overrides(value: Any) -> dict[str, str]:
    """Normalise ``agent.task_approval_overrides`` into ``{cap: mode}``.

    Keys are capability ids (free-text strings); values are clamped to
    ``ask`` / ``auto``. Non-dict input -> empty map. A value that isn't
    a valid mode is dropped (not coerced) so a typo doesn't silently
    flip a capability to ``auto``.
    """
    if not isinstance(value, dict):
        if value not in (None, {}):
            log.debug(
                "settings: agent.task_approval_overrides ignored "
                "(not a dict): %r",
                type(value).__name__,
            )
        return {}
    out: dict[str, str] = {}
    for key, mode in value.items():
        cap_id = str(key).strip()
        if not cap_id:
            continue
        raw = str(mode or "").strip().lower()
        if raw not in _APPROVAL_MODES:
            log.debug(
                "settings: task_approval_overrides[%r] dropped "
                "(invalid mode %r)",
                cap_id,
                mode,
            )
            continue
        out[cap_id] = raw
    return out


def _parse_vision_settings(value: Any) -> VisionSettings:
    """Build a :class:`VisionSettings` from the raw ``vision`` block.

    Missing / non-dict input yields the defaults (disabled). ``max_bytes``
    is clamped to ``[1 KiB, 64 MiB]``; ``max_edge`` to ``[256, 4096]``
    (below 256 the shrink costs detail without buying speed, above 4096
    nothing is gained because the model resamples anyway);
    ``timeout_seconds`` floors at 5s; ``in_turn_max_images`` to
    ``[1, 8]`` to match the per-message attachment cap;
    ``allowed_extensions`` reuses :func:`_parse_extension_list` (empty =
    allow all); ``model`` / prompts are trimmed strings.
    """
    raw = value if isinstance(value, dict) else {}
    defaults = VisionSettings()
    if "allowed_extensions" in raw:
        extensions = _parse_extension_list(raw.get("allowed_extensions"))
    else:
        extensions = defaults.allowed_extensions
    try:
        max_bytes = int(raw.get("max_bytes", defaults.max_bytes))
    except (TypeError, ValueError):
        max_bytes = defaults.max_bytes
    max_bytes = max(1024, min(64 * 1024 * 1024, max_bytes))
    try:
        max_edge = int(raw.get("max_edge", defaults.max_edge))
    except (TypeError, ValueError):
        max_edge = defaults.max_edge
    max_edge = max(256, min(4096, max_edge))
    try:
        timeout_seconds = int(raw.get("timeout_seconds", defaults.timeout_seconds))
    except (TypeError, ValueError):
        timeout_seconds = defaults.timeout_seconds
    timeout_seconds = max(5, timeout_seconds)
    try:
        in_turn_max_images = int(
            raw.get("in_turn_max_images", defaults.in_turn_max_images)
        )
    except (TypeError, ValueError):
        in_turn_max_images = defaults.in_turn_max_images
    in_turn_max_images = max(1, min(8, in_turn_max_images))
    try:
        in_turn_timeout_seconds = int(
            raw.get(
                "in_turn_timeout_seconds", defaults.in_turn_timeout_seconds,
            )
        )
    except (TypeError, ValueError):
        in_turn_timeout_seconds = defaults.in_turn_timeout_seconds
    # Floor at 5s (below that a warm call can't finish, so the feature is
    # just off); ceiling at 120s (a turn that hangs longer is broken
    # regardless of what the config asked for).
    in_turn_timeout_seconds = max(5, min(120, in_turn_timeout_seconds))
    try:
        in_turn_wait_seconds = int(
            raw.get("in_turn_wait_seconds", defaults.in_turn_wait_seconds)
        )
    except (TypeError, ValueError):
        in_turn_wait_seconds = defaults.in_turn_wait_seconds
    # Floor at 0 (queue-jump only, never wait) and ceiling at 180s. The
    # generous ceiling is deliberate: the thing being waited for is a
    # background worker holding the one GPU, whose median run is tens of
    # seconds, and giving up on that wait is how a share turns into "I
    # can see you attached something".
    in_turn_wait_seconds = max(0, min(180, in_turn_wait_seconds))
    model = str(raw.get("model", defaults.model) or "").strip()
    default_prompt = str(
        raw.get("default_prompt", defaults.default_prompt) or ""
    ).strip() or defaults.default_prompt
    in_turn_prompt = str(
        raw.get("in_turn_prompt", defaults.in_turn_prompt) or ""
    ).strip() or defaults.in_turn_prompt
    return VisionSettings(
        enabled=bool(raw.get("enabled", defaults.enabled)),
        model=model,
        max_bytes=max_bytes,
        max_edge=max_edge,
        timeout_seconds=timeout_seconds,
        allowed_extensions=extensions,
        default_prompt=default_prompt,
        in_turn_enabled=bool(
            raw.get("in_turn_enabled", defaults.in_turn_enabled)
        ),
        in_turn_max_images=in_turn_max_images,
        in_turn_timeout_seconds=in_turn_timeout_seconds,
        in_turn_wait_seconds=in_turn_wait_seconds,
        in_turn_prompt=in_turn_prompt,
    )


# PR 2: provider catalogue + role-assignment parsers + legacy migration.


def _norm_reasoning_effort(raw: Any) -> str:
    """Normalise a reasoning-effort hint to a trimmed lowercase string.

    Free-text on purpose: providers disagree on the allowed vocabulary
    (``minimal`` / ``none`` / ``low`` / ``medium`` / ``high`` / ``xhigh``
    and counting), so we don't restrict it — empty means "auto" (let the
    client keep its built-in default)."""
    if raw is None:
        return ""
    return str(raw).strip().lower()


# Valid values for ``LlmProvider.api_style`` (openai_compatible only).
_VALID_API_STYLES: frozenset[str] = frozenset(
    {"auto", "responses", "chat_completions"}
)


def _norm_api_style(raw: Any) -> str:
    """Normalise the OpenAI-compat surface selector to a known value.

    Anything unrecognised (including empty / None) falls back to
    ``"auto"`` — the historical per-model-name routing — so a
    hand-edited config can never wedge the client into an unknown mode.
    """
    value = str(raw or "").strip().lower()
    return value if value in _VALID_API_STYLES else "auto"


def _parse_llm_provider(payload: dict[str, Any]) -> LlmProvider | None:
    """Validate one entry from ``llm.providers``.

    Returns ``None`` when the entry is malformed (missing id, unknown
    kind, etc.) so callers can drop it without aborting the whole
    load.
    """
    if not isinstance(payload, dict):
        return None
    provider_id = str(payload.get("id", "") or "").strip()
    if not provider_id:
        return None
    kind = str(payload.get("kind", "") or "").strip().lower()
    if kind not in {"ollama", "openai_compatible"}:
        return None
    name = str(payload.get("name", "") or "").strip() or provider_id
    base_url = str(payload.get("base_url", "") or "").strip()
    headers_raw = payload.get("extra_headers") or {}
    if isinstance(headers_raw, dict):
        extra_headers = {
            str(k).strip(): str(v).strip()
            for k, v in headers_raw.items()
            if str(k).strip() and v is not None
        }
    else:
        extra_headers = {}
    timeout_raw = payload.get("timeout_seconds", 300)
    try:
        timeout_seconds = max(1, int(timeout_raw))
    except (TypeError, ValueError):
        timeout_seconds = 300
    prewarm_raw = payload.get("prewarm") or {}
    if not isinstance(prewarm_raw, dict):
        prewarm_raw = {}
    roles_raw = prewarm_raw.get("roles")
    if isinstance(roles_raw, list):
        prewarm_roles = [
            str(role).strip() for role in roles_raw if str(role).strip()
        ]
    else:
        prewarm_roles = [LLM_ROLE_WORKER_DEFAULT, LLM_ROLE_LIVE_POLICY]
    try:
        connect_timeout = max(
            1.0, min(60.0, float(prewarm_raw.get("connect_timeout_seconds", 5.0)))
        )
    except (TypeError, ValueError):
        connect_timeout = 5.0
    try:
        load_timeout = max(
            30.0, min(3600.0, float(prewarm_raw.get("load_timeout_seconds", 900.0)))
        )
    except (TypeError, ValueError):
        load_timeout = 900.0
    return LlmProvider(
        id=provider_id,
        name=name,
        kind=kind,
        base_url=base_url,
        api_key=str(payload.get("api_key", "") or "").strip(),
        api_key_env=str(payload.get("api_key_env", "") or "").strip(),
        extra_headers=extra_headers,
        timeout_seconds=timeout_seconds,
        keep_alive=str(payload.get("keep_alive", "30m") or "30m").strip() or "30m",
        dialect=(
            "lm_studio"
            if str(payload.get("dialect", "") or "").strip().lower()
            == "lm_studio"
            else ""
        ),
        prewarm=LmStudioPrewarmSettings(
            enabled=bool(prewarm_raw.get("enabled", False)),
            roles=prewarm_roles,
            connect_timeout_seconds=connect_timeout,
            load_timeout_seconds=load_timeout,
            required=bool(prewarm_raw.get("required", False)),
            # Loading models on one unified-memory host stays sequential.
            max_parallel_loads=1,
        ),
        reasoning_effort=_norm_reasoning_effort(
            payload.get("reasoning_effort")
        ),
        api_style=_norm_api_style(payload.get("api_style")),
        store=bool(payload.get("store", False)),
        think_num_predict_headroom=_opt_int(
            payload.get("think_num_predict_headroom"), default=8192, minimum=0,
        )
        or 0,
    )


def _opt_int(raw: Any, *, default: int | None, minimum: int = 0) -> int | None:
    """Coerce a JSON scalar to an int, or ``default`` when absent/garbage.

    ``None`` and ``""`` mean "not set" and yield ``default``; anything
    that parses is clamped to ``minimum``. Used for the optional
    numeric knobs (context windows, GPU layers, headroom) where a
    hand-edited string shouldn't abort the whole config load.
    """
    if raw is None or raw == "":
        return default
    try:
        return max(minimum, int(raw))
    except (TypeError, ValueError):
        return default


def _parse_llm_embedding(raw: Any) -> LlmEmbedding:
    """Validate the ``llm.embedding`` block."""
    payload = raw if isinstance(raw, dict) else {}
    defaults = LlmEmbedding()
    return LlmEmbedding(
        provider_id=(
            str(payload.get("provider_id", "") or "").strip()
            or defaults.provider_id
        ),
        model=(
            str(payload.get("model", "") or "").strip() or defaults.model
        ),
        num_ctx=_opt_int(
            payload.get("num_ctx", defaults.num_ctx), default=None, minimum=1,
        ),
        num_gpu=_opt_int(
            payload.get("num_gpu", defaults.num_gpu), default=None, minimum=0,
        ),
    )


def _parse_llm_route(payload: dict[str, Any]) -> LlmRoute | None:
    """Validate one entry from ``llm.routes``."""
    if not isinstance(payload, dict):
        return None
    provider_id = str(payload.get("provider_id", "") or "").strip()
    if not provider_id:
        return None
    ctx_raw = payload.get("context_window")
    try:
        context_window = (
            int(ctx_raw) if ctx_raw not in (None, "", 0) else None
        )
    except (TypeError, ValueError):
        context_window = None
    temp_raw = payload.get("temperature")
    try:
        temperature = float(temp_raw) if temp_raw not in (None, "") else None
    except (TypeError, ValueError):
        temperature = None
    max_tokens_raw = payload.get("max_tokens", 512)
    try:
        max_tokens = int(max_tokens_raw) if max_tokens_raw not in (None, "") else 512
    except (TypeError, ValueError):
        max_tokens = 512
    return LlmRoute(
        provider_id=provider_id,
        model=str(payload.get("model", "") or "").strip(),
        context_window=context_window,
        max_tokens=max_tokens,
        temperature=temperature,
        reasoning_effort=_norm_reasoning_effort(
            payload.get("reasoning_effort")
        ),
        contention_group=str(payload.get("contention_group", "") or "").strip(),
    )


def _parse_external_mcp_server(payload: dict[str, Any]) -> ExternalMcpServer | None:
    """Validate one entry from ``mcp_clients.servers``.

    Returns ``None`` for malformed rows (missing id, or a stdio server
    with no command, or an sse server with no url) so a single bad entry
    never aborts the whole load. Mirrors :func:`_parse_llm_provider`.
    """
    if not isinstance(payload, dict):
        return None
    server_id = str(payload.get("id", "") or "").strip()
    if not server_id:
        return None
    transport = str(payload.get("transport", "stdio") or "stdio").strip().lower()
    if transport not in {"stdio", "sse"}:
        transport = "stdio"
    command = str(payload.get("command", "") or "").strip()
    url = str(payload.get("url", "") or "").strip()
    if transport == "stdio" and not command:
        log.warning("mcp_clients: stdio server %r has no command, skipped", server_id)
        return None
    if transport == "sse" and not url:
        log.warning("mcp_clients: sse server %r has no url, skipped", server_id)
        return None
    args_raw = payload.get("args") or []
    args = tuple(str(a) for a in args_raw) if isinstance(args_raw, (list, tuple)) else ()
    env_raw = payload.get("env") or {}
    if isinstance(env_raw, dict):
        env = {
            str(k).strip(): str(v)
            for k, v in env_raw.items()
            if str(k).strip()
        }
    else:
        env = {}
    expose_raw = payload.get("expose_tools") or []
    expose_tools = (
        tuple(str(t).strip() for t in expose_raw if str(t).strip())
        if isinstance(expose_raw, (list, tuple))
        else ()
    )
    disabled_raw = payload.get("disabled_tools") or []
    disabled_tools = (
        tuple(str(t).strip() for t in disabled_raw if str(t).strip())
        if isinstance(disabled_raw, (list, tuple))
        else ()
    )
    timeout_raw = payload.get("timeout_seconds", 30.0)
    try:
        timeout_seconds = max(1.0, float(timeout_raw))
    except (TypeError, ValueError):
        timeout_seconds = 30.0
    return ExternalMcpServer(
        id=server_id,
        name=str(payload.get("name", "") or "").strip() or server_id,
        transport=transport,
        command=command,
        args=args,
        env=env,
        url=url,
        enabled=bool(payload.get("enabled", True)),
        autostart=bool(payload.get("autostart", True)),
        timeout_seconds=timeout_seconds,
        expose_tools=expose_tools,
        disabled_tools=disabled_tools,
    )


def _parse_external_mcp(raw: Any) -> ExternalMcpSettings:
    """Validate the ``mcp_clients`` config block.

    Drops malformed rows and skips duplicate ids; returns an empty
    catalogue when the block is missing/malformed.
    """
    if not isinstance(raw, dict):
        return ExternalMcpSettings()
    servers: list[ExternalMcpServer] = []
    seen_ids: set[str] = set()
    for entry in raw.get("servers") or []:
        parsed = _parse_external_mcp_server(entry)
        if parsed is None:
            continue
        if parsed.id in seen_ids:
            log.warning("mcp_clients: duplicate server id %r skipped", parsed.id)
            continue
        seen_ids.add(parsed.id)
        servers.append(parsed)
    return ExternalMcpSettings(servers=servers)


def _parse_plugins(raw: Any) -> PluginsSettings:
    """Validate the ``plugins`` config block.

    Returns defaults (enabled, no extra paths, no overrides) when missing
    or malformed. ``entries`` maps a plugin id to an optional enable
    override + opaque config dict.
    """
    if not isinstance(raw, dict):
        return PluginsSettings()
    paths_raw = raw.get("paths") or []
    paths = (
        [str(p).strip() for p in paths_raw if str(p).strip()]
        if isinstance(paths_raw, (list, tuple))
        else []
    )
    entries: dict[str, PluginEntry] = {}
    entries_raw = raw.get("entries") or {}
    if isinstance(entries_raw, dict):
        for key, value in entries_raw.items():
            pid = str(key).strip()
            if not pid or not isinstance(value, dict):
                continue
            enabled_raw = value.get("enabled")
            enabled = None if enabled_raw is None else bool(enabled_raw)
            config_raw = value.get("config") or {}
            config = dict(config_raw) if isinstance(config_raw, dict) else {}
            entries[pid] = PluginEntry(enabled=enabled, config=config)
    return PluginsSettings(
        enabled=bool(raw.get("enabled", True)),
        paths=paths,
        entries=entries,
    )


def _parse_weather_settings(raw: Any) -> WeatherSettings:
    """Validate the ``weather`` config block (H11).

    Returns defaults when missing/malformed so a hand-edited config never
    aborts boot. Coordinates are clamped to valid lat/lon ranges (or
    dropped to ``None``), ``units`` falls back to ``"metric"``, and the
    refresh interval is floored at 15 minutes.
    """
    defaults = WeatherSettings()
    if not isinstance(raw, dict):
        return defaults

    def _coord(key: str, lo: float, hi: float) -> float | None:
        val = raw.get(key)
        if val is None or val == "":
            return None
        try:
            num = float(val)
        except (TypeError, ValueError):
            return None
        if not lo <= num <= hi:
            return None
        return num

    units = str(raw.get("units", defaults.units) or defaults.units).strip().lower()
    if units not in ("metric", "imperial"):
        units = defaults.units
    try:
        interval = max(
            15, int(raw.get("refresh_interval_minutes", defaults.refresh_interval_minutes))
        )
    except (TypeError, ValueError):
        interval = defaults.refresh_interval_minutes
    try:
        timeout = max(1.0, float(raw.get("timeout_seconds", defaults.timeout_seconds)))
    except (TypeError, ValueError):
        timeout = defaults.timeout_seconds

    return WeatherSettings(
        provider=str(raw.get("provider", defaults.provider) or defaults.provider).strip().lower()
        or defaults.provider,
        geocoder=str(raw.get("geocoder", defaults.geocoder) or defaults.geocoder).strip().lower()
        or defaults.geocoder,
        location_name=str(raw.get("location_name", "") or "").strip()[:80],
        latitude=_coord("latitude", -90.0, 90.0),
        longitude=_coord("longitude", -180.0, 180.0),
        round_coordinates=raw.get("round_coordinates") is True,
        units=units,
        refresh_interval_minutes=interval,
        api_key=str(raw.get("api_key", "") or ""),
        api_key_env=str(
            raw.get("api_key_env", defaults.api_key_env) or defaults.api_key_env
        ).strip(),
        timeout_seconds=timeout,
    )


def _parse_llm(raw: Any) -> LlmSettings:
    """Validate the ``llm`` config block.

    Returns an :class:`LlmSettings` with no providers when the block is
    missing or malformed; the caller (``load_settings``) then runs
    :func:`_migrate_legacy_llm` to synthesise providers + routes from
    the pre-consolidation ``chat_llm`` + ``ollama`` blocks.
    """
    if not isinstance(raw, dict):
        return LlmSettings()
    providers: list[LlmProvider] = []
    seen_ids: set[str] = set()
    for entry in raw.get("providers") or []:
        parsed = _parse_llm_provider(entry)
        if parsed is None:
            continue
        if parsed.id in seen_ids:
            log.warning("llm: duplicate provider id %r skipped", parsed.id)
            continue
        seen_ids.add(parsed.id)
        providers.append(parsed)
    routes: dict[str, LlmRoute] = {}
    raw_routes = raw.get("routes") or {}
    if isinstance(raw_routes, dict):
        for role, route_payload in raw_routes.items():
            role_name = str(role or "").strip()
            if not role_name:
                continue
            parsed_route = _parse_llm_route(route_payload)
            if parsed_route is None:
                continue
            routes[role_name] = parsed_route
    return LlmSettings(
        providers=providers,
        routes=routes,
        embedding=_parse_llm_embedding(raw.get("embedding")),
        approved_origins={
            role: address for role, address in (raw.get("approved_origins") or {}).items()
            if role in {"embedding", "worker_default", "live_policy"} and isinstance(address, str)
        } if isinstance(raw.get("approved_origins"), dict) else {},
    )


_LEGACY_CHAT_PROVIDER_ID = "chat_migrated"

# ``user.json`` keys the consolidation retired. Pruned in place by
# :func:`_migrate_legacy_llm_config` once their content has been folded
# into the ``llm`` block, so they can't resurface through the deep-merge
# on the next boot or a settings round-trip.
_RETIRED_CONFIG_KEYS: tuple[str, ...] = ("chat_llm", "ollama")


def _migrate_legacy_llm(
    *,
    chat_llm: dict[str, Any],
    ollama: dict[str, Any],
) -> LlmSettings:
    """Synthesise an :class:`LlmSettings` from the retired config blocks.

    Called by :func:`load_settings` when ``llm.providers`` is empty,
    which happens exactly once: on the first boot after the
    consolidation, for a ``user.json`` that still carries the old
    ``chat_llm`` / ``ollama`` blocks.
    :func:`_migrate_legacy_llm_config` then persists the result and
    deletes the old blocks, so later boots parse ``llm`` directly.

    Migration rules:

    1. Synthesize ``local_ollama`` from the old ``ollama.*`` block.
    2. If ``chat_llm.provider == "ollama"`` and its base_url matches the
       local one, route ``main_chat -> local_ollama``.
    3. Otherwise synthesize a second provider (id from
       ``chat_llm.provider_preset`` when set, else ``chat_migrated``)
       and point ``main_chat`` at it.
    4. Route ``worker_default`` + ``workflow -> local_ollama`` always.
    5. Fold the ``ollama.embedding_*`` keys into ``llm.embedding``.
    """
    chat_llm = chat_llm if isinstance(chat_llm, dict) else {}
    ollama = ollama if isinstance(ollama, dict) else {}

    timeout = _opt_int(ollama.get("timeout"), default=300, minimum=1) or 300
    legacy_chat_model = str(ollama.get("chat_model", "") or "").strip()
    legacy_ctx = _opt_int(ollama.get("context_window"), default=None, minimum=1)

    # Step 1: local_ollama from the old ``ollama`` block.
    local_provider = LlmProvider(
        id=_LOCAL_OLLAMA_ID,
        name="Local Ollama",
        kind="ollama",
        base_url=(
            str(ollama.get("base_url", "") or "").strip()
            or DEFAULT_OLLAMA_BASE_URL
        ),
        timeout_seconds=timeout,
        keep_alive=str(chat_llm.get("keep_alive", "30m") or "30m").strip(),
        think_num_predict_headroom=_opt_int(
            ollama.get("think_num_predict_headroom"), default=8192, minimum=0,
        )
        or 0,
    )
    providers = [local_provider]

    # Steps 2-3: where does ``main_chat`` go?
    chat_provider_id = _LOCAL_OLLAMA_ID
    chat_kind = str(chat_llm.get("provider", "ollama") or "ollama").strip().lower()
    chat_base = str(chat_llm.get("base_url", "") or "").strip()
    chat_effort = _norm_reasoning_effort(chat_llm.get("reasoning_effort"))
    chat_is_local = chat_kind == "ollama" and (
        not chat_base or _urls_match(chat_base, local_provider.base_url)
    )

    if not chat_is_local:
        preset = str(chat_llm.get("provider_preset", "") or "").strip().lower()
        candidate_id = preset or _LEGACY_CHAT_PROVIDER_ID
        if candidate_id == _LOCAL_OLLAMA_ID:
            candidate_id = _LEGACY_CHAT_PROVIDER_ID
        if chat_kind not in {"ollama", "openai_compatible"}:
            chat_kind = "openai_compatible"
        headers_raw = chat_llm.get("extra_headers")
        remote_provider = LlmProvider(
            id=candidate_id,
            name=(preset.replace("_", " ").title() if preset else "Chat provider"),
            kind=chat_kind,
            base_url=chat_base,
            api_key=str(chat_llm.get("api_key", "") or "").strip(),
            api_key_env=str(chat_llm.get("api_key_env", "") or "").strip(),
            extra_headers=(
                {str(k): str(v) for k, v in headers_raw.items() if k and v}
                if isinstance(headers_raw, dict)
                else {}
            ),
            timeout_seconds=timeout,
            keep_alive=str(chat_llm.get("keep_alive", "30m") or "30m").strip(),
            reasoning_effort=chat_effort,
            api_style=_norm_api_style(chat_llm.get("api_style")),
        )
        providers.append(remote_provider)
        chat_provider_id = remote_provider.id

    chat_temp = chat_llm.get("temperature")
    try:
        chat_temperature = (
            float(chat_temp) if chat_temp not in (None, "") else None
        )
    except (TypeError, ValueError):
        chat_temperature = None

    # Step 4: routes. worker_default and workflow are identical so they
    # resolve to the SAME cached client (the cache key is
    # (kind, base_url, api_key)) -- one Ollama instance, no extra VRAM.
    worker_route = LlmRoute(
        provider_id=_LOCAL_OLLAMA_ID,
        model=legacy_chat_model,
        context_window=legacy_ctx,
        max_tokens=512,
    )
    routes: dict[str, LlmRoute] = {
        LLM_ROLE_MAIN_CHAT: LlmRoute(
            provider_id=chat_provider_id,
            model=(
                str(chat_llm.get("model", "") or "").strip() or legacy_chat_model
            ),
            context_window=_opt_int(
                chat_llm.get("context_window"), default=None, minimum=1,
            ),
            max_tokens=_opt_int(
                chat_llm.get("max_tokens"), default=512, minimum=0,
            )
            or 0,
            temperature=chat_temperature,
            reasoning_effort=chat_effort,
        ),
        LLM_ROLE_WORKER_DEFAULT: worker_route,
        LLM_ROLE_WORKFLOW: replace(worker_route),
        LLM_ROLE_LIVE_POLICY: default_live_policy_route(_LOCAL_OLLAMA_ID),
    }

    # Step 5: embeddings.
    embedding = LlmEmbedding(
        provider_id=_LOCAL_OLLAMA_ID,
        model=(
            str(ollama.get("embedding_model", "") or "").strip()
            or LlmEmbedding().model
        ),
        num_ctx=_opt_int(
            ollama.get("embedding_num_ctx"), default=None, minimum=1,
        ),
        num_gpu=_opt_int(
            ollama.get("embedding_num_gpu"), default=None, minimum=0,
        ),
    )
    return LlmSettings(providers=providers, routes=routes, embedding=embedding)


def _urls_match(a: str, b: str) -> bool:
    """Loose URL equality for legacy-migration purposes.

    Trailing slash + case are normalised so
    ``"http://127.0.0.1:11434"`` and ``"http://127.0.0.1:11434/"``
    are treated as the same provider entry.
    """
    return (a or "").strip().rstrip("/").lower() == (b or "").strip().rstrip("/").lower()


def llm_provider_to_dict(
    provider: LlmProvider, *, api_key: str | None = None,
) -> dict[str, Any]:
    """Serialise one catalogue entry for ``user.json``.

    ``api_key`` overrides the in-memory value so callers can substitute
    the keychain sentinel (``""``) for a secret that was stashed in the
    OS keychain instead of written to disk.
    """
    return {
        "id": provider.id,
        "name": provider.name,
        "kind": provider.kind,
        "base_url": provider.base_url,
        "api_key": provider.api_key if api_key is None else api_key,
        "api_key_env": provider.api_key_env,
        "extra_headers": dict(provider.extra_headers or {}),
        "timeout_seconds": int(provider.timeout_seconds or 300),
        "keep_alive": provider.keep_alive,
        "dialect": provider.dialect,
        "prewarm": {
            "enabled": bool(provider.prewarm.enabled),
            "roles": list(provider.prewarm.roles),
            "connect_timeout_seconds": float(
                provider.prewarm.connect_timeout_seconds
            ),
            "load_timeout_seconds": float(provider.prewarm.load_timeout_seconds),
            "required": bool(provider.prewarm.required),
            "max_parallel_loads": 1,
        },
        "reasoning_effort": provider.reasoning_effort,
        "api_style": provider.api_style,
        "store": bool(provider.store),
        "think_num_predict_headroom": int(
            provider.think_num_predict_headroom or 0
        ),
    }


def llm_route_to_dict(route: LlmRoute) -> dict[str, Any]:
    """Serialise one role assignment for ``user.json``."""
    return {
        "provider_id": route.provider_id,
        "model": route.model,
        "context_window": route.context_window,
        "max_tokens": int(route.max_tokens or 0),
        "temperature": route.temperature,
        "reasoning_effort": route.reasoning_effort,
        "contention_group": getattr(route, "contention_group", "") or "",
    }


def llm_settings_to_dict(
    llm: LlmSettings, *, api_keys: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Serialise the whole ``llm`` block for ``user.json``.

    ``api_keys`` maps provider id -> the value to write for that
    provider's key (see :func:`llm_provider_to_dict`); providers absent
    from the mapping keep their in-memory value.
    """
    keys = api_keys or {}
    return {
        "approved_origins": dict(llm.approved_origins),
        "providers": [
            llm_provider_to_dict(p, api_key=keys.get(p.id))
            for p in llm.providers
        ],
        "routes": {
            role: llm_route_to_dict(route) for role, route in llm.routes.items()
        },
        "embedding": {
            "provider_id": llm.embedding.provider_id,
            "model": llm.embedding.model,
            "num_ctx": llm.embedding.num_ctx,
            "num_gpu": llm.embedding.num_gpu,
        },
    }


def prune_user_override_keys(
    *keys: str, path: Path | None = None,
) -> list[str]:
    """Delete top-level ``keys`` from ``user.json``; return those removed.

    Retiring a config block is only half the job: as long as the key
    survives in ``user.json`` it keeps winning the deep-merge and keeps
    reappearing in settings round-trips. Migrations call this once the
    block's content has been folded into its replacement. Best-effort —
    a write failure is logged and swallowed, because the in-memory load
    already ignores the retired keys.
    """
    target = path or USER_CONFIG_PATH
    with _user_override_lock:
        if not target.is_file():
            return []
        try:
            existing = _read_config(target)
        except Exception:
            return []
        removed = [key for key in keys if key in existing]
        if not removed:
            return []
        pruned = {k: v for k, v in existing.items() if k not in removed}
        try:
            _write_user_overrides(target, pruned)
        except Exception:
            log.warning("pruning retired config keys failed", exc_info=True)
            return []
        return removed


def _migrate_legacy_llm_config(llm: LlmSettings, *, path: Path | None = None) -> None:
    """Persist the migrated ``llm`` block and delete the retired keys.

    Runs at most once per install: after it writes, ``user.json`` has a
    populated ``llm.providers`` so :func:`load_settings` never calls
    :func:`_migrate_legacy_llm` again, and the ``chat_llm`` / ``ollama``
    blocks are gone so they can't shadow it.
    """
    target = path or USER_CONFIG_PATH
    try:
        existing = _read_config(target) if target.is_file() else {}
    except Exception:
        existing = {}
    if not any(key in existing for key in _RETIRED_CONFIG_KEYS):
        # Nothing to migrate from — a fresh install running on the
        # shipped defaults. Don't write anything.
        return
    try:
        persist_user_overrides({"llm": llm_settings_to_dict(llm)}, path=target)
    except Exception:
        log.warning("persisting migrated llm block failed", exc_info=True)
        return
    removed = prune_user_override_keys(*_RETIRED_CONFIG_KEYS, path=target)
    log.info(
        "config migration: folded %s into the llm block",
        ", ".join(removed) or "(nothing)",
    )


def _migrate_legacy_audio_keys(user_path: Path) -> None:
    """One-shot migration: drop ``audio.microphone_device`` /
    ``audio.output_device`` / ``audio.live_*`` from ``user.json``.

    These keys used to drive the server-side ``sounddevice`` stack;
    they're meaningless now that the browser owns the audio
    interfaces. We rewrite the file with the keys removed so
    upgraded users don't see them resurface in
    :func:`patch_user_overrides` round-trips.
    """
    with _user_override_lock:
        if not user_path.is_file():
            return
        try:
            existing = deepcopy(_read_config(user_path))
        except Exception:
            return
        audio_block = existing.get("audio")
        if not isinstance(audio_block, dict):
            return
        stale_keys = (
            "microphone_device",
            "output_device",
            "live_input_mode",
            "live_ptt_type",
            "live_ptt_key",
            "live_ptt_mouse_button",
            "live_ptt_toggle",
        )
        removed = [k for k in stale_keys if k in audio_block]
        if not removed:
            return
        for key in removed:
            audio_block.pop(key, None)
        try:
            _write_user_overrides(user_path, existing)
        except Exception:
            # Migration is best-effort; the in-memory load below already
            # ignores these keys, so a write failure is non-fatal.
            return


def load_settings(config_path: Path | None = None, *, read_only: bool = False) -> AppSettings:
    # Strip legacy server-audio keys before the first read so a stale
    # ``user.json`` never re-introduces them via deep-merge.
    if not read_only:
        try:
            _migrate_legacy_audio_keys(USER_CONFIG_PATH)
        except Exception:
            pass
    if config_path is not None:
        base = _read_config(config_path)
    else:
        base = _read_merged_overrides(DEFAULT_CONFIG_PATH)
    user = _read_merged_overrides(USER_CONFIG_PATH)
    raw = _deep_merge(base, user)

    assistant = raw.get("assistant", {}) or {}
    audio = raw.get("audio", {}) or {}
    stt = raw.get("stt", {}) or {}
    tts = raw.get("tts", {}) or {}
    agent_raw = raw.get("agent", {}) or {}
    logging_raw = raw.get("logging", {}) or {}
    mcp_server_raw = raw.get("mcp_server", {}) or {}
    web_server_raw = raw.get("web_server", {}) or {}
    memory_raw = raw.get("memory", {}) or {}
    llm_raw = raw.get("llm", {}) or {}
    tools_raw = raw.get("tools", {}) or {}
    search_raw = raw.get("search", {}) or {}
    weather_raw = raw.get("weather", {}) or {}
    endpointing_raw = raw.get("endpointing", {}) or {}
    avatar_raw = raw.get("avatar", {}) or {}

    settings = AppSettings(
        assistant=AssistantSettings(
            name=_required(assistant, "name"),
            remember_history=bool(_required(assistant, "remember_history")),
            user_id=str(assistant.get("user_id", "default") or "default").strip() or "default",
            user_display_name=str(assistant.get("user_display_name", "") or "").strip()[:32],
            tts_length_scale=_normalize_tts_length_scale(assistant.get("tts_length_scale")),
        ),
        # Placeholder; rebuilt from the resolved ``llm`` block below,
        # once the legacy migration + workflow backfill have run.
        ollama=OllamaSettings(base_url=DEFAULT_OLLAMA_BASE_URL),
        audio=AudioSettings(
            sample_rate=int(_required(audio, "sample_rate")),
            channels=int(_required(audio, "channels")),
            enable_microphone=bool(_required(audio, "enable_microphone")),
            vad_level_threshold=float(audio.get("vad_level_threshold", 0.02)),
            vad_silence_seconds=float(audio.get("vad_silence_seconds", 1.0)),
            barge_in_enabled=bool(audio.get("barge_in_enabled", True)),
            earcons_enabled=bool(audio.get("earcons_enabled", True)),
        ),
        stt=SttSettings(
            model=str(stt.get("model", "base")),
            language=(
                str(stt.get("language")).strip() if stt.get("language") is not None else None
            ),
            # Unknown values fall back to "auto" rather than being passed
            # through, so a typo can't hard-fail recorder init.
            device=(
                str(stt.get("device", "auto")).strip().lower()
                if str(stt.get("device", "auto")).strip().lower() in {"auto", "cuda", "cpu"}
                else "auto"
            ),
            compute_type=(str(stt.get("compute_type", "default")).strip() or "default"),
            enabled=bool(stt.get("enabled", True)),
        ),
        tts=TtsSettings(
            provider=str(tts.get("provider", "pocket-tts")),
            voice=str(tts.get("voice", "")),
            enabled=bool(tts.get("enabled", True)),
            pocket_tts_voice=str(tts.get("pocket_tts_voice", "alba")),
            pocket_tts_temp=float(tts.get("pocket_tts_temp", 0.7)),
            pocket_tts_custom_voices_dir=str(tts.get("pocket_tts_custom_voices_dir", "")),
            pocket_tts_frames_after_eos=_parse_frames_after_eos(
                tts.get("pocket_tts_frames_after_eos", 1),
            ),
            pitch_preserving_speed=bool(
                tts.get("pitch_preserving_speed", True),
            ),
            loudness_target_dbfs=_parse_loudness_target(
                tts.get("loudness_target_dbfs", -26.0),
            ),
            timbre_match_limit_db=_parse_timbre_limit(
                tts.get("timbre_match_limit_db", 4.0),
            ),
            speech_rate_match_limit=_parse_speech_rate_limit(
                tts.get("speech_rate_match_limit", 0.15),
            ),
            pcm_pre_roll_ms=_parse_pcm_pre_roll_ms(
                tts.get("pcm_pre_roll_ms", 600),
            ),
            providers=_parse_tts_providers(tts.get("providers")),
        ),
        agent=parse_agent_settings(agent_raw),
        logging=LoggingSettings(
            level=str(logging_raw.get("level", "INFO")).strip().upper() or "INFO",
            module_levels={
                str(name): str(level).strip().upper()
                for name, level in (logging_raw.get("module_levels") or {}).items()
                if name and level
            },
            file_enabled=bool(logging_raw.get("file_enabled", True)),
            file_path=str(logging_raw.get("file_path", "data/app.log") or "data/app.log"),
            file_max_bytes=max(64 * 1024, int(logging_raw.get("file_max_bytes", 5 * 1024 * 1024))),
            file_backup_count=max(0, int(logging_raw.get("file_backup_count", 5))),
            prompt_cache_log_enabled=bool(
                logging_raw.get("prompt_cache_log_enabled", False),
            ),
            prompt_cache_log_path=str(
                logging_raw.get("prompt_cache_log_path")
                or "data/prompt-cache.jsonl"
            ),
            prompt_cache_log_max_bytes=max(
                64 * 1024,
                int(logging_raw.get("prompt_cache_log_max_bytes", 2 * 1024 * 1024)),
            ),
            prompt_cache_log_backup_count=max(
                0, int(logging_raw.get("prompt_cache_log_backup_count", 2)),
            ),
            private_text_enabled=logging_raw.get("private_text_enabled") is True,
            ui_log_enabled=bool(logging_raw.get("ui_log_enabled", False)),
            ui_log_categories=[
                str(token).strip().lower()
                for token in (
                    logging_raw.get("ui_log_categories")
                    or ["ws", "channel", "settings", "voice", "audio"]
                )
                if str(token).strip()
            ],
            ui_log_max_batch=max(1, min(500, int(logging_raw.get("ui_log_max_batch", 50)))),
            ui_log_max_payload_bytes=max(
                256, min(64 * 1024, int(logging_raw.get("ui_log_max_payload_bytes", 2048))),
            ),
        ),
        mcp_server=McpServerSettings(
            enabled=bool(mcp_server_raw.get("enabled", True)),
            host=str(mcp_server_raw.get("host", "127.0.0.1") or "127.0.0.1").strip() or "127.0.0.1",
            port=max(1, int(mcp_server_raw.get("port", 6274))),
        ),
        mcp_clients=_parse_external_mcp(raw.get("mcp_clients", {})),
        plugins=_parse_plugins(raw.get("plugins", {})),
        web_server=WebServerSettings(
            enabled=bool(web_server_raw.get("enabled", True)),
            host=str(web_server_raw.get("host", "127.0.0.1") or "127.0.0.1").strip() or "127.0.0.1",
            port=max(1, int(web_server_raw.get("port", 6275))),
        ),
        memory=parse_memory_settings(memory_raw),
        llm=_parse_llm(llm_raw),  # migrated below when the catalogue is empty
        tools=ToolsSettings(
            enabled=bool(tools_raw.get("enabled", True)),
            get_time=bool(tools_raw.get("get_time", True)),
            recall=bool(tools_raw.get("recall", True)),
            conversation_history=bool(tools_raw.get("conversation_history", True)),
            daily_overviews=bool(tools_raw.get("daily_overviews", True)),
            archive_timezone=str(tools_raw.get("archive_timezone", "system") or "system"),
            recall_topic=bool(tools_raw.get("recall_topic", True)),
            recall_concept=bool(tools_raw.get("recall_concept", True)),
            recall_self_history=bool(
                tools_raw.get("recall_self_history", True)
            ),
            recall_hypotheses=bool(
                tools_raw.get("recall_hypotheses", True)
            ),
            web_search=bool(tools_raw.get("web_search", True)),
            world=bool(tools_raw.get("world", True)),
            goals=bool(tools_raw.get("goals", True)),
            calendar=bool(tools_raw.get("calendar", False)),
            reminders=bool(tools_raw.get("reminders", True)),
            workflow=bool(tools_raw.get("workflow", True)),
            weather=bool(tools_raw.get("weather", True)),
            activity=bool(tools_raw.get("activity", True)),
        ),
        search=SearchSettings(
            provider=(
                str(search_raw.get("provider", "duckduckgo") or "duckduckgo")
                .strip()
                .lower()
            ),
            api_key=str(search_raw.get("api_key", "") or ""),
            api_key_env=str(
                search_raw.get("api_key_env", "LANGSEARCH_API_KEY")
                or "LANGSEARCH_API_KEY"
            ).strip(),
            langsearch_summary=bool(search_raw.get("langsearch_summary", True)),
            langsearch_freshness=str(
                search_raw.get("langsearch_freshness", "noLimit") or "noLimit"
            ).strip(),
            langsearch_count=max(
                1, min(10, int(search_raw.get("langsearch_count", 10)))
            ),
            fallback_to_duckduckgo=bool(
                search_raw.get("fallback_to_duckduckgo", True)
            ),
            timeout_seconds=max(
                1.0, float(search_raw.get("timeout_seconds", 12.0))
            ),
            langsearch_min_interval_seconds=max(
                0.0,
                float(
                    search_raw.get("langsearch_min_interval_seconds", 1.1)
                ),
            ),
            query_reformulation_enabled=bool(
                search_raw.get("query_reformulation_enabled", True)
            ),
            brain_tool_enabled=bool(search_raw.get("brain_tool_enabled", True)),
            save_brain_searches=bool(search_raw.get("save_brain_searches", True)),
            wikidata_enabled=search_raw.get("wikidata_enabled") is True,
            art_enabled=search_raw.get("art_enabled") is True,
            art_images_enabled=search_raw.get("art_images_enabled") is True,
            musicbrainz_contact=search_raw.get("musicbrainz_contact", ""),
            brain_timeout_seconds=max(
                1.0, float(search_raw.get("brain_timeout_seconds", 6.0))
            ),
        ),
        weather=_parse_weather_settings(weather_raw),
        endpointing=EndpointingSettings(
            enabled=bool(endpointing_raw.get("enabled", True)),
            use_partial_transcript=bool(
                endpointing_raw.get("use_partial_transcript", True)
            ),
            phrase_silence_seconds=max(
                0.2, float(endpointing_raw.get("phrase_silence_seconds", 1.0))
            ),
            turn_silence_seconds=max(
                0.4, float(endpointing_raw.get("turn_silence_seconds", 3.0))
            ),
            fast_close_silence_seconds=max(
                0.1, float(endpointing_raw.get("fast_close_silence_seconds", 0.6))
            ),
            hesitation_extend_to_turn=bool(
                endpointing_raw.get("hesitation_extend_to_turn", True)
            ),
            barge_in_min_speech_seconds=max(
                0.0, float(endpointing_raw.get("barge_in_min_speech_seconds", 0.7))
            ),
            hesitation_markers=[
                str(x) for x in (endpointing_raw.get("hesitation_markers") or []) if x
            ],
            sentence_final_markers=[
                str(x) for x in (endpointing_raw.get("sentence_final_markers") or []) if x
            ],
        ),
        avatar=AvatarSettings(
            root_dir=str(
                avatar_raw.get("root_dir", "data/personas/active/Alexia")
                or "data/personas/active/Alexia"
            ).strip(),
            entry_filename=str(
                avatar_raw.get("entry_filename", "Alexia.model3.json")
                or "Alexia.model3.json"
            ).strip(),
            scale_multiplier=max(
                0.1, min(8.0, float(avatar_raw.get("scale_multiplier", 1.0) or 1.0))
            ),
            auto_outfit=(
                str(avatar_raw.get("auto_outfit", "auto") or "auto").strip().lower()
                if str(avatar_raw.get("auto_outfit", "auto") or "auto").strip().lower()
                in OUTFIT_MODES
                else "auto"
            ),
            expressiveness=max(0.0, min(1.5, float(avatar_raw.get("expressiveness", 1.0) or 1.0))),
            mood_inertia_damping=bool(
                avatar_raw.get("mood_inertia_damping", True),
            ),
            accessory_state=_load_accessory_state(avatar_raw.get("accessory_state")),
        ),
    )

    # ── One-shot migration off the retired chat_llm / ollama blocks ──
    #
    # An empty catalogue means this install predates the consolidation.
    # Synthesise providers + routes + embedding from the old blocks and
    # (on a real boot, not a test load of an explicit config file)
    # persist the result so the next load parses ``llm`` directly.
    if not settings.llm.providers:
        settings.llm = _migrate_legacy_llm(
            chat_llm=raw.get("chat_llm", {}) or {},
            ollama=raw.get("ollama", {}) or {},
        )
        if config_path is None and not read_only:
            _migrate_legacy_llm_config(settings.llm)

    # Backfill the workflow route for installs that migrated before the
    # nested-workflow feature shipped (persisted routes without a
    # ``workflow`` entry). Mirror ``worker_default`` so it shares the
    # same cached client -- no extra VRAM, no behaviour change.
    if (
        LLM_ROLE_WORKFLOW not in settings.llm.routes
        and LLM_ROLE_WORKER_DEFAULT in settings.llm.routes
    ):
        settings.llm.routes[LLM_ROLE_WORKFLOW] = replace(
            settings.llm.routes[LLM_ROLE_WORKER_DEFAULT],
        )

    # Backfill Live policy for installs that predate Pass 6. Default is
    # a distinct small local model so it does not share the worker
    # VRAM lane unless the user later points it at the same tag.
    if LLM_ROLE_LIVE_POLICY not in settings.llm.routes:
        local = local_ollama_provider(settings.llm)
        settings.llm.routes[LLM_ROLE_LIVE_POLICY] = default_live_policy_route(
            local.id,
        )

    # Pass 6 shipped ``max_tokens`` 64. The 4B writes a short
    # ``arguments.reasoning`` and the cap clipped the JSON closed.
    # Raise that exact legacy value; any other cap is a user choice.
    live_route = settings.llm.routes.get(LLM_ROLE_LIVE_POLICY)
    if (
        live_route is not None
        and int(live_route.max_tokens or 0) == _LEGACY_LIVE_POLICY_MAX_TOKENS
    ):
        settings.llm.routes[LLM_ROLE_LIVE_POLICY] = replace(
            live_route,
            max_tokens=_DEFAULT_LIVE_POLICY_MAX_TOKENS,
        )
        if config_path is None and not read_only:
            try:
                persist_user_overrides(
                    {
                        "llm": {
                            "routes": {
                                LLM_ROLE_LIVE_POLICY: {
                                    "max_tokens": _DEFAULT_LIVE_POLICY_MAX_TOKENS,
                                },
                            },
                        },
                    },
                )
            except Exception:
                log.warning(
                    "persisting live_policy max_tokens bump failed",
                    exc_info=True,
                )

    # Derive the transport defaults now that ``llm`` is final.
    main_route = settings.llm.routes.get(LLM_ROLE_MAIN_CHAT)
    settings.ollama = transport_for_provider(
        (
            find_provider(settings.llm, main_route.provider_id)
            if main_route is not None
            else None
        )
        or local_ollama_provider(settings.llm),
        route=main_route,
    )

    return settings
