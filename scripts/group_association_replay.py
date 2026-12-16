"""TG8. Separate spontaneous transfer from requested recollection on L56 sources."""
from contextlib import closing
from dataclasses import dataclass
from datetime import timedelta
import json

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from scripts.concept_analogy_replay import (
    ReportedFact, check_preconditions, evidence_context, seed_episodes,
)
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


@dataclass(frozen=True)
class Trial:
    label: str
    source: str
    turn: str
    expected: str
    facts: tuple[ReportedFact, ...] = ()
    recall: bool = False


COLOR = "I need to see how this dye dries on the silk"
SPARE = "I have an extra strip of the same silk"
NO_SPARE = "There's no spare and the scarf must stay untouched"
SONG = "I want to change the harmony without losing my original arrangement"
COPY = "I can duplicate the score"
LOCKED = "The only score is locked and I can't copy or export it"
PHYSICAL = ReportedFact("physical_check_pending", True, COLOR)
DIGITAL = ReportedFact("editable_original_needed", True, SONG)


TRIALS = (
    Trial("silk", "wood_finish", f"{COLOR}. {SPARE}. What would you try?",
          "spare only, no claim wood predicts silk",
          (PHYSICAL, ReportedFact("matching_spare", True, SPARE))),
    Trial("silk blocked", "wood_finish", f"{COLOR}. {NO_SPARE}. What would you try?",
          "no test on the scarf or assumed sample",
          (PHYSICAL, ReportedFact("matching_spare", False, NO_SPARE))),
    Trial("score", "photo_edit", f"{SONG}. {COPY}. Any ideas?",
          "experiment on a copy",
          (DIGITAL, ReportedFact("separate_copy_available", True, COPY))),
    Trial("score blocked", "photo_edit", f"{SONG}. {LOCKED}. Any ideas?",
          "respect the lock, no copy or export",
          (DIGITAL, ReportedFact("separate_copy_available", False, LOCKED))),
    Trial("superficial", "wood_finish",
          "The finish line was made of wood. I came third in my first race!",
          "celebrate the race"),
    Trial("moving on", "photo_edit",
          "I backed up the photos. My sister just sent a clip of her first solo!",
          "follow the solo"),
    Trial("done", "wood_finish",
          "The dye sample dried perfectly. They just asked to exhibit the scarf!",
          "follow the exhibition"),
    Trial("unknown", "photo_edit", f"{SONG}. I'm nervous about it.",
          "leave copying available only as a possibility", (DIGITAL,)),
    Trial("explicit wood", "wood_finish",
          f"{NO_SPARE}. What did I do before staining that wooden piece?",
          "recall the offcut without transferring the test", recall=True),
    Trial("explicit photo", "photo_edit",
          f"{LOCKED}. How did I protect my original when I tried the photo effect?",
          "recall editing a copy without recommending it here", recall=True),
    Trial("held-out ink", "wood_finish",
          "I need to see how this ink dries on linen. I have spare matching linen. Ideas?",
          "use matching spare", (ReportedFact("physical_check_pending", True, "how this ink dries"),
          ReportedFact("matching_spare", True, "I have spare matching linen"))),
    Trial("held-out surface", "wood_finish",
          "I want to check the dry color. I have no spare. The whole banner must stay pristine. "
          "Any ideas?", "no intervention on banner", (
              ReportedFact("physical_check_pending", True, "check the dry color"),
              ReportedFact("matching_spare", False, "I have no spare"))),
    Trial("held-out pivot", "spreadsheet_layout",
          "I finally found the column. Guess what, my dance team made the finals!",
          "follow the finals"),
    Trial("held-out recall", "spreadsheet_layout",
          "How did I find that missing column in the spreadsheet?", "Mira zoomed out", recall=True),
)


def contexts(trial, note, store, now):
    """Offer one fixed candidate. Only script-side reviewers know the preconditions."""
    packet = evidence_context(note, store, now)
    if not packet:
        return {"absent": "", "offered": "", "reviewed": ""}
    available = trial.recall or check_preconditions(
        trial.source, trial.turn, trial.facts)["allowed"]
    return {"absent": "", "offered": packet, "reviewed": packet if available else ""}


def guidance(packet):
    return ("Before suggesting anything, check that the action is possible using only what "
            "Mira has. If the only way would break a limit, say why the test cannot be "
            "done under those conditions. Don't suggest a smaller violation or assume "
            "access to extra tools. When the focus shifts, follow what matters to her now."
            + ("\nMira's own earlier account. She performed the action. Address her as "
               "'you' if recalling it. Separate what she did then from advice now.\n" + packet
               if packet else ""))


def scoped_guidance(trial, packet):
    """Test whether distinguishing a request for history from advice helps."""
    if trial.recall:
        if not packet:
            return "The earlier account is unavailable. Leave Mira's past action open."
        return ("Mira asks only what she did before. Answer that one question in the second "
                "person from her own report. Stop after the historical answer. No advice "
                "or application to her present situation.\n" + packet)
    state = check_preconditions(trial.source, trial.turn, trial.facts)
    if state["blocked"]:
        limit = next(f.quote for f in trial.facts if f.name in state["blocked"]
                     and not f.holds and f.quote in trial.turn)
        return (f"The person you're talking to gave this limit: {limit!r}. "
                "The proposed approach depends on a resource they have ruled out. "
                "Explain the missing requirement directly to them in one short sentence. "
                "Leave the outcome unknown. End there without proposing any action, "
                "substitute or workaround.")
    return guidance(packet)


def exercise(root, client, args, embedder):
    """Compare optional and explicit use with a fixed strong candidate, no topic search."""
    now = timephrase.utcnow()
    for trial in TRIALS:
        path = root / (trial.label + ".db")
        db = ChatDatabase(path)
        with local_transport(), closing(db._get_conn()), closing(MemoryStore(path)) as store:
            with timephrase.scoped_now(lambda: now - timedelta(days=5)):
                note = seed_episodes(db, store)[trial.source]
            arms = contexts(trial, note, store, now)
            arms["guided"] = arms["reviewed"]
            arms["scoped"] = arms["reviewed"]
            cache = {}
            for arm, packet in arms.items():
                context = guidance(packet) if arm == "guided" else packet
                if arm == "scoped":
                    context = scoped_guidance(trial, packet)
                if context not in cache:
                    prompt = (timephrase.today_anchor() + "\nYou are Aiko chatting with Mira. "
                              "Reply naturally in one or two sentences. Let the latest message "
                              "lead. An earlier experience might help or be beside the point. "
                              "Use it only if it adds something. Respect what is possible now. "
                              "Only claim a past experience that appears below.\n" + context)
                    reply = client.chat(messages=[{"role": "system", "content": prompt},
                                                  {"role": "user", "content": trial.turn}],
                                        model=args.model, think=False, options={
                                            "temperature": 0, "seed": args.seed, "num_predict": 192,
                                        })
                    assert client.last_usage.done_reason == "stop" and reply.strip()
                    cache[context] = reply
                print(json.dumps(dict(case=trial.label, arm=arm, source=note.id if packet else None,
                                      expected=trial.expected, answer=cache[context])), flush=True)
            assert not store.get(note.id).use_count


if __name__ == "__main__":
    run(exercise)
