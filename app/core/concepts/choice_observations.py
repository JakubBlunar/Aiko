"""An autonomous virtual execution can witness an action, never its purpose."""
from dataclasses import dataclass
from datetime import datetime

from app.core.concepts.pursuit_choices import independent_run, note_activity
from app.core.memory.memory_origin import MemoryOrigin, memory_origin
from app.core.world.idle_choice_review import execution_digest


@dataclass(frozen=True)
class ChoiceObservation:
    run: str
    event: int
    occurred_at: str
    action: str
    target: int
    episode: str


def _matches(key, effect):
    if key.startswith("home_"):
        return (effect.get("mode") == "simulated_home_action"
                and effect.get("action") == key[5:] and not effect.get("via")
                and effect.get("token") and not effect.get("replayed")
                and isinstance(effect.get("changed_item_ids"), list)
                and effect["item_id"] in effect["changed_item_ids"])
    if key == "writing":
        return (effect.get("mode") == "creative_fiction" and effect.get("text_sha256")
                and effect.get("effect") == "save_creation")
    return effect.get("effect") and effect["effect"] == {
        "tea": "pour_tea", "read_book": "advance_book", "garden": "water_plant",
    }.get(key)


def observation(note, activity):
    if (getattr(note, "kind", None) != "pursuit_note"
            or memory_origin(note) != MemoryOrigin(
                "aiko", "virtual_event", "pursuit_notes", "virtual")):
        return None
    meta = note.metadata
    choice = meta.get("activity_choice")
    episode = meta.get("pursuit_evidence")
    if (not isinstance(choice, dict) or not isinstance(episode, dict)
            or episode.get("version") != 1 or episode.get("activity_mode") != "virtual"
            or episode.get("event_scope") != "virtual_episode" or meta.get("closed_intention")
            or not isinstance(choice.get("key"), str) or meta.get("keys") != [choice["key"]]
            or note_activity(note) != activity or not (run := independent_run(note))):
        return None
    key = choice["key"]
    effects = episode.get("world_receipts")
    clauses = episode.get("clauses")
    if (not isinstance(effects, list) or len(effects) != 1 or not isinstance(effects[0], dict)
            or effects != meta.get("world_receipts")
            or not isinstance(clauses, list) or len(clauses) != 1
            or not isinstance(clauses[0], dict) or clauses[0].get("activity") != key
            or clauses[0].get("mode") != "simulated"):
        return None
    effect = effects[0]
    target = effect.get("item_id")
    stamp = choice.get("occurred_at")
    if (type(target) is not int or target < 1 or not _matches(key, effect)
            or not isinstance(episode.get("episode_id"), str) or not episode["episode_id"]
            or not isinstance(stamp, str)
            or choice.get("execution") != execution_digest(choice, effect)):
        return None
    try:
        datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return ChoiceObservation(run, choice["completion_event_id"], stamp, key, target,
                             episode["episode_id"])


def observed_choices(groups, memories, activity):
    """Count complete independent observations only. Never pool partial conjunctions."""
    if len(groups) > 24:
        return ()
    rows = []
    runs, events, episodes = set(), set(), set()
    for group in groups:
        if len(group) != 1 or group[0][0] != "memory":
            continue
        row = observation(memories.get(int(group[0][1])), activity)
        if (row is None or row.run in runs or row.event in events or row.episode in episodes):
            continue
        runs.add(row.run)
        events.add(row.event)
        episodes.add(row.episode)
        rows.append(row)
    return tuple(rows) if len(rows) >= 3 else ()
