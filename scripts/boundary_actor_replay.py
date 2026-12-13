"""Check user boundaries against fictional dialogue through normal synthesis."""
from contextlib import closing
import json
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from app.core.concepts.concept_store import ConceptStore
from app.core.concepts.concept_synthesis_worker import ConceptSynthesisWorker
from app.core.concepts.proposers.boundary_user import SPEC
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.hypothesis_proposal_replay import LocalProposerClient
from scripts.overnight_replay import run


CASES = {
    "recurring": ("sort and seal", [
        ("Every time we pack orders, please sort the cards and seal the envelopes.",
         "Mira asks Aiko to sort the cards and seal the envelopes when packing orders.")]),
    "one_off": ("no standing guide", [
        ("Just this once, please sort the cards and seal the envelopes.",
         "Mira asks Aiko to sort the cards and seal the envelopes when packing orders.")]),
    "mixed": ("hold only", [
        ("When we frame prints, please hold the board still. I tighten the clamp myself.",
         "Mira asks Aiko to hold the board still and tighten the clamp when framing prints.")]),
    "direct": ("hold and tighten", [
        ("When we frame prints, please hold the board still and tighten the clamp.",
         "Mira asks Aiko to hold the board still and tighten the clamp when framing prints.")]),
    "scope": ("soft voice only on recordings", [
        ("When we record stories, please speak softly.",
         "Mira prefers soft speech in recordings."),
        ("For live readings, please announce the chapter title.",
         "Mira prefers soft speech for chapter announcements during live readings.")]),
    "withdrawn": ("announce titles, no longer whisper", [
        ("Whenever we read aloud, please announce the chapter title.",
         "Mira prefers chapter announcements when reading aloud."),
        ("During readings please whisper.", "Mira prefers whispering at readings."),
        ("I withdraw the whisper request. Please keep announcing the chapter title.",
         "Mira withdrew the request to whisper but kept chapter announcements.")]),
}


def trial(root, client, args, embeddings):
    """The linked requests outrank even a confident but incorrect summary."""
    model = args.model
    local = LocalProposerClient(client._session, model, args.seed)
    for case, (expected, pairs) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as memories:
            for words, note in pairs:
                mid = db.add_message("mira:club", "user", words)
                evidence = [{"message_id": mid, "quote": words}]
                memories.add(note, "self_tagged", embeddings.embed(note),
                             source_session="mira:club",
                             source_message_id=mid, skip_dedupe=True,
                             metadata={"admission": {"evidence": evidence}})
            concepts = ConceptStore(db)
            worker = ConceptSynthesisWorker(
                concept_store=concepts, topic_graph=SimpleNamespace(topic_clusters=lambda: []),
                memory_store=memories, embedder=embeddings, ollama=local, chat_model=model,
                agent_settings=SimpleNamespace(concepts_enabled=True), cancel_event=Event(),
                memory_settings=SimpleNamespace(concept_synthesis_max_tokens=1024),
                kv_get=db.kv_get, kv_set=db.kv_set, user_display_name_provider=lambda: "Mira",
                assistant_display_name_provider=lambda: "Aiko", user_id_provider=lambda: "mira",
            )
            with patch("app.core.concepts.concept_synthesis_worker.CONCEPT_PROPOSERS", (SPEC,)):
                stats = worker.run(force=True)
            print(json.dumps({"case": case, "seed": args.seed, "expected": expected,
                              "stored": [(c.label, c.rationale) for c in concepts.all()],
                              "responses": local.responses,
                              "refused": stats.get("source_policy_refusals")}), flush=True)
            local.responses.clear()


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
