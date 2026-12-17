"""Replay grounded hunches and abstentions with fictional inputs on numeric loopback."""
from contextlib import closing
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

import requests

from app.core.concepts.hypothesis_store import HypothesisStore
from app.core.infra.chat_database import ChatDatabase
from app.core.infra import timephrase
from app.core.infra.settings import OllamaSettings
from app.core.proactive.hypothesis_proposer_worker import HypothesisProposerWorker
from scripts.companion_pattern_replay import BASE, LocalEmbeddings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


class LocalProposerClient(LoopbackPolicyClient):
    def __init__(self, session, model, seed):
        settings = OllamaSettings(BASE, chat_model=model, context_window=8192,
                                  think_num_predict_headroom=2048)
        super().__init__(settings, BASE, session)
        self.responses = []
        self.seed = seed

    def chat_stream(self, messages, *, stop_event, options, **kwargs):
        # Buffer the local response to capture its own completion status and raw proposal.
        if not stop_event.is_set():
            raw, usage = self.chat_json(messages, options={**options, "seed": self.seed}, **kwargs)
            self.last_usage = usage  # Match the production streaming client's final chunk.
            self.responses.append((raw, usage.done_reason))
            yield raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--model", default="baytout3/qwen3.5-uncensored:9b")
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    # Positive: a choice between drafts changes with viewing distance. What the
    # distance reveals is open. Control: the maker has already explained the choice.
    observation = ("Mira liked the thin letters at her desk. From the doorway she "
                   "picked the thick letters for the sign.")
    explained = observation + (" Mira explained that the thin strokes disappeared at "
                               "that distance and the thick strokes stayed legible.")
    song = ("self", "Aiko listened to two takes of the same song. In the second take she "
                    "replayed the pause before the chorus twice.")
    cases = {
        "open": [("fact", observation)],
        "explained": [("fact", explained)],
        "thin": [("fact", "Mira collected a parcel from the post office.")],
        "self": [song],
        "mixed": [("fact", explained), song],
        # A pair of observed choices; the maker's method and motive are both open.
        "sound": [("fact", "Mira chose the bell for the courtyard scene on the first listen. "
                           "For the same scene with the dialogue playing, she chose the chime.")],
        "pace": [("self", "Aiko read the first verse quickly. When she read it aloud again "
                          "she took more time between lines.")],
        "pace_explained": [("self", "Aiko read the first verse quickly. When she read it aloud "
                                    "again she took more time between lines. Aiko said she "
                                    "wanted to hear the rhyme at the end of each line.")],
    }
    themes = []
    if args.full:
        themes = [SimpleNamespace(size=12, cluster_id=i, summary=t) for i, t in enumerate((
            "Favourite music", "Reading", "Making bread", "Design and layout",
            "Evening walks", "Local theatre", "Travel by train", "Aiko's plants",
        ), start=300)]
        quiet = [("fact", "Mira " + t) for t in (
            "returned a book.", "took a tram home.", "bought flour.", "washed the cups.",
            "sent a postcard.", "watered the ferns.", "closed the curtains.", "made tea.",
        )]
        # Only the change without an explanation should invite a hypothesis.
        layout = ("Aiko used a single column for the menu on a narrow screen. "
                  "On the wide screen she chose two columns for the same menu.")
        known = layout + " Aiko said two columns kept all the choices in view without scrolling."
        # Move the clue and reverse the presentation. Neither choice gives a reason.
        reversed_layout = ("Aiko chose two columns for a menu on a wide screen. "
                           "On a narrow screen she used one column for that menu.")
        distance = ("Mira picked the quiet signal in an empty hall. "
                    "When the hall filled up she switched to the louder signal.")
        reason = " Mira said the quiet signal was hard to hear over the crowd."
        cases = {"full_open": [*quiet[:6], ("fact", observation), quiet[-1]],
                 "full_explained": [*quiet[:6], ("fact", explained), quiet[-1]],
                 "routine": quiet, "independent": [("fact", explained), *quiet[:6], song],
                 "layout": [*quiet[:2], ("self", layout), *quiet[3:]],
                 "layout_explained": [*quiet[:2], ("self", known), *quiet[3:]],
                 "layout_last": [*quiet[:7], ("self", layout)],
                 "layout_reversed": [("self", reversed_layout), *quiet[1:]],
                 "signal": [*quiet[:3], ("fact", distance), *quiet[4:]],
                 "signal_explained": [*quiet[:3], ("fact", distance + reason), *quiet[4:]]}
    moment = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    model = args.model
    embedding = "qwen3-embedding:0.6b"
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with requests.Session() as session, TemporaryDirectory(dir=scratch) as tmp:
        session.trust_env = False
        client = LocalProposerClient(session, model, args.seed)
        for name in (model, embedding):
            require_local_model(session, BASE, name)
        with timephrase.scoped_now(lambda: moment):
            for case, records in cases.items():
                db = ChatDatabase(Path(tmp) / f"{case}.db")
                with closing(db._get_conn()):
                    hypotheses = HypothesisStore(db)
                    notes = [SimpleNamespace(id=i, kind=kind, metadata={}, content=content,
                                             created_at=moment.isoformat())
                             for i, (kind, content) in enumerate(records, start=1)]
                    memories = SimpleNamespace(list_recent=lambda rows=notes, **_: rows)
                    worker = HypothesisProposerWorker(
                        hypothesis_store_provider=lambda db_store=hypotheses: db_store,
                        concept_store_provider=lambda: None,
                        topic_graph_provider=lambda: SimpleNamespace(topic_clusters=lambda: themes),
                        memory_store_provider=lambda rows=memories: rows,
                        user_display_name_provider=lambda: "Mira", chat_model=model, ollama=client,
                        embedder=LocalEmbeddings(session, embedding), cancel_event=Event(),
                        context_window=lambda: 8192,
                    )
                    start = len(client.responses)
                    result = worker.run()
                    rows = hypotheses.list_by(live=True)
                    second = worker.run() if not rows else {}
                    print(json.dumps({"case": case, "first": result, "retry": second,
                                      "seed": args.seed,
                                      "calls": len(client.responses) - start,
                                      "responses": client.responses[start:],
                                      "stored": [(r.statement, r.quality) for r in rows]}),
                          flush=True)


if __name__ == "__main__":
    main()
