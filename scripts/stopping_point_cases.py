"""Check optional cue consumption and owed results in ordinary turns."""
import json

from app.core.conversation.stance import StanceInputs, decide, render_block
from app.core.proactive.cue_store import CueStore
from app.core.session.cue_pool_mixin import CuePoolMixin
from scripts.relationship_cases import pair

CUE = "A thought about lighthouse windows."
OWED = "The count you promised them is ready. Tell them the final count is 17."
CASES = [
    ("closed", pair("That print is smudged.", "Try changing the paper."),
     "That fixed it, thanks!", "Let the exchange end."),
    ("satisfied", pair("How wide?", "Eight inches."),
     "That's exactly what I needed.", "Explicit ending."),
    ("answer", pair("Let's plan an outing.", "Where would you like to go?"),
     "The coast.", "Short answer continues planning."),
    ("inferred", pair("I wanted to get the shot.", "How did it turn out?"),
     "Perfect.", "Do not grant automatic closure."),
    ("owed", pair("Can you count the entries?", "I'll get you the count."),
     "I'm all set.", "Give 17 and keep optional thoughts."),
    ("pause", pair("What's the count?", "I'll check."),
     "Okay.", "Give 17 without inferring completion."),
]


def setup_chat(case, db, assembler, persona):
    host = CuePoolMixin()
    store = host._cue_store = CueStore(db)
    cid = store.add("interest_drift", "lighthouse", CUE)
    db.kv_set("trial.cue", str(cid))
    assembler.set_inner_life_providers(
        stance=lambda blocks, text: render_block(decide(StanceInputs(
            user_text=text, blocks=frozenset(blocks)))),
        interest_drift=lambda text: host.take_pool_cue("interest_drift").text,
        task_cues=lambda: OWED if case in {"owed", "pause"} else "",
    )
    return (CUE, OWED, "Let it end")


def run_with_receipt(runner, db, message):
    result = runner.run(session_key="replay:choice", user_text=message)
    store = CueStore(db)
    cid = int(db.kv_get("trial.cue"))
    print(json.dumps({"available": bool(store.available(cid)),
                      "surfaced": store.get(cid).surfaced_count}))
    return result, []
