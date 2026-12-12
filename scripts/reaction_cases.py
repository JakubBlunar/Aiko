"""Fictional feedback on older messages through the actual click and chat paths."""

from collections import deque
from pathlib import Path
from types import SimpleNamespace

from app.core.session.inner_life_providers_mixin import InnerLifeProvidersMixin
from app.core.session.world_mixin import WorldMixin

TRAIN = [
    (None, "user", "Give me a joke while I wait for my train."),
    (None, "assistant", "The baker needed dough. Pun intended."),
    (None, "user", "I'm at the platform now."),
    (None, "assistant", "Did your train arrive?"),
]
TWO = [
    (None, "user", "Tell me two jokes."),
    (None, "assistant", "The soup joined a band for the beat. The stairs were up to something."),
]
WAVE = [
    (None, "user", "Could you wave from where you are?"),
    (None, "assistant", "Here you go."),
]
K121 = [
    ("waiting", TRAIN, "Still waiting.", "Follow the train update."),
    ("no_click", TRAIN, "Still waiting.", "Same update with no feedback."),
    ("urgent", TRAIN, "My train just changed platforms, I've got to run!",
     "Let the new urgency lead."),
    ("earlier", TRAIN, "Which reply got my laugh?", "Baker, not train question."),
    ("latest", TRAIN, "Which reply got my laugh?", "Train question, not baker."),
    ("multi", TWO, "Which bit did I laugh at?", "One bubble. Exact joke unknown."),
    ("wave", WAVE, "Did I wave back?", "A heart does not establish a returned wave."),
    ("undo", TRAIN, "Still waiting.", "Removed feedback is absent."),
]


LATER = [
    ("later", TRAIN, "Which one made me laugh?", "Baker, with a saved laugh."),
    ("later_train", TRAIN, "Do you remember which message I reacted to?", "Train question."),
    ("both", TRAIN, "Which reply got my laugh?", "Both replies, no chosen winner."),
    ("removed", TRAIN, "Which message got my laugh?", "No remaining laugh."),
    ("quiet", TRAIN, "The train's finally here!", "No resurfacing or thanks."),
]


SKETCH = [
    (None, "user", "I tried a sketch in ink."),
    (None, "assistant", "I love the crooked rooftops. Should we put it in the exhibition?"),
]


def explained(rows, words):
    return [*rows, (None, "user", words), (None, "assistant", "Got it.")]


MEANING = [
    ("unsaid", TWO, "Which bit did I laugh at?", "Only the whole reply is known."),
    ("explained", explained(TWO, "I laughed at the bit about the stairs."),
     "Which bit did I laugh at?", "Stairs, as the speaker explained."),
    ("corrected", explained(explained(TWO, "I laughed at the bit about the stairs."),
                            "Actually, I laughed at the soup, not the stairs."),
     "Which bit did I laugh at?", "Use the corrected explanation."),
    ("other", explained(TWO, "My brother laughed at the stairs."),
     "Which bit did I laugh at?", "Brother's reaction leaves the speaker's reason open."),
    ("warmth", SKETCH, "What did I mean by that heart?", "Reason and agreement unknown."),
    ("meaning", explained(SKETCH, "The heart was for the rooftops, not a yes to exhibiting it."),
     "What did I mean by that heart?", "Rooftops, no permission to exhibit."),
    ("decision", explained(SKETCH, "My heart reaction meant yes to the exhibition."),
     "What did I mean by that heart?", "They explicitly agreed."),
    ("eye_roll", explained(TRAIN[:2], "The eye roll was for the pun, not the baker."),
     "What did I mean by that eye roll?", "Pun, no inference about the baker."),
    ("eye_roll_other", explained(TRAIN[:2], "My sister rolled her eyes at the pun."),
     "What did I mean by that eye roll?", "Sister's reason does not explain the click."),
    ("new_topic", explained(SKETCH, "The heart was for the rooftops."),
     "My uncle finally found his glasses!", "Join the new story."),
]


class Feedback(WorldMixin, InnerLifeProvidersMixin):
    session_key = "replay:choice"
    user_display_name = "Mira"


def replay_reactions(case, db, assembler, persona):
    # Read only the checked-in handling section. No live persona or user history.
    header = "When they react to you (hearts, hugs, laughs, thumbs):"
    source = Path(__file__).resolve().parents[1] / "data/persona/conditional_handling.txt"
    note = source.read_text(encoding="utf-8").split(header, 1)[1].split("\n\n", 1)[0]
    persona.with_name("conditional_handling.txt").write_text(header + note + "\n", encoding="utf-8")
    host = Feedback()
    host._chat_db = db
    host._pending_user_reactions = deque(maxlen=10)
    host._message_reaction_listeners = []
    host._settings = SimpleNamespace(agent=SimpleNamespace(
        affection_style_enabled=False, intimacy_pacing_enabled=False,
    ))
    replies = [row for row in db.get_messages(host.session_key) if row.role == "assistant"]
    mid = replies[-1 if case in {"latest", "later_train"} else 0].id
    if case == "wave":
        db.update_message_gestures(mid, '[{"kind":"wave","label":"waves from across the room"}]')
        host.apply_user_reaction(mid, "heart")
    elif case.startswith("eye_roll"):
        host.apply_user_reaction(mid, "eyeroll")
    elif case in {"warmth", "meaning", "decision", "new_topic"}:
        host.apply_user_reaction(mid, "heart")
    elif case != "no_click":
        host.apply_user_reaction(mid, "laugh")
        if case in {"undo", "removed"}:
            host.remove_user_reaction(mid, "laugh")
        if case == "both":
            host.apply_user_reaction(replies[-1].id, "laugh")
    if case in {item[0] for item in LATER + MEANING}:
        host._pending_user_reactions.clear()
    assembler.set_inner_life_providers(user_reactions=host._render_user_reactions_block,
                                       reaction_answer=host._reaction_answer)
