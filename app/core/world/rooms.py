"""Apartment fixtures installed in place, with one first visit per area."""
from copy import deepcopy
import json

from app.core.infra import timephrase
from app.core.world import kitchen
from app.core.world.home_drinks import HomeAction, _version


def surface(name, capacity, kinds):
    return {"name": name, "capacity": capacity, "accepts": kinds.split()}


def fixture(slug, name, kind="furniture", **state):
    if kind == "container":
        state["box"] = {"open": False}
    return slug, name, kind, {"home_essential": True, "home_fixture": True, **state}


def accessory(key, name):
    return "care_" + key, name, "accessory", {"care_item": key}


def area(label, description, *pieces):
    return label, description, pieces


SMALL = "book toy keepsake decor vessel"
SEAT_SPOTS = ["beanbag", "window_seat", "bed", "desk", "bookshelf"]
ROOMS = {
    "entrance": area("Entrance hall", "a delivery console, coat hooks, shoe rack and key bowl",
                     fixture("hall_console", "hall console", home_surfaces={
                         "hall_console": surface("hall console", 3, SMALL + " accessory"),
                         "outgoing": surface("outgoing shelf", 3, "book toy sketchbook accessory"),
                         "key_bowl": surface("key bowl", 2, "keepsake accessory"),
                         "coat_hooks": surface("coat hooks", 2, "accessory"),
                         "shoe_rack": surface("shoe rack", 2, "accessory")}),
                     fixture("hall_mirror", "hall mirror"),
                     accessory("coat", "walking coat"), accessory("shoes", "walking shoes"),
                     accessory("keys", "apartment keys")),
    "garden": area("Potting station", "a potting bench with soil, seed storage and drying hooks",
                   fixture("potting_station", "potting bench", home_surfaces={
                       "potting_bench": surface("potting bench", 3, "plant"),
                       "seed_rack": surface("seed packet rack", 8, "seed"),
                       "drying_hooks": surface("herb drying hooks", 3, "food")}),
                   fixture("harvest_basket", "harvest basket", home_surfaces={
                       "harvest_basket": surface("harvest basket", 4, "food")})),
    "garden_bench": area("Garden bench", "a garden seat and a small outdoor table",
                         fixture("outdoor_table", "outdoor table", home_surfaces={
                             "outdoor_table": surface("outdoor table", 3, SMALL +
                                                      " sketchbook art_supply")}),
                         fixture("garden_seat", "garden bench", seat=True, furniture_spots=[])),
    "bathroom": area("Bathroom", "a cabinet, individual brushes and a toiletries tray",
                     fixture("sink_tray", "toiletries tray", home_surfaces={
                         "tray": surface("toiletries tray", 4, "accessory")}),
                     fixture("bathroom_cabinet", "bathroom cabinet", "container"),
                     accessory("hairbrush", "hairbrush"), accessory("toothbrush", "toothbrush"),
                     accessory("soap", "soap dish"), accessory("toothpaste", "toothpaste tube")),
    "mirror_corner": area("Vanity", "a vanity table and a rack for the rolled mat",
                          fixture("vanity", "vanity table", home_surfaces={
                              "vanity_top": surface("vanity top", 4, SMALL + " accessory")}),
                          fixture("vanity_drawer", "vanity drawer", "container")),
    "window_seat": area("Window seat", "cushions, a writing ledge and an indoor herb rail",
                        fixture("window_ledge", "window ledge", home_surfaces={
                            "herb_rail": surface("window herb rail", 3, "plant"),
                            "ledge": surface("writing ledge", 3, SMALL + " sketchbook"),
                            "window_cushions": surface("window cushions", 2, "toy decor")})),
    "bookshelf": area("Library", "bookends, a keepsake cubby and a rotating display shelf",
                      fixture("library_shelves", "library shelves", home_surfaces={
                          "book_row": surface("row between the bookends", 8, "book"),
                          "keepsake_cubby": surface("keepsake cubby", 4, "keepsake toy"),
                          "showcase": surface("display shelf", 3, "book keepsake decor toy")}),
                      fixture("library_drawer", "library archive drawer", "container")),
    "desk": area("Studio", "a drawing board, a pinboard, a portfolio and a wastebasket",
                 fixture("studio_board", "drawing board", studio_papers=[], home_surfaces={
                     "drawing_board": surface("drawing board", 2, "sketchbook book keepsake"),
                     "pencil_holder": surface("pencil holder", 2, "art_supply"),
                     "references": surface("reference stand", 2, "book keepsake toy decor")}),
                 fixture("supplies_drawer", "studio supplies drawer", "container")),
    "bed": area("Bedroom", "a bedside table, a reading lamp and a wardrobe",
                fixture("nightstand", "bedside table", home_surfaces={
                    "nightstand": surface("bedside table", 3, SMALL),
                    "pillow_side": surface("pillow side of the bed", 2, "toy keepsake")}),
                fixture("bedside_drawer", "bedside drawer", "container"),
                fixture("wardrobe", "wardrobe", "container"),
                fixture("bedside_lamp", "bedside reading lamp", "gadget")),
    "beanbag": area("Reading corner", "a side table, reading light and space for books",
                    fixture("reading_table", "reading side table", home_surfaces={
                        "side_table": surface("reading side table", 3, SMALL),
                        "blanket_rail": surface("blanket rail", 1, "decor"),
                        "next_reads": surface("next reads stack", 4, "book")}),
                    fixture("reading_lamp", "reading lamp", "gadget"),
                    fixture("reading_beanbag", "beanbag", seat=True, furniture_spots=SEAT_SPOTS),
                    fixture("reading_armchair", "reading armchair", seat=True,
                            furniture_spots=SEAT_SPOTS)),
}
NEW_SPOTS = {"garden_bench": "the garden bench", "entrance": "the entrance hall"}


