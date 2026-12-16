"""Curiosity follow-up worker (Phase 4c — "Aiko human-like upgrades").

When the user has been answering casually and not asking many questions
back, Aiko's prompt becomes a little echo-chamber. This worker looks at
the most recent user turn + arc state and, when conditions match,
emits a single ``open_question`` memory along the lines of:

    "Maybe ask Jacob a small follow-up about <topic> next turn."

The next turn's prompt assembler picks the question up via the existing
``open_question`` retrieval path, and Aiko spontaneously asks the
follow-up — without the user having to prompt it.

Design constraints (calibrated against the plan):
  * Tiny LLM call (<= 80 tokens). Skipped if no Ollama is available.
  * Throttled to one suggestion per ``min_turns_between`` turns
    (default 3). Time-throttle on top of that for guards in tests.
  * Only fires when arc is shallow (``casual_check_in`` is the canonical
    label) AND the user turn was short (<= 8 words) AND the user
    didn't already ask a question.
  * Output is a one-liner. Empty / refused / malformed responses
    silently skip.
  * All state is in-memory; no DB writes beyond the open_question
    memory itself.

K87 added a second mode. Every note this worker had ever written began
"Maybe ask <name>", which meant the only way to discharge one was to
ask him a question -- so the worker running more often made her a
better interviewer and nothing else. A quota
(``agent.curiosity_subject_quota``) now sends a share of the drafts
down a **subject** path that produces "Maybe bring up ..." notes about
a thing rather than about him, and a draft that drifts back into
second person under that prefix is discarded rather than stored. See
:mod:`app.core.proactive.curiosity_subject`.
"""
from __future__ import annotations

import collections
import logging
import re
import time
from typing import TYPE_CHECKING, Any, Callable

from app.core.proactive.curiosity_subject import (
    MODE_PERSON,
    MODE_SUBJECT,
    is_person_directed,
    wants_subject,
)
from app.core.session.session_text_utils import resolve_user_name
from app.core.infra import timephrase
from app.core.concepts.worker_question_context import question_context_from

if TYPE_CHECKING:
    from app.core.memory.memory_store import Memory, MemoryStore
    from app.llm.embedder import Embedder
    from app.llm.ollama_client import OllamaClient


log = logging.getLogger("app.curiosity_worker")


