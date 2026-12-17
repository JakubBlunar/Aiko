"""Background extractor that mines durable facts out of a chat transcript.

Triggered by :class:`SummaryWorker` right after a successful
``save_summary``: at that point the conversation is paused, the GPU is free,
and there's a fresh batch of unsummarized turns whose long-term-relevant
content we want to capture.

The extractor runs ONE ``chat_json`` call on the configured worker route.
The model is asked for a JSON list of memories:

    {"memories": [
        {"content": "...", "kind": "preference", "salience": 0.7,
         "temporal_type": "durable", "event_time": null}, ...
    ]}

Each candidate is validated, embedded, and pushed into :class:`MemoryStore`,
which dedupes against already-stored near-duplicates.

Schema v10 — the prompt now carries the current date so the extractor can
resolve relative phrases ("yesterday", "tonight at 8", "next Monday") into
absolute ISO-8601 ``event_time`` and a ``temporal_type`` classification.
``relevance_until`` is derived server-side from the type so the LLM only
needs to think about *what* the memory is, not *how long* it stays fresh.

The extractor keeps a **watermark** per session (H31). It rides on
:class:`SummaryWorker`, which advances its own watermark and fires once
every ``summary_min_unsummarized_messages`` new messages; the extractor
used to read the trailing ``max_window_messages`` regardless, so every turn
was mined about five times over and each re-read was an independent chance
to duplicate the claim or mis-assign its owner. Now only messages after the
watermark are offered for extraction, with the rows before it rendered as
labelled read-only context so a pronoun at the boundary still resolves.
"""
from __future__ import annotations

import json
from functools import partial
from copy import deepcopy
import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Callable

from app.core.infra.chat_database import ChatDatabase, MessageRow
from app.core.memory.memory_store import (
    VALID_KINDS,
    VALID_PROVENANCE,
    VALID_TEMPORAL_TYPES,
    MemoryStore,
    _DEFAULT_PROVENANCE,
    _DEFAULT_TEMPORAL_TYPE,
    derive_relevance_until,
)
from app.core.session.session_text_utils import resolve_user_name, speaker_labels
from app.llm.chat_client import content_looks_complete
from app.llm.embedder import Embedder
from app.llm.ollama_client import OllamaClient
from app.core.infra import timephrase
from app.core.proactive.worker_prompt_budget import (
    pack_worker_prompt, report_worker_prompt,
)
from app.core.memory.actor_revision import prepare_actor_changes
from app.core.memory.item_reference import prepare_item_references
from app.core.memory.memory_admission import admit_source_note
from app.core.memory.request_wording import immediate_changes, prepare_changes, prepare_exchanges
from app.core.memory.self_taste import taste_reminder
from app.core.memory.name_scope import news_reminder
from app.core.memory.activity_reports import feature_reminder, separate_aspirations
from app.core.memory.reported_timing import collective_reminder
from app.core.memory.reported_action import transition_report


log = logging.getLogger("app.memory_extractor")


# The relevance-window table and its derivation now live next to the
# writer in ``memory_store``, because ``MemoryStore.add`` can change a
# row's temporal type and therefore has to be able to recompute the
# expiry that type implies (H40). Re-exported under the old private names
# so existing importers keep working.
_derive_relevance_until = derive_relevance_until


def _parse_iso(value: str | None) -> datetime | None:
    """Best-effort ISO-8601 -> aware datetime, with tz-naive promotion to UTC."""
    if not value:
        return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    # Normalize trailing ``Z`` (which fromisoformat doesn't accept on
    # Python 3.10) to ``+00:00`` so we don't lose zone info.
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _build_system_prompt(
    user_display_name: str = "the user",
    *,
    today: datetime | None = None,
    max_memories: int = 5,
) -> str:
    """System prompt for the memory extractor, name- and date-templated.

    Resolved at run time so a rename via the onboarding modal takes
    effect on the next sweep without restarting the worker. The
    ``today`` anchor is what lets the LLM resolve relative phrases
    ("yesterday", "tonight", "next Monday") to absolute ISO-8601 in
    ``event_time``; without it, the model has no way to know what
    "yesterday" means.
    """
    name = user_display_name or "the user"
    if today is None:
        today = timephrase.utcnow().astimezone()
    today_human = today.strftime("%A, %B %d, %Y, %H:%M %Z").strip()
    today_iso = today.isoformat()
    valid_types = ", ".join(VALID_TEMPORAL_TYPES)
    valid_provenance = ", ".join(VALID_PROVENANCE)
    return (
        f"You extract useful memories from a dated chat between {name} and Aiko. "
        "Keep durable preferences, projects, relationships, significant events and "
        "specific unresolved intentions; skip throwaway chatter, single-turn moods, "
        "nonrecurring jokes, and duplicates of existing memories. Abstain when nothing "
        "new matters. A request to look up a fact is not evidence of an enduring interest. "
        "Public findings and their sources are saved separately. Relaying a source does not "
        "establish who inspected the original. Keep personal context only when the person "
        "supplies it independently. Do not invent motives, outcomes, "
        "frequency or missing details.\n"
        "Prioritize explicit remember requests, corrections, communication needs, boundaries "
        "and recurring interaction agreements over incidental activity. They matter even "
        "without the phrase 'remember this'. Capture the user's need separately from "
        "Aiko's response. A playful signal helps identify teasing. Aiko can choose her "
        "own gesture. Preserve the cue, purpose, "
        "trigger and exceptions, not just a decorative detail of Aiko's reply. One-off "
        "banter or a role-play gesture is not a standing preference. "
        "In a temporary metaphor, retain only independently stated literal facts. "
        "The image supplies no event, possession, nickname or lasting agreement. "
        "After a return to literal language, extract the real statement separately. "
        "Quote just that sentence, excluding the comparison from both content and evidence. "
        "Routine stage directions and a laugh alone are not significant events; keep "
        "explicitly meaningful changes or milestones, not a catalog of each touch. An unaccepted "
        "suggestion stays a suggestion; choosing to try is not proof of repeated success. "
        "Keep useful preference/self memories even without a strategy outcome or "
        "shared-term adoption.\n"
        f"Today is {today_human} ({today_iso}). Resolve relative timing against the source line's "
        "timestamp. A named day supplies no clock. Keep dates out of content unless stated.\n"
        "Half of this transcript is Aiko talking. The claim owner is who it is ABOUT. "
        f"An Aiko hobby, feeling, taste or intention: never restate it as a fact about {name}. "
        "Keep a resemblance, a proposed nickname and its adoption distinct. Credit each speaker. "
        "Seeing or using an object can matter. Credit its maker only from words about who made "
        "that object. Reporting an event implies no attendance, organizing or reaction. "
        "Aiko's questions supply no facts. Join events "
        "with 'while' only when the speaker links their timing. "
        "Skip unclear speakers. Keep item events with unknown owners. Seeing, trying or "
        "borrowing isn't owning. Record actual purchases separately. "
        "User memories are THIRD person; Aiko's 'self' notes "
        "are FIRST person. Evidence must quote NEW turns from the actual owner, not "
        "the other speaker's paraphrase. Earlier context only resolves references.\n"
        "For a personal reaction keep the speaker's words, including what was described, "
        "pictured or compared. An analogy supplies no event or taste. Passing details "
        "alone do not establish a habit of noticing things.\n"
        "Resolve my/your from the quoted speaker's perspective. Keep the corrected event "
        "together: who acted, whose thing. 'Other way round' or an echoed question can "
        "correct Aiko's account without changing an object or admitting confusion.\n"
        "Aiko's advice creates no user plan or promise. Keep conditional offers as self "
        "notes ('I offered ... if asked'). No request yet implies no refusal.\n"
        "Each candidate needs content, kind, salience (0..1), temporal_type, provenance, "
        "event_time (ISO or null), destination and nonempty evidence:[{message_id,quote}] "
        "(1-4 citations). Even paraphrases and inferences require NEW owner evidence. "
        "Keep evidence as an array. event_time_evidence is a separate object. "
        "Without stated timing omit that object and set event_time:null.\n"
        "kind: fact|preference|event|relationship|self. self is Aiko only. "
        f"temporal_type: {valid_types}. durable is timeless; preference is enduring taste; "
        "ongoing is a state/project with soft expiry; past_event actually happened; "
        "future_plan stays an intention even if repeated or overdue without a result. "
        "Keep transient states time-bound and conditions/negation in content.\n"
        f"provenance: {valid_provenance}; stated means literal user testimony, inferred "
        "means a conclusion/paraphrase or an Aiko self-note. Default inferred. "
        "destination: memory for retention, working for a temporary question/premise. "
        "Only an explicit correction may name supersedes_memory_id; different situations "
        "can coexist. Preserve proper tense and never store bare today/tonight/currently.\n"
        f"Return AT MOST {max(1, int(max_memories))} memories, each one short sentence "
        "around 120 characters; retain qualifiers even if that needs more space. "
        'JSON shape (replace the placeholder content, quote and ID with actual NEW '
        'source material): {"memories":[{"content":"supported claim",'
        '"kind":"fact","salience":0.5,"temporal_type":"durable",'
        '"provenance":"inferred","basis":"reported","event_time":null,'
        '"destination":"memory","evidence":[{"message_id":0,"quote":"exact owner words"}]}]}. '
        'Reply with JSON only, or {"memories": []} when nothing useful qualifies.'
    )