def install(conn, *, renovation):
    scene = conn.execute("SELECT id FROM world_scenes WHERE origin='builtin'").fetchone()
    if not scene:
        return False
    locations = dict(conn.execute("SELECT slug,id FROM world_locations WHERE scene_id=?", scene))
    at = timephrase.utcnow().isoformat()
    before = conn.total_changes
    # A location lasts even if its namesake seat moves. Preserve personal descriptions.
    if loc := locations.get("beanbag"):
        conn.execute(
            "UPDATE world_locations SET name='the reading corner' "
            "WHERE id=? AND name='the beanbag'", (loc,))
        conn.execute(
            "UPDATE world_locations SET description='a reading corner with a side table' "
            "WHERE id=? AND description='a squashy beanbag wrapped in fairy lights'", (loc,))
        conn.execute(
            "UPDATE world_items SET description='warm twinkling fairy lights' "
            "WHERE home_location_id=? AND slug='fairy_lights' AND given_by IS NULL "
            "AND description='warm twinkling lights wrapped around the beanbag'", (loc,))
    for slug, name in NEW_SPOTS.items():
        if slug not in locations:
            row = conn.execute(
                "INSERT INTO world_locations(slug,name,description,position,scene_id,locked) "
                "VALUES (?,?,?,(SELECT COALESCE(MAX(position),0)+1 FROM world_locations),?,1)",
                (slug, name, ROOMS[slug][1], scene[0]))
            locations[slug] = row.lastrowid
    for slug, (label, description, pieces) in ROOMS.items():
        if slug not in locations:
            continue
        loc = locations[slug]
        # The anchor records installation even if a loose accessory is later put away.
        if conn.execute(
            "SELECT 1 FROM world_items WHERE home_location_id=? AND given_by='household' "
            "AND json_extract(state_json,'$.home_area.slug')=?", (loc, slug)
        ).fetchone():
            continue
        for index, (key, name, kind, spec) in enumerate(pieces):
            if key == "reading_armchair" and conn.execute(
                "SELECT 1 FROM world_exposed_items i JOIN world_locations l ON l.id=i.location_id "
                "WHERE l.scene_id=? AND i.kind='furniture' AND lower(i.name) LIKE '%armchair%'",
                scene,
            ).fetchone():
                continue
            state = deepcopy(spec)
            if index == 0:
                state["home_area"] = {"slug": slug, "label": label, "description": description,
                                      "installed_at": at, "renovation": renovation}
            conn.execute(
                "INSERT INTO world_items (slug,name,description,kind,consumable,quantity,"
                "location_id,home_location_id,state_json,given_by,created_at,updated_at) "
                "VALUES (?,?,?,?,0,1,?,?,?,'household',?,?)",
                (key, name, description if index == 0 else name, kind, loc, loc,
                 json.dumps(state), at, at),
            )
    return conn.total_changes != before


