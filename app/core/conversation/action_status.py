"""Recognize a standalone question about the outcome of an earlier garden action."""
import hashlib
import re

from app.core.conversation.dated_garden_action import (
    dated_request, prior_request, recorded_intention,
)
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.world.home_actions_mixin import WATERING_KEY


_QUESTION = re.compile(
    r"(?:(?:before|while|after) [^,.!?;\n]+,\s*)?"
    r"(?:did you (?:already |manage to |get to )?|have you (?:already )?|were you able to )"
    r"(?P<verb>water(?:ed)?|harvest(?:ed)?|plant(?:ed)?)\b\s+(?P<object>[^?!.;\n]+?)"
    r"\??", re.I,
)
_ADDITIONAL = re.compile(r"[,;]|\b(?:and|or|but|then|otherwise|if|please|can you|could you)\b",
                         re.I)
_OPEN_END = re.compile(r",?\s+or (?:is (?:that|it) still (?:open|pending)|not yet)$", re.I)
_WHY_HERE = re.compile(
    r"why (?:are you|did you (?:walk|go|move)) (?:over )?"
    r"(?:there|here|(?:to|at|by|beside|near) (?:the )?(?P<spot>[\w -]+))\??", re.I)


class GardenReceipt(PracticalAnswer):
    """The referenced attempt is resolved. A fresh inspection answers a different question."""


def _past_action(question: str) -> tuple[str, str]:
    match = _QUESTION.fullmatch(question.strip())
    if not match:
        return "", ""
    target = _OPEN_END.sub("", match["object"]).strip()
    if _ADDITIONAL.search(target):
        return "", ""
    verb = match["verb"].lower().removesuffix("ed")
    return {"water": "water_plant", "harvest": "harvest_plant", "plant": "plant_seed"}[verb], target


def _location_question(question):
    if not _ADDITIONAL.search(question):
        return _WHY_HERE.fullmatch(question.strip())


def previous_garden_action(question: str) -> str:
    """Keep the particular past action out of the tools offered for its own status check."""
    dated = dated_request(question)
    action, _ = _past_action(dated[1] if dated else question)
    return action


def garden_status(question, db, session=None, before=None):
    if re.fullmatch(r"did you (?:make it|get|walk) (?:over )?there\??", question.strip(), re.I):
        return last_attempt(db, session, before, arrival=True)
    where = _location_question(question)
    if where:
        return last_attempt(db, session, before, spot=where["spot"] or "")
    dated = dated_request(question)
    action, target = _past_action(dated[1] if dated else question)
    if not action:
        return PracticalAnswer()
    guidance = ("They are checking an earlier action. Use its recorded outcome if available. "
                "When a record establishes only the item's condition, leave the actor open.")
    if action != "water_plant" and not dated:
        return PracticalAnswer(guidance)
    target = re.sub(r"^(?:the|our|your|my)\s+", "", target, flags=re.I)
    if dated:
        return _dated_status(db, session, before, dated, action, target)
    rows = db.execute_fetchall(
        """SELECT json_extract(i.state_json, '$.last_watered_at'),
                  json_extract(i.state_json, '$.last_watered_by'), i.id, i.slug
           FROM world_exposed_items i LEFT JOIN world_locations l ON l.id = i.location_id
           WHERE i.kind = 'plant' AND json_valid(i.state_json)
             AND (i.location_id IS NULL OR l.scene_id = (SELECT scene_id FROM world_state))
             AND (i.slug = ? OR i.name = ? COLLATE NOCASE) LIMIT 2""",
        (target.lower().replace(" ", "_"), target),
    )
    if len(rows) == 1:
        attempt = last_attempt(db, session, before, item_id=rows[0][2],
                               unverified_slug=rows[0][3] if not rows[0][0] else "")
        if attempt.guidance:
            return attempt
    if len(rows) == 1 and (stamp := timephrase.parse_iso(rows[0][0])):
        speaker = "You watered it" if rows[0][1] == "aiko" else "Watering was recorded"
        guidance += f" {speaker} at {stamp.isoformat()}. Further effects are unverified."
    else:
        guidance = ("Watering is unconfirmed. Tell them you can't verify whether you watered "
                    "this plant. There is no verified watering time for this exact reference. "
                    "Dryness and similar names cannot establish that you did it.")
    return PracticalAnswer(guidance)