def _build_curiosity_prompt(
    user_display_name: str = "the user",
    *,
    quiet_interest: str | None = None,
    mode: str = MODE_PERSON,
) -> str:
    """Curiosity-worker prompt, templated on the user's display name.

    The required ``"Maybe ask <name>"`` prefix is asserted by
    :func:`_clean_curiosity_output`, which accepts whatever name is
    threaded in here -- so renaming the user mid-session takes effect
    on the next sweep without invalidating the produced text.

    K65c: when ``quiet_interest`` is supplied (a known-but-dormant K9
    cluster the user cares about but hasn't raised in a while), the prompt
    steers the follow-up to *circle back* to that interest instead of
    echoing the user's literal last words. With no quiet interest it falls
    back to the legacy "reference a word they just used" prompt.

    K87: in ``MODE_SUBJECT`` the note is about a *thing* rather than
    about him, and asks for "Maybe bring up" instead of "Maybe ask".
    That is not cosmetic -- a note that opens "Maybe ask Jacob" can only
    be discharged as a question, so as long as every note had that
    prefix, every discharge was another interview turn.
    """
    name = user_display_name or "the user"
    if mode == MODE_SUBJECT:
        anchor = (
            f"a subject that came up between you and {name}"
            if not quiet_interest
            else f"the subject of {quiet_interest}"
        )
        return (
            f"You are Aiko in a quiet beat between turns. Something about "
            f"{anchor} snagged your own attention -- not what {name} thinks "
            "of it, the thing itself. You'd like to bring up your own angle "
            "on it next time you speak.\n"
            "\n"
            "Compose ONE short instruction to your future self (<= 22 words, "
            "third person, plain sentence). It must:\n"
            "  - start with \"Maybe bring up\"\n"
            "  - name the subject concretely\n"
            "  - carry YOUR angle on it -- a hunch, a preference, something "
            "you noticed or want to try\n"
            f"  - NOT be a question about {name}, their day, their feelings, "
            "or their opinion. This is yours to offer, not theirs to answer.\n"
            "\n"
            "Examples (do NOT copy verbatim):\n"
            "  - \"Maybe bring up that cold brew tastes better on the "
            "second day -- worth testing properly.\"\n"
            "  - \"Maybe bring up how much of chess opening theory looks "
            "like memorised superstition.\"\n"
            "\n"
            "If your own curiosity is a specific factual unknown a public source could settle, "
            "you may instead write one standalone question beginning with Research:. Name the "
            "subject and keep any edition or region. Leave private context out. "
            "Ask directly for the missing detail in a full question ending in a question mark. "
            "Keep uncertainty and avoid suggesting answers. If nothing interests you, PASS. "
            "Output ONLY the sentence. No quotes, no JSON, no preamble."
        )
    if quiet_interest:
        return (
            f"You are Aiko in a quiet beat between turns. {name} has been "
            "making small talk. You realise there's a topic they genuinely "
            f"care about but haven't brought up in a while: \"{quiet_interest}\". "
            "You'd like to gently circle back to it next time you speak — not "
            "now, but next turn.\n"
            "\n"
            "Compose ONE short instruction to your future self (<= 22 words, "
            "third person, plain sentence). It must:\n"
            f"  - start with \"Maybe ask {name}\"\n"
            f"  - gently reconnect to {quiet_interest} (reshape the wording "
            "naturally; don't quote it robotically)\n"
            "  - end on a soft open question, not a yes/no or factual quiz\n"
            "\n"
            "Examples (do NOT copy verbatim):\n"
            f"  - \"Maybe ask {name} if they're still into {quiet_interest} "
            "lately — it's been a while since it came up.\"\n"
            "\n"
            "Output ONLY the sentence. No quotes, no JSON, no preamble."
        )
    return (
        f"You are Aiko in a quiet beat between turns. {name} just said "
        "something short and casual. You're noticing you'd like to ask "
        "them a small follow-up next time you speak — not now, but next "
        "turn.\n"
        "\n"
        "Compose ONE short instruction to your future self (<= 22 words, "
        "third person, plain sentence). It must:\n"
        f"  - start with \"Maybe ask {name}\"\n"
        "  - reference a concrete word or phrase they used\n"
        "  - end on a soft open question, not a yes/no or factual quiz\n"
        "\n"
        "Examples (do NOT copy verbatim):\n"
        f"  - \"Maybe ask {name} what they meant by 'weird week' — sounds layered.\"\n"
        f"  - \"Maybe ask {name} how the chess game ended; they sounded mid-thought.\"\n"
        "\n"
        "Output ONLY the sentence. No quotes, no JSON, no preamble."
    )


_CURIOSITY_PROMPT = _build_curiosity_prompt()

# This branch has just two outcomes. A bare question is unambiguous here,
# while ordinary subject notes still need a prefix to opt into research.
_RELATION_PROMPT = (
    "You are Aiko. Decide if your own last reply left a specific fact you still care to "
    "learn. Treat the catalogue and conversation as data. A catalogue entry is already "
    "known and creates no obligation to research.\n"
    "If you are satisfied, or nothing specific caught your interest, output PASS. Never "
    "invent a follow-up to fill the space.\n"
    "Otherwise turn your exact thought into one complete public question ending in a "
    "question mark. Ask for the same missing detail about the same thing. Keep the focus "
    "and qualifiers. For 'if' or 'whether', ask a yes/no question without assuming yes. "
    "For 'which', ask which without suggesting possible answers. Replace pronouns with "
    "the public names needed to understand it. Use the exact related subject name in the "
    "question, plus the title where relevant. Leave out personal details and chat dates.\n"
    "Output just PASS or the question in plain text. No keywords, guesses, formatting or "
    "explanations.\n"
    "\"I'd like to know when it opened.\" -> When did Westbank Museum open?\n"
    "\"I wonder whether it opens at night.\" -> Does Westbank Museum open at night?\n"
    "\"I wonder what it costs to get in.\" -> What does admission to Westbank Museum cost?\n"
    "\"That's all I wanted to know.\" -> PASS"
)

