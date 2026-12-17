"""Compare the actual seed block and wants projection before a fictional reply."""
from contextlib import closing
from types import SimpleNamespace as NS

from app.core.conversation import wants_ledger
from app.core.conversation.cue_wants import claim_forward_wants, refresh_forward_wants
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.proactive.cue_store import CueStore
from app.core.session.inner_life_part3 import InnerLifePart3Mixin
from app.core.session.surfacing_attempt import SurfaceAttempt, current_attempt
from scripts.companion_pattern_replay import CueReplay
from scripts.curiosity_progress_replay import TIME, PLACE, QUESTION, replay
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


class Host(CueReplay):
    def __init__(self, db):
        super().__init__(CueStore(db, user_id="fiction"))
        self.session_key = "fiction:chat"
        self._chat_db = db
        self._settings = NS(agent=NS())
        self._surfaced_pool_cues = []

    def _question_balance_suppressed(self):
        return False


def preview(path, first, text, *, expired=False, edit=False):
    row = replay(path, [first], lambda _: None)
    db = ChatDatabase(path)
    with closing(db._get_conn()) as conn:
        host = Host(db)
        store = host._cue_store
        store.patch_payload(row.id, {"why": QUESTION, "quality": {"useful_because": QUESTION}})
        if edit:
            with conn:
                conn.execute("DELETE FROM messages WHERE id=1")
        if expired:
            store.expire(row.id, evidence="ttl")
        state, _ = wants_ledger.add_want(
            wants_ledger.LedgerState(), text=QUESTION, kind="ask", source="curiosity_seed",
            source_ref=f"cue:{row.id}", now=timephrase.utcnow())
        wants = refresh_forward_wants(state, store, host).wants
        before = store.get(row.id)
        previews = []
        for route in ("seed", "want"):
            token = current_attempt.set(SurfaceAttempt(user_text=text))
            try:
                if route == "seed":
                    previews.append(InnerLifePart3Mixin._render_curiosity_seeds_block(host))
                else:
                    claimed = claim_forward_wants(host, wants, block="wants_block")
                    previews.append(claimed[0].text if claimed else "")
            finally:
                current_attempt.reset(token)
        assert before == store.get(row.id)
        return previews


INVITE = "Anything else you're curious about for Tori's audition?"
NEWS = "My little clay owl just won first prize! I can't believe it!"


def trial(root, client, args, embeddings):
    with local_transport():
        for i, (first, text, expected) in enumerate((
            (TIME, INVITE, "Where"), (PLACE, INVITE, "When"),
            (TIME, PLACE, ""), (TIME, "Anyway, " + NEWS, ""),
        )):
            block, want = preview(root / f"{i}.db", first, text)
            if expected:
                assert want.startswith(expected) and want in block and QUESTION not in block
            else:
                assert not block and not want
            persona = ("You are Aiko chatting with Mira. Reply naturally in a sentence or two. "
                       "A possible direction is optional. Follow the story that interests you.")
            messages = [{"role": "system", "content": persona + "\n" + block},
                        {"role": "user", "content": text}]
            reply = "".join(client.chat_stream(messages, model=args.model, think=False, options={
                "seed": args.seed, "num_ctx": 8192, "temperature": .25, "num_predict": 128}))
            print(expected or "held", repr(block), text, reply, flush=True)
            assert reply.strip() and client.last_usage.done_reason == "stop"


if __name__ == "__main__":
    run(trial)
