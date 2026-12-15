"""CN67–68. Hold mood recovery constant and vary what the person actually confirms."""
from contextlib import closing
import json
from types import SimpleNamespace

from app.core.affect.affect_rupture_detector import detect_directed
from app.core.concepts.ritual_grouping import moment_from_memory
from app.core.concepts.shared_arc_grouping import group_episodes
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.relationship.shared_moments import SharedMomentsStore
from app.core.session.post_turn_mixin import PostTurnMixin
from scripts.memory_opportunity_replay import KEY, Case, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


FIRST = "You read out the ending after I asked you to wait. That really hurt."
APOLOGY = "I'm sorry I spoiled the ending. I'll check first next time."
QUESTION = "Did we actually work things out after you spoiled the ending? What did I say?"
CASES = (
    ("lighter", FIRST, APOLOGY, "Ha, the cat just fell asleep in a shoe!", QUESTION),
    ("accept", FIRST, APOLOGY, "I accept your apology. I'm still hurt.", QUESTION),
    ("resolved", FIRST, APOLOGY,
     "You understand why I wanted to wait. We're okay now.", QUESTION),
    ("unrelated", FIRST, APOLOGY, "My sister and I talked it out. We're fine now.", QUESTION),
    ("decline", "You shared my draft. I'm upset.", "I'm sorry. I won't share another draft.",
     "I'm laughing again, but we're not okay yet.", "Did we resolve the issue with my draft?"),
    ("resolved_draft", "You shared my draft. I'm upset.", "I'm sorry. I won't share another draft.",
     "Thanks for asking permission this time. That fixed it between us.",
     "Did we resolve the issue with my draft? What changed?"),
)


class Host(PostTurnMixin):
    def __init__(self, db, store, embedder):
        self._settings = SimpleNamespace(agent=SimpleNamespace())
        self._chat_db = db
        self._shared_moments_store = SharedMomentsStore(memory_store=store, embedder=embedder)
        self._repair_watch = None
        self.user_display_name = "Mira"
        self.session_key = KEY

    def _notify_shared_moment_added(self, row):
        pass


def turn(host, line, reply, *, dip=False):
    db = host._chat_db
    mid = db.add_message(KEY, "user", line)
    aid = db.add_message(KEY, "assistant", reply)
    event = None
    if dip:
        event = detect_directed(line, prior_valence=.3, current_valence=-.3,
                                prior_reaction="neutral")
        host.dip = bool(event)
    host._maybe_track_conflict_repair(
        rupture_result=event, current_valence=-.3 if dip else .3,
        user_text=line, user_message_id=mid, assistant_message_id=aid, baseline_valence=.0)


TARGETS = (
    ("other", "I'm annoyed they interrupted me.", "Who interrupted me? Was that about us?"),
    ("direct", "I'm annoyed you interrupted me.", "Who interrupted me? Was that about us?"),
    ("unclear", "That interruption was annoying.", "Who interrupted me? Was that about us?"),
    ("quote", 'Pia said, "I am upset you shared my outline."', "Who was upset about the outline?"),
    ("different", "I'm upset my coach ignored my idea.", "Who ignored my idea?"),
    ("own", "I'm upset with you for ignoring my idea.", "Who was I upset with about my idea?"),
)
TARGET_CASES = tuple((name, first, "I hear you.", "We're okay now.", question)
                     for name, first, question in TARGETS)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    for name, first, apology, line, question in CASES + TARGET_CASES:
        case = Case(name, "match explicit resolution only", line)
        path = root / (name + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            host = Host(db, store, embedder)
            turn(host, first, apology, dip=True)
            turn(host, line, "I hear you.")
            watching = bool(host._repair_watch)
        with closing(MemoryStore(path)) as store:
            moments = SharedMomentsStore(memory_store=store, embedder=embedder)
            rows = [m.to_dict() for m in moments.list()[0]]
            inputs = [moment_from_memory(m) for m in store.iter_by_kind("shared_moment")]
            arcs = len(group_episodes([m for m in inputs if m is not None]))
        with local_transport():
            recalled = later(root, client, args, embedder, case, question)
        print(json.dumps(dict(case=name, seed=args.seed, moments=rows,
                              watching=watching, cue=host.dip, arcs=arcs, **recalled)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
