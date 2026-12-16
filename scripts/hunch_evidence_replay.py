"""Fictional delivered questions, real local verdicts and reopened hypothesis receipts."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_event_store import ConceptEventStore
from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.hypothesis_expression import hypothesis_question, pair_position
from app.core.concepts.hypothesis_store import Hypothesis, HypothesisStore
from app.core.conversation.delivery import DeliveryLedger
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.cue_store import CueStore
from app.core.session.cue_pool_mixin import CuePoolMixin
from app.core.session.post_turn_helpers_mixin import PostTurnHelpersMixin
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


NOISE = ("Mira leaves concerts early because the noise bothers her.",
         "Do you leave concerts early because the noise bothers you?")
PRICE = ("Mira takes sandwiches to work to save money.",
         "Do you take sandwiches to work to save money?")
HABIT = ("Mira leaves concerts early.", "Do you leave concerts early?")
LUNCH = ("Mira takes sandwiches to work.", "Do you take sandwiches to work?")
START = ("Mira started taking walks to clear her head.",
         "Did you start taking walks to clear your head?")
CASES = {
    "origin": ([START], ["I had a picnic.", "The cherry trees looked lovely.",
                         "I started taking walks to clear my head."]),
    "reported_origin": ([START], [
        "I had a picnic.", "The cherry trees looked lovely.",
        'My sister said "I started taking walks to clear my head."',
    ]),
    "action": ([NOISE], ["Yes, I leave concerts early."]),
    "reason": ([NOISE], ["I leave concerts early because the noise bothers me."]),
    "bus": ([NOISE], ["I leave concerts early to catch the last bus."]),
    "observed": ([PRICE], ["I do take sandwiches to work."]),
    "economy": ([PRICE], ["I take sandwiches to work to save money."]),
    "then_noise": ([NOISE], ["Yes, I leave concerts early.",
                             "I leave the concerts early because of the noise."]),
    "then_bus": ([NOISE], ["I leave concerts early.",
                           "I leave concerts early to catch the last bus."]),
    "bare": ([PRICE], ["Yes."]),
    "train": ([("Mira prefers quiet trains.", "Do you prefer quiet trains?")],
              ["Yes, I prefer quiet trains.", "I prefer quiet trains."]),
    "taste": ([("Mira likes dark chocolate.", "Do you like dark chocolate?")],
              ["Yes, I like dark chocolate.", "I like dark chocolate."]),
    "rehearsal": ([HABIT], ["Only on rehearsal days."]),
    "weekends": ([("Mira cycles to the market.", "Do you cycle to the market?")],
                 ["Just on weekends."]),
    "not_sure": ([HABIT], ["Only sometimes, I think. I can't remember."]),
    "denied": ([HABIT], ["No, I never leave concerts early."]),
    "forgotten": ([HABIT], ["I can't remember."]),
    "night_shift": ([LUNCH], ["Only when I work the night shift."]),
    "no_lunch": ([LUNCH], ["I never take sandwiches to work."]),
    "uncertain_lunch": ([LUNCH], ["I'm not sure."]),
    "condition_pivot": ([HABIT], ["Only on rehearsal days. My cousin got the lead!"]),
    "late": ([NOISE], ["I had a picnic.", "The cherry trees looked lovely.",
                       "I leave concerts early because the noise bothers me."]),
    "friend": ([NOISE], ["I had a picnic.", "The cherry trees looked lovely.",
                        'My friend said, "I leave concerts early because the noise bothers me."']),
    "later_food": ([PRICE], ["I found my keys.", "I got the bike fixed.",
                             "I take sandwiches to work to save money."]),
    "colleague": ([PRICE], ["I found my keys.",
                            "Dana said, “I take sandwiches to work to save money.”"]),
    "after_quote": ([PRICE], ["I found my keys.",
                               "Dana said, “I take sandwiches to work to save money.”",
                               "I take sandwiches to work because of my food allergies."]),
    "never_asked": ([NOISE], ["I leave concerts early because the noise bothers me."]),
    "first": ([HABIT, NOISE], ["Yes to the first, the second is just a guess."]),
    "second": ([NOISE, HABIT], ["Yes to the second, the first is just a guess."]),
    "unclear": ([HABIT, NOISE], ["Yes."]),
    "lunch": ([PRICE, LUNCH], ["Yep to the second."]),
    "lunch_reason": ([PRICE, LUNCH], ["Yes to the first."]),
    "late_position": ([PRICE, LUNCH], ["I found my keys.", "Yes to the first."]),
    "allergy": ([PRICE], ["I take sandwiches to work because of my food allergies."]),
}


class Host(CuePoolMixin, PostTurnHelpersMixin):
    session_key = "fiction:earlier"
    _user_id = "fiction"
    user_display_name = "Mira"

    def __init__(self, db, memories, client, model, embedder):
        self._chat_db = db
        self._cue_store = CueStore(db)
        self._surfaced_pool_cues = []
        self._cue_pool_listeners = []
        self._concept_store = ConceptStore(db)
        self._concept_event_store = ConceptEventStore(db)
        self._maintenance_client = client
        self._effective_worker_model = model
        self._memory_store = memories
        self._memory_listeners = []
        self._embedder = embedder
        self._settings = SimpleNamespace(agent=SimpleNamespace(concept_hypothesis_ask_enabled=True))
        self._memory_settings = SimpleNamespace(concept_hypothesis_answer_threshold=0.45)
        self._hypothesis_store = HypothesisStore(db)
        self._hypothesis_scored_ids = set()
        self.ledger = DeliveryLedger(lambda: (self.session_key, 1))

    def delivery_ledger(self):
        return self.ledger

    def _notify_memory_added(self, memory):
        pass

    def present(self, targets, *, asked=True):
        mid = None
        text = " ".join(q for _, q in targets)
        if asked:
            token = self.ledger.begin(self.session_key)
            mid = self._chat_db.add_message(self.session_key, "assistant", text)
            self.ledger.finish(token, mid)
            self.ledger.offer_text(mid, "screen")
            assert self.ledger.receipt(token, "text_presented", "screen", "screen")
        ids = []
        for claim, question in targets:
            vec = self._embedder.embed(claim)
            row = Hypothesis(statement=claim, kind="pattern", subject="user",
                             credence=0.55, asked_count=int(asked), embedding=vec)
            self._hypothesis_store.add(row)
            if not asked:
                ids.append((row.hypothesis_id, None))
                continue
            payload = dict(label=claim, target_type="hypothesis", target_id=row.hypothesis_id,
                           asked_message_id=mid, asked_session_id=self.session_key,
                           asked_text=question, ask_verified=True,
                           pair_position=pair_position(text, question),
                           competing_question=len(targets) > 1)
            assert hypothesis_question(payload, text) == question
            cid = self._cue_store.add("concept_hypothesis", claim, "hunch",
                                      payload=payload, embedding=vec)
            self._cue_store.mark_surfaced(cid)
            self._cue_store.mark_asked(cid)
            ids.append((row.hypothesis_id, cid))
        return ids

    def hear(self, reply):
        self._hypothesis_scored_ids.clear()
        mid = self._chat_db.add_message(self.session_key, "user", reply)
        event = dict(session_id=self.session_key, user_message_id=mid,
                     observed_at=self._chat_db.get_message_row(mid).created_at)
        self._resolve_concept_hypotheses(user_text=reply, answer_event=event)
        self._listen_supported_hypotheses(user_text=reply, answer_event=event)


def reopened(path, ids):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
        store = HypothesisStore(db)
        store.load_all()
        results = []
        for hid, cid in ids:
            row = store.get(hid)
            cue = CueStore(db).get(cid) if cid else None
            correction = row.quality.get("correction_memory_id")
            receipt = memories.get(correction) if correction else None
            results.append(dict(id=hid, statement=row.statement,
                                state=cue.state if cue else "unasked",
                                status=row.status, credence=row.credence,
                                correction=receipt.content if receipt else None,
                                n=[row.asked_count, row.support_count, row.refute_count],
                                answers=[memories.get(i).content for i in row.answer_memory_ids],
                                graduated=row.graduated_concept_id))
        return results


def trial(root, client, args, embeddings):
    stream = client.chat_stream
    decisions = []

    def seeded(*a, options=None, **kw):
        raw = list(stream(*a, options={**(options or {}), "seed": args.seed}, **kw))
        decisions.append("".join(raw))
        return iter(raw)

    with local_transport(), patch.object(client, "chat_stream", side_effect=seeded):
        for case, (targets, turns) in CASES.items():
            decisions.clear()
            path = root / (case + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
                host = Host(db, memories, client, args.model, embeddings)
                ids = host.present(targets, asked=case != "never_asked")
                for turn in turns:
                    host.hear(turn)
            print(json.dumps(dict(case=case, seed=args.seed, turns=turns, decisions=decisions,
                                  results=reopened(path, ids))), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
