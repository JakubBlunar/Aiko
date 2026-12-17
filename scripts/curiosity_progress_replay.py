"""Separate volunteered answers with real cue rows and a fresh reader on every turn."""
from contextlib import closing

from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from scripts.companion_pattern_replay import CueReplay
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


EVENT = "Tori's audition"
QUESTION = f"When and where is {EVENT}?"
TIME = f"{EVENT} starts at noon."
PLACE = f"{EVENT} is in the blue studio."
CASES = (
    ("time_first", [TIME, PLACE], True),
    ("place_first", [PLACE, TIME], True),
    ("wrong_person", [TIME, "Liam's audition is in the blue studio."], False),
    ("question", [TIME, f"Is {EVENT} in the blue studio?"], False),
    ("correction", [TIME, f"Actually, {EVENT} starts at ten.", PLACE], True),
    ("uncertain", [TIME, f"Maybe {EVENT} is in the blue studio."], False),
    ("same_part", [TIME, f"Actually, {EVENT} starts at ten."], False),
    ("withdrawal", [TIME, f"The time for {EVENT} changed.", PLACE], False),
    ("time_denied", [TIME, f"{EVENT} isn't at noon after all.", PLACE], False),
    ("place_denied", [PLACE, f"{EVENT} is no longer in the blue studio.", TIME], False),
    ("other_time", [TIME, f"{EVENT} isn't at ten.", PLACE], True),
    ("other_room", [PLACE, f"{EVENT} isn't in the red studio.", TIME], True),
    ("different_owner", [TIME, "Liam's audition isn't at noon.", PLACE], True),
    ("question_about_time", [TIME, f"{EVENT} isn't at noon?", PLACE], True),
    ("checking", [TIME, f"Has the time for {EVENT} changed?", PLACE], True),
    ("unchanged", [TIME, f"The time for {EVENT} hasn't changed.", PLACE], True),
    ("new_time", [TIME, f"{EVENT} isn't at noon.", f"{EVENT} is at ten.", PLACE], True),
    ("other_change", [TIME, "The time for Liam's audition changed.", PLACE], True),
    ("new_story", [TIME, "My band won a prize!", PLACE], True),
)


def replay(path, messages, embed, subject=EVENT, question=QUESTION):
    db = ChatDatabase(path)
    with closing(db._get_conn()):
        store = CueStore(db, user_id="fiction")
        ident = store.add("curiosity_seed", subject, question, payload={"prompt_text": question},
                          embedding=embed(subject))
    for index, message in enumerate(messages):
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            store = CueStore(db, user_id="fiction")
            host = CueReplay(store)
            host.session_key = "fiction:chat"
            host._chat_db = db
            mid = db.add_message(host.session_key, "user", message)
            reply = "I see."
            aid = db.add_message(host.session_key, "assistant", reply)
            host._settle_pool_cues(user_text=message, user_message_id=mid, assistant_text=reply,
                                   assistant_message_id=aid, turn_vec=embed(message + " " + reply))
            saved = store.get(ident)
            if index < len(messages) - 1:
                assert saved.state == "pending", (message, saved)
    return saved


def trial(root, client, args, embeddings):
    with local_transport():
        for name, messages, expected in CASES:
            row = replay(root / f"{name}.db", messages, embeddings.embed)
            print(name, row.state, row.used_evidence, flush=True)
            assert (row.state == "used") == expected
        for color, expected in (("The winter coat is red.", True),
                                ("The coat rack is red.", False)):
            row = replay(root / f"coat{expected}.db", ["The winter coat is made of wool.", color],
                         embeddings.embed, "winter coat",
                         "What material and what color is the winter coat?")
            print(color, row.state, flush=True)
            assert (row.state == "used") == expected


if __name__ == "__main__":
    run(trial, embedding=True)
