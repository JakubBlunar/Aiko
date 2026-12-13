"""Answer direct factual questions from current exchanges, without executing an action."""
import json
import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.world.home_drinks import RECIPES, drink_view
from app.core.world.shared_table import GIFTS


_GIFT = re.compile(r"(?:did i|have i) (?:already )?(?:take|taken|accept|accepted|keep|kept) "
                   r"(?:the|your|that) (gift|drawing|sketch|present|note)(?: yet)?[?.!]*", re.I)
_DRINK = re.compile(
    r"(?:(?:did i|have i) (?:already )?(?:drink|drunk|sip|sipped|finish|finished)"
    r"(?: any of)? (?:the |my |that )?([\w ]+?)(?: yet)?"
    r"(?:[?.!, ]+(?:and )?how much(?: is|'s) left)?|"
    r"how much (?:of (?:the |my )?)?([\w ]+?) (?:is left|did i drink|have i drunk))[?.!]*", re.I)


def handoff_status(text, db):
    question = (text or "").strip().replace("’", "'")
    if not db or len(question) > 160:
        return PracticalAnswer()
    if request := _GIFT.fullmatch(question):
        data = db.kv_get(GIFTS)
        if not data:
            return PracticalAnswer()
        gifts = json.loads(data)
        subject = request[1].casefold()
        if subject in {"note", "drawing", "sketch"}:
            gifts = [g for g in gifts if (g.get("kind") == "note") == (subject == "note")]
        if not gifts:
            return PracticalAnswer()
        row = gifts[-1]
        outcome = {"offered": "I offered it, but you haven't taken it yet.",
                   "kept": "Yes, you took a copy.", "declined": "You turned it down."}
        kind = "note" if row.get("kind") == "note" else "drawing"
        return PracticalAnswer("Use the recorded response to the requested gift.",
                               f'For my {kind} “{row["title"]}” — {outcome[row["status"]]}')
    match = _DRINK.fullmatch(question)
    if not match:
        return PracticalAnswer()
    name = (match[1] or match[2]).strip().lower()
    if name not in {r["name"] for r in RECIPES.values()}:
        return PracticalAnswer()
    rows = db.execute_fetchall(
        "SELECT state_json FROM world_exposed_items WHERE kind='vessel' AND quantity>0 "
        "AND location_id IN (SELECT id FROM world_locations WHERE scene_id="
        "(SELECT scene_id FROM world_state WHERE id=1)) "
        "AND json_valid(state_json) AND COALESCE(json_extract(state_json,"
        "'$.home_lifecycle.status'),'') NOT IN ('stored','discarded') "
        "AND COALESCE(json_extract(state_json,'$.home_vessel.drink.name'),"
        "json_extract(state_json,'$.recipient_action.drink'))=? LIMIT 2", (name,))
    if not rows:
        return PracticalAnswer()
    guide = "Use the recorded consumption and final amount in the current cup."
    if len(rows) != 1:
        return PracticalAnswer(guide, f"Which cup of {name} do you mean?")
    state = json.loads(rows[0][0])
    view = drink_view({"state": state})
    receipt = state.get("recipient_action") or {}
    total = receipt.get("total_ml", 0) if isinstance(receipt, dict) else None
    if not view or type(total) not in (int, float) or not 0 <= total <= 2000:
        return PracticalAnswer()
    answer = f"You drank {total:g} ml" if total else "I haven't seen you take a sip"
    left = view["remaining_ml"]
    return PracticalAnswer(guide, f"{answer} of the {name}. There's {left:g} ml left.")