def notice(items, changes, spot, at):
    discovery = kitchen.notice(items, changes, spot, at)
    if discovery:
        return discovery
    for anchor in items:
        area = anchor["state"].get("home_area")
        if anchor["location_id"] != spot or not area or not kitchen.pending(area):
            continue
        changed = next((i for i in changes if i["id"] == anchor["id"]), None)
        if not changed:
            changed = deepcopy(anchor)
            changes.append(changed)
        changed["state"]["home_area"]["noticed_at"] = at.isoformat()
        return "noticed " + area["description"]
    return None


def context(items, location_id):
    local = [i for i in items if i.location_id == location_id]
    area = next((i.state["home_area"] for i in local if i.state.get("home_area")), None)
    if not area:
        return ""
    facts = [area["description"]]
    seats = [i.name for i in local if i.state.get("seat") or (
        i.kind == "furniture" and "armchair" in i.name.casefold())]
    if seats:
        facts.append("Seating here: " + ", ".join(seats))
    elif area["slug"] == "beanbag":
        facts.append("No seats here")
    if area["slug"] == "bookshelf" and any(
        i.slug == "shared_keepsake_box" and i.given_by == "household" for i in local
    ):
        facts.append("Our keepsake box has its own nook here")
    if kitchen.pending(area):
        facts.append("This area has changed. Exploring is optional")
    for item in local:
        for key, spec in item.state.get("home_surfaces", {}).items():
            names = [other.name for other in local
                     if (other.state.get("display") or {}).get("surface") == key
                     and other.state["display"].get("anchor_id") == item.id]
            if names:
                facts.append(spec["name"] + " holds " + ", ".join(names))
    return area["label"] + " — " + ". ".join(facts) + "."


def offers(items, local, at):
    for item in items:
        area = item["state"].get("home_area")
        if item["location_id"] in local and area and kitchen.pending(area):
            yield HomeAction("explore_room", item["id"], item["location_id"],
                             "looked around the " + area["label"].lower(), (_version(item),),
                             parameters={"area": area["slug"], "change": area["description"]})


def menu(families, intention, rng):
    pool = families.pop("explore_room", [])
    if not pool:
        return []
    named = [row for row in pool if row["parameters"]["area"].replace("_", " ")
             in intention.casefold()]
    return [rng.choice(named or pool)]


def weather_context(provider, at):
    """Only a recent, enabled report. Do not copy a location or infer a view."""
    if not provider:
        return ""
    try:
        from app.core.world.home_drinks import parse_at
        from datetime import timedelta

        report = provider() or {}
        fetched = parse_at(report.get("fetched_at"))
        if fetched and timedelta() <= at - fetched < timedelta(hours=2):
            condition = report.get("condition")
            if isinstance(condition, str) and condition.isascii() and len(condition) <= 42:
                if condition.replace("_", " ").replace("-", " ").replace(" ", "").isalpha():
                    return ("Recent weather report near your companion: " + condition
                            + ". This is context, not a sighting from your window.")
    except Exception:
        return ""
    return ""


def focus(items, locations, intention, at, rng):
    """Offer one place as observed, without inventing a preference from a room default."""
    import re
    from app.core.world import home_atmosphere, object_history

    terms = set(re.findall(r"[a-z]{4,}", intention.lower()))
    areas = {i.location_id: i.state["home_area"] for i in items if i.state.get("home_area")}
    allowed = {loc.id for loc in locations}
    choices = []
    for loc, area in areas.items():
        if loc not in allowed:
            continue
        local = [i for i in items if i.location_id == loc]
        labels = [area["label"]]
        settings, recent, work = [], [], []
        for item in local:
            labels.append(item.name)
            if value := home_atmosphere.setting(item.slug, item.state):
                settings.append(f"{item.name}: {value}")
            for paper in item.state.get("studio_papers", []):
                if paper["place"] in {"board", "pinboard"}:
                    labels.append(paper["title"])
                    work.append(f"{paper['title']} (revision {paper['revision']}, "
                                f"{paper['place']})")
            if past := object_history.context(item, at):
                recent.append(f"{item.name}: {past[-1]}")
        match = len(terms.intersection(re.findall(r"[a-z]{4,}", " ".join(labels).lower())))
        facts = [context(local, loc)[:220], *settings[:3]]
        if work:
            facts.append("Working copy: " + rng.choice(work))
        if recent:
            facts.append("Your earlier action: " + rng.choice(recent))
        choices.append((match, " ".join(facts)))
    if not choices:
        return ""
    rng.shuffle(choices)
    return ("Optional surroundings: " + max(choices, key=lambda pair: pair[0])[1]
            + " Consider what suits you, or let a detail give you another idea. "
            "An earlier purpose need not still apply.")
