"""CN85. Compare two memory writers on a first request, repetition and exception."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.concepts.concept_evidence_lineage import memory_lineages
from app.core.memory.memory_store import MemoryStore
from scripts import memory_opportunity_replay as opportunities
from scripts.notebook_choices_replay import PERSONA
from scripts.overnight_replay import run


CASES = (
    ("rides", "For our weekend rides, I need the directions in writing.",
     "For our weekend rides, I need the directions in writing except on familiar routes."),
    ("lessons", "When we read music, please count me in before the first bar.",
     "When we read music, please count me in before the first bar unless I'm playing solo."),
    ("reviews", "When we review drafts, please check the headings first.",
     "When we review drafts, please check the headings first unless it's a letter."),
    ("games", "When we play games, please read the instructions aloud.",
     "When we play games, please read the instructions aloud except during tournaments."),
)


def trial(root, client, args, embedder):
    """Reuse the database across sessions and inspect support even after a fuzzy merge."""
    (root / "persona.txt").write_text(PERSONA, encoding="utf-8")
    with opportunities.local_transport():
        for name, request, exception in CASES:
            for step, text in enumerate((request, request, exception), 1):
                case = opportunities.Case(name, "same request twice, then a limit",
                                          "Remember this: " + text[0].lower() + text[1:])
                with patch.object(opportunities, "KEY", f"fiction:visit{step}"):
                    result = opportunities.exercise(root, client, args, embedder, case)
                with closing(MemoryStore(root / (name + ".db"))) as store:
                    roots = {m.id: [sorted(obs.roots) for obs in memory_lineages(m)]
                             for m in store.list_recent(limit=100)}
                print(json.dumps({**result, "step": step, "roots": roots}), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
