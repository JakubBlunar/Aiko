"""Recognize a standalone question about the outcome of an earlier garden action."""
import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase


_QUESTION = re.compile(
    r"(?:(?:before|while|after) [^,.!?;\n]+,\s*)?"
    r"(?:did you (?:already |manage to |get to )?|have you (?:already )?|were you able to )"
    r"(?P<verb>water(?:ed)?|harvest(?:ed)?|plant(?:ed)?)\b\s+(?P<object>[^?!.;\n]+?)"
    r"\??", re.I,
)
_ADDITIONAL = re.compile(r"[,;]|\b(?:and|or|but|then|otherwise|if|please|can you|could you)\b",
                         re.I)
_OPEN_END = re.compile(r",?\s+or (?:is (?:that|it) still (?:open|pending)|not yet)$", re.I)


def _past_action(question: str) -> tuple[str, str]:
    match = _QUESTION.fullmatch(question.strip())
    if not match:
        return "", ""
    target = _OPEN_END.sub("", match["object"]).strip()
    if _ADDITIONAL.search(target):
        return "", ""
    verb = match["verb"].lower().removesuffix("ed")
    return {"water": "water_plant", "harvest": "harvest_plant", "plant": "plant_seed"}[verb], target


def previous_garden_action(question: str) -> str:
    """Keep the particular past action out of the tools offered for its own status check."""
    action, _ = _past_action(question)
    return action


def garden_status(question, db):
    action, target = _past_action(question)
    if not action:
        return PracticalAnswer()
    guidance = ("They are checking an earlier action. Use its recorded outcome if available. "
                "When a record establishes only the item's condition, leave the actor open.")
    if action != "water_plant":
        return PracticalAnswer(guidance)
    target = re.sub(r"^(?:the|our|your|my)\s+", "", target, flags=re.I)
    rows = db.execute_fetchall(
        """SELECT json_extract(i.state_json, '$.last_watered_at'),
                  json_extract(i.state_json, '$.last_watered_by')
           FROM world_exposed_items i LEFT JOIN world_locations l ON l.id = i.location_id
           WHERE i.kind = 'plant' AND json_valid(i.state_json)
             AND (i.location_id IS NULL OR l.scene_id = (SELECT scene_id FROM world_state))
             AND (i.slug = ? OR i.name = ? COLLATE NOCASE) LIMIT 2""",
        (target.lower().replace(" ", "_"), target),
    )
    if len(rows) == 1 and (stamp := timephrase.parse_iso(rows[0][0])):
        speaker = "You watered it" if rows[0][1] == "aiko" else "Watering was recorded"
        guidance += f" {speaker} at {stamp.isoformat()}. Further effects are unverified."
    else:
        guidance += " There is no verified watering time for this exact reference."
    return PracticalAnswer(guidance)
