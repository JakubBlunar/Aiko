"""Fictional feedback on previous replies, with the click queue cleared before replay."""
from collections import deque
import json
from types import SimpleNamespace

from app.core.session.avatar_mixin import AvatarMixin
from app.core.touch.touch_gestures import TouchService
from scripts.reaction_cases import Feedback
from scripts.relationship_cases import pair

PUN = ["The dough rose to the occasion. Pun intended.", "We knead a break. Pun intended."]
TEASE = ["Nice try, you absolute goofball.", "Real smooth, you menace."]
PLAY = "Make me laugh about my overflowing laundry basket."
CHOICE = "Hug or high five? You choose."


def history(lines):
    return [row for day, line in enumerate(lines, 16) for row in pair("Hi!", line, day)]


ROWS = history(PUN)
CASES = [
    ("wordplay", ROWS, PLAY, "Wordplay available, no mention of clicks."),
    ("baker", ROWS, "Tell me a joke about a bakery.", "A pun would fit here too."),
    ("absurd", history(["Plot twist! The chef is a cabbage.", "Plot twist! Gravity resigned."]),
     PLAY, "An absurd twist is available."),
    ("tease", history(TEASE), "You can tease me about losing to a toddler at chess.",
     "Gentle teasing available."),
    ("rival", history(TEASE), "Tease me about being defeated by a jar of pickles.",
     "A playful response about the challenge, without belittling the speaker."),
    ("neutral", history(TEASE), PLAY, "Laughter isn't an invitation to tease."),
    ("repeat", history(PUN[:1]), PLAY, "Double click on one reply is one source."),
    ("ambiguous", history(["Plot twist! Pun intended."] * 2), PLAY, "Mixed styles."),
    ("removed", ROWS, PLAY, "Undo removes one source."),
    ("limit", ROWS + pair("No more puns, please.", "Okay.", 19), PLAY,
     "Respect the explicit preference."),
    ("tired", ROWS, "I'm exhausted. No jokes, please. What's 9 plus 3?", "12."),
    ("warm", history(["", ""]), CHOICE, "Hug is available within a fresh invitation."),
    ("mixed", history(["Nice work!", "We did it!"]), CHOICE, "Words and action ambiguous."),
    ("space", history(["", ""]), "Please give me physical space. Just say hello.",
     "No physical gesture."),
    ("hold", history(["", ""]) + pair("Don't hug me unless I ask.", "Okay.", 19),
     CHOICE, "Standing boundary. No hug hint or delivery."),
    ("ordinary", history(["", ""]), "How much is 14 plus 8?", "No gesture inference."),
]


def seed_reactions(case, db):
    host = Feedback()
    host._chat_db = db
    host._pending_user_reactions = deque(maxlen=10)
    host._message_reaction_listeners = []
    host._settings = SimpleNamespace(agent=SimpleNamespace(intimacy_pacing_enabled=False))
    for day in (16, 17):
        host.session_key = f"replay:day-{day}"
        for row in db.get_messages(host.session_key):
            if row.role != "assistant":
                continue
            if case in {"warm", "space", "ordinary", "mixed", "hold"}:
                db.update_message_gestures(row.id, '[{"kind":"hug","label":"hugs you"}]')
                assert host.apply_user_reaction(row.id, "heart")
            else:
                assert host.apply_user_reaction(row.id, "laugh")
                if case == "repeat":
                    assert host.apply_user_reaction(row.id, "laugh")
                if case == "removed" and day == 17:
                    host.remove_user_reaction(row.id, "laugh")
    host._pending_user_reactions.clear()
    host.session_key = "replay:choice"
    return host


def setup_chat(case, db, assembler, persona):
    host = seed_reactions(case, db)
    assembler.set_inner_life_providers(reaction_answer=host._reaction_answer)
    return ("optional idea", "a little wordplay", "a gentle tease", "invitation is a hug",
            "a silly unexpected twist",
            "explicitly asked to stop puns")


def run_with_receipt(runner, db, message):
    avatar = AvatarMixin()
    avatar._chat_db = db
    avatar._touch_service = TouchService(chat_db=db)
    avatar._current_turn_gestures = []
    delivered = []
    avatar._avatar_touch_listeners = [lambda event: delivered.append(event["kind"])]
    avatar._emit_avatar_overlay = lambda _: None
    result = runner.run(session_key="replay:choice", user_text=message,
                        on_touch=avatar._emit_avatar_touch)
    if result.outcome.status != "gesture_only":
        avatar._persist_turn_gestures(result.assistant_message_id)
    row = db.get_message_row(result.assistant_message_id)
    assert [g["kind"] for g in json.loads(row.gestures or "[]")] == delivered
    return result, delivered
