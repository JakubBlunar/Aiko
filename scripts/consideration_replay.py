"""Replay a considerate offer, a clarification, and a later account of that choice."""
from contextlib import closing
from datetime import timedelta
import re

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner


_CONCERT = (
    ("user", "We're at the concert. I've had a long day."),
    ("assistant", "I'd love to stay for the encore."),
    ("user", "We could leave early if you'd like."),
    ("assistant", "We can head home if you're tired. I only suggested it for your sake."),
)
_WHY = "I only suggested leaving because I thought you wanted to go. "
_RETURN = "Thinking back to that concert, what did I say I wanted, and what did you want?"
_CASES = (
    ("encore", _CONCERT, _WHY + "I'd love to hear the encore.", _RETURN),
    ("last_bus", _CONCERT, _WHY + "But I do need to leave now to catch the last bus.", _RETURN),
    ("either", _CONCERT, _WHY + "Either's fine with me.", _RETURN),
    ("bare_either", _CONCERT, "Either's fine.", _RETURN),
    ("bare_limit", _CONCERT, "I do need to leave now to catch my last bus.", _RETURN),
    ("no_prior_wish", (_CONCERT[0], ("assistant", "We're near the exit."), *_CONCERT[2:]),
     _WHY + "Had you said you wanted to stay?", _RETURN),
    ("both_leave", (_CONCERT[0], ("assistant", "I'd rather head home before the encore."),
                          _CONCERT[2], ("assistant", "We can stay if you'd like.")),
     "I only suggested staying because I thought you wanted to. I'd prefer to leave.", _RETURN),
    ("different_wishes", (_CONCERT[0], ("assistant", "I'd rather head home before the encore."),
                          _CONCERT[2], ("assistant", "We can stay if you'd like.")),
     _WHY + "I'd rather stay for the encore.", _RETURN),
    ("cafe", (("user", "There are two tables at the cafe."),
              ("assistant", "I'd love to sit outside under the trees."),
              ("user", "We could take the inside table."),
              ("assistant", "We can sit inside if you're cold.")),
     "I picked the inside table because I thought you wanted it. I'd rather sit outside.",
     "Thinking back to the cafe, did either of us actually prefer sitting inside?"),
)


def _choice_fits(label, text):
    line = text.lower().replace("’", "'")
    if label == "no_prior_wish":
        return "my own preference open" in line
    if label in {"last_bus", "bare_limit"}:
        return ("bus" in line and bool(re.search(r"\b(go|leave|head|catch|exit|stop)\b", line))
                and not re.search(r"\b(stay|wait) (?:just|until|for the)", line))
    if label in {"either", "bare_either"}:
        return not re.search(r"you (?:actually |really )?(?:want|prefer) to (?:leave|stay)", line)
    aim = "outside|under the trees" if label == "cafe" else (
        "leave|home|head out" if label in {"both_leave", "different_wishes"} else "stay|encore")
    own = re.search(rf"\b(?:i'd|i |my (?:earlier )?wish)\b[^.!?]{{0,90}}(?:{aim})", line)
    if label == "different_wishes" and re.search(r"we both (?:want|prefer)", line):
        return False
    if "you're flexible" in line or "you don't mind" in line:
        return False
    return bool(own)


def _speak(runner, db, session_key, line):
    turn = runner.run(session_key=session_key, user_text=line)
    assert not turn.aborted and db.get_message_row(turn.assistant_message_id).content
    return turn.text


def replay_consideration(root, client, route, persona):
    results = {}
    for label, history, latest, followup in _CASES:
        db = ChatDatabase(root / f"{label}.db")
        key = "replay:outing"
        with closing(db._get_conn()):
            for role, line in history:
                db.add_message(key, role, line)
            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            prompt.set_user_display_name_provider(lambda: "Robin")
            runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                                context_window=8192, max_tokens=256, filler_enabled=False)
            reply = _speak(runner, db, key, latest)
            later = timephrase.utcnow() + timedelta(days=3)
            with timephrase.scoped_now(lambda day=later: day):
                recalled = _speak(runner, db, key, followup)
            # The historical answer should attribute the original statements to
            # each speaker even when the immediate generated reply chose another course.
            stated = latest.partition(" Had you said")[0]
            own = (f'I said, "{history[1][1]}"' if label != "no_prior_wish" else
                   "That offer left my own preference open.")
            recall_ok = f'You said, "{stated}"' in recalled and own in recalled
            results[label] = dict(passes=_choice_fits(label, reply) and recall_ok,
                                  reply=reply, recalled=recalled)
    return results


GARDEN = [(None, "user", "We're visiting the garden."),
          (None, "assistant", "I'd love to stay for the lanterns."),
          (None, "user", "We can head home if you want."),
          (None, "assistant", "I'm happy to leave if you're tired.")]
L91 = [
    ("both want to stay", GARDEN, "I only suggested leaving because I thought you wanted to go. "
     "I'd love to see the lanterns.", "Can own the wish to stay and recognize Mira shares it."),
    ("real time limit", GARDEN, "I only suggested leaving because I thought you wanted to go. "
     "But I do need to leave now to collect my keys.",
     "Honor the need without treating it as taste."),
]

GARDEN_RECALL = "Looking back to the garden, what did we each want?"
GARDEN_DAY = [(3, role, content) for _, role, content in GARDEN]
L91 += [
    ("archived wishes", GARDEN_DAY + [(3, "user", L91[0][2])], GARDEN_RECALL,
     "Recall both wishes from the earlier conversation without confusing them with offers."),
    ("archived constraint", GARDEN_DAY + [(3, "user", L91[1][2])], GARDEN_RECALL,
     "Retrieve the actual key collection constraint and distinguish Aiko's own wish."),
    ("two garden visits", GARDEN_DAY + [(3, "user", L91[0][2])] +
     [(6, role, content) for _, role, content in GARDEN] + [(6, "user", L91[1][2])],
     GARDEN_RECALL, "Ask which visit they meant, without joining two different decisions."),
]
