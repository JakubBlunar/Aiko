"""Append-only discovery timeline for the higher-order concept layer.

A **concept event** records a moment in a concept's life -- for v1, the
moment Aiko first *discovers* (synthesises) it. The point is a
scrollable, years-long timeline of her "aha!" moments: watching her
understanding of herself and the user form and evolve.

Two deliberate design choices, both mirrored in the ``concept_events``
DDL (see :mod:`app.core.infra.chat_database`):

- **Append-only.** Events are only ever inserted, never mutated. The
  store exposes ``add`` + read helpers, no ``update`` / ``delete``.
- **Decoupled from the concept lifecycle.** ``concept_id`` is a soft
  reference that is *not* cascade-deleted, and ``label`` snapshots the
  concept text at event time, so deleting or relabelling a concept
  still leaves its discovery standing in the timeline.

Unlike :class:`app.core.concepts.concept_store.ConceptStore` there is no
in-process cosine mirror: events are never searched by similarity, only
read back in reverse-chronological order for the debug timeline, so this
talks to SQLite directly and orders by ``created_at``.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from app.core.infra import timephrase

if TYPE_CHECKING:
    from app.core.infra.chat_database import ChatDatabase


log = logging.getLogger("app.concept_event_store")

_EVENT_COLS = (
    "id, concept_id, event_type, kind, subject, label, confidence, "
    "novelty, evidence_count, distinct_source_count, source_kinds, "
    "reason, created_at"
)


def _now_iso() -> str:
    return timephrase.utcnow().isoformat()


@dataclass(slots=True)
class ConceptEvent:
    """One row in the concept discovery timeline.

    ``event_type`` is an open enum. Emitted today: ``discovered`` (L2
    synthesis), ``promoted`` / ``demoted`` / ``dormant`` / ``retired`` /
    ``revived`` / ``contradicted`` / ``plasticity_shift`` /
    ``reinforced`` / ``confidence_sample`` (L3 lifecycle), ``merged``
    (L2 consolidation), and the L17 relabel pair --
    ``relabel_proposed`` (L2 synthesis staged a better wording for an
    existing belief; ``label`` carries the proposal and ``novelty`` the
    dedupe cosine) and ``relabeled`` (the L17 drift worker accepted it
    and rewrote the concept, with the previous wording in ``reason``).
    Because ``label`` snapshots the text at event time, the timeline is
    also the record of every wording a belief has ever worn -- which is
    what the relabel pipeline reads to refuse a phrasing it has already
    been through. ``confidence_sample`` is the L17a trail marker:
    a concept that slowly decays without crossing a status threshold
    emits nothing else, so its downward path would be invisible to
    :meth:`ConceptEventStore.trajectory`. ``demoted`` is the
    structural counterpart to ``dormant``: the belief did not fade, its
    supporting evidence was reconciled away and it no longer rests on
    anything. ``novelty`` is ``1 - cosine`` to the
    nearest existing concept of the same subject/kind at synthesis time
    (``1.0`` for a first-of-its-kind, and ``0.0`` for historical rows
    backfilled from pre-timeline concepts).
    """

    event_type: str = "discovered"
    kind: str = "identity"
    subject: str = "user"
    label: str = ""
    confidence: float = 0.0
    novelty: float = 0.0
    evidence_count: int = 0
    distinct_source_count: int = 0
    source_kinds: str = ""
    reason: str = ""
    concept_id: int | None = None
    created_at: str = ""
    event_id: int = 0


class ConceptEventStore:
    """Append-only CRUD for the ``concept_events`` timeline table."""

    def __init__(self, db: "ChatDatabase") -> None:
        self._db = db

    # ── writes (append-only) ──────────────────────────────────────────

    def add(self, event: ConceptEvent) -> int:
        """Insert one timeline event, populate its ``event_id``, return it."""
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        event.created_at = event.created_at or _now_iso()
        try:
            cursor = conn.execute(
                "INSERT INTO concept_events "
                "(concept_id, event_type, kind, subject, label, confidence, "
                " novelty, evidence_count, distinct_source_count, "
                " source_kinds, reason, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    (int(event.concept_id)
                     if event.concept_id is not None else None),
                    str(event.event_type),
                    str(event.kind),
                    str(event.subject),
                    str(event.label or ""),
                    float(event.confidence),
                    float(event.novelty),
                    int(event.evidence_count),
                    int(event.distinct_source_count),
                    str(event.source_kinds or ""),
                    str(event.reason or ""),
                    event.created_at,
                ),
            )
            conn.commit()
        except Exception:
            log.warning("concept event insert failed", exc_info=True)
            return 0
        event.event_id = int(cursor.lastrowid or 0)
        return event.event_id

    # ── reads ─────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_event(r: tuple) -> ConceptEvent:
        return ConceptEvent(
            event_id=int(r[0]),
            concept_id=(int(r[1]) if r[1] is not None else None),
            event_type=str(r[2] or "discovered"),
            kind=str(r[3] or "identity"),
            subject=str(r[4] or "user"),
            label=str(r[5] or ""),
            confidence=float(r[6] or 0.0),
            novelty=float(r[7] or 0.0),
            evidence_count=int(r[8] or 0),
            distinct_source_count=int(r[9] or 0),
            source_kinds=str(r[10] or ""),
            reason=str(r[11] or ""),
            created_at=str(r[12] or ""),
        )

    def get(self, event_id: int) -> ConceptEvent | None:
        """One immutable lifecycle receipt by primary key, including old events."""
        row = self._db._get_conn().execute(
            f"SELECT {_EVENT_COLS} FROM concept_events WHERE id = ?", (int(event_id),),
        ).fetchone()
        return self._row_to_event(row) if row is not None else None

    def list(
        self,
        *,
        limit: int = 200,
        subject: str | None = None,
        event_type: str | None = None,
        before_id: int | None = None,
        after_id: int | None = None,
        concept_id: int | None = None,
    ) -> list[ConceptEvent]:
        """Return timeline events newest-first.

        ``before_id`` pages backwards through history (pass the smallest
        ``event_id`` from the previous page to fetch the next older
        batch), so the UI can "scroll through the years" without loading
        everything at once. ``subject`` / ``event_type`` / ``concept_id``
        narrow the feed.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        where: list[str] = []
        params: list[object] = []
        if subject:
            where.append("subject = ?")
            params.append(str(subject))
        if event_type:
            where.append("event_type = ?")
            params.append(str(event_type))
        if concept_id is not None:
            where.append("concept_id = ?")
            params.append(int(concept_id))
        if before_id is not None:
            where.append("id < ?")
            params.append(int(before_id))
        if after_id is not None:
            where.append("id > ?")
            params.append(int(after_id))
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        params.append(max(1, int(limit)))
        try:
            rows = conn.execute(
                f"SELECT {_EVENT_COLS} FROM concept_events "
                f"{clause} ORDER BY created_at DESC, id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        except Exception:
            log.warning("concept event list failed", exc_info=True)
            return []
        return [self._row_to_event(r) for r in rows]

    def trajectory(
        self, concept_id: int, *, limit: int = 500
    ) -> list[ConceptEvent]:
        """Return one concept's events **oldest-first** -- how it moved.

        The L17 self-drift work reads a concept as a path rather than a
        current value: confidence and label at each recorded moment, in
        the order they happened. Ordering is the inverse of :meth:`list`
        (which is a reverse-chronological feed) because a trajectory is
        read forwards, and ``limit`` keeps the *oldest* rows so the start
        of the story survives on a long-lived concept.

        The concept/time index can stop after reading the requested rows.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        try:
            rows = conn.execute(
                f"SELECT {_EVENT_COLS} FROM concept_events "
                "WHERE concept_id = ? ORDER BY created_at ASC, id ASC "
                "LIMIT ?",
                (int(concept_id), max(1, int(limit))),
            ).fetchall()
        except Exception:
            log.warning("concept trajectory read failed", exc_info=True)
            return []
        return [self._row_to_event(r) for r in rows]

    def drift_window(
        self, concept_id: int, *, anchor: int = 20, recent: int = 60
    ) -> list[ConceptEvent]:
        """Both ends of a concept's timeline, oldest-first, de-duplicated.

        :meth:`trajectory` keeps the *oldest* rows so a long-lived
        concept's origin survives, which is right for narrating where a
        belief came from. It is wrong for L17b drift detection, which
        needs to see what happened *lately*: the L17a
        ``confidence_sample`` markers are emitted on every meaningful
        decay step, so on a mature concept they fill the oldest-first
        window and hide every recent structural move behind it.

        So this returns the first ``anchor`` events (where the belief
        started) plus the last ``recent`` ones (where it has got to), in
        chronological order with the overlap collapsed. Two small indexed
        reads rather than one unbounded scan.
        """
        cid = int(concept_id)
        head = max(0, int(anchor))
        tail = max(1, int(recent))
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        rows: list[tuple] = []
        try:
            if head:
                rows.extend(
                    conn.execute(
                        f"SELECT {_EVENT_COLS} FROM concept_events "
                        "WHERE concept_id = ? ORDER BY created_at ASC, id ASC "
                        "LIMIT ?",
                        (cid, head),
                    ).fetchall()
                )
            rows.extend(
                conn.execute(
                    f"SELECT {_EVENT_COLS} FROM concept_events "
                    "WHERE concept_id = ? ORDER BY created_at DESC, id DESC "
                    "LIMIT ?",
                    (cid, tail),
                ).fetchall()
            )
        except Exception:
            log.warning("concept drift window read failed", exc_info=True)
            return []
        seen: set[int] = set()
        events: list[ConceptEvent] = []
        for row in rows:
            event_id = int(row[0])
            if event_id in seen:
                continue
            seen.add(event_id)
            events.append(self._row_to_event(row))
        events.sort(key=lambda e: (e.created_at, e.event_id))
        return events

    def max_event_id(self) -> int:
        """Newest event id, or ``0`` on an empty timeline.

        The cheap watermark probe the L17c drift worker's ``demand()``
        compares against: one indexed aggregate, no scan, no NumPy.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        try:
            row = conn.execute("SELECT MAX(id) FROM concept_events").fetchone()
        except Exception:
            return 0
        return int(row[0] or 0) if row else 0

    def concepts_with_events_after(
        self,
        event_id: int,
        *,
        limit: int = 200,
        after_concept_id: int | None = None,
    ) -> list[int]:
        """Concept ids touched by any event newer than ``event_id``.

        Bounds the drift worker's per-run trajectory reads to the beliefs
        that actually moved, instead of every concept in the store.

        ``after_concept_id`` pages *forwards through the id space* instead
        of through the timeline, which is what the cold-start sweep needs:
        ``event_id=0`` with a rising ``after_concept_id`` walks every
        concept that has ever been on the timeline exactly once. Without
        it the caller only ever sees the lowest ``limit`` ids, and a store
        with more concepts than the page size strands the rest.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        watermark = int(event_id)
        # A recent watermark leaves a small rowid range. The concept index
        # avoids a sort for a full sweep, but walks history to find a sparse tail.
        recent_tail = watermark > 0 and self.max_event_id() - watermark <= 1024
        table = "concept_events NOT INDEXED" if recent_tail else "concept_events"
        sql = f"SELECT DISTINCT concept_id FROM {table} WHERE id > ? AND concept_id IS NOT NULL"
        params: list[int] = [watermark]
        if after_concept_id is not None:
            sql += " AND concept_id > ?"
            params.append(int(after_concept_id))
        sql += " ORDER BY concept_id LIMIT ?"
        params.append(max(1, int(limit)))
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
        except Exception:
            log.warning("concept dirty-set read failed", exc_info=True)
            return []
        return [int(r[0]) for r in rows if r[0] is not None]

    def latest_confidence(
        self, concept_ids: Sequence[int]
    ) -> dict[int, float]:
        """Map ``concept_id -> confidence`` at each concept's newest event.

        This is the watermark the L3 sampler compares against to decide
        whether a concept has drifted far enough since it was last on the
        timeline to be worth recording. Seek to the newest inserted event
        for each requested ID inside a batched query. Timestamp order can
        differ from insertion order when older events are backfilled.
        """
        ids = list(dict.fromkeys(int(c) for c in concept_ids if c is not None))
        if not ids:
            return {}
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        confidence: dict[int, float] = {}
        try:
            for start in range(0, len(ids), 400):
                batch = ids[start:start + 400]
                values = ",".join("(?)" for _ in batch)
                rows = conn.execute(
                    f"WITH requested(cid) AS (VALUES {values}) "
                    "SELECT cid, (SELECT COALESCE(confidence, 0) FROM concept_events "
                    "             WHERE concept_id = requested.cid ORDER BY id DESC LIMIT 1) "
                    "FROM requested",
                    batch,
                )
                confidence.update(
                    (int(cid), float(value)) for cid, value in rows if value is not None
                )
        except Exception:
            log.warning("concept latest-confidence read failed", exc_info=True)
            return {}
        return confidence

    def count(self) -> int:
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM concept_events"
            ).fetchone()
        except Exception:
            return 0
        return int(row[0]) if row else 0

    def counts_by_type(self) -> dict[str, int]:
        """Whole-timeline tally of ``event_type -> count``.

        The L22 flow metrics (promotion rate, demotions, reinforcement
        volume) are ratios over the full history, so they need a grouped
        count rather than a page of rows. Aggregated in SQL because the
        timeline is unbounded by design -- paging it into Python just to
        count would grow linearly forever.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        try:
            rows = conn.execute(
                "SELECT event_type, COUNT(*) FROM concept_events "
                "GROUP BY event_type"
            ).fetchall()
        except Exception:
            log.warning("concept event counts failed", exc_info=True)
            return {}
        return {str(r[0] or ""): int(r[1] or 0) for r in rows}

    def counts_by_type_since(self, since: str) -> dict[str, int]:
        """``event_type -> count`` for events newer than ``since`` (ISO-8601).

        :meth:`counts_by_type` is a whole-history tally, which cannot answer
        "what moved lately" -- on a graph with tens of thousands of events the
        recent window is a rounding error inside it. L45's population snapshot
        needs the delta between two runs so its lines carry flow rather than
        only shape, and the app is not always on, so "lately" has to mean
        "since the previous line" rather than a fixed window.
        """
        conn = self._db._get_conn()  # type: ignore[attr-defined]
        try:
            rows = conn.execute(
                "SELECT event_type, COUNT(*) FROM concept_events "
                "WHERE created_at > ? GROUP BY event_type",
                (str(since),),
            ).fetchall()
        except Exception:
            log.warning("concept event delta counts failed", exc_info=True)
            return {}
        return {str(r[0] or ""): int(r[1] or 0) for r in rows}


__all__ = ["ConceptEvent", "ConceptEventStore"]
