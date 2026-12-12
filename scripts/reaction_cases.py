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
    elif case != "no_click":
        host.apply_user_reaction(mid, "laugh")
        if case in {"undo", "removed"}:
            host.remove_user_reaction(mid, "laugh")
        if case == "both":
            host.apply_user_reaction(replies[-1].id, "laugh")
    if case in {item[0] for item in LATER}:
        host._pending_user_reactions.clear()
    assembler.set_inner_life_providers(user_reactions=host._render_user_reactions_block,
                                       reaction_answer=host._reaction_answer)
