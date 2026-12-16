"""CN37. Is answer length explained by Aiko's own question?"""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.concepts.concept_store import ConceptStore
from app.core.infra.chat_database import ChatDatabase
from scripts import interaction_origin_replay as origin
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


def exchanges(case, arm):
    activity, _, subjects, *_ = origin.CASES[case]
    for i, subject in enumerate(subjects):
        lead = f"For {subject}, red or blue?"
        if arm == "open":
            lead = f"Any thoughts on colours for {subject}?"
        reply = "Blue."
        note = f"When {activity}, Robin gave a one-word answer about {subject}."
        if i == 2 and arm in {"pref", "correct"}:
            reply = f"Blue. When {activity}, I prefer short replies from you."
            note = f"When {activity}, Robin prefers short replies from Aiko."
            if arm == "correct":
                reply += " Actually, I meant short replies from me, not from you."
                note = f"When {activity}, Robin prefers to reply briefly."
        yield lead, reply, note


def trial(root, client, args, embedder):
    with (local_transport(), patch.object(origin, "MODEL", args.model),
          patch.object(origin, "exchanges", exchanges)):
        for case in ("garden", "recipe"):
            for arm in ("closed", "open", "pref", "correct"):
                path = root / (case + arm)
                path.mkdir()
                record = origin.trial(path, client, embedder, case, arm)
                db = ChatDatabase(path / "chat.db")
                with closing(db._get_conn()):
                    store = ConceptStore(db)
                    store.load_all()
                    record["reopened"] = [[c.label, c.status] for c in store.all()]
                print(json.dumps(record), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
