"""An optional stroke from a confirmed shared drink, attributed while receipts survive."""
from datetime import timedelta
import math

from app.core.infra import timephrase
from app.core.world.home_sketches import drawing_hash, validate_drawing


def shared_sips(events):
    offered = set()
    for event in events:
        item = event.get("item_id")
        if event.get("action") == "prepare_drink":
            offered.discard(item)
            if event.get("for_user"):
                offered.add(item)
        if (item in offered and event.get("actor") == "user" and event.get("action") == "sip"
                and event.get("consumed_ml", 0) > 0):
            yield event


def inspiration(store, now):
    events = store.home_action_receipts()
    used = {e.get("sip_source") for e in events}
    for event in reversed(list(shared_sips(events))):
        when = timephrase.parse_iso(event.get("at"))
        if (when and timedelta() <= now - when <= timedelta(hours=24)
                and event["token"] not in used and store.get_item(event["item_id"])):
            return event["token"]
    return ""


def rim():
    """A closed outline with enough points left for the artist's own drawing."""
    points = [[round(256 + 56 * math.cos(i * math.pi / 10), 1),
               round(160 + 56 * math.sin(i * math.pi / 10), 1)] for i in range(21)]
    return dict(points=points, width=2.0, shade=1, filled=False)


def sketch_receipt(events, token, drawing, item, at, items):
    """Bind the selected source to this exact saved page in the same transaction."""
    event = next((e for e in shared_sips(events) if e["token"] == token), None)
    if (not event or not any(i["id"] == event["item_id"] for i in items)
            or drawing["strokes"][0] != rim()
            or any(e.get("sip_source") == token for e in events)
            or not timedelta() <= at - timephrase.parse_iso(event["at"]) <= timedelta(hours=24)):
        raise ValueError("This sketch reference is no longer available")
    page = item["state"]["home_sketchbook"]["pages"][-1]
    return {"sip_source": token, "sketch_page": page["id"]}


def origin(store, book, sketch):
    """Return only supported attribution. No inheritance on later revisions."""
    drawing = sketch.get("drawing")
    if not drawing or drawing.get("revision") != 1 or not drawing.get("strokes"):
        return ""
    if drawing["strokes"][0] != rim():
        return ""
    page = book.state["home_sketchbook"]["pages"][sketch["page"] - 1]
    events = store.home_action_receipts()
    receipt = next((e for e in events if e.get("action") == "new_sketch"
                    and e.get("item_id") == book.id and e.get("sketch_page") == page["id"]), None)
    if not receipt:
        return ""
    try:
        art = validate_drawing({k: drawing.get(k) for k in ("title", "strokes", "note")})
    except ValueError:
        return ""
    if not drawing_hash(art) == drawing.get("sha256") == receipt["drawing_sha256"]:
        return ""
    if any(e["token"] == receipt.get("sip_source") and store.get_item(e["item_id"])
           for e in shared_sips(events)):
        return ("Aiko chose a cup rim for the first circle after her companion sipped "
                "a drink in the virtual apartment. The shape is an artistic interpretation.")
    return ""
