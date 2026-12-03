"""Size and retrieve one evidence region for a prompt assembly."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.session.prompt_support import _MESSAGE_OVERHEAD, clip_text_to_tokens
from app.llm.token_utils import estimate_tokens, estimate_tokens_for_chars

if TYPE_CHECKING:
    from app.core.memory.episode_recall import PendingEpisodeQuestion
    from app.core.session.context_budget_selector import RelevantContext

log = logging.getLogger("app.prompt_assembler")


@dataclass
class RegionLookup:
    region: RelevantContext | None
    pending_episode: PendingEpisodeQuestion | None
    cleaned_user: str
    user_tokens: int
    reserved: int
    degrade_level: int
    elapsed_ms: float


def lookup_region(*, system_base_chars, budget_tokens, context_window, user_text, history_msgs,
                  session_key, aggressive, size_budget, provider) -> RegionLookup:
    system_base_tokens = (
        estimate_tokens_for_chars(system_base_chars)
        + (_MESSAGE_OVERHEAD if system_base_chars else 0)
    )

    cleaned_user = (user_text or "").strip()
    # Hardening: a single pathological user message (a pasted log / file
    # dump) can be larger than the whole budget. Clip it to what the
    # budget can afford after the system base, keeping a floor so a
    # normal message is never touched.
    if cleaned_user:
        user_cap_tokens = max(
            2048, budget_tokens - system_base_tokens - 512,
        )
        clipped_user = clip_text_to_tokens(cleaned_user, user_cap_tokens)
        if clipped_user is not cleaned_user and len(clipped_user) < len(cleaned_user):
            log.info(
                "clipped oversized user message: %d -> %d chars (cap=%d tokens)",
                len(cleaned_user), len(clipped_user), user_cap_tokens,
            )
            cleaned_user = clipped_user
    user_tokens = (
        estimate_tokens(cleaned_user) + _MESSAGE_OVERHEAD if cleaned_user else 0
    )

    surfacing_budget, region_degrade = size_budget(
        context_window=int(context_window),
        budget_tokens=budget_tokens,
        system_base_tokens=system_base_tokens,
        user_tokens=user_tokens,
        aggressive=aggressive,
    )
    region = pending_episode = None
    rag_lookup_ms = 0.0
    if surfacing_budget > 0 and provider is not None:
        from app.core.memory.episode_recall import pending_episode_question

        pending_episode = pending_episode_question(cleaned_user, history_msgs)
        recent_turns = [
            (row.content or "").strip()
            for row in history_msgs[-3:]
            if (row.content or "").strip()
        ]
        region_started = time.perf_counter()
        try:
            region = provider(
                user_text=user_text,
                recent_turns=recent_turns,
                session_key=session_key,
                budget_tokens=surfacing_budget,
                degrade_level=region_degrade,
                episode_question=pending_episode.text if pending_episode else "",
            )
        except Exception:
            log.debug("relevant_context provider raised", exc_info=True)
            region = None
        rag_lookup_ms = (time.perf_counter() - region_started) * 1000.0
    return RegionLookup(region, pending_episode, cleaned_user, user_tokens, surfacing_budget,
                        region_degrade, rag_lookup_ms)
