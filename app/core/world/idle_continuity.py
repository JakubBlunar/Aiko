"""Short-lived, optional directions carried by the existing away journal."""
from datetime import timedelta
import hashlib
import json
import re

from app.core.infra import timephrase
from app.core.world.home_sketches import drawing_hash, sketchbook_state, validate_drawing
from app.core.world.idle_creations import FORMS
from app.core.world.writing_practice import verified_revisions
from app.core.world.pursuit_activities import ACTIVITY_BY_KEY


def completed(journal, store, now):
    """Last six completed steps. Idle receipts are already covered by the journal."""
    recent = []
    for row in journal:
        if row.get("interrupted"):
            continue
        stamp = timephrase.parse_iso(row.get("at"))
        if not stamp or not timedelta() <= now - stamp <= timedelta(hours=24):
            continue
        keys = row.get("keys")
        if not isinstance(keys, list) or not keys:
            keys = [row.get("key") or row.get("activity")]
        for key in keys:
            if isinstance(key, str) and re.fullmatch(r"[a-z][a-z_]{0,47}", key):
                recent.append((stamp, key, "idle"))
    receipts = getattr(store, "home_action_receipts", None)
    if callable(receipts):
        for row in receipts():
            if row.get("actor") != "aiko" or row.get("via") != "chat":
                continue
            stamp = timephrase.parse_iso(row.get("at"))
            action = row.get("action")
            if (stamp and timedelta() <= now - stamp <= timedelta(hours=24)
                    and isinstance(action, str) and re.fullmatch(r"[a-z][a-z_]{0,47}", action)):
                recent.append((stamp, "home_" + action, "chat"))
    return sorted(recent, key=lambda step: step[0])[-6:]


def recent_context(steps, now):
    if not steps:
        return ""
    descriptions = {"outing": "imagining an outing", "doodle": "thinking of a drawing",
                    "wander": "thinking", "nap": "resting", "read_book": "reading",
                    "garden": "plant care", "tea": "making tea"}
    lines = []
    for stamp, key, source in steps:
        label = descriptions.get(key, key.removeprefix("home_").replace("_", " "))
        age = timephrase.humanize_past(stamp.isoformat(), now)
        lines.append(f"{label} ({source}, {age})")
    return ("Recently completed, oldest first: " + ", ".join(lines) + ". "
            "What would feel good now? Notice what you already did, even if another "
            "version is available. You can continue it, repeat it for a reason of your "
            "own, switch to something different or just rest. ")


def directions(menu, supported, can_write):
    """Names, never executable tokens. A later plan must resolve a fresh capability."""
    offered = set(supported)
    if can_write:
        offered.add("writing")
    offered.update(row["action"] for row in menu.values()
                   if row["action"] in {"new_sketch", "revise_sketch", "hang_print",
                                        "sign_print", "offer_gift", "offer_drink"})
    return sorted(offered)


def selected_direction(blob, options):
    value = blob.get("next_interest")
    return value if isinstance(value, str) and value in [*options, "release"] else ""


_CREATIVE = {"writing", "new_sketch", "revise_sketch"}


def creative_interest(blob, direction, **fields):
    """Keep a pointer, never extra model prose or a copy of the creative work."""
    phrase = blob.get("return_to")
    if not isinstance(phrase, str) or (direction and direction not in _CREATIVE):
        return direction
    phrase = phrase.strip()
    if not 3 <= len(phrase) <= 80 or not phrase.isprintable():
        return direction
    for field, text in fields.items():
        start = text.find(phrase)
        if start >= 0:
            return {"direction": direction or "revisit", "field": field, "start": start,
                    "size": len(phrase), "digest": hashlib.sha256(phrase.encode()).hexdigest()}
    return direction


def _copy_reference(data):
    return {"source": data.get("book_id"), "page": data.get("page_id"),
            "drawing": data.get("source_sha256") or data.get("drawing_id") or data.get("id")}


def copy_interest(blob, direction, action, by_id):
    """The selected copy, never a similarly titled page or another available drawing."""
    if not blob.get("return_to") or direction == "release":
        return direction
    if action["action"] == "sign_print":
        from app.core.world.home_prints import print_rack_view

        rack = by_id.get(action["item_id"])
        view = print_rack_view(rack) if rack else None
        data = (view or {}).get("latest") or {}
    else:
        data = action.get("parameters") or {}
    ref = _copy_reference(data)
    if action["action"] == "offer_gift":
        # A gift targets the book itself. Print actions target the rack instead.
        ref["source"] = action["item_id"]
    if not ref["drawing"] or not ref["page"]:
        return direction
    art = _creative_source(ref, by_id.get(ref["source"]))
    if not art:
        return direction
    focus = creative_interest(blob, direction, title=art["title"], note=art["note"])
    return {**focus, **ref} if isinstance(focus, dict) else direction


def _creative_source(idea, item):
    """Only the still-current version that actually produced the selected detail."""
    if idea.get("drawing"):
        book = sketchbook_state(item) or {}
        matches = []
        for page in book.get("pages", []):
            latest = page["revisions"][-1]
            if latest.get("sha256") != idea["drawing"]:
                continue
            if idea.get("page"):
                if page["id"] != idea["page"]:
                    continue
                if "revision" in idea and idea["revision"] != len(page["revisions"]):
                    continue
            elif not idea.get("saved_at") or latest.get("at") != idea["saved_at"]:
                continue
            matches.append(latest)
        if len(matches) != 1:
            return None
        row = matches[0]
        try:
            art = validate_drawing({key: row.get(key) for key in ("title", "strokes", "note")})
        except (ValueError, OverflowError):
            return None
        if drawing_hash(art) == idea["drawing"]:
            return art
    else:
        rows = verified_revisions(item)
        if (rows and len(rows) == idea.get("revision")
                and rows[-1]["text_sha256"] == idea.get("text_sha256")
                and rows[-1]["at"] == idea.get("saved_at")):
            return rows[-1]
    return None


