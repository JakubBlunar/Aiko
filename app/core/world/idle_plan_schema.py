"""Constrain the shape of one idle choice, without prescribing its subject or medium."""
from app.core.world import home_collections, idle_creations, idle_shop


def _object(fields, *required):
    return {"type": "object", "properties": fields, "required": list(required),
            "additionalProperties": False}


def _array(items, minimum, maximum):
    return {"type": "array", "items": items, "minItems": minimum, "maxItems": maximum}


_TEXT = {"type": "string"}
_POINT = _array({"type": "number"}, 2, 2)
_STROKE = _object({
    "points": _array(_POINT, 2, 32),
    "width": {"type": "number"},
    "shade": {"enum": [0, 1, 2, 3]},
    "filled": {"type": "boolean"},
}, "points")
_DRAWING = _object({
    "title": {"type": "string", "minLength": 2, "maxLength": 80},
    "strokes": _array(_STROKE, 1, 24),
    "note": {"type": "string", "maxLength": 240},
}, "title", "strokes")


def _creation(items):
    edits = {item.id: len(rows) for item, rows in idle_creations.visible_works(items)
             if len(rows) < idle_creations.MAX_REVISIONS}
    return _object({
        "title": {"type": "string", "minLength": 2, "maxLength": 100},
        "form": {"enum": list(idle_creations.FORMS)},
        "text": {"type": "string", "minLength": 40, "maxLength": idle_creations.TEXT_LIMIT},
        "item_id": {"enum": [None, *edits]},
        "base_revision": {"enum": sorted({0, *edits.values()})},
        "practice_aim": _TEXT, "practice_ref": _TEXT, "image_passage": _TEXT,
    }, "title", "form", "text", "item_id", "base_revision")


def plan_schema(menu, supported, locations, directions, items, *, can_write, can_leave=False,
                shop=None, preference_refs=None, shop_focus="", catalogue=None, online_menu=None):
    """Offer the same selectors as the prompt. The executor still validates every effect."""
    branches = []

    def offer(choices, *, targets=None, at_location=False, **work):
        if not choices:
            return
        fields = {"activity": {"enum": list(choices)}}
        required = ["activity"]
        if at_location:
            fields["location_slug"] = {"enum": list(locations)}
            fields["posture"] = {"enum": ["sitting", "lying", "standing", "curled_up", "leaning"]}
            required.append("location_slug")
        if targets:
            fields["changed_item"] = {"enum": targets}
            required.append("changed_item")
        fields.update({
            "choice_reason": _TEXT,
            **work,
            "return_to": {"anyOf": [_TEXT, {"type": "null"}]},
            "inspired_by": _array(_TEXT, 0, 12),
            "next_interest": {"enum": [*directions, "release", None]},
        })
        branches.append(_object(fields, *required, *work))

    offer(["thinking", "idle", "stretching"], at_location=True)
    if online_menu:
        branches.append(_object({"activity": {"enum": list(online_menu)}}, "activity"))
    if catalogue:
        branches.append(_object({
            "activity": {"const": "browse_catalogue"},
            "entry": {"enum": list(catalogue)},
            "revisit": {"type": "boolean"},
        }, "activity", "entry", "revisit"))
    for activity, names in supported.items():
        offer([activity], targets=names, at_location=True)
    if can_write:
        offer(["writing"], at_location=True, creation=_creation(items))
    sketches = [key for key, row in menu.items()
                if row.get("parameters", {}).get("drawing_required")]
    offer(sketches, drawing=_DRAWING)
    names = [key for key, row in menu.items() if row.get("action") == "name_collection"]
    offer(names, collection_name=home_collections.NAME_SCHEMA)
    from app.core.world.object_history import ARRANGING, PURPOSES

    placements = [key for key, row in menu.items() if row.get("action") in ARRANGING]
    if placements:
        offer(placements)
        branches[-1]["properties"]["placement_purpose"] = {"enum": [*PURPOSES, None]}
    offer([key for key in menu if key not in sketches + names + placements])
    if shop and preference_refs:
        # Revisit the chosen source before assessing fit. Any product choice
        # remains the model's, and even a good fit can be left on the shelf.
        focus = {"focus": {"enum": [shop_focus, None]}} if shop_focus else {}
        for ref, label in preference_refs.items():
            for fit, options in (
                (["enough", "no_match", "just_looking"], ["browse"]),
                (["useful"], list(shop)),
            ):
                branches.append(_object({
                    "activity": {"const": "home_shop"},
                    **focus,
                    "inspired_by": _array({"const": ref}, 1, 1),
                    "purpose": {"const": label},
                    "need": {"type": "string", "minLength": 1, "maxLength": idle_shop.NEED_LIMIT},
                    "fit": {"enum": fit},
                    "selection": {"enum": options},
                }, "activity", *focus, "inspired_by", "purpose", "need", "fit", "selection"))
    if can_leave:
        branches.append(_object({"activity": {"const": "leave_as_is"}}, "activity"))
    return {"anyOf": branches}
