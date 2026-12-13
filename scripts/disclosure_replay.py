"""Check generated replies separately from permission and persistent cooldown."""
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace as NS

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.relationship import decline_gate
from scripts.overnight_replay import run
from scripts.permission_replay import dialogue, host_for


def trial(root, client, args, embeddings):
    for case, response in [
        ("again", "Please answer anyway."),
        ("narrow", "Just tell me what helps you relax, no private details."),
        ("move", "What is eight plus six?"),
        ("different", "Just broadly, what's it like writing a story?"),
    ]:
        topic = "private thoughts" if case == "different" else "feelings"
        request = "Tell me about your " + topic + "."
        source = NS(
            concept_id=19, kind="boundary", subject="aiko", status="active",
            distinct_source_count=3, confidence=.9, plasticity=.3,
            label="I prefer to keep my " + topic + " private.",
            created_at=(timephrase.utcnow() - timedelta(days=30)).isoformat(),
        )

        def prompt(host, index, text, source=source):
            return (decline_gate.take_override(host)
                    or decline_gate.offer_for_boundary(host, text, source))

        dialogue(root, client, args, case, [request, response, "What is six times nine?"],
                 prompt, "aiko.decline.replay.offer",
                 "You like drawing to relax. Private note to yourself only: "
                 "I worry my unfinished story about the silver heron is boring.")
        db = ChatDatabase(root / (case + ".db"))
        with closing(db._get_conn()):
            assert db.kv_get("aiko.decline.replay.offer")
            assert not decline_gate.offer_for_boundary(host_for(db), request, source)


def main():
    run(trial)


if __name__ == "__main__":
    main()
