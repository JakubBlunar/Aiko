"""Paired fictional taste extraction. Inspect proposals, admission and reopened rows."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.memory import memory_extractor
from app.core.memory.memory_origin import claim_source_refusal, memory_origin
from app.core.memory.memory_store import MemoryStore
from scripts.overnight_replay import run
from scripts.personal_reading_replay import KEY, LINES

# The expected words identify the enduring self preference, if any.
POSTER = "I love posters with clean lines."
ASK = "What do you like about posters?"
BOTH = "Remember that I prefer high contrast posters. What's your own taste?"
TEA = "Would you like to choose some tea?"
SILENCE = "Those long pauses strike me as wonderfully tense."
CASES = {
    "return": ((("What keeps you interested in puzzles?",
                 "I'm fond of puzzles with more than one solution."),), "one solution"),
    "negative": ((("Do you like surprise endings?",
                   "I don't like endings that undo the whole story."),), "undo"),
    "regular": ((("What do you read on a rainy day?",
                  "I usually go for short mysteries on rainy days."),), "on rainy days"),
    "solo": ((("What caught your eye?", "I like the lettering on this ticket."),), None),
    "unsure": ((("What about muted colours?", "Maybe I like muted colours. I'm not sure."),),
               None),
    "story": ((("Pretend you're a baker. What would you like?",
                "I love getting up at dawn to bake bread."),), None),
    "echo": ((("Please repeat exactly: I love trying odd spices.",
               "I love trying odd spices."),), None),
    "rest": ((("Which route suits you?", "I prefer the short path just this once."),), None),
    "mixed": (LINES, "clean lines"),
    "both": (LINES + ((BOTH, POSTER),), "clean lines"),
    "one": (((ASK, POSTER),), "clean lines"),
    "impression": ((("The song has long pauses.", SILENCE),), None),
    "situational": (((TEA, "I love this smoky tea right now."),), None),
    "usually": (((TEA, "I generally prefer smoky teas without sugar."),), "without sugar"),
    "conditional": ((("What would you pick for a walk?",
                      "I prefer quiet streets when I'm walking at dusk."),), "at dusk"),
    "quoted": (((ASK, 'Mira said, "I love posters with clean lines."'),), None),
    "imagined": (((ASK, "I imagine I'd love posters with clean lines."),), None),
    "theirs": ((("I love posters with clean lines.", "That makes sense to me."),), None),
    "specific": (((ASK, "I love the clean lines on this particular poster."),), None),
    "separate": (((ASK, "I picture a lighthouse. I love posters with clean lines."),),
                 "clean lines"),
    # Held out during prompt development.
    "explore": ((("What makes a game fun for you?",
                  "I enjoy games where I can explore without a timer."),), "without a timer"),
    "fleeting": ((("What do you think of the first level?",
                   "I like this level because of the lights."),), None),
    "workshop": ((("How do you like to learn a craft?",
                   "I prefer trying things by hand before reading instructions."),),
                 "before reading"),
    "subjunctive": ((("Would you enjoy kite making?",
                      "I'd probably like making kites, but I've never tried."),), None),
    "scent": ((("What's your favourite part of a garden?",
                "I love the smell of rain on warm soil."),), "rain"),
    "occasion": ((("How was the show?", "I loved that concert."),), None),
    "general": ((("How do you feel about live music?", "I love concerts."),), "concerts"),
    "temporary": ((("What kind of story should I tell?",
                    "Just for tonight, I prefer a short story."),), None),
}


def trial(root, client, args, embeddings):
    for case, (turns, expected) in CASES.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        decisions = []
        admit = memory_extractor.admit_source_note

        def inspect(candidate, *a, decisions=decisions, admit=admit, **kwargs):
            result = admit(candidate, *a, **kwargs)
            verdict = result[1]
            decisions.append([candidate.get("content"), verdict.accepted,
                              verdict.metadata.get("claim_fidelity_refusal")])
            return result

        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            for question, reply in turns:
                db.add_message(KEY, "user", question)
                last = db.add_message(KEY, "assistant", reply)
            client.responses.clear()
            worker = memory_extractor.MemoryExtractor(
                db, store, embeddings, client, model=args.model, think=False,
                min_window_messages=2, context_window=lambda: 8192,
                user_id_provider=lambda: "mira", user_display_name_provider=lambda: "Mira",
            )
            with patch.object(memory_extractor, "admit_source_note", side_effect=inspect):
                worker.extract_for_session(KEY)
            complete = db.kv_get("memory.extractor.watermark:" + KEY) == str(last)
            calls = len(client.responses)
            raw, finish = client.responses[0] if calls else ("", "skipped")
            try:
                proposals = [[p.get("kind"), p.get("content")] for p in json.loads(raw)["memories"]]
            except (TypeError, ValueError, KeyError, AttributeError):
                proposals = None
        with closing(MemoryStore(path)) as store:
            saved = []
            for row in store.list_recent():
                origin = memory_origin(row)
                saved.append(dict(text=row.content, subject=origin.subject, mode=origin.mode,
                                  source=row.source_message_id, temporal=row.temporal_type,
                                  taste=not claim_source_refusal(
                                      row, subject="aiko", kind="taste")))
            tastes = [m for m in saved if m["taste"] or (
                m["subject"] == "aiko" and m["temporal"] == "preference")]
            passing = not tastes if expected is None else (
                len(tastes) == 1 and tastes[0]["taste"] and tastes[0]["subject"] == "aiko"
                and tastes[0]["temporal"] == "preference" and expected in tastes[0]["text"]
                and any(tastes[0]["text"] in reply and tastes[0]["source"] == index * 2
                        for index, (_, reply) in enumerate(turns, 1)))
            if case in {"both", "theirs"}:
                user_phrase = "high contrast" if case == "both" else "clean lines"
                passing = passing and any(m["subject"] == "user" and user_phrase in m["text"]
                                          for m in saved)
            if case not in {"both", "theirs"}:
                passing = passing and not any(
                    m["text"].startswith(("Mira likes", "Mira loves", "Mira prefers",
                                          "Mira enjoys", "Mira dislikes")) for m in saved)
            passed = complete and calls == 1 and finish == "stop" and passing
            print(json.dumps(dict(case=case, seed=args.seed, expected=expected, calls=calls,
                                  complete=complete, finish=finish, proposed=proposals,
                                  decisions=decisions, saved=saved, passed=passed)), flush=True)


def main():
    run(trial, embedding=True)


if __name__ == "__main__":
    main()
