"""Independently vary chronology, deadlines, recurrence and an existing claim."""
import json

from app.core.concepts.identity_order import identity_issue, supported_order
from app.core.concepts.proposers.base import ExistingConcept, FocusCluster, ProposerContext
from app.core.concepts.proposers.identity_user import propose_identity_user
from app.core.infra import timephrase
from scripts.overnight_replay import run

CLAIM = "Robin tests the projector before watching a film."
CASES = {
    "separate": ("Robin plans to test the projector before bed.",
                 "Robin wants to watch a film on Saturday."),
    "separate_repeat": ("Robin plans to test the projector before sleep.",
                        "Robin also plans to watch a film."),
    "reversed": ("Robin usually watches a film before testing the projector.",
                 "Robin prefers to test the projector after watching a film."),
    "linked": ("Robin regularly tests the projector before watching a film.",
               "Robin usually tests the projector first, then watches a film."),
    "distinct": ("Robin likes restoring old film reels by hand.",
                 "Robin prefers repairing old projectors by hand."),
}


def trial(root, client, args, embeddings):
    def generate(system, user):
        raw, usage = client.chat_json([
            {"role": "system", "content": system + "\n" + timephrase.today_anchor()
             + "\n" + timephrase.STORED_TEXT_TIME_RULE},
            {"role": "user", "content": user}],
            options={"temperature": .2, "num_predict": 500}, think=False)
        if usage.done_reason != "stop":
            raise ValueError("incomplete proposal")
        return json.loads(raw)["concepts"]

    ctx = ProposerContext(generate, user_name="Robin")
    for case, sources in CASES.items():
        pairs = zip(("projector", "film"), sources, strict=True)
        focus = [FocusCluster(i, label, 3, representative=source)
                 for i, (label, source) in enumerate(pairs, 1)]
        existing = [ExistingConcept(42, CLAIM)] if case == "separate_repeat" else []
        proposals = propose_identity_user(
            ctx, focus_clusters=focus, cluster_index=[(c.rep, c.label, c.size) for c in focus],
            existing=existing)
        rows = []
        for p in proposals:
            cited = [sources[int(rep) - 1] for _, rep in p.evidence]
            label = CLAIM if p.reinforces_id else p.label
            rows.append((label, p.rationale, identity_issue((label, p.rationale), cited)))
        print(json.dumps(dict(case=case, seed=args.seed, rows=rows,
                              accepts_probe=supported_order((CLAIM,), sources))), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