def _dated_status(db, session, before, dated, action, target):
    verb = {"water_plant": "water", "harvest_plant": "harvest", "plant_seed": "plant"}[action]
    unknown = "I can't verify what I did on that occasion."
    source = prior_request(db, session, before, dated[0], verb, target)
    line = ""
    imagined = False
    if source:
        speech, imagined = recorded_intention(db, session, source, before, verb, target)
        if action == "water_plant":
            plants = db.execute_fetchall(
                "SELECT i.id FROM world_exposed_items i LEFT JOIN world_locations l "
                "ON l.id=i.location_id WHERE i.kind='plant' AND (i.location_id IS NULL "
                "OR l.scene_id=(SELECT scene_id FROM world_state)) AND "
                "(i.slug=? OR i.name=? COLLATE NOCASE) LIMIT 2",
                (target.lower().replace(" ", "_"), target))
            if len(plants) == 1:
                attempt = last_attempt(db, session, before, item_id=plants[0][0], source_id=source)
                line = attempt.reply
        if not line and speech:
            line = speech + " I can't confirm I finished."
    line = line or unknown
    if dated[2]:
        line += (" I pictured a result, but I don't have a confirmed observation of it."
                 if imagined else " I don't have a confirmed observation of what happened next.")
    return GardenReceipt("They asked about a dated request. Keep its recorded extent.", line)


def last_attempt(db, session, before, *, item_id=None, spot="", unverified_slug="", source_id=None,
                 arrival=False):
    """Resolve the previous user turn against the live, exposed item and room."""
    if not session or not before or session.endswith(":noremember"):
        return PracticalAnswer()
    slug = (hashlib.sha256(unverified_slug.casefold().encode()).hexdigest()
            if unverified_slug else None)
    rows = db.execute_fetchall(
        """SELECT i.name, r.value ->> 'step', l.name, r.value ->> 'item',
                  r.value ->> 'location' = w.location_id AND r.value ->> 'stamp' = w.updated_at
           FROM kv_meta k, json_each(k.value) r
           LEFT JOIN world_exposed_items i ON i.id = r.value ->> 'item' AND i.kind='plant'
           JOIN world_state w ON w.id=1
           LEFT JOIN world_locations l ON l.id = r.value ->> 'location'
           WHERE k.key=? AND r.value ->> 'message' = (
               SELECT id FROM messages WHERE session_id=? AND role='user' AND id < ?
               AND (? IS NULL OR id=?)
               ORDER BY id DESC LIMIT 1)
           AND ((i.id IS NOT NULL AND (? IS NULL OR i.id=?)) OR r.value ->> 'slug'=?)
           AND (?='' OR l.slug=? OR l.name=? COLLATE NOCASE)
           AND (i.location_id IS NULL OR i.location_id IN
                (SELECT id FROM world_locations WHERE scene_id=w.scene_id))
           LIMIT 2""", (WATERING_KEY, session, before, source_id, source_id, item_id, item_id, slug,
                        spot, spot.lower().replace(" ", "_"), spot))
    if len(rows) != 1:
        return PracticalAnswer()
    name, step, place, prior_id, still_there = rows[0]
    if item_id is not None and prior_id != item_id:
        return GardenReceipt(
            "The earlier attempt involved a different plant with the same label. "
            "For this one there is no verified watering time. Leave its history open.",
            "That was a different plant with the same label. I can't tell whether "
            "this one got watered.",
        )
    if arrival:
        # Past arrival is distinct from where she is now. A failed walk
        # records no location. Never reconstruct it from the plant's shelf.
        if not place and step != "move_failed":
            return PracticalAnswer()
    elif item_id is None and not still_there:
        return PracticalAnswer()
    start = (f"You walked to {place} to water {name}." if place else
             f"You tried to water {name}.")
    outcome = {
        "move_failed": "The walk failed before watering.",
        "relocated": ("The plant was elsewhere when you arrived, so you did not water it. "
                      "Who moved it is unknown."),
        "unreachable": ("You did not water it. On arrival you couldn't confirm the same "
                        "plant was still within reach. Leave the reason open."),
        "watered": "You watered it.",
    }.get(step, "Watering is unconfirmed.")
    focus = "In one sentence, say what you tried and how far you got."
    # Keep the purpose, destination and outcome separate. Current inventory
    # cannot establish any of these facts about the earlier attempt.
    subject = name if re.fullmatch(r"[\w '-]{1,60}", name or "") else "plant"
    destination = f"to {place}" if re.fullmatch(r"[\w '-]{1,60}", place or "") else "over"
    purpose = f"I went {destination} to water the {subject}"
    reply = {
        "arrived": f"{purpose}. I can't confirm whether I watered it.",
        "relocated": f"{purpose}, but it was somewhere else when I got there. I didn't water it.",
        "watered": f"{purpose}, and I watered it." if place else f"I watered the {subject}.",
        "move_failed": f"I tried to water the {subject}, but I couldn't get there.",
        "unreachable": f"{purpose}. I couldn't confirm it was in reach, so I didn't water it.",
    }.get(step, "")
    return GardenReceipt(f"Previous attempt: {start} {outcome} {focus}", reply)