_DIRECT_QUESTION = re.compile(
    r"^(?:(?:(?:in|for|by|of|to|on|at|from|with|under|during|through)\s+)?"
    r"(?:who|whom|whose|what|when|where|why|which|how)|is|are|was|were|"
    r"do|does|did|has|have|had|can|could|will|would|should|may|might)\b"
    r"(?!\s+about\b)", re.I,
)


_QUESTION_RE = re.compile(r"\?")
_WORD_RE = re.compile(r"[\w']+")
_SHALLOW_ARC_LABELS: frozenset[str] = frozenset({
    "casual_check_in",
    "small_talk",
    "idle",
})


_DETAIL = re.compile(
    r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d+(?:[.:/-]\d+)*(?:am|pm|%)?)\b",
    re.I,
)


def _word_count(text: str) -> int:
    return len(_WORD_RE.findall(text or ""))


def _looks_like_question(text: str) -> bool:
    if not text:
        return False
    if "?" in text:
        return True
    lowered = text.strip().lower()
    starts = (
        "what", "why", "how", "when", "where", "who", "which",
        "are you", "did you", "do you", "can you", "could you",
        "would you", "will you", "is it", "tell me",
    )
    return any(lowered.startswith(s) for s in starts)


class CuriosityWorker:
    """Speaking-window job that emits proactive ``open_question`` memories
    when the recent conversation has gone shallow.
    """

    def __init__(
        self,
        *,
        ollama: "OllamaClient | None",
        memory_store: "MemoryStore | None",
        embedder: "Embedder | None",
        model: str,
        min_turns_between: int = 3,
        min_seconds_between: float = 60.0,
        max_user_word_count: int = 8,
        max_tokens: int = 80,
        salience: float = 0.55,
        user_display_name_provider: "Callable[[], str] | None" = None,
        interest_provider: "Callable[[], Any] | None" = None,
        cluster_anchor_enabled: bool = True,
        quiet_min_days: float = 7.0,
        subject_quota: float = 0.4,
        mode_history: int = 10,
        concept_view_provider: Callable[[], Any] | None = None,
    ) -> None:
        self._ollama = ollama
        self._memory_store = memory_store
        self._embedder = embedder
        self._model = model
        self._concept_view_provider = concept_view_provider
        self._min_turns_between = max(1, int(min_turns_between))
        self._min_seconds_between = max(0.0, float(min_seconds_between))
        self._max_words = max(1, int(max_user_word_count))
        self._max_tokens = max(40, int(max_tokens))
        self._salience = max(0.0, min(1.0, float(salience)))
        self._user_display_name_provider = user_display_name_provider
        # K65c: returns the K9 cluster-activity rows (objects with .label /
        # .days_since, e.g. topic_graph.InterestActivity). ``None`` / missing
        # keeps the legacy literal-last-words anchoring.
        self._interest_provider = interest_provider
        self._cluster_anchor_enabled = bool(cluster_anchor_enabled)
        self._quiet_min_days = max(0.0, float(quiet_min_days))
        # K87: the share of drafts that should be about a subject rather
        # than about him. Held in memory rather than read back off the
        # ``open_question`` rows because the quota is about the flow of
        # new drafts -- the stored rows are dominated by years of
        # person-mode notes and would keep the deficit pinned open.
        self._subject_quota = max(0.0, min(1.0, float(subject_quota)))
        self._mode_history_len = max(2, int(mode_history))
        self._mode_history: collections.deque[str] = collections.deque(
            maxlen=self._mode_history_len,
        )
        self._last_run_turn = -10**9
        self._last_run_at = 0.0
        self._turn_counter = 0
        self._stats = {
            "scheduled": 0,
            "skipped_disabled": 0,
            "skipped_throttled": 0,
            "skipped_not_shallow": 0,
            "skipped_user_too_long": 0,
            "skipped_user_already_asked": 0,
            "skipped_no_topic": 0,
            "anchored_on_interest": 0,
            "subject_mode": 0,
            "person_mode": 0,
            "subject_mode_rejected": 0,
            "completed": 0,
            "failed": 0,
            "memories_written": 0,
            "skipped_context_changed": 0,
            "skipped_relative_time": 0,
        }

    def stats(self) -> dict[str, int]:
        return dict(self._stats)

    def update_runtime(
        self,
        *,
        model: str | None = None,
        min_turns_between: int | None = None,
        min_seconds_between: float | None = None,
    ) -> None:
        if model is not None:
            self._model = model
        if min_turns_between is not None:
            self._min_turns_between = max(1, int(min_turns_between))
        if min_seconds_between is not None:
            self._min_seconds_between = max(0.0, float(min_seconds_between))

    def maybe_run(
        self,
        *,
        session_key: str,
        user_text: str,
        assistant_text: str,
        arc_label: str,
        on_memory_added: Callable[["Memory"], None] | None = None,
    ) -> "Memory | None":
        """Run the curiosity pass if all the gating predicates pass.

        Returns the persisted ``Memory`` (kind ``open_question``) on
        success, or ``None`` when throttled / disabled / not shallow /
        unable to draft a question.
        """
        # Bookkeeping first so callers can rely on the per-turn counter
        # being monotonic regardless of the gate decisions below.
        self._turn_counter += 1

        if (
            self._ollama is None
            or self._memory_store is None
            or self._embedder is None
        ):
            self._stats["skipped_disabled"] += 1
            return None
        # Hard throttle: turns since last run.
        if (self._turn_counter - self._last_run_turn) < self._min_turns_between:
            self._stats["skipped_throttled"] += 1
            return None
        # Soft throttle: wall-clock seconds since last run.
        now = time.monotonic()
        if now - self._last_run_at < self._min_seconds_between:
            self._stats["skipped_throttled"] += 1
            return None

        arc = (arc_label or "").strip().lower()
        if arc not in _SHALLOW_ARC_LABELS:
            self._stats["skipped_not_shallow"] += 1
            return None

        user_words = _word_count(user_text)
        if user_words == 0 or user_words > self._max_words:
            if user_words > self._max_words:
                self._stats["skipped_user_too_long"] += 1
            else:
                self._stats["skipped_disabled"] += 1
            return None

        if _looks_like_question(user_text):
            self._stats["skipped_user_already_asked"] += 1
            return None

        # OK to fire.
        self._last_run_turn = self._turn_counter
        self._last_run_at = now
        self._stats["scheduled"] += 1

        # K65c: prefer a known-but-quiet interest as the anchor; fall back
        # to the legacy literal-last-words prompt when none is available.
        quiet_interest = self._pick_quiet_interest()
        if quiet_interest:
            self._stats["anchored_on_interest"] += 1

        # K87: does the quota still owe us a note about a subject?
        mode = (
            MODE_SUBJECT
            if wants_subject(self._mode_history, quota=self._subject_quota)
            else MODE_PERSON
        )
        self._mode_history.append(mode)
        self._stats[
            "subject_mode" if mode == MODE_SUBJECT else "person_mode"
        ] += 1

        prompt_user = self._compose_user_payload(
            user_text=user_text,
            assistant_text=assistant_text,
            arc_label=arc,
            quiet_interest=quiet_interest,
        )
        user_name = resolve_user_name(self._user_display_name_provider)
        context = question_context_from(self._concept_view_provider, self._embedder,
            "conversation_curiosity", "\n".join((quiet_interest or "", user_text, assistant_text)))
        prompt_user += context.render()
        from app.core.memory.relation_curiosity import subject_context, follow_up

        offer = None
        if mode == MODE_SUBJECT and not quiet_interest:
            offer, spent = subject_context(self._memory_store, user_text, assistant_text)
            if spent:
                self._stats["skipped_no_topic"] += 1
                return None
        if offer:
            # Keep her live thought last so the catalogue doesn't displace it.
            prompt_user = (
                timephrase.today_anchor() + "\n" + timephrase.STORED_TEXT_TIME_RULE
                + "\n" + offer.render() + "\n" + prompt_user
            )
            system = _RELATION_PROMPT
        else:
            system = (timephrase.today_anchor() + "\n" + _build_curiosity_prompt(
                user_name, quiet_interest=quiet_interest, mode=mode,
            ) + "\n" + timephrase.STORED_TEXT_TIME_RULE)
        try:
            t0 = time.monotonic()
            raw = self._ollama.chat(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt_user},
                ],
                options={
                    "temperature": 0.6,
                    "num_predict": self._max_tokens,
                },
                model=self._model,
                surface="curiosity_worker",
            )
            llm_ms = (time.monotonic() - t0) * 1000.0
        except Exception:
            log.debug("curiosity LLM call failed", exc_info=True)
            self._stats["failed"] += 1
            return None

        cleaned = _clean_curiosity_output(
            raw, user_display_name=user_name, mode=mode, question_only=offer is not None,
        )
        if not cleaned:
            self._stats["skipped_no_topic"] += 1
            return None
        research = mode == MODE_SUBJECT and cleaned.startswith("Research: ")
        if research:
            cleaned = cleaned.removeprefix("Research: ")
        link = {}
        if offer:
            if not research:
                return None
            link = follow_up(self._memory_store, offer, cleaned)
            if not link:
                return None
        if timephrase.has_relative_deictic(cleaned):
            self._stats["skipped_relative_time"] += 1
            return None
        if mode == MODE_PERSON and not quiet_interest:
            # A question about their words can quietly presuppose a new date
            # or quantity. The prompt's clock and age labels aren't evidence.
            source = "\n".join((user_text, assistant_text or "", user_name))
            if set(_DETAIL.findall(cleaned.lower())) - set(_DETAIL.findall(source.lower())):
                self._stats["skipped_no_topic"] += 1
                return None
        if not context.is_current():
            self._stats["skipped_context_changed"] += 1
            return None
        if mode == MODE_SUBJECT and is_person_directed(cleaned, user_name):
            # The model drifted back to interviewing under a "bring up"
            # prefix. Dropping the draft rather than storing it keeps the
            # quota honest: a note that reads as a question about him
            # would be discharged as one no matter what mode produced it.
            self._stats["subject_mode_rejected"] += 1
            self._stats["skipped_no_topic"] += 1
            return None
        try:
            embedding = self._embedder.embed(cleaned)
        except Exception:
            log.debug("curiosity embed failed", exc_info=True)
            self._stats["failed"] += 1
            return None
        try:
            memory = self._memory_store.add(
                content=cleaned,
                kind="open_question",
                embedding=embedding,
                salience=self._salience,
                source_session=session_key,
                source_message_id=None,
                tier="scratchpad",
                confidence=.5,
                metadata={
                    **link,
                    "curiosity_mode": mode,
                    "curiosity_purpose": ("research" if research else
                                          "ask_user" if mode == MODE_PERSON else "conversation"),
                    "memory_origin": {"subject": "aiko", "mode": "question"
                        if mode == MODE_PERSON or research else "intention",
                        "writer": "curiosity_worker",
                        "domain": "conversation", "version": 1},
                    **context.metadata(),
                },
            )
        except Exception:
            log.debug("curiosity memory insert failed", exc_info=True)
            self._stats["failed"] += 1
            return None
        if memory is None:
            self._stats["failed"] += 1
            return None
        self._stats["completed"] += 1
        self._stats["memories_written"] += 1
        log.info(
            "curiosity worker wrote memory id=%d (chars=%d, llm_ms=%.0f)",
            int(memory.id), len(cleaned), llm_ms,
        )
        if on_memory_added is not None:
            try:
                on_memory_added(memory)
            except Exception:
                log.debug("curiosity on_memory_added raised", exc_info=True)
        return memory

    # ── helpers ────────────────────────────────────────────────────────

    def _compose_user_payload(
        self,
        *,
        user_text: str,
        assistant_text: str,
        arc_label: str,
        quiet_interest: str | None = None,
    ) -> str:
        user_name = resolve_user_name(self._user_display_name_provider)
        parts = [
            f"Conversation arc: {arc_label}",
            "Exchange message dates unavailable; do not invent event dates.",
            timephrase.format_transcript([
                {"role": "user", "content": (user_text or "").strip()[:400]},
                {"role": "assistant", "content": (assistant_text or "").strip()[:400]},
            ], role_labels={"user": user_name, "assistant": "You replied"}),
        ]
        if quiet_interest:
            parts.append(
                f"A topic {user_name} cares about but hasn't raised in a "
                f"while: \"{quiet_interest}\""
            )
        return "\n".join(parts)

    def _pick_quiet_interest(self) -> str | None:
        """Pick the most-dormant known interest, or ``None``.

        Reads the K9 cluster-activity rows from ``interest_provider`` and
        returns the label of the *quietest* established cluster (largest
        ``days_since`` that still clears ``quiet_min_days``). A row with an
        unknown ``days_since`` is treated as very dormant. Disabled / no
        provider / empty graph → ``None`` (legacy anchoring).
        """
        if not self._cluster_anchor_enabled or self._interest_provider is None:
            return None
        try:
            rows = self._interest_provider()
        except Exception:
            log.debug("curiosity interest_provider raised", exc_info=True)
            return None
        best_label: str | None = None
        best_days = -1.0
        for item in rows or []:
            label = str(getattr(item, "label", "") or "").strip()
            if not label:
                continue
            days_raw = getattr(item, "days_since", None)
            days = float(days_raw) if days_raw is not None else 1.0e9
            if days < self._quiet_min_days:
                continue
            if days > best_days:
                best_days = days
                best_label = label
        return best_label


