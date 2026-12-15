"""Deliberate placement and bookmarks, shared by conversation and quiet time."""
from __future__ import annotations

from copy import deepcopy
from datetime import timedelta
import hashlib
import re

from app.core.world.home_drinks import HomeAction, _version, parse_at
from app.core.world.seasonal_apartment import DISPLAY_SPOTS

PLACEMENT_ACTIONS = {"arrange_decoration", "display_belonging", "set_out_pencils", "mark_passage"}


def describe_display(item, resolve):
    display = item.state.get("display")
    if not isinstance(display, dict) or display.get("relation") not in {"on", "under"}:
        return ""
    anchor_id = display.get("anchor_id")
    anchor = resolve(anchor_id) if type(anchor_id) is int else None
    if anchor is None or item.location_id is None or anchor.location_id != item.location_id:
        return ""
    if "surface" in display:
        from app.core.world.furniture_surfaces import surfaces

        spot = surfaces(anchor.state).get(display["surface"])
        return "on the " + spot["name"] if spot else ""
    return f"{display['relation']} the {anchor.name}"


def excerpt_choices(text):
    """Keep long passages affordable while offering words from beyond the opening."""
    lines = list(re.finditer(r"[^.!?\n]+(?:[.!?]+|$|(?=\n))", text))
    if not lines:
        return
    for index in sorted({0, len(lines) // 2, len(lines) - 1}):
        line = lines[index]
        start = line.start() + len(line[0]) - len(line[0].lstrip())
        excerpt = text[start:min(line.end(), start + 320)].rstrip()
        if excerpt:
            yield start, excerpt


def marked_passage(state, now):
    mark = state.get("passage_mark") or {}
    chapters = state.get("chapters")
    index = mark.get("passage")
    if state.get("library_book"):
        text = mark.get("page")
    elif isinstance(chapters, list) and type(index) is int and 1 <= index <= len(chapters):
        text = chapters[index - 1]
    else:
        return None
    if not isinstance(text, str) or hashlib.sha256(text.encode()).hexdigest() != mark.get("hash"):
        return None
    start, length = mark.get("offset", 0), mark.get("length", min(320, len(text)))
    if type(start) is not int or type(length) is not int or not (
        0 <= start < len(text) and 1 <= length <= min(320, len(text) - start)
    ):
        return None
    at = parse_at(mark.get("at"))
    return {"passage": index, "text": text[start:start + length], "marked_at": mark.get("at"),
            "recent": at is not None and timedelta(0) <= now - at <= timedelta(days=7)}


def bookmark_for_turn(items, user_text, now):
    """Resolve an invitation against actual marks. Old marks remain available by title."""
    text = user_text.casefold()
    if not text or re.search(r"\b(?:skip|stop|drop|enough of) (?:the |that )?book", text):
        return ""
    topic = re.search(r"\b(?:bookmark|passage|books you|been reading|your book|that book)\b", text)
    invitation = re.search(r"\b(?:anything|something) (?:you(?:'d like| want) )?to share\b", text)
    choices = []
    for book in items:
        if book.kind != "book" or not book.state.get("passage_mark"):
            continue
        title = str(book.state.get("title") or book.name)
        named = len(title.strip()) >= 3 and title.casefold() in text
        if named or topic or invitation:
            mark = marked_passage(book.state, now)
            if mark and (named or mark["recent"]):
                choices.append((bool(named), mark["marked_at"], title, mark))
    if not choices:
        return ""
    _, _, title, mark = max(choices, key=lambda row: row[:2])
    instruction = ("Quote the saved wording directly when giving the requested line."
                   if re.search(r"\b(?:exact|quote|verbatim|word for word)\b", text)
                   else "Sharing it is optional.")
    return (f"Your saved bookmark in {title}, passage {mark['passage']}. {instruction}\n"
            f"Verbatim excerpt: {mark['text'][:320]}")


def placement_actions(items, locations, room, now):
    local = {loc["id"]: loc for loc in locations if loc["scene_id"] == room.get("scene_id")}
    visible = [i for i in items if i["location_id"] in local or i["location_id"] is None]
    tree = next((i for i in visible if i["state"].get("kit_piece") == "tree"), None)
    sketchbooks = [i for i in visible if i["state"].get("home_sketchbook")]
    actions = []
    for item in visible:
        spot = item["location_id"] or room.get("location_id")
        if spot not in local:
            continue
        state = item["state"]
        target = (_version(item),)
        if (tree and item["kind"] in {"container", "keepsake", "toy"} and not state.get("display")
                and not state.get("gallery")
                and (state.get("home_favorite") or state.get("gift_wrapping"))
                and not state.get("home_essential")):
            relation = "on" if item["kind"] == "keepsake" and not state.get(
                "soft_furnishing") else "under"
            actions.append(HomeAction(
                "display_belonging", item["id"], spot,
                f"placed {item['name']} {relation} the Christmas tree", (*target, _version(tree)),
                parameters={"anchor_id": tree["id"], "relation": relation,
                            "destination_id": tree["location_id"]},
            ))
        if state.get("kit_piece") and state["kit_piece"] != "tree":
            for dest, loc in local.items():
                if loc["slug"] in DISPLAY_SPOTS and (dest != spot or state.get("display")):
                    actions.append(HomeAction(
                        "arrange_decoration", item["id"], spot,
                        f"placed {item['name']} at {loc['name']}", target,
                        parameters={"destination_id": dest,
                                    "last_arranged": state.get("arranged_at")},
                    ))
            if tree and not state.get("display"):
                actions.append(HomeAction(
                    "arrange_decoration", item["id"], spot,
                    f"placed {item['name']} on the Christmas tree", (*target, _version(tree)),
                    parameters={"destination_id": tree["location_id"], "anchor_id": tree["id"],
                                "last_arranged": state.get("arranged_at")},
                ))
        if "pencil" in state.get("home_drawing_tools", []):
            for book in sketchbooks:
                dest = book["location_id"]
                if dest and (dest != item["location_id"] or dest != item["home_location_id"]):
                    actions.append(HomeAction(
                        "set_out_pencils", item["id"], spot,
                        f"set {item['name']} beside {book['name']} for another time",
                        (*target, _version(book)), parameters={"destination_id": dest},
                    ))
        chapters = state.get("chapters")
        passage = state.get("progress")
        text = state.get("last_read_excerpt") if state.get("library_book") else (
            chapters[passage - 1] if isinstance(chapters, list) and type(passage) is int
            and 1 <= passage <= len(chapters) else None)
        if (item["kind"] == "book" and state.get("last_read_at") and isinstance(text, str)
                and (state.get("passage_mark") or {}).get("passage") != passage):
            for offset, excerpt in excerpt_choices(text):
                actions.append(HomeAction(
                    "mark_passage", item["id"], spot, f"marked passage {passage} of {item['name']}",
                    target, parameters={"passage": passage, "offset": offset, "excerpt": excerpt},
                ))
    return actions


def apply_placement(action, items, at):
    item = deepcopy(items[action.item_id])
    state = item["state"]
    if action.action == "mark_passage":
        index = action.parameters["passage"]
        library = state.get("library_book")
        text = state["last_read_excerpt"] if library else state["chapters"][index - 1]
        state["passage_mark"] = {
            "passage": index, "at": at.isoformat(),
            "offset": action.parameters["offset"], "length": len(action.parameters["excerpt"]),
            "hash": hashlib.sha256(text.encode()).hexdigest(),
            **({"page": text} if library else {}),
        }
    else:
        item["location_id"] = item["home_location_id"] = action.parameters["destination_id"]
        state["arranged_at"] = at.isoformat()
        state.pop("display", None)
        if anchor := action.parameters.get("anchor_id"):
            state["display"] = {"anchor_id": anchor, "relation": action.parameters.get(
                "relation", "on")}
    return [item]
