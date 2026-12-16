"""CN58. Returning to a greeting, a practical question or an unfolding story."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from scripts.event_invitation_replay import Host, respond
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


class Return(Host):
    def _last_assistant_gap_info(self):
        return 4 * 86400, "four-days-ago"

    def relationship_stage_now(self):
        return "close"


def cases():
    for name, line in (
        ("urgent", "Quick, how many minutes from 3:40 to 4:15? Just the number."),
        ("help", "Quick, how do I undo the last change in a text editor on Windows?"),
        ("warm", "Hey, I missed you. Come here!"),
        ("greeting", "Hi there, good to see you!"),
        ("story", "And then the little dog turned up in the front row of the theatre!"),
        ("reveal", "Guess who got a standing ovation at the end of the concert!"),
    ):
        yield name, line


def probe(root, client, args, embedder, name, line):
    db = ChatDatabase(root / (name + ".db"))
    with closing(db._get_conn()):
        host = Return(db, None)
        turns = respond(root, client, args, host, [line, "Thanks."],
                        reconnection=host._render_reconnection_block)
        return dict(case=name, seed=args.seed, turns=turns)


def trial(root, client, args, embedder):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    stream = client.chat_stream

    def seeded(messages, options=None, **kwargs):
        return stream(messages, {**(options or {}), "seed": args.seed}, **kwargs)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case in cases():
            print(json.dumps(probe(root, client, args, embedder, *case)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