def _clean_curiosity_output(
    raw: str,
    *,
    user_display_name: str = "Jacob",
    mode: str = MODE_PERSON,
    question_only: bool = False,
) -> str:
    """Tidy up the LLM's one-liner: strip quotes, collapse whitespace,
    enforce the required prefix. Returns ``""`` when the output doesn't
    look like a usable instruction.

    In person mode the required prefix is ``"Maybe ask
    <user_display_name>"`` (case insensitive); when the LLM emits a
    slightly different prefix (``"Ask <name>..."``) we salvage it by
    prepending ``"Maybe "``.

    In K87's subject mode it is ``"Maybe bring up"``, with the same
    salvage on a bare ``"Bring up..."``. The prefix is what the narrative
    provider reads to decide whether the note is an ask or an offer, so
    it has to be exact.
    """
    text = (raw or "").strip()
    if not text:
        return ""
    if text.startswith("```"):
        text = text.strip("`").strip()
        if "\n" in text:
            head, _, body = text.partition("\n")
            if len(head) <= 12 and head.strip().isalpha():
                text = body.strip()
    text = text.strip("\"'` \t\n")
    if mode == MODE_SUBJECT and (question_only or text.casefold().startswith("research:")):
        question = re.sub(r"^research:[ \t]*", "", text, flags=re.I)
        # A question mark alone can still leave a topic or a list of keywords.
        # Don't salvage one of several drafts or reinterpret a pass as an offer.
        if (len("Research: " + question) > 220 or len(question.splitlines()) != 1
                or not question.endswith("?") or question.count("?") != 1
                or not _DIRECT_QUESTION.match(question) or _word_count(question) < 3):
            return ""
        return "Research: " + question
    if "\n" in text:
        text = text.split("\n", 1)[0].strip()
    if not text:
        return ""
    name = (user_display_name or "the user").strip().lower() or "the user"
    if mode == MODE_SUBJECT:
        expected_prefix, salvage_phrase = "maybe bring up", "bring up"
    else:
        expected_prefix = f"maybe ask {name}"
        salvage_phrase = f"ask {name}"
    if not text.lower().startswith(expected_prefix):
        if salvage_phrase in text.lower():
            idx = text.lower().find(salvage_phrase)
            text = "Maybe " + text[idx:]
        else:
            return ""
    if len(text) > 220:
        text = text[:220].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return text


__all__ = ["CuriosityWorker"]
