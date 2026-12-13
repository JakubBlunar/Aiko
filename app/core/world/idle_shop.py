"""An occasional virtual desk visit. The planner, never a weighted draw, picks a product."""
from datetime import timedelta
import json

from app.core.world.home_belongings import PRODUCTS, pending_orders, product_use
from app.core.world.home_drinks import parse_at

VISIT = frozenset({"browse_home_shop", "wish_for_item", "place_home_order"})
MAX_KEPT = 3
NEED_LIMIT = 100
NO_NEED = "nothing"
ORDER_GAP = timedelta(days=7)
VISIT_GAP = timedelta(days=1)


def preference_refs(context):
    """Only sources actually admitted by the idle context provider."""
    if not context.sampled or not context.text:
        return {}
    labels = dict(context.concept_labels)
    return {s["ref"]: labels[s["ref"]] for s in context.sources
            if s.get("type") == "concept" and s.get("subject") == "aiko"
            and s.get("kind") in {"taste", "pursuit", "aspiration", "value"}
            and s.get("basis_memory_ids") and labels.get(s.get("ref"))}


def _inventory(conn):
    # Count hidden shop belongings too (storage, boxes, loans and the recoverable bin).
    # Never put a hidden name or contents into the model menu.
    owned = set()
    count = 0
    for name, raw in conn.execute("SELECT name,state_json FROM world_items"):
        try:
            state = json.loads(raw or "{}")
        except (ValueError, TypeError):
            continue
        if not isinstance(state, dict):
            continue
        origin = state.get("home_origin")
        if (isinstance(origin, dict) and isinstance(origin.get("product"), str)
                and origin["product"] in PRODUCTS):
            owned.add(origin["product"])
            count += 1
        for key, (title, _, _) in PRODUCTS.items():
            if name.casefold() == title.casefold():
                owned.add(key)
        if state.get("home_sketchbook"):
            owned.add("sketchbook")
        if state.get("home_drawing_tools"):
            owned.add("pencils")
        vessel = state.get("home_vessel")
        if isinstance(vessel, dict):
            if vessel.get("has_lid"):
                owned.add("lidded_mug")
            if vessel.get("insulated"):
                owned.add("thermos")
    return count, owned


def eligible(conn, state, now):
    """Extra limits for idle shopping, on top of ordinary stock, computer and space checks."""
    last_visit = parse_at(state.get("last_idle_shop_at"))
    if pending_orders(state) or (last_visit and now - last_visit < VISIT_GAP):
        return set()
    last_order = parse_at(state.get("last_ordered_at"))
    if last_order and now - last_order < ORDER_GAP:
        return set()
    count, owned = _inventory(conn)
    return set(PRODUCTS) - owned if count < MAX_KEPT else set()


def allowed(action, products):
    """Apply the same product check to a menu offer and its later execution."""
    if action.action == "browse_home_shop":
        return bool(products)
    return action.parameters["product"] in products


# Short, prompt-local selectors. The underlying tokens and ledger keep product IDs.
USES = {
    "lidded_mug": "cover_drink",
    "thermos": "preserve_drink_temperature",
    "sketchbook": "supply_blank_pages",
    "pencils": "draw_on_paper",
    "cushion": "support_back_or_seat",
    "frame": "decorate_with_frame",
    "plant_pot": "decorate_with_pot",
    "bookmarks": "mark_book_pages",
    "storage_tin": "store_small_objects",
}


def options(actions):
    """One menu branch for the whole shop, independent of catalogue size."""
    rows = {}
    for action in actions:
        verb = action["action"]
        if verb == "browse_home_shop":
            rows["browse"] = action
        elif verb in VISIT:
            product = action["parameters"]["product"]
            rows[("order_" if verb == "place_home_order" else "wish_") + USES[product]] = action
    return rows if "browse" in rows and len(rows) > 1 else {}


def prompt(rows, refs, interests, shop_focus=""):
    if not rows:
        return ""
    focus = ('First set "focus" to your exact intention and choose the source that '
             'would help with it, or null if changing direction. '
             if shop_focus else "")
    products = {a["parameters"]["product"] for a in rows.values()
                if a["action"] != "browse_home_shop"}
    catalogue = [{"can_do": product_use(key), "item": title, "key": USES[key]}
                 for key, (title, _, _) in PRODUCTS.items() if key in products]
    return (
        "\nVirtual desk shop (data): " + json.dumps(catalogue, ensure_ascii=False) + ". "
        + interests + "\nFor a visit choose home_shop. " + focus
        + "Start with your own interest from "
        + json.dumps(list(refs)) + ". Copy the chosen interpretation exactly into purpose. "
        "In need, name the specific missing action in a few words, before looking at "
        f"products. Set it to '{NO_NEED}' if you're already set. Compare the starting "
        "point and result you want with can_do. These are the available actions in your "
        "room. Start from no_match. Only change to useful if a listed action directly "
        "supplies the missing function. A decorative item only decorates. Preserving "
        "a condition requires it to exist first. An imagined extra feature or a "
        "workaround outside the room still means no_match, even for a wish. "
        "A gift idea can guide choosing supplies to make it. "
        "Don't invent a recipient's wishes. Buying materials doesn't make or give a gift. "
        "If you already have enough, want less, or nothing supplies the missing feature, "
        "select browse without saving or buying. You can always do something else. "
        "Check fit for that exact purpose before choosing: enough, no_match or just_looking "
        "means browse. Only useful means a feature here supplies something missing. "
        "A wish saves an idea. An order needs later unpacking. "
        'For a visit return only {"activity":"home_shop",'
        + ('"focus":"<intention or null>",' if focus else "")
        + '"inspired_by":["<one ref>"],'
        '"purpose":"<exact source label>","need":"<missing action or nothing>",'
        '"fit":"<enough|no_match|just_looking|useful>",'
        '"selection":"<browse or an offered wish_ or order_ key>"}.\n"'
    )
