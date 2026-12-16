"""Attempt-scoped pooled claims and content-free surfacing diagnostics."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from typing import Callable
from uuid import uuid4

from app.core.conversation.turn_shape import brief_reply_kind

@dataclass
class SurfaceClaim:
    cue_id: int
    cue_type: str
    text: str
    commit: Callable[[], None]
    state: str = "staged"
    blocks: set[str] = field(default_factory=set)
    source_revision: str = ""
    rendered_blocks: dict[str, str] = field(default_factory=dict)


@dataclass
class SurfaceAttempt:
    identity: str = field(default_factory=lambda: uuid4().hex)
    completed_exchange: bool = False
    preview: bool = False
    current_user_message_id: int | None = None
    claims: dict[tuple[int, int], SurfaceClaim] = field(default_factory=dict)
    declines: dict[str, str] = field(default_factory=dict)
    decision: dict[str, str] = field(default_factory=dict)
    optional_choice: dict = field(default_factory=dict)
    handling_note_chars: dict[str, int] = field(default_factory=dict)
    user_text: str = field(default="", repr=False)
    context_exposure: Callable[[], None] | None = field(default=None, repr=False)
    cue_targets: dict[str, tuple[str, int]] = field(default_factory=dict)
    grounding_bullets: dict[str, str] = field(default_factory=dict, repr=False)
    commit_tension: Callable[[], None] | None = field(default=None, repr=False)

    def stage(self, owner: object, row, commit: Callable[[], None], *, block: str = "") -> None:
        claim = self.claims.setdefault(
            (id(owner), row.id), SurfaceClaim(row.id, row.cue_type, row.text, commit),
        )
        claim.blocks.add(block)
        claim.source_revision = f"{row.created_at}:{row.surfaced_count}"
        if block == "concept_hypothesis_block":
            payload = row.payload
            try:
                target = int(payload.get("target_id") or 0)
            except (TypeError, ValueError):
                return
            if target > 0:
                self.cue_targets[block] = (str(payload.get("target_type") or "concept"), target)

    def repeated_cues(self, region) -> set[str]:
        """Only complete entries from this assembly can displace an optional cue."""
        if not getattr(region, "text", ""):
            return set()
        trace = getattr(region, "concept_trace", {}) or {}
        visible = {("concept", row["concept_id"]) for row in trace.get("surfaced", ())}
        visible.update(("concept", row["concept_id"]) for row in trace.get("understanding_arcs", ())
                       if row.get("included"))
        for row in trace.get("hypotheses", {}).get("surfaced", ()):
            if row.get("hypothesis_id"):
                visible.add(("hypothesis", row["hypothesis_id"]))
            else:
                visible.add(("concept", row["concept_id"]))
        repeated = {block for block, target in self.cue_targets.items() if target in visible}
        self.declines.update(dict.fromkeys(repeated, "cross_lane"))
        return repeated

    def claim_for_block(self, owner: object, cue_id: int, block: str) -> SurfaceClaim | None:
        claim = self.claims.get((id(owner), cue_id))
        return claim if claim and block in claim.blocks else None

    def record_transformation(self, block: str, original: str, rendered: str) -> None:
        """Bind a trusted assembly transformation to its staged source cue."""
        for claim in self.claims.values():
            if claim.state == "staged" and block in claim.blocks and claim.text in original:
                claim.rendered_blocks[block] = rendered

    def finish(
        self, text: str, *, discarded: str = "", included_blocks: dict | None = None,
    ) -> None:
        publish, self.context_exposure = self.context_exposure, None
        if publish is not None and not discarded:
            publish()
        commit, self.commit_tension = self.commit_tension, None
        if commit and not discarded and (included_blocks or {}).get("tension_block"):
            commit()
        for claim in self.claims.values():
            if claim.state != "staged":
                continue
            if discarded:
                claim.state = discarded
            elif not claim.text or not any(
                candidate and candidate in text
                for candidate in (claim.text, *claim.rendered_blocks.values())
            ):
                claim.state = "omitted"
            elif included_blocks is not None and not any(
                included_blocks.get(block, 0) for block in claim.blocks
            ):
                claim.state = "omitted"
            else:
                try:
                    claim.commit()
                    claim.state = "committed"
                except Exception as exc:
                    claim.state = "error:" + type(exc).__name__

    def snapshot(self) -> dict:
        return {
            "attempt_id": self.identity,
            "declines": dict(self.declines),
            "decision": dict(self.decision),
            "optional_choice": dict(self.optional_choice),
            "claims": [
                {
                    "cue_id": claim.cue_id, "cue_type": claim.cue_type, "state": claim.state,
                    "source_revision": claim.source_revision, "blocks": sorted(claim.blocks),
                }
                for claim in self.claims.values()
            ],
        }


current_attempt: ContextVar[SurfaceAttempt | None] = ContextVar(
    "surfacing_attempt", default=None,
)


def publish_context_on_accept(publish: Callable[[], None]) -> None:
    """Direct region builds are final. During assembly only the accepted build publishes."""
    attempt = current_attempt.get()
    if attempt is None:
        publish()
    else:
        attempt.context_exposure = publish


def guard_optional_provider(provider, block: str):
    if getattr(provider, "_completion_guarded", False) is True:
        return provider

    @wraps(provider)
    def guarded(*args, **kwargs):
        attempt = current_attempt.get()
        if attempt is not None and attempt.completed_exchange:
            attempt.declines[block] = "completed_exchange"
            return ""
        return provider(*args, **kwargs)

    guarded._completion_guarded = True
    return guarded


def trace_assembly(assemble):
    @wraps(assemble)
    def wrapped(self, *args, **kwargs):
        preview = bool(kwargs.pop("preview", False))
        user_text = kwargs.get("user_text", args[1] if len(args) > 1 else "")
        attempt = SurfaceAttempt(
            user_text=user_text or "",
            preview=preview,
            current_user_message_id=kwargs.get("current_user_message_id"),
            completed_exchange=brief_reply_kind(user_text) == "completion",
            context_exposure=getattr(self, "_empty_context_exposure", None),
        )
        token = current_attempt.set(attempt)
        try:
            messages, telemetry = assemble(self, *args, **kwargs)
            # TurnRunner retries the initial estimate exactly once. The
            # aggressive prompt is the one sent even if its estimate stays high.
            retrying = telemetry.compaction_triggered and not kwargs.get("aggressive", False)
            discarded = "preview" if preview else ("overflow_retry" if retrying else "")
            attempt.finish(
                telemetry.system_prompt, discarded=discarded, included_blocks=telemetry.block_chars,
            )
            record = attempt.snapshot()
            record["providers"] = dict(telemetry.provider_outcomes)
            record["blocks"] = {
                name: "included" if size else "empty_or_gated"
                for name, size in telemetry.block_chars.items()
            }
            record["handling"] = {
                "included": bool(telemetry.block_chars.get("handling_notes_block")),
                "note_chars": attempt.handling_note_chars,
                "bundles_omitted": [
                    name for name, reason in attempt.declines.items() if reason == "handling_budget"
                ],
            }
            previous = getattr(self, "_surfacing_attempt_history", [])
            history = previous[-1:] if kwargs.get("aggressive", False) else []
            self._surfacing_attempt_history = [*history, record]
            telemetry.surfacing_trace = list(self._surfacing_attempt_history)
            return messages, telemetry
        finally:
            current_attempt.reset(token)

    return wrapped
