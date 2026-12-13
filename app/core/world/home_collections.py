"""A collection is an optional label for one real box, never a second inventory."""
from copy import deepcopy

from app.core.world.home_drinks import HomeAction, _version

VERBS = {"name_collection", "visit_collection", "retire_collection"}
LIMIT = 3
NAME_SCHEMA = {"type": "string", "minLength": 2, "maxLength": 48}


def label(item):
    return item["state"].get("box", {}).get("collection_name")


def validate_name(value):
    if (not isinstance(value, str) or not value.isprintable()
            or not 2 <= len(value.strip()) <= NAME_SCHEMA["maxLength"]
            or any(c in value for c in "<>[]{}")):
        raise ValueError("Choose a short plain collection name (2 to 48 characters)")
    return value.strip()


def offers(item, spot, children, items):
    box = item["state"]["box"]
    target = (_version(item),)
    title = label(item)
    if not title:
        if children and sum(bool(label(i)) for i in items) < LIMIT:
            yield HomeAction("name_collection", item["id"], spot,
                             f"named the collection in {item['name']}", target,
                             parameters={"members": children})
        return
    params = {"collection_name": title, "members": children}
    if children:
        yield HomeAction("visit_collection", item["id"], spot,
                         f"looked through {title} in {item['name']}", target,
                         parameters={**params, "last_observed": box.get("visited_at")})
    yield HomeAction("retire_collection", item["id"], spot,
                     f"removed the label {title} from {item['name']} and left the contents alone",
                     target, parameters=params)


def apply(action, target, at, name):
    item = deepcopy(target)
    box = item["state"]["box"]
    members = action.parameters["members"]
    title = label(item)
    if action.action == "name_collection":
        title = box["collection_name"] = name
    elif action.action == "retire_collection":
        box.pop("collection_name")
        box.pop("visited_at", None)
    else:
        box["visited_at"] = at.isoformat()
    box.update(last_seen=members, observed_at=at.isoformat())
    return [item], {"collection": {"name": title, "members": members}}
