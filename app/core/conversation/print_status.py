"""Answer narrowly scoped questions about actual prints, without choosing an action."""
import json
import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.world.home_belongings import active_item
from app.core.world.home_prints import print_rack_view


_QUESTION = re.compile(
    r"(?:(?:which|what) print did you (hang|sign)|did you (hang|sign) (?:any|a) prints?)"
    r"(?: up| on the rack)?(?:,? if any)?[?!.]*"
    r"(?:(?:\s+|,\s*)(?:and )?(?:do you remember )?why[?!.]*)?", re.I)


def print_status(text, db):
    question = (text or "").strip()
    match = _QUESTION.fullmatch(question)
    if not match or not db:
        return PracticalAnswer()
    verb = (match[1] or match[2]).lower()
    past = "hung" if verb == "hang" else "signed"
    # Read the durable folio. The short action ledger and diagnostic traces
    # may have expired, and signing a print says nothing about who hung it.
    rows = db.execute_fetchall(
        "SELECT state_json FROM world_exposed_items WHERE quantity>0 AND "
        "(location_id IS NULL OR location_id IN (SELECT id FROM world_locations WHERE "
        "scene_id=(SELECT scene_id FROM world_state WHERE id=1))) "
        "AND json_valid(state_json) AND json_type(state_json,'$.home_print_rack')='object'")
    works = []
    for row in rows:
        item = {"state": json.loads(row[0])}
        if active_item(item) and print_rack_view(item):
            works.extend(p for p in item["state"]["home_print_rack"]["prints"]
                         if p.get(past + "_at"))
    own = [p for p in works if p.get(past + "_by") == "aiko"]
    if len(own) > 1:
        reply = f"I {past} more than one print here. Which one do you mean?"
    elif own:
        title = own[0]["title"]
        if not title.isprintable() or len(title) > 80 or re.search(r"\[\[|[<>]", title):
            reply = f"I {past} one of the prints here."
        else:
            reply = f"I {past} “{title}”."
        if re.search(r"\bwhy\b", question, re.I):
            reply += " I don't remember why I picked it."
    elif works:
        reply = f"I can't tell who {past} the print{'s' if len(works) > 1 else ''} here."
    else:
        reply = f"I can't find a print I {past} here."
    return PracticalAnswer("Only claim the recorded action on the saved print.", reply)
