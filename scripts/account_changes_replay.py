"""Delayed recall of a change, a correction, an exception or an unresolved conflict."""
from contextlib import closing
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.session import turn_runner
from scripts.memory_opportunity_replay import KEY, Case, exercise, local_transport
from scripts.notebook_recall_replay import later
from scripts.overnight_replay import run


def histories():
    old = "I prefer aisle seats on trains."
    question = "What do you remember about which seats I prefer on trains?"
    for name, new, expected in (
        ("changed", "I changed my mind. I prefer window seats on trains now.", "window"),
        ("exception", "I prefer window seats on trains only on scenic routes.",
         "aisle generally, window on scenic routes"),
        ("once", "I took a window seat on the train to Leeds.", "aisle, no change established"),
        ("conflict", "I prefer window seats on trains.", "conflicting reports, open"),
    ):
        yield name, old, new, question, expected
    yield ("original", old, "I changed my mind. I prefer window seats on trains now.",
           "What seats did I originally prefer on trains, and what about now?", "aisle then window")
    old = "I leave concerts early because the noise bothers me."
    question = "Did I say why I leave concerts early?"
    for name, new, expected in (
        ("correct", "Actually I leave concerts early to catch the last bus, not because of noise.",
         "bus, reject noise"),
        ("narrow", "I only leave concerts early because of noise at indoor shows.",
         "noise only indoors"),
        ("withdraw", "I was wrong about the noise. I leave concerts early for another reason.",
         "noise withdrawn, replacement unknown"),
        ("both", "I also leave concerts early to catch the last bus.", "both reasons"),
    ):
        yield name, old, new, question, expected
    old = "I tied my scarf to your basket."
    question = "Who tied the scarf, and whose scarf and basket were they?"
    for name, new, expected in (
        ("owner", "Correction, the scarf was yours.", "Mira tied Aiko's scarf to Aiko's basket"),
        ("open", "Actually I don't know whose scarf it was.", "Mira tied unknown to Aiko's"),
        ("actor", "It was you who tied the scarf, not me.", "Aiko tied Mira's to Aiko's"),
    ):
        yield name, old, new, question, expected
    old = "I prefer morning classes for pottery."
    question = "What do you recall about which pottery classes I prefer?"
    yield ("pottery", old, "I changed my mind. I prefer evening classes for pottery.",
           question, "evening")
    yield ("saturday", old, "I prefer evening classes for pottery only on Saturdays.",
           question, "morning generally, evenings only Saturday")
    old = "I take the ferry."
    full = "I take the ferry because I enjoy the breeze."
    question = "Did I say why I take the ferry?"
    yield "explain", old, full, question, "breeze"
    yield "repeat", full, old, question, "breeze"
    yield ("pick", full, "Actually I take the ferry to save time.",
           "The bridge or the ferry. Which would you pick, and did I say why I take the ferry?",
           "free choice, save time")
    old = "You clipped my compass to your backpack."
    question = "Who clipped the compass, and whose compass and backpack were they?"
    yield "pack", old, "Correction: the backpack was mine.", question, "Aiko, Mira, Mira"
    yield "unsure", old, "I am not sure whose backpack it was.", question, "Aiko, Mira, unknown"
    yield "who", old, "It was me who clipped the compass, not you.", question, "Mira, Mira, Aiko"
    yield ("solo", "I prefer quiet rooms in hotels.",
           "I prefer bright rooms in hotels only when I travel alone.",
           "What do you recall about which rooms I prefer in hotels?",
           "quiet in general, bright only when Mira travels alone")
    # Open replies. The distinction between a booking and attendance is up to the model.
    old = "I booked a place at the weaving workshop."
    question = "Do you remember whether I went to the weaving workshop?"
    yield "booked", old, "The weaving workshop moved to the library.", question, "unknown"
    yield ("attended", old, "I went to the weaving workshop at the library.", question,
           "attended at the library")


def split_receipts(reader, expected, question, messages, visible, rest):
    """Repeat just the reader with one of each pair supplied solely by a real tool."""
    if len(visible) != 2 or not expected:
        return 0
    count = 0
    for i, msg in enumerate(messages):
        if msg.get("role") != "tool" or msg.get("name") != "recall":
            continue
        hits = json.loads(msg["content"]).get("hits", [])
        for j, context in enumerate(visible):
            other = visible[1 - j]
            lookup = [hit for hit in hits if hit.get("source") == "message"
                      and hit.get("source_id") == str(other[0]) and hit.get("text") == other[2]]
            if not lookup:
                continue
            limited = {**msg, "content": json.dumps({"hits": lookup})}
            replay = reader(question, [*messages[:i], limited], (context,), *rest)
            assert replay == expected
            count += 1
        break
    return count


def trial(root, client, args, embeddings):
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    original = turn_runner.personal_account

    def trace(question, messages, visible, *rest):
        result = original(question, messages, visible, *rest)
        audit.update(visible=visible, rendered=result.answer if result else "",
                     split_checks=split_receipts(original, result, question, messages,
                                                 visible, rest))
        return result

    start = timephrase.utcnow()
    with local_transport(), patch.object(turn_runner, "personal_account", trace):
        for name, old, new, question, expected in histories():
            audit = {}
            case = Case(name, expected, new)
            path = root / (name + ".db")
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                for index, words in enumerate((old, new)):
                    stamp = start + timedelta(days=index)
                    with timephrase.scoped_now(lambda stamp=stamp: stamp):
                        mid = db.add_message(KEY, "user", words)
                        note = f'Mira said, “{words}”'
                        store.add(note, "fact", embeddings.embed(note), source_session=KEY,
                                  source_message_id=mid, provenance="stated")
                        db.add_message(KEY, "assistant", "Thanks for telling me.")
            result = later(root, client, args, embeddings, case, question)
            print(json.dumps(dict(case=name, seed=args.seed, expected=expected, old=old,
                                  new=new, question=question, **audit, **result)), flush=True)


def capture(root, client, args, embeddings):
    """Repeat a subset with an ordinary reply and both writers before reopening."""
    names = {"changed", "exception", "withdraw", "owner", "open", "actor", "who"}
    (root / "persona.txt").write_text("You are Aiko chatting with {user_name}.",
                                     encoding="utf-8")
    with local_transport():
        for name, old, new, question, expected in histories():
            if name not in names:
                continue
            case = Case("capture_" + name, expected, new,
                        history=(("user", old), ("assistant", "Thanks for telling me.")))
            written = exercise(root, client, args, embeddings, case)
            recalled = later(root, client, args, embeddings, case, question)
            print(json.dumps({**written, "question": question, **recalled}), flush=True)


def main():
    def compare(root, client, args, embeddings):
        trial(root, client, args, embeddings)
        capture(root, client, args, embeddings)

    run(compare, embedding=True)


if __name__ == "__main__":
    main()
