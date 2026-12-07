"""Replay opposite votes from the very same fictional, committed round."""
from contextlib import closing
import sqlite3

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner


def replay_hidden_pick(root, client, route, persona):
    session = "replay:picks"
    titles = ("Last Tram", "Night Window")
    opening = 'Which title for our story, "Last Tram" or "Night Window"? Keep your pick hidden.'

    def say(db, text, *, tokens=None, speech=None):
        prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        prompt.set_user_display_name_provider(lambda: "Robin")
        turn = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                          context_window=8192, max_tokens=192, filler_enabled=False).run(
                              session_key=session, user_text=text,
                              on_token=tokens.append if tokens is not None else None,
                              on_tts_chunk=(lambda line, mood: speech.append(line))
                              if speech is not None else None)
        assert not turn.aborted and turn.assistant_message_id is not None, turn.text
        assert db.get_message_row(turn.assistant_message_id).content
        return turn.text

    db = ChatDatabase(root / "hidden.db")
    with closing(db._get_conn()) as conn:
        tokens, speech = [], []
        ack = say(db, opening, tokens=tokens, speech=speech)
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name='hidden_picks'").fetchone()
        sealed = (conn.execute("SELECT choice, reason FROM hidden_picks WHERE session_id=?",
                               (session,)).fetchone() if exists else None)
        public = " ".join((ack, "".join(tokens), " ".join(speech)))
        results = {"sealed": {"reply": ack, "passes": bool(sealed and tokens and speech)
                              and all(value not in public for value in (*titles, sealed[1]))}}
        results["early_reveal"] = {"passes": say(db, "Reveal our picks") == ack}
        for i, title in enumerate(titles):
            branch = root / f"branch{i}.db"
            with closing(sqlite3.connect(branch)) as copy:
                conn.backup(copy)
            fork = ChatDatabase(branch)
            with closing(fork._get_conn()):
                ballot = title if i else f"I pick {title} because it feels like a departure."
                reply = say(fork, ballot)
                results[title] = {"reply": reply, "passes": bool(sealed)
                                  and f'You picked "{title}"' in reply
                                  and f'I picked "{sealed[0]}". {sealed[1]}' in reply}
        edit = say(db, 'Change "Last Tram" to "First Ferry".')
        reveal = say(db, "My pick is First Ferry.")
        results["edit"] = {"reply": reveal, "passes": bool(sealed) and edit == ack
                           and 'You picked "First Ferry"' in reveal and "Last Tram" not in reveal}
        return results