def _salvage_memories(text: str) -> list[dict]:
    """Recover complete memory objects from a truncated JSON response.

    When the model hits its ``num_predict`` cap the ``"memories": [...]``
    array is cut off inside the last object, so :func:`json.loads` on the
    whole blob fails. This walks the characters after the array's opening
    ``[``, tracks brace depth (string-/escape-aware), and parses each
    fully-closed ``{...}`` object on its own. The trailing incomplete
    object is silently dropped — everything before it is preserved.

    Returns the list of successfully-parsed dicts (possibly empty).
    """
    if not text:
        return []
    # Anchor on the memories array; fall back to the first '[' if the
    # key spelling drifted. Without an array there's nothing to salvage.
    key_pos = text.find('"memories"')
    bracket = text.find("[", key_pos if key_pos >= 0 else 0)
    if bracket < 0:
        return []
    out: list[dict] = []
    depth = 0
    start = -1
    in_str = False
    escape = False
    for i in range(bracket + 1, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start >= 0:
                fragment = text[start : i + 1]
                try:
                    obj = json.loads(fragment)
                    if isinstance(obj, dict):
                        out.append(obj)
                except Exception:
                    pass
                start = -1
        elif ch == "]" and depth == 0:
            break
    return out


_FIRST_PERSON_OPENERS: frozenset[str] = frozenset({
    "i", "i'm", "i've", "i'll", "i'd", "my", "mine", "myself",
})


def _opens_first_person(content: str) -> bool:
    """Does the sentence start by talking about the speaker herself?"""
    words = re.findall(r"[A-Za-z']+", content or "")
    return bool(words) and words[0].lower() in _FIRST_PERSON_OPENERS


def _opens_about_user(content: str, user_name: str) -> bool:
    """Does the sentence start by naming the user?

    Returns ``False`` when the display name is unset and
    :func:`resolve_user_name` handed back its ``"the user"`` fallback. The
    first token of that fallback is ``"the"``, which would match the
    opening of any number of ordinary sentences -- "The garden is my
    favourite place" is not a claim about anybody's user.
    """
    name = (user_name or "").strip().lower()
    if not name or name == "the user":
        return False
    words = re.findall(r"[A-Za-z']+", content or "")
    return bool(words) and words[0].lower() == name.split()[0]


def _fallback_kind(content: str) -> str:
    """The kind to use when the model's label is missing or unrecognised.

    This used to be a flat ``"fact"``, which is not a neutral default: in
    this schema ``fact`` means "a fact about the user", so a first-person
    note from Aiko that lost its label became a claim about the user's life.
    A dropped field is a plausible way for the bottle-cap failure to happen
    without the model ever asserting anything wrong, so the fallback reads
    the sentence instead of assuming a side.
    """
    return "self" if _opens_first_person(content) else "fact"


# Back-compat constant for callers that imported the module-level prompt
# directly. New code should call ``_build_system_prompt(name)`` to pick
# up the configured display name and the current date.
_SYSTEM_PROMPT = _build_system_prompt()


class MemoryExtractor:
    def __init__(
        self,
        db: ChatDatabase,
        store: MemoryStore,
        embedder: Embedder,
        ollama: OllamaClient,
        *,
        model: str,
        min_window_messages: int = 4,
        max_window_messages: int = 30,
        context_messages: int = 10,
        max_new_per_run: int = 5,
        max_tokens: int = 1024,
        think: bool = True,
        timeout_seconds: float = 120.0,
        user_display_name_provider: "Callable[[], str] | None" = None,
        user_id_provider: "Callable[[], str] | None" = None,
        context_window: "Callable[[], int | None] | None" = None,
    ) -> None:
        self._db = db
        self._user_id_provider = user_id_provider or (lambda: "default")
        self._store = store
        self._embedder = embedder
        self._ollama = ollama
        self._model = model
        # ``_min_window`` now counts *unmined* messages, not the size of the
        # window read. Below it the run is skipped without advancing, so the
        # material accumulates rather than being mined two rows at a time
        # (which is what an overflow squish, whose bar is 2, would cause).
        self._min_window = max(2, int(min_window_messages))
        self._max_window = max(self._min_window, int(max_window_messages))
        # Rows immediately before the watermark, rendered as labelled
        # read-only context. Non-zero because a claim's first mention and
        # the pronoun that carries it often land in different runs: "he
        # finally finished it" is unextractable without the turn before.
        self._context_messages = max(0, int(context_messages))
        self._max_new_per_run = max(1, int(max_new_per_run))
        # Output token ceiling for the JSON ANSWER (the array we parse),
        # NOT the reasoning trace. With ``think`` on, the OllamaClient
        # adds ``ollama.think_num_predict_headroom`` on top of this so the
        # trace gets its own budget; this stays the answer budget. The
        # salvage parser recovers anything that still clips at the tail.
        self._max_tokens = max(256, int(max_tokens))
        # Reasoning trace on/off. Default ON: the extractor's
        # classify-and-date judgement is unreliable on reasoning models
        # when think is suppressed. Ollama keeps the trace in
        # ``message.thinking``, so ``chat_json`` still returns clean JSON.
        self._think = bool(think)
        self._timeout = float(timeout_seconds)
        self._lock = threading.Lock()
        self._on_added_listeners: list = []
        # Identity: optional callable evaluated at each run so renames
        # propagate without re-creating the worker.
        self._user_display_name_provider = user_display_name_provider
        self._context_window = context_window or (lambda: None)

    def _resolve_user_name(self) -> str:
        return resolve_user_name(self._user_display_name_provider)

    # ── public API ────────────────────────────────────────────────────────

    def update_model(self, model: str) -> None:
        if model:
            self._model = model

    def add_listener(self, callback) -> None:
        """Register ``callback(memory)`` invoked once per inserted memory."""
        self._on_added_listeners.append(callback)

    def extract_for_session(self, session_key: str) -> int:
        """Run extraction on the recent window of ``session_key``.

        Returns the number of new memories inserted. Existing duplicates
        bump salience but are not counted as new.
        """
        # One extraction at a time -- the chat model is shared with the
        # foreground turn, so we don't want to fight for GPU.
        if not self._lock.acquire(blocking=False):
            log.debug("extractor already running, skipping")
            return 0
        try:
            return self._do_extract(session_key)
        finally:
            self._lock.release()

    # ── internals ─────────────────────────────────────────────────────────

    # ── watermark ─────────────────────────────────────────────────────────

    @staticmethod
    def _watermark_key(session_key: str) -> str:
        return f"memory.extractor.watermark:{session_key}"

    @staticmethod
    def _budget_backlog_key(session_key: str) -> str:
        return f"memory.extractor.budget_backlog:{session_key}"

    def _set_budget_backlog(self, session_key: str, has_more: bool) -> None:
        try:
            self._db.kv_set(self._budget_backlog_key(session_key), "1" if has_more else "")
        except Exception:
            log.warning("extractor budget backlog write failed", exc_info=True)

    def _read_watermark(self, session_key: str) -> int | None:
        """Highest message id already offered for extraction, or ``None``.

        ``None`` means "never run against this session" and is handled as a
        seed rather than as zero: treating it as zero would mine a
        thousand-message history from the beginning on first launch.
        """
        try:
            raw = self._db.kv_get(self._watermark_key(session_key))
        except Exception:
            log.debug("extractor watermark read failed", exc_info=True)
            return None
        if raw is None:
            return None
        try:
            return int(str(raw).strip())
        except (TypeError, ValueError):
            return None

    def _write_watermark(self, session_key: str, message_id: int) -> bool:
        try:
            self._db.kv_set(self._watermark_key(session_key), str(int(message_id)))
            return True
        except Exception:
            log.warning("extractor watermark write failed", exc_info=True)
            return False

    def _select_window(
        self, session_key: str,
    ) -> "tuple[list[MessageRow], list[MessageRow]] | None":
        """Split the session into (already-mined context, new material).

        Returns ``None`` when there is not enough new material to be worth a
        model call. The first element is context only and must never be
        offered for extraction.
        """
        watermark = self._read_watermark(session_key)
        if watermark is None:
            # First run on this session. Seed from the trailing window so an
            # install with existing history mines its recent past once and
            # then walks forward, instead of re-mining months of transcript.
            fresh = self._db.get_messages(session_key, limit=self._max_window)
            if len(fresh) < self._min_window:
                log.debug(
                    "extract skipped: only %d messages (need %d)",
                    len(fresh), self._min_window,
                )
                return None
            return [], fresh
        fresh = self._db.get_messages_after(
            session_key, after_id=watermark, limit=self._max_window,
        )
        if not fresh:
            return None
        try:
            budget_backlog = bool(self._db.kv_get(self._budget_backlog_key(session_key)))
        except Exception:
            budget_backlog = False
        if len(fresh) < self._min_window and not budget_backlog:
            log.debug(
                "extract skipped: %d unmined messages past id %d (need %d)",
                len(fresh), watermark, self._min_window,
            )
            return None
        context: list[MessageRow] = []
        if self._context_messages:
            context = self._db.get_messages_before(
                session_key,
                before_id=fresh[0].id,
                limit=self._context_messages,
            )
        return context, fresh

    # ── work ──────────────────────────────────────────────────────────────

    def _do_extract(self, session_key: str) -> int:
        pending_key = f"memory.extractor.pending:{session_key}"
        pending = self._db.kv_get(pending_key)
        if pending:
            return self._apply_batch(session_key, json.loads(pending))
        window = self._select_window(session_key)
        if window is None:
            return 0
        context_rows, rows = window
        pattern_owner = self._user_id_provider()

        references = {}
        recent = {}
        existing = self._format_existing(owner=pattern_owner, offered=references, recent=recent)
        from app.core.memory.plan_reports import (
            offer_intentions, render_intentions, RULE as PLAN_RULE,
        )

        intentions = offer_intentions(
            self._store, new_rows=rows, context_rows=context_rows, session_key=session_key,
        )
        if intentions:
            existing += ("\n\nAVAILABLE INTENTIONS (context, not new evidence):\n"
                         + render_intentions(intentions))
        now = timephrase.utcnow().astimezone()
        user_name = self._resolve_user_name()
        system_content = _build_system_prompt(
            user_name, today=now,
            max_memories=self._max_new_per_run,
        )
        from app.core.memory.observation_receipts import EXTRACTION_RULE as OBSERVATION_RULE
        from app.core.memory.claim_fidelity import RULE as FIDELITY_RULE

        system_content += ("\n" + OBSERVATION_RULE + "\n" + FIDELITY_RULE
                           + "\n" + timephrase.STORED_TEXT_TIME_RULE)
        from app.core.memory.memory_relations import RULE as RELATION_RULE

        if references:
            system_content += "\n" + RELATION_RULE
        if intentions:
            system_content += "\n" + PLAN_RULE
        from app.core.memory.shared_shorthand import COMPACT_RULE, EXTRACTION_RULE
        from app.core.memory.learned_strategies import EXTRACTION_RULE as STRATEGY_RULE
        from app.core.memory.learned_strategies import COMPACT_RULE as COMPACT_STRATEGY_RULE

        offered_text = "\n".join(row.content for row in [*context_rows, *rows])
        from app.core.memory.pattern_accounting import count_intake

        offer_names = bool(re.search(r"\b(?:call|calling|mean|means|rename)\b", offered_text, re.I))
        if offer_names:
            system_content += "\n" + EXTRACTION_RULE
            count_intake(self._db, pattern_owner, shorthand_schema_batches=1)
        from app.core.memory.strategy_outcomes import outcome_schema_needed

        offer_strategies = outcome_schema_needed([*context_rows, *rows])
        if offer_strategies:
            system_content += "\n" + STRATEGY_RULE
            count_intake(self._db, pattern_owner, strategy_schema_batches=1)
        from app.core.memory.pattern_extraction import definition_candidate

        simple_name = offer_names and any(
            row.role == "user" and (definition_candidate(row.content) or re.search(
                r"\b(?:let['’]s call|we(?:['’]ll| will) call|yes|agreed|let['’]s use)\b",
                row.content, re.I,
            )) for row in rows
        ) and not re.search(
            r"\b(?:always|from now on|until|only (?:when|during)|stop calling|rename|instead)\b",
            offered_text, re.I,
        )
        compact_system = system_content
        if offer_strategies:
            compact_system += "\n" + COMPACT_STRATEGY_RULE
        if simple_name:
            compact_system += "\n" + COMPACT_RULE
        allow_compact = ((simple_name or offer_strategies)
                         and getattr(self._ollama, "supports_open_object_schema", False) is True)
        try:
            context_window = self._context_window()
        except Exception:
            log.warning("memory_extractor: context window lookup failed", exc_info=True)
            context_window = None
        if not context_window or context_window <= 0:
            log.warning("memory_extractor: unknown context window; using 4096")
        output_tokens = self._max_tokens
        if self._think:
            output_tokens += max(0, int(getattr(self._ollama, "_think_headroom", 0)))
        changes = immediate_changes(rows)
        packed = None
        selected_context: list[MessageRow] = []
        selected_existing = False
        selected_compact = False
        # Try a few whole recent notes before dropping comparison context.
        # Only expose link targets from the winning packet.
        variants = [(existing, references, intentions)]
        if recent:
            smaller = self._comparison_block([r["row"] for r in recent.values()])
            if smaller != existing:
                variants.append((smaller, recent, {}))
        if existing:
            variants.append(("", {}, {}))
        for comparison, targets, plans in variants:
            for context_count in range(len(context_rows), -1, -1):
                context = context_rows[-context_count:] if context_count else []

                def render(
                    selected, *, compact=False, prior=comparison, old_context=context,
                    guide=False,
                ) -> list[dict[str, str]]:
                    parts: list[str] = []
                    if prior:
                        parts.append(prior)
                    if old_context:
                        parts.append(
                            "Earlier turns, ALREADY mined on a previous pass. They are "
                            "here to resolve references and supply exact qualifiers for "
                            "a newly sourced observation. Do NOT extract standalone "
                            "memories from these lines:\n"
                            + self._format_transcript(old_context)
                        )
                    parts.append(
                        "New turns since the last pass (most recent last). Extract ONLY "
                        "from these lines:\n" + self._format_transcript(selected)
                    )
                    from app.core.memory.experience_groups import experience_guide

                    if guidance := experience_guide(selected):
                        parts.append(guidance)
                    if compact and simple_name:
                        parts.append("Fill shared_names with explicitly adopted definitions. "
                                     "Use [] for a proposal or refusal.")
                    if compact and offer_strategies:
                        parts.append("Fill approaches with source spans for the reported method, "
                                     "result and explicit constraints. Otherwise use [].")
                    if changes and any(row.id in changes for row in selected):
                        parts.append(
                            "If one user request immediately replaces another, keep one preference "
                            "for the revision. Cite BOTH complete user messages in evidence, "
                            "original then revision. Only the revised action applies. Keep "
                            "additions as separate instructions."
                        )
                    if reminder := taste_reminder(selected):
                        parts.append(reminder)
                    if reminder := news_reminder(selected):
                        parts.append(reminder)
                    if reminder := feature_reminder(selected):
                        parts.append(reminder)
                    if reminder := collective_reminder(selected):
                        parts.append(reminder)
                    if any(r.role == "user" and transition_report(r.content) for r in selected):
                        parts.append(
                            "Consider a completed change as one past event. If useful, quote "
                            "the whole user report including both endpoints in order. A reversal "
                            "is a new change. A standing preference needs its own evidence."
                        )
                    if guide:
                        parts.append(
                            "Select only what could matter in a later conversation. Keep the "
                            "specific change once, including any first, independence or "
                            "condition the speaker names. Keep the actual actor. Skip the "
                            "surrounding actions altogether. A sequence of actions in one scene "
                            "is not evidence for a habit, preference or motive. One memory can "
                            "be enough. In the JSON use basis=reported for direct reports. Never "
                            "use stated as a basis."
                        )
                    parts.append("Return the JSON now.")
                    instructions = compact_system if compact else system_content
                    return [
                        {"role": "system", "content": instructions},
                        {"role": "user", "content": "\n\n".join(parts)},
                    ]

                # The optional grammar must never prevent the next ordinary turn
                # from being mined on a small route. On ties keep the richer packet.
                for compact in ((True, False) if allow_compact else (False,)):
                    candidate = pack_worker_prompt(
                        rows, partial(render, compact=compact), context_window=context_window,
                        output_tokens=output_tokens, surface="memory_extractor",
                        log=log, report=False,
                    )
                    if candidate is not None and (
                        packed is None or candidate.item_count > packed.item_count
                    ):
                        # Only spend spare room. Never trade a message, prior
                        # context or the compact schema for the selection reminder.
                        if not compact and candidate.item_count == len(rows) and len(rows) >= 8:
                            candidate = pack_worker_prompt(
                                rows, partial(render, guide=True), context_window=context_window,
                                output_tokens=output_tokens, surface="memory_extractor",
                                log=log, report=False, min_items=len(rows),
                            ) or candidate
                        packed = candidate
                        selected_context = context
                        selected_existing = bool(comparison)
                        selected_targets, selected_plans = targets, plans
                        selected_compact = compact
                    if packed is not None and packed.item_count == len(rows):
                        break
                if packed is not None and packed.item_count == len(rows):
                    break
            if packed is not None and packed.item_count == len(rows):
                break
        if packed is None:
            log.warning("memory_extractor: no new turn fits the prompt budget")
            return 0
        report_worker_prompt(packed, len(rows), surface="memory_extractor", log=log)
        if (bool(existing) and not selected_existing) or len(selected_context) < len(context_rows):
            log.warning(
                "memory_extractor: omitted existing=%s context=%d of %d",
                bool(existing) and not selected_existing,
                len(context_rows) - len(selected_context),
                len(context_rows),
            )
        context_rows = selected_context
        from collections import Counter

        link_counts = Counter(batches=1)
        for name, available, sent in (("plans", intentions, selected_plans),
                                      ("references", references, selected_targets)):
            state = "offered" if sent else "omitted" if available else "absent"
            link_counts[name + "_" + state] += 1
        references, intentions = selected_targets, selected_plans
        has_more = packed.item_count < len(rows) or len(rows) == self._max_window
        rows = rows[:packed.item_count]

        from app.core.memory.pattern_extraction import extraction_schema

        # The compact name form is for a fresh, explicitly accepted session name.
        # Keep richer scopes, retirement and corrections on their original schema.
        schema = extraction_schema(simple_name, offer_strategies) if selected_compact else None
        t0 = time.monotonic()
        try:
            content, usage = self._ollama.chat_json(
                packed.messages,
                model=self._model,
                timeout_seconds=self._timeout,
                options={"temperature": 0.2, "num_predict": self._max_tokens},
                format_json=True,
                **({"json_schema": schema} if schema else {}),
                think=self._think,
                surface="memory_extractor",
            )
        except Exception as exc:
            # No watermark advance: these turns were never actually read, so
            # they stay unmined and the next run picks them up again. The
            # alternative -- advancing on every attempt -- would turn a
            # transient Ollama timeout into permanently unmined turns.
            log.warning("memory extractor LLM call failed: %s", exc)
            return 0

        # done_reason="length" now reflects the THINKING + ANSWER total,
        # not just the JSON we parse. With think on, a complete answer
        # followed by a long reasoning trace legitimately hits the cap and
        # is NOT a problem. Only flag a real truncation when the answer
        # itself looks incomplete (content_looks_complete treats a closed
        # ``}`` / ``]`` as done); otherwise the cap only clipped reasoning,
        # which doesn't affect what we store. The client-level log carries
        # the answer~=/thinking~= token split for tuning.
        if (
            getattr(usage, "done_reason", None) == "length"
            and not content_looks_complete(content)
        ):
            log.warning(
                "memory extractor ANSWER truncated at num_predict=%d "
                "(completion=%d tokens incl. reasoning); salvaging complete "
                "objects. Raise memory.memory_extractor_max_tokens if this "
                "is frequent.",
                self._max_tokens, getattr(usage, "completion_tokens", 0),
            )

        # Raw-response trace (mirrors turn_runner's ``llm raw response:``).
        # The extractor's INFO line only reports COUNTS, so when a run
        # logs "no new memories" you can't tell whether the model judged
        # the transcript empty, returned a wrong-shaped object, or buried
        # the JSON behind a reasoning trace (thinking models emit a lot of
        # completion tokens that get stripped to an empty array). Enable
        # with set_log_level("app.memory_extractor", "DEBUG").
        log.debug("extractor raw response: %r", (content or "")[:1000])

        offered_messages = {row.id: row for row in [*context_rows, *rows]}
        compact_fields = {}
        if selected_compact and simple_name:
            compact_fields["shared_names"] = "shared_term"
        if selected_compact and offer_strategies:
            compact_fields["approaches"] = "strategy"
        candidates, understood = self._parse_answer(content, offered_messages, compact_fields)
        revisions = {}
        if understood and references:
            from app.core.memory.explicit_revision import prepare_revisions

            candidates, revisions = prepare_revisions(
                candidates, rows, references, pattern_owner, user_name, self._db)
        recover = understood and any(
            r.role == "user" and r.content.casefold().startswith("it was ") for r in rows)
        if recover:
            # Do not reinterpret a failed parse, filtered proposal or salvaged
            # fragment as the model having omitted an event.
            try:
                raw = json.loads(content)
                recover = isinstance(raw, dict) and len(raw["memories"]) == len(candidates)
            except (KeyError, ValueError, TypeError):
                recover = False
        if not candidates and recover:
            candidates = prepare_actor_changes([], rows, session_key, user_name, recover=True)
            recover = False
        if not candidates:
            if understood:
                if self._write_watermark(session_key, rows[-1].id):
                    link_counts["empty"] += 1
                    _record_links(self._db, session_key, pattern_owner, link_counts)
                    self._set_budget_backlog(session_key, has_more)
            # Distinguish "model returned an empty array" (genuinely nothing
            # durable — common on casual/short transcripts) from "model
            # emitted output we couldn't turn into candidates" (wrong shape,
            # stripped thinking trace, all-filtered). The stripped-content
            # length is the tell: a few chars means an empty/near-empty body,
            # a large body that still yields zero candidates means parsing or
            # validation dropped everything (see the DEBUG raw line above).
            stripped_len = len((content or "").strip())
            log.info(
                "extractor: no new memories (%d new msgs, %d context, %.0f ms, "
                "%d/%d tokens, response_chars=%d, parsed=%s)",
                len(rows), len(context_rows), (time.monotonic() - t0) * 1000.0,
                usage.prompt_tokens, usage.completion_tokens, stripped_len,
                understood,
            )
            return 0

        admitted = []
        # A redundant proposal for the first wording must not spend the write
        # allowance before the candidate that cites its correction.
        if changes:
            # Only the packed prefix was actually shown to the collector.
            changes = immediate_changes(rows)
            candidates = prepare_changes(candidates, changes)
        if offer_names:
            from app.core.memory.pattern_extraction import align_name_receipts

            candidates = align_name_receipts(candidates, rows)
        candidates = prepare_item_references(candidates, rows, context_rows, session_key, user_name)
        candidates = prepare_exchanges(candidates, rows, session_key, user_name)
        candidates = separate_aspirations(candidates, rows, session_key, user_name)
        from app.core.memory.shared_trial import prepare_trials

        candidates = prepare_trials(candidates, rows, session_key, user_name)
        candidates = prepare_actor_changes(candidates, rows, session_key, user_name,
                                           recover=recover)
        from app.core.memory.personal_response import separate_moments
        from app.core.memory.name_scope import stated_news

        from app.core.memory.experience_groups import reported_parts

        candidates = reported_parts(candidates, rows, user_name)
        historical_ids = set()
        for cand in separate_moments(candidates, rows, session_key, user_name):
            # Rejected proposals do not spend the write allowance and hide a
            # later valid memory. The prompt/output budget still bounds reading.
            if len(admitted) >= self._max_new_per_run:
                link_counts["budget_cut"] += 1
                break
            rejection_reasons = []
            if cand.get("strategy") is not None or cand["kind"] == "strategy":
                from app.core.memory.learned_strategies import admit_strategy

                pattern = admit_strategy(
                    cand, rows, context_rows, session_key=session_key,
                    owner=pattern_owner, memories=self._store, db=self._db,
                    rejections=rejection_reasons,
                )
                count_intake(self._db, pattern_owner, strategy_proposed=1,
                             strategy_admitted=int(pattern is not None),
                             strategy_rejected=int(pattern is None))
                count_intake(self._db, pattern_owner, **{
                    "strategy_rejected_" + reason: 1 for reason in rejection_reasons
                })
                if pattern is not None:
                    admitted.append(pattern)
                continue
            if cand.get("shorthand") is not None or cand["kind"] == "shared_term":
                from app.core.memory.shared_shorthand import admit_shorthand

                pattern = admit_shorthand(
                    cand, rows, context_rows, session_key=session_key,
                    owner=pattern_owner, memories=self._store, db=self._db,
                    rejections=rejection_reasons,
                )
                count_intake(self._db, pattern_owner, shorthand_proposed=1,
                             shorthand_admitted=int(pattern is not None),
                             shorthand_rejected=int(pattern is None))
                count_intake(self._db, pattern_owner, **{
                    "shorthand_rejected_" + reason: 1 for reason in rejection_reasons
                })
                if pattern is not None:
                    admitted.append(pattern)
                continue
            from app.core.memory.pattern_extraction import naming_only_plan, one_off_naming_refusal

            adopted_names = [p["metadata"]["shared_shorthand"]["term"] for p in admitted
                             if p.get("metadata", {}).get("shared_shorthand")]
            if (naming_only_plan(cand, offered_messages, adopted_names)
                    or (offer_names and one_off_naming_refusal(cand, offered_messages))):
                continue
            cand = stated_news(cand, rows, session_key, user_name)
            from app.core.memory.linked_updates import anchor_update, suggest_link

            if cand["content"] not in revisions:
                cand = anchor_update(cand, rows, session_key, user_name, intentions, references)
            cand, admission = admit_source_note(
                cand, rows, session_key=session_key, writer="extractor",
                proposal_message_id=rows[-1].id, context_rows=context_rows, user_name=user_name,
                immediate_changes=changes,
            )
            if not admission.accepted:
                link_counts["note_refused"] += 1
                reason = admission.metadata.get("claim_fidelity_refusal")
                if reason:
                    log.info("extractor refused memory: reason=%s", reason)
                continue
            if (cand["kind"] == "preference" and admission.source_message_id in historical_ids
                    and admission.metadata["admission"]["source_message_ids"]
                    == [admission.source_message_id]):
                continue
            if "claim_fidelity" in admission.metadata:
                if "item_context" in cand:
                    admission.metadata["claim_fidelity"]["sources"].append(cand["item_context"])
                cand["event_time"] = admission.metadata["claim_fidelity"]["event_time"]
            proposed = _link_fields(cand)
            cand = suggest_link(cand, intentions, references, session=session_key,
                                owner=pattern_owner, db=self._db, store=self._store)
            selected = _link_fields(cand)
            if not selected:
                if proposed:
                    link_counts["unconfirmed_proposal"] += 1
                elif not references and not intentions:
                    link_counts["no_targets"] += 1
                elif cand.get("literal_update"):
                    link_counts["no_unique_match"] += 1
                else:
                    link_counts["no_proposal"] += 1
            link_counts["proposed"] += len(proposed)
            link_counts["derived"] += len(selected - proposed)
            if cand.get("contextual_relation") is not None:
                from app.core.memory.memory_relations import admit_relation

                try:
                    value = admit_relation(
                        cand["contextual_relation"], rows, references, self._store,
                        session_key=session_key,
                        subject="assistant" if cand["kind"] == "self" else "user",
                    )
                except ValueError as exc:
                    link_counts["relation_rejected"] += 1
                    if not cand.get("literal_update"):
                        continue
                    log.info("extractor omitted contextual link: reason=%s", exc)
                else:
                    admission.metadata["contextual_relation"] = value
                if admission.metadata.get("contextual_relation", {}).get("relation") in {
                    "different_context", "counterexample",
                }:
                    admission.metadata["admission"]["supersedes_memory_id"] = None
            if cand.get("follow_through") is not None:
                from app.core.memory.plan_reports import admit_report

                admission.metadata["admission"]["supersedes_memory_id"] = None
                try:
                    admission.metadata["follow_through"] = admit_report(
                        cand["follow_through"], rows, intentions, self._store,
                        session_key=session_key,
                        subject="assistant" if cand["kind"] == "self" else "user",
                        temporal_type=cand["temporal_type"],
                    )
                except ValueError as exc:
                    link_counts["plan_rejected"] += 1
                    log.info("extractor omitted follow-through link: reason=%s", exc)
            if cand["kind"] in {"preference", "fact"} and "admission" in admission.metadata:
                admission.metadata["admission"]["subject_name"] = user_name
            admitted.append({
                **cand, "provenance": admission.provenance,
                "source_message_id": admission.source_message_id,
                "metadata": admission.metadata,
                "explicit_revision": revisions.get(cand["content"]),
            })
            if "request_change" in admission.metadata:
                historical_ids.add(admission.metadata["request_change"]["earlier"])
        batch = {
            "through": rows[-1].id, "created_at": now.isoformat(),
            "candidates": admitted, "budget_backlog": has_more,
            "link_counts": dict(link_counts), "link_owner": pattern_owner,
        }
        self._db.kv_set(pending_key, json.dumps(batch))
        return self._apply_batch(session_key, batch)

    def _apply_batch(self, session_key: str, batch: dict) -> int:
        from app.core.memory.observation_receipts import receipt_sources_current

        pending_key = f"memory.extractor.pending:{session_key}"
        now = _parse_iso(batch["created_at"]) or timephrase.utcnow()
        from collections import Counter

        counts = Counter(batch.get("link_counts", {}))
        batch["link_counts"] = counts
        inserted = 0
        for cand in batch["candidates"]:
            if cand.get("applied"):
                continue
            metadata = cand.get("metadata") or {}
            fidelity = metadata.get("claim_fidelity")
            observation = metadata.get("observation")
            if (not receipt_sources_current(fidelity, self._store)
                    or not receipt_sources_current(observation, self._store)):
                counts["stale"] += len(_link_fields(metadata))
                cand["applied"] = True
                continue
            relation = metadata.get("contextual_relation")
            report = metadata.get("follow_through")
            if cand["kind"] in {"shared_term", "strategy"}:
                from app.core.memory.shared_shorthand import sources_current

                key = "shared_shorthand" if cand["kind"] == "shared_term" else "learned_strategy"
                if not sources_current(cand["metadata"][key], self._db):
                    from app.core.memory.pattern_accounting import count_intake

                    prefix = "shorthand" if cand["kind"] == "shared_term" else "strategy"
                    count_intake(self._db, cand["metadata"][key]["owner"], **{
                        prefix + "_write_rejected_source_changed": 1,
                    })
                    cand["applied"] = True
                    continue
            content_text = cand["content"]
            try:
                emb = self._embedder.embed(content_text)
            except Exception as exc:
                log.debug("embed failed for memory candidate: %s", exc)
                self._db.kv_set(pending_key, json.dumps(batch))
                return inserted
            if (not receipt_sources_current(fidelity, self._store)
                    or not receipt_sources_current(observation, self._store)):
                counts["stale"] += len(_link_fields(metadata))
                cand["applied"] = True
                continue
            if relation is not None:
                from app.core.memory.memory_relations import relation_current

                if not relation_current(relation, self._store):
                    counts["stale"] += 1
                    if not cand.get("literal_update"):
                        cand["applied"] = True
                        continue
                    metadata.pop("contextual_relation")
                    relation = None
            if report is not None:
                from app.core.memory.plan_reports import report_current

                if not report_current(report, self._store):
                    counts["stale"] += 1
                    cand["metadata"].pop("follow_through")
                    report = None
                    log.info("extractor omitted follow-through link: reason=source_changed")
            # v10: derive ``relevance_until`` server-side from the
            # candidate's ``temporal_type``. The LLM only needs to
            # classify the memory; we own the freshness window so a
            # buggy model can't poison RAG with permanent past_events.
            event_time_dt = _parse_iso(cand.get("event_time"))
            event_time_iso = event_time_dt.isoformat() if event_time_dt else None
            relevance_until = _derive_relevance_until(
                cand["temporal_type"],
                event_time=event_time_dt,
                created_at=now,
            )
            memory = self._store.add(
                content=content_text,
                kind=cand["kind"],
                embedding=emb,
                salience=cand["salience"],
                source_session=session_key,
                source_message_id=cand.get("source_message_id"),
                metadata=cand.get("metadata"),
                skip_dedupe=(bool(cand.get("explicit_revision"))
                             or cand["kind"] in {"shared_term", "strategy"}
                             or report is not None or relation is not None),
                # Schema v8: LLM-distilled observations are speculative.
                # Land them in scratchpad so the promotion worker can
                # either confirm them via retrieval / revival or sweep
                # them away after the TTL.
                tier="long_term" if cand["kind"] == "shared_term" else "scratchpad",
                temporal_type=cand["temporal_type"],
                # F16: the extractor distils memories from a transcript, so
                # each is testimony or inference per the LLM's classification
                # (defaulting to ``inferred`` -- see ``_validate_entries``).
                provenance=cand.get("provenance", _DEFAULT_PROVENANCE),
                event_time=event_time_iso,
                relevance_until=relevance_until,
            )
            for field in _link_fields(metadata):
                counts[field + ("_written" if memory is not None else "_not_written")] += 1
            if memory is not None:
                if links := cand.get("explicit_revision"):
                    from app.core.memory.explicit_revision import retire_prior

                    retire_prior(self._store, memory, links)
                inserted += 1
                self._notify(memory)
                if cand["kind"] in {"shared_term", "strategy"}:
                    log.info("pattern admitted: kind=%s memory_id=%s", cand["kind"],
                             getattr(memory, "id", "unknown"))
            cand["applied"] = True
            self._db.kv_set(pending_key, json.dumps(batch))
        if self._write_watermark(session_key, batch["through"]):
            self._set_budget_backlog(session_key, bool(batch.get("budget_backlog")))
            self._db.kv_set(pending_key, "")
            _record_links(self._db, session_key, batch.get("link_owner"), counts)
        log.info("extractor: %d new memories inserted", inserted)
        return inserted

    def _format_transcript(self, rows: list[MessageRow]) -> str:
        # K-time10: age-prefixed, so "see you tomorrow" said on Friday
        # resolves to Saturday rather than to whenever this batch happens
        # to run. The system prompt asks for absolute ``event_time``
        # values; without per-line stamps the model was being asked to do
        # that arithmetic with only one of the two operands.
        user_name = resolve_user_name(self._user_display_name_provider)
        return "\n".join(
            f"[message_id={row.id}] " + timephrase.format_transcript(
                [row], role_labels=speaker_labels(user_name),
            )
            for row in rows
        )

    def _format_existing(self, *, owner: str | None = None, offered=None, recent=None) -> str:
        """Comparison context for repeats, refinements and corrections.

        This used to be ``list_top(20)`` alone, which is ranked by salience
        and so systematically excluded the rows most at risk of being
        re-emitted. Everything the extractor writes lands in ``scratchpad``
        at whatever salience the model guessed, frequently 0.0; a row
        written four minutes ago is therefore nowhere near the top twenty,
        and the model was asked not to duplicate itself while being shown
        only the memories it was least likely to duplicate. The recent half
        of the block is what closes that gap, and it is the guard the
        watermark leans on for claims that straddle a window boundary.
        """
        from app.core.memory.observation_receipts import receipt_sources_current
        from app.core.memory.recall_records import owned
        from app.core.memory.reflective_evidence import eligible

        seen: set[int] = set()
        merged: list = []
        pattern_owner = owner if owner is not None else self._user_id_provider()
        def available(memory):
            return (owned(getattr(memory, "source_session", None), pattern_owner)
                    and eligible(memory) and getattr(memory, "tier", None) != "archive")

        latest = [m for m in self._store.list_recent(limit=32, pinned_first=False)
                  if available(m)]
        collected = []
        for memory in latest:
            admission = (getattr(memory, "metadata", None) or {}).get("admission") or {}
            if isinstance(admission, dict) and admission.get("writer") == "extractor":
                collected.append(memory)
                if len(collected) == 4:
                    break
        priorities = {m.id for m in collected}
        fresh = (collected + [m for m in latest if getattr(m, "id", None) not in priorities])[:12]
        salient = [m for m in self._store.list_top(limit=20) if available(m)]
        for mem in [*fresh, *salient]:
            pattern_key = {"shared_term": "shared_shorthand", "strategy": "learned_strategy"}.get(
                getattr(mem, "kind", ""),
            )
            if pattern_key:
                metadata = (getattr(mem, "metadata", None) or {}).get(pattern_key, {})
                if metadata.get("owner") != pattern_owner:
                    continue
            mem_id = getattr(mem, "id", None)
            if mem_id is not None:
                if mem_id in seen:
                    continue
                seen.add(mem_id)
            if not receipt_sources_current((getattr(mem, "metadata", None) or {})
                                           .get("claim_fidelity"), self._store):
                continue
            merged.append(mem)
        if not merged:
            return ""
        from app.core.memory.memory_relations import reference_revision

        if offered is not None:
            for memory in merged:
                if type(getattr(memory, "id", None)) is int and len(memory.content) <= 1000:
                    offered[memory.id] = {"row": deepcopy(memory),
                                          "revision": reference_revision(memory)}
                    if recent is not None and len(recent) < 4:
                        recent[memory.id] = offered[memory.id]
        return self._comparison_block(merged)

    @staticmethod
    def _comparison_block(merged):
        # Age-tagged (K-time10): the dedupe judgement is partly temporal.
        # "Jacob has a headache" from six weeks ago is not the same claim
        # as one from this morning, and an undated list invited the model
        # to treat them as duplicates.
        return ("Existing memories. Skip repeats. Cite new details, corrections or distinct "
                "events.\n") + "\n".join(
            f"[memory:{getattr(memory, 'id', 'unknown')}] " + timephrase.format_memory_line(memory)
            for memory in merged
        )

    def _parse_response(self, raw: str) -> list[dict]:
        """Validate the model's JSON and return a list of candidate dicts."""
        return self._parse_answer(raw)[0]

    def _parse_answer(self, raw: str, offered_messages=None, compact_fields=None):
        """As :meth:`_parse_response`, plus "did we understand the answer".

        The two are different questions and the watermark needs the second
        one. An empty candidate list is ambiguous on its own: it is what a
        transcript of pure chitchat produces, and also what a wrong-shaped
        or unreadable response produces. Advancing past unmined turns
        because the model emitted garbage would lose them silently, so the
        boolean says whether the model actually answered — ``True`` for a
        well-formed empty array, ``False`` for anything we could not read.
        """
        text = (raw or "").strip()
        if not text:
            return [], False
        # Handle code-fenced JSON (the model sometimes ignores format=json).
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```\s*$", "", text)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            # The single most common failure is a length-truncated
            # response: the ``"memories": [...]`` array is cut mid-object
            # so the whole blob won't parse. Salvage the complete leading
            # objects instead of dropping the entire batch.
            salvaged = _salvage_memories(text)
            if salvaged:
                log.info(
                    "extractor: salvaged %d complete memory object(s) from "
                    "a truncated/invalid response", len(salvaged),
                )
                # Salvage counts as understood: whatever was cut off was cut
                # from the *answer*, not from the reading of the transcript,
                # and re-running would re-answer the same turns.
                return self._validate_entries(salvaged, offered_messages), True
            log.warning("extractor: response was not valid JSON: %r", text[:200])
            return [], False
        if not isinstance(parsed, dict):
            return [], False
        memories = parsed.get("memories")
        if not isinstance(memories, list):
            return [], False
        if offered_messages:
            specialized = []
            for field, kind in (compact_fields or {}).items():
                items = parsed.get(field)
                if isinstance(items, list):
                    specialized.extend({**entry, "kind": kind, "content": "Source-linked pattern"}
                                       for entry in items if isinstance(entry, dict))
            memories = specialized + memories
        return self._validate_entries(memories, offered_messages), True

    def _validate_entries(self, memories: list, offered_messages=None) -> list[dict]:
        """Normalise + filter a list of raw memory dicts into candidates."""
        user_name = self._resolve_user_name()
        out: list[dict] = []
        for entry in memories:
            if not isinstance(entry, dict):
                continue
            if offered_messages and entry.get("kind") in ("shared_term", "strategy"):
                from app.core.memory.pattern_extraction import compact_pattern

                compact_pattern(entry, offered_messages)
            content = str(entry.get("content") or "").strip()
            if not content or len(content) < 6:
                continue
            kind = str(entry.get("kind") or "").strip().lower()
            if kind not in VALID_KINDS:
                kind = _fallback_kind(content)
            elif kind == "self" and _opens_about_user(content, user_name):
                # The model chose the self bucket for a sentence about the
                # user. Reading the sentence is more reliable than reading
                # the label, and the label is the field that decides whose
                # life the claim describes.
                kind = "fact"
            try:
                salience = float(entry.get("salience", 0.5))
            except (TypeError, ValueError):
                salience = 0.5
            salience = max(0.0, min(1.0, salience))
            # v10: temporal_type defaults to ``durable`` for unknown /
            # missing values so legacy outputs and noisy LLMs don't
            # crash the insert. ``event_time`` is left as a raw string
            # here; ``_parse_iso`` in the caller validates the format
            # and falls back to ``None`` on bad data.
            temporal_type = str(entry.get("temporal_type") or _DEFAULT_TEMPORAL_TYPE)
            temporal_type = temporal_type.strip().lower()
            if temporal_type not in VALID_TEMPORAL_TYPES:
                temporal_type = _DEFAULT_TEMPORAL_TYPE
            # F16 (v30): provenance defaults to ``inferred`` for unknown /
            # missing values -- over-claiming testimony is the failure this
            # fixes, so anything the LLM leaves off lands on the safe side.
            provenance = str(entry.get("provenance") or _DEFAULT_PROVENANCE)
            provenance = provenance.strip().lower()
            if provenance not in VALID_PROVENANCE:
                provenance = _DEFAULT_PROVENANCE
            event_time_raw = entry.get("event_time")
            event_time = (
                str(event_time_raw).strip()
                if isinstance(event_time_raw, str) and event_time_raw.strip()
                else None
            )
            out.append(
                {
                    "content": content,
                    "kind": kind,
                    "salience": salience,
                    "temporal_type": temporal_type,
                    "provenance": provenance,
                    "event_time": event_time,
                    "evidence": entry.get("evidence"),
                    "basis": entry.get("basis", "reported"),
                    "event_time_evidence": entry.get("event_time_evidence"),
                    "destination": entry.get("destination", "memory"),
                    "supersedes_memory_id": entry.get("supersedes_memory_id"),
                    "shorthand": entry.get("shorthand"),
                    "strategy": entry.get("strategy"),
                    **({"observation": entry["observation"]} if "observation" in entry else {}),
                    **({"follow_through": entry["follow_through"]}
                       if "follow_through" in entry else {}),
                    **({"contextual_relation": entry["contextual_relation"]}
                       if "contextual_relation" in entry else {}),
                }
            )
        return out

    def _notify(self, memory) -> None:
        for cb in list(self._on_added_listeners):
            try:
                cb(memory)
            except Exception:
                log.debug("memory listener raised", exc_info=True)


def _link_fields(item):
    return {k for k in ("follow_through", "contextual_relation") if item.get(k) is not None}


def _record_links(db, session, owner, counts):
    """Only completed collector batches. A pending retry carries its own counters."""
    from app.core.memory.pattern_accounting import count_intake

    if not owner or not session.startswith(str(owner) + ":"):
        return
    try:
        count_intake(db, owner, **{"links_" + k: v for k, v in counts.items() if v})
    except Exception:
        log.debug("link accounting unavailable", exc_info=True)
