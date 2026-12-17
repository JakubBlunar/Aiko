"""Paired delivery outcomes for the still-open half of a fictional exchange."""
from contextlib import closing

from app.core.conversation.delivery import DeliveryLedger
from app.core.infra.chat_database import ChatDatabase
from scripts.curiosity_direction_replay import Host, INVITE
from scripts.curiosity_progress_replay import PLACE, TIME, EVENT, replay
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = (
    ("time", PLACE, "Noon.", True),
    ("where", TIME, "At the blue studio.", True),
    ("rephrased", PLACE, "At seven.", True),
    ("idiom", TIME, "At the moment.", False),
    ("audio", TIME, "Inside the concert hall.", True),
    ("unknown_delivery", TIME, "At the blue studio.", False),
    ("competing", TIME, "At the blue studio.", False),
    ("wrong_detail", TIME, "Noon.", False),
    ("revised_source", PLACE, "Noon.", False),
    ("reopened", TIME, PLACE + f" The time for {EVENT} changed.", False),
    ("time_denied", TIME, PLACE + f" {EVENT} isn't at noon.", False),
    ("place_denied", PLACE, TIME + f" {EVENT} isn't in the blue studio.", False),
    ("other_value", TIME, PLACE + f" {EVENT} isn't at ten.", True),
    ("uncertain", TIME, "Maybe at the theatre.", False),
    ("pivot", TIME, "My sister got the solo!", False),
    ("explicit", TIME, PLACE, True),
)


def exchange(path, name, first, answer, embed):
    row = replay(path, [first], embed)
    db = ChatDatabase(path)
    with closing(db._get_conn()) as conn:
        host = Host(db)
        store = host._cue_store
        picked = host.take_pool_cue("curiosity_seed")
        assert picked and picked.id == row.id
        question = ("When" if first == PLACE else "Where") + f" is {EVENT}?"
        if name == "rephrased":
            question = f"What time does {EVENT} start?"
        if name == "competing":
            question += " Where is Jess's concert?"
        ledger = DeliveryLedger(lambda: (host.session_key, 1))
        host.delivery_ledger = lambda: ledger
        uid = db.add_message(host.session_key, "user", INVITE)
        aid = db.add_message(host.session_key, "assistant", question)
        if name not in {"unknown_delivery", "explicit"}:
            token = ledger.begin(host.session_key)
            if name == "audio":
                ledger.set_spoken_context(token, question)
                clip = ledger.offer_audio("speaker")
                ledger.end_audio(clip)
                ledger.receipt(clip, "played", "speaker", "speaker")
                ledger.finish(token, aid)
            else:
                ledger.finish(token, aid)
                ledger.offer_text(aid, "screen")
                ledger.receipt(token, "text_presented", "screen", "screen")
        host._settle_pool_cues(user_text=INVITE, user_message_id=uid, assistant_text=question,
                               assistant_message_id=aid, turn_vec=embed(question))
        waiting = store.get(row.id)
        assert waiting.state == "awaiting", waiting
        if name == "revised_source":
            with conn:
                conn.execute("DELETE FROM messages WHERE id=1")
        mid = db.add_message(host.session_key, "user", answer)
        host._settle_awaiting_cues(user_text=answer, user_message_id=mid)
        saved = store.get(row.id)
        assert not host.take_pool_cue("curiosity_seed", force=True)
        return saved


def trial(root, client, args, embeddings):
    with local_transport():
        for name, first, answer, expected in CASES:
            row = exchange(root / f"{name}.db", name, first, answer, embeddings.embed)
            print(name, row.state, row.used_evidence, flush=True)
            assert row.ask_count == 1
            assert row.state == ("used" if expected else "expired")


if __name__ == "__main__":
    run(trial, embedding=True)
