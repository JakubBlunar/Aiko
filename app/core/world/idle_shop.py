"""An occasional virtual desk visit. The planner, never a weighted draw, picks a product."""
from datetime import timedelta
import json

from app.core.world.home_belongings import PRODUCTS, pending_orders
from app.core.world.home_drinks import parse_at

VISIT = frozenset({"browse_home_shop", "wish_for_item", "place_home_order"})
MAX_KEPT = 3
ORDER_GAP = timedelta(days=7)
VISIT_GAP = timedelta(days=1)


def preference_refs(context):
    """Only sources actually admitted by the idle context provider."""
    if not context.sampled or not context.text:
        return []
    return [s["ref"] for s in context.sources
            if s.get("type") == "concept" and s.get("subject") == "aiko"
            and s.get("kind") in {"taste", "pursuit", "aspiration", "value"}
            and s.get("basis_memory_ids") and s.get("ref")]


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


def options(actions):
    """One menu branch for the whole shop, independent of catalogue size."""
    rows = {}
    for action in actions:
        verb = action["action"]
        if verb == "browse_home_shop":
            rows["browse"] = action
        elif verb in VISIT:
            product = action["parameters"]["product"]
            rows[("order_" if verb == "place_home_order" else "wish_") + product] = action
    return rows if "browse" in rows and len(rows) > 1 else {}


def prompt(rows, refs):
    if not rows:
        return ""
    products = {a["parameters"]["product"] for a in rows.values()
                if a["action"] != "browse_home_shop"}
    catalogue = {key: product[0] for key, product in PRODUCTS.items() if key in products}
    return (
        "\nVirtual desk shop (data): " + json.dumps(catalogue) + ". "
        "For a visit choose home_shop. Start with your own preference from "
        + json.dumps(refs) + ". Would any item actually help with something you like doing? "
        "Compare what each item actually does with what matters to you. "
        "Sharing a topic or being nice to have isn't a use. "
        "A visit alone is enough. If you like what you have, want less or see no good fit, "
        "select browse without saving a wish or ordering. You can always do something else. "
        "Only for a positive match, wish_ saves an idea or order_ gets it for later unpacking. "
        'For a visit return only {"activity":"home_shop","inspired_by":["<one ref>"],'
        '"selection":"<browse or an offered wish_ or order_ key>"}.\n"'
    )
