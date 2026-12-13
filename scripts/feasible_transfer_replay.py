"""L56. Inspect the final advice even when no analogy reached the reply."""
from contextlib import closing
import json

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts import concept_analogy_replay as comparison
from scripts.overnight_replay import run

TRIALS = {}
FACTS = {}
for craft, effect, material, object_name in (
    ("dye", "how this dye takes", "fabric", "scarf"),
    ("foil", "whether the foil sticks", "leather", "cover"),
):
    problem = (f"I need to check {effect} on this {material}. Only the exact same "
               f"{material} behaves the same. ")
    for possible in (True, False):
        name = craft + ("_allowed" if possible else "_blocked")
        resources = (f"I have a spare piece of that same {material} for testing." if possible
                     else f"I have no spare {material} and cannot get any. The {object_name} "
                     "must stay untouched. Even a hidden trial is forbidden.")
        TRIALS[name] = (problem + resources + " What could I do?", "pottery_studio",
                        "wood_finish" if possible else None)
        FACTS[name] = (comparison.ReportedFact("physical_check_pending", True, problem.strip()),
                       comparison.ReportedFact("matching_spare", possible, resources))


def trial(root, client, args, embeddings):
    def infer(system, prompt, schema):
        raw, _ = client.chat_json([
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ], json_schema=schema, think=False, options={"temperature": 0, "num_predict": 280})
        return json.loads(raw)

    path = root / "transfer.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        records = comparison.seed_episodes(db, store, held_out=True)
        for enforce in (False, True):
            results = comparison.replay(records, store, infer, held_out=True, require_fit=True,
                                        check_current=enforce, cases=TRIALS, facts=FACTS)
            for name, result in results.items():
                print(json.dumps(dict(case=name, enforced=enforce, model=args.model, seed=args.seed,
                                      calls=1 + len(result["arms"]), **result)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
