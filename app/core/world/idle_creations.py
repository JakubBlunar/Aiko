"""Small original writings with immutable, inspectable saved revisions.

These are creative texts, never observations, research findings or user facts.
The item is the durable output; the away journal only points to its revision.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import hashlib
from typing import Any
from uuid import uuid4

from app.core.world import writing_practice

MAX_REVISIONS = 8
DAILY_WRITES = 3
TEXT_LIMIT = 1400
FORMS = ("poem", "short_scene", "character_sketch", "wordplay", "riddle", "lyrics", "game_rules")


@dataclass(frozen=True)
class CreationDraft:
    title: str
    form: str
    text: str
    item_id: int | None = None
    base_revision: int = 0
    expected_updated_at: str | None = None
    practice_aim: str = ""
    practice_ref: str = ""
    image_passage: str = ""
    cut_line: writing_practice.CutLine | None = None


def revisions(item: Any) -> list[dict[str, Any]]:
    state = getattr(item, "state", None) or {}
    if state.get("creation_schema") != 1:
        return []
    rows = state.get("revisions")
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def writes_on_day(items: list[Any], now: datetime) -> int:
    day = now.astimezone().date()
    total = 0
    for item in items:
        for row in revisions(item):
            try:
                at = datetime.fromisoformat(row["at"])
                if at.tzinfo is not None and at.astimezone().date() == day:
                    total += 1
            except (KeyError, TypeError, ValueError):
                continue
    return total


def parse_draft(raw: Any, visible_items: list[Any], *, cut_sources=None) -> CreationDraft | None:
    if not isinstance(raw, dict):
        return None
    title, form, text = raw.get("title"), raw.get("form"), raw.get("text")
    if not all(isinstance(value, str) for value in (title, form, text)):
        return None
    title, form, text = title.strip(), form.strip(), text.strip()
    if (not 2 <= len(title) <= 100 or form not in FORMS or not 40 <= len(text) <= TEXT_LIMIT
            or "[[" in title + text or "<|" in title + text):
        return None
    item_id, base = raw.get("item_id"), raw.get("base_revision", 0)
    aim = writing_practice.latest_aim(visible_items)
    ref = writing_practice.reference(*aim) if aim else ""
    passage = raw.get("image_passage")
    attempted = (ref and raw.get("practice_ref") == ref and isinstance(passage, str)
                 and 3 <= len(passage) <= 150 and passage in text)
    practice = dict(practice_aim=(writing_practice.AIM if raw.get("practice_aim")
                                  == writing_practice.AIM else ""),
                    practice_ref=ref if attempted else "", image_passage=passage if attempted
                    else "")
    if item_id is None:
        if type(base) is not int or base != 0:
            return None
        line = None
        offered = writing_practice.available_cut_line(visible_items if cut_sources is None
                                                     else cut_sources)
        if offered and writing_practice.matching_line(offered.passage, text):
            line = offered
        return CreationDraft(title, form, text, **practice, cut_line=line)
    if type(item_id) is not int or type(base) is not int:
        return None
    item = next((i for i in visible_items if i.id == item_id), None)
    rows = writing_practice.verified_revisions(item)
    if not rows or len(rows) >= MAX_REVISIONS or base != len(rows):
        return None
    return CreationDraft(title, form, text, item_id, base, item.updated_at, **practice)


def draft_change(draft: CreationDraft, items) -> str:
    """Compare with the targeted revision, preserving intentional changes of title or form."""
    fingerprint = " ".join(draft.text.split()).casefold()
    if any(" ".join(str(row.get("text") or "").split()).casefold() == fingerprint
           for item in items if item.id != draft.item_id for row in revisions(item)):
        return "duplicate"
    if draft.item_id is None:
        return "new"
    item = next((i for i in items if i.id == draft.item_id), None)
    rows = revisions(item)
    if not rows or len(rows) != draft.base_revision:
        return "stale"
    latest = rows[-1]
    if " ".join(str(latest.get("text") or "").split()).casefold() != fingerprint:
        return "text"
    changed = [key for key in ("title", "form") if latest.get(key) != getattr(draft, key)]
    return " and ".join(changed) or "unchanged"


def save_draft(store: Any, draft: CreationDraft, *, location_id: int | None,
               now: datetime) -> dict[str, Any] | None:
    items = store.list_items()
    checked = parse_draft(asdict(draft), items, cut_sources=[])
    if checked is None:
        return None
    if draft.item_id is not None and draft.expected_updated_at is None:
        return None
    if writes_on_day(items, now) >= DAILY_WRITES:
        return None
    if draft_change(draft, items) in ("duplicate", "unchanged", "stale"):
        return None
    row = {"revision": draft.base_revision + 1, "at": now.isoformat(),
           "title": draft.title, "form": draft.form, "text": draft.text,
           "text_sha256": hashlib.sha256(draft.text.encode()).hexdigest(),
           "mode": "creative_fiction", "author": "aiko"}
    if checked.practice_aim:
        row["practice_aim"] = checked.practice_aim
    if checked.practice_ref:
        row.update(practice_ref=checked.practice_ref, image_passage=checked.image_passage)
    if (draft.item_id is None and draft.cut_line
            and writing_practice.matching_line(draft.cut_line.passage, draft.text)):
        source = store.get_item(draft.cut_line.item_id)
        if source and writing_practice.available_cut_line([source]) == draft.cut_line:
            row["reused_line"] = {"item_id": source.id, "original": draft.cut_line.original,
                                  "removed_in": draft.cut_line.removed_in,
                                  "passage": draft.cut_line.passage}
    if draft.item_id is None:
        result = store.add_item(
            name=draft.title, slug="aiko_writing_" + uuid4().hex,
            kind="other", location_id=location_id,
            description=f"Aiko's original {draft.form.replace('_', ' ')}; saved writing.",
            state={"creation_schema": 1, "revisions": [row]},
        )
        if result is None:
            return None
        item = result[0]
    else:
        item = store.get_item(draft.item_id)
        prior = writing_practice.verified_revisions(item)
        if len(prior) != draft.base_revision or not prior:
            return None
        item = store.update_item(
            item.id, name=draft.title,
            description=f"Aiko's original {draft.form.replace('_', ' ')}; saved writing.",
            state={**item.state, "revisions": [*prior, row]},
            expected_updated_at=draft.expected_updated_at,
        )
        if item is None:
            return None
    return {"effect": "save_creation", "item_id": item.id, "item": item.name,
            "revision": row["revision"], "text_sha256": row["text_sha256"],
            "mode": "creative_fiction", "at": row["at"]}


def visible_works(items: list[Any]):
    works = [(item, rows) for item in items if (rows := writing_practice.verified_revisions(item))]
    works.sort(key=lambda pair: pair[1][-1].get("at", ""), reverse=True)
    return works[:4]


def prompt_context(items: list[Any], *, can_write: bool = True) -> str:
    lines = []
    for item, rows in visible_works(items):
        latest = rows[-1]
        edit = (f"To revise use item_id={item.id}, base_revision={len(rows)}"
                if can_write and len(rows) < MAX_REVISIONS else "Read only")
        lines.append(
            f"{edit}; title={latest.get('title')!r}; form={latest.get('form')}; "
            f"saved_at={latest.get('at')}; "
            f"creative text (not life evidence): {str(latest.get('text') or '')[:800]}"
        )
    if aim := writing_practice.available_aim(items):
        lines.append(aim)
    if can_write and (line := writing_practice.available_cut_line(items)):
        lines.append(line.offer())
    return "\n".join(lines) or "No saved original writings here yet."


def inspect_revision(
    item: Any, revision: Any = None, offset: Any = 0, *, get_item=None,
) -> dict[str, Any]:
    rows = revisions(item)
    number = len(rows) if revision is None else revision
    if type(number) is not int or not 1 <= number <= len(rows):
        raise ValueError(f"revision must be an integer 1-{len(rows)}")
    row = dict(rows[number - 1])
    row.pop("reused_line", None)
    if get_item and "reused_line" in rows[0]:
        if credit := writing_practice.verified_reuse(item, number, get_item):
            row["reused_line"] = credit
    text = str(row.get("text") or "")
    if type(offset) is not int or not 0 <= offset <= len(text):
        raise ValueError("offset must be a valid character position")
    return {**row, "text": text[offset:offset + 1000], "offset": offset,
            "next_offset": offset + 1000 if offset + 1000 < len(text) else None,
            "total_characters": len(text), "revision_count": len(rows),
            "source_status": (
                "saved_text_matches" if row.get("text_sha256") == hashlib.sha256(
                    text.encode()).hexdigest() else "text_changed_or_untracked"
            ),
            "interpretation": "Original creative fiction, not an autobiographical claim."}