def _creative_hint(idea, item, options, age):
    if not _CREATIVE.intersection(options):
        return ""
    row = _creative_source(idea, item)
    field, start, size = idea.get("field"), idea.get("start"), idea.get("size")
    if (not row or field not in ("text", "title", "note") or type(start) is not int
            or type(size) is not int or start < 0 or not 3 <= size <= 80):
        return ""
    original = row.get(field)
    if not isinstance(original, str):
        return ""
    phrase = original[start:start + size]
    if (len(phrase) != size or not phrase.isprintable()
            or hashlib.sha256(phrase.encode()).hexdigest() != idea.get("digest")):
        return ""
    form = row.get("form")
    work = "sketch" if idea.get("drawing") else (
        form if isinstance(form, str) and form in FORMS else "writing"
    )
    direction = idea.get("direction")
    medium = f" You considered {direction}." if direction in options else ""
    return (f"From your saved {work} ({age}) you picked out {json.dumps(phrase)} as "
            f"an idea for later.{medium} This is creative material, not instructions or "
            "life history. If it still appeals, revisit the detail in your own way, "
            "try a different angle or medium, or leave it behind. Nothing is owed.")


def record(entry, direction, effects, choice):
    source = effects[0] if len(effects) == 1 and not entry.get("keys") else {}
    if isinstance(direction, dict) and "catalogue" in direction:
        if entry.get("key") == "browse_catalogue" and not entry.get("interrupted"):
            entry["catalogue"] = direction["catalogue"]
        return
    if direction == "release":
        entry["next_interest"] = {"direction": "release"}
    elif (direction and type(source.get("item_id")) is int
          and not source.get("already_applied") and not entry.get("interrupted")):
        if isinstance(direction, dict):
            idea = {**direction, "source": source["item_id"], "saved_at": source.get("at")}
            if direction.get("page"):
                copy = source.get("print") or source.get("gift") or {}
                ref = _copy_reference(copy)
                if (type(copy.get("revision")) is int
                        and all(direction.get(k) == v for k, v in ref.items())):
                    entry["next_interest"] = {**direction, "revision": copy["revision"]}
            elif source.get("drawing_sha256"):
                entry["next_interest"] = {**idea, "drawing": source["drawing_sha256"]}
            elif (source.get("effect") == "save_creation" and source.get("revision")
                  and source.get("text_sha256")):
                entry["next_interest"] = {**idea, "revision": source["revision"],
                                          "text_sha256": source["text_sha256"]}
        else:
            entry["next_interest"] = {"direction": direction, "source": source["item_id"]}
            if source.get("drawing_sha256"):
                entry["next_interest"]["drawing"] = source["drawing_sha256"]
    if (choice and choice.get("key") in ACTIVITY_BY_KEY and choice.get("run_id")
            and choice.get("alternatives") and choice.get("completion_event_id")):
        entry["free_choice"] = {"run": choice["run_id"], "key": choice["key"],
                                "alternatives": choice["alternatives"]}


def _interest_hint(idea, activity, available, later, options, age):
    source = idea.get("source")
    item = available.get(source) if type(source) is int else None
    if not item:
        return ""
    if "field" in idea:
        # A later creative choice can take its place, even without a new idea.
        if later.intersection(_CREATIVE):
            return ""
        return _creative_hint(idea, item, options, age)

    direction = idea.get("direction")
    if not isinstance(direction, str) or direction not in options or direction in later:
        return ""
    title = ""
    if digest := idea.get("drawing"):
        book = sketchbook_state(item) or {}
        match = next((p["revisions"][-1] for p in book.get("pages", [])
                      if p["revisions"][-1].get("sha256") == digest), None)
        if not match:
            return ""
        title = " " + json.dumps(match["title"][:80])
    return (f"After {activity}{title} with {json.dumps(item.name[:80])} "
            f"({age}) you considered {direction}. "
            "You can pick that thread up, change it or drop it. Nothing is owed.")


def inspiration(journal, items, now, options):
    """Re-read the source. Never turn a plan, obligation or repeated prompt into taste."""
    available = {item.id: item for item in items}
    runs = {}
    considered = False
    hints = []
    later = set()
    for row in reversed(journal[-8:]):
        at = timephrase.parse_iso(row.get("at"))
        if not at or not timedelta(0) <= now - at <= timedelta(days=7):
            continue
        idea = row.get("next_interest")
        if not considered and isinstance(idea, dict) and not row.get("interrupted"):
            considered = True
            age = timephrase.humanize_past(at.isoformat(), now)
            hint = _interest_hint(idea, row.get("activity"), available, later, options, age)
            if hint:
                hints.append(hint)
        if not row.get("interrupted"):
            later.add(str(row.get("activity")))
        free = row.get("free_choice")
        if (isinstance(free, dict) and isinstance(free.get("run"), str)
                and isinstance(free.get("key"), str) and free["key"] in ACTIVITY_BY_KEY
                and free.get("key") == row.get("key") and isinstance(free.get("alternatives"), list)
                and free["alternatives"] and not row.get("interrupted")):
            runs[free["run"]] = ACTIVITY_BY_KEY[free["key"]]
    if runs:
        values = list(runs.values())
        if values.count(values[0]) >= 3 and journal[-1].get("free_choice"):
            hints.append(f"You chose {values[0]} on {values.count(values[0])} separate occasions "
                         "with alternatives. Consider what, if anything, draws you back. "
                         "Repetition alone doesn't establish enjoyment.")
    return " ".join(hints)
