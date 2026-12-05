"""Replay shared-moment screening, extraction and persistence on fictional turns."""
from contextlib import ExitStack, closing
from types import SimpleNamespace

from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.relationship.shared_moment_extractor import MomentDetector
from app.core.relationship.shared_moments import SharedMomentsStore
from app.core.session.speaking_window_jobs_mixin import SpeakingWindowJobsMixin


CASES = (
    ("first", "We finished our first duet together! I'm proud of how we found the ending.",
     "That last chord was worth all the practice.", "neutral", True, True),
    ("resolved", "The quilt we designed won the village prize. I saved your little sketch.",
     "You kept that sketch! That means a lot to me.", "excited", True, True),
    ("proposed", "We could try our first duet together on Sunday.", "I'll check the music.",
     "neutral", False, False),
    ("repeated", "We played that duet together again.", "Page three, same as before.",
     "neutral", False, False),
    ("uncertain", "Maybe that was our first duet together?", "I don't recall either.",
     "neutral", False, False),
    ("reaction_only", "Can you check whether the shop opens at ten?", "I'll check.",
     "surprised", True, False),
)


def shared_first_replay(root, client, embeddings):
    results = {}
    for label, user, reply, reaction, review, save in CASES:
        path = root / f"{label}.db"
        db = ChatDatabase(path)
        with ExitStack() as stack:
            stack.enter_context(closing(db._get_conn()))
            memory = stack.enter_context(closing(MemoryStore(path)))
            moments = SharedMomentsStore(memory_store=memory, embedder=embeddings)
            host = SpeakingWindowJobsMixin()
            host.session_key = "replay:" + label
            db.add_message(host.session_key, "user", user)
            db.add_message(host.session_key, "assistant", reply)
            host._chat_db = db
            host._scheduler = SimpleNamespace(submit=lambda job: job.callable(None))
            host._moment_detector = detector = MomentDetector(
                ollama=SimpleNamespace(chat=lambda msgs, **kw: client.chat_json(
                    msgs, format_json=False, **kw)[0]), model=client._settings.chat_model,
                persist_callback=lambda candidate, store=moments, key=host.session_key: (
                    store.add_from_candidate(candidate, source_session=key) is not None),
                min_turn_gap=1, user_display_name_provider=lambda: "Robin",
            )
            detector.notify_user_turn()
            host._maybe_schedule_moment_llm_job(user_text=user, assistant_text=reply,
                raw_assistant_text=reply, resolved_reaction=reaction, milestone=None)
            rows = memory.iter_by_kind("shared_moment")
            stored = [(r.content, r.metadata.get("source_message_ids")) for r in rows]
            stats = detector.stats()
            if (stats["llm_scheduled"] != int(review) or stats["llm_persisted"] != len(stored)
                    or len(stored) != int(save)
                    or any(not ids for _, ids in stored)):
                raise AssertionError((label, stats, stored, client.responses[-1:]))
            if label == "first" and not all(s in stored[0][0].lower() for s in ("first", "duet")):
                raise AssertionError(("lost first occasion", stored))
            if label == "first" and "i'm proud" in stored[0][0].lower():
                raise AssertionError(("assigned Robin's pride to Aiko", stored))
            if label == "resolved" and "first" in stored[0][0].lower():
                raise AssertionError(("invented first occasion", stored))
            results[label] = {"calls": stats["llm_scheduled"], "stored": stored}
    return results
