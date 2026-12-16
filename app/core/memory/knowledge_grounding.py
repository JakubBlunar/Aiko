"""Choose the strongest distinct learned facts for a prompt."""
from __future__ import annotations

import heapq
import math
from collections.abc import Iterable
from typing import Any

import numpy as np

from app.core.memory.public_knowledge import usable_for
from app.core.memory.release_scope import scope
from app.llm.embedder import cosine_similarity


def lookup_knowledge(
    rows: Iterable[Any], query: np.ndarray, *, threshold: float, limit: int,
    question: str = "",
) -> tuple[list[tuple[float, Any]], int]:
    """Return distinct eligible source rows, preferring earlier rows on equal scores."""
    if limit <= 0:
        return [], 0
    try:
        query_norm = float(np.linalg.norm(query)) if query is not None else 0.0
    except (TypeError, ValueError):
        return [], 0

    # Rank by score and input order. Only the best occurrence of a text can
    # occupy a slot; an evicted occurrence cannot beat the current floor.
    heap: list[tuple[float, int, str]] = []
    selected: dict[str, tuple[float, int, str]] = {}
    candidates = 0
    winners = {}
    from app.core.memory.public_relations import select, structured

    catalogue = []
    requested = scope(question)
    for order, memory in enumerate(rows):
        if not usable_for(memory, question, requested=requested):
            continue
        if structured(getattr(memory, "metadata", None) or {}):
            catalogue.append(memory)
            continue
        embedding = getattr(memory, "embedding", None)
        if embedding is None or getattr(embedding, "size", 0) == 0:
            continue
        try:
            score = cosine_similarity(query, embedding, a_norm=query_norm)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(score) or score < threshold:
            continue
        content = (getattr(memory, "content", "") or "").strip()
        if not content:
            continue
        candidates += 1
        key = content.lower()
        rank = (score, -order, content)
        if key in selected:
            if rank <= selected[key]:
                continue
        elif len(selected) >= limit:
            weakest = heap[0]
            if rank <= weakest:
                continue
            evicted = heapq.heappop(heap)[2].lower()
            del selected[evicted]
            winners.pop(evicted, None)

        selected[key] = rank
        winners[key] = memory
        heapq.heappush(heap, rank)
        # Replacing an existing text leaves its old rank stale. Discard stale
        # roots and cap the physical heap even if duplicates keep improving.
        while heap and selected.get(heap[0][2].lower()) != heap[0]:
            heapq.heappop(heap)
        if len(heap) > 2 * limit:
            heap = list(selected.values())
            heapq.heapify(heap)

    ranked = sorted(selected.values(), reverse=True)
    facts = select(catalogue, question, limit)
    hits = [(1., row) for row in facts]
    keys = {row.content.lower() for row in facts}
    hits.extend((score, winners[text.lower()]) for score, _, text in ranked
                if text.lower() not in keys)
    return hits[:limit], candidates + len(facts)


def rank_knowledge(rows, query, *, threshold, limit):
    ranked, count = lookup_knowledge(rows, query, threshold=threshold, limit=limit)
    return [(score, row.content.strip()) for score, row in ranked], count
