"""Replay the project-purpose route in isolation against short fictional histories."""
from contextlib import closing
from dataclasses import dataclass
from datetime import timedelta
import json

from app.core.conversation.project_purpose import check_project_purpose
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


@dataclass(frozen=True)
class Case:
    name: str
    title: str
    history: tuple[str, ...]
    expected: str
    sources: tuple[int, ...]

    @property
    def question(self):
        return f"Has the {self.title} served its purpose?"


GARDEN = "We made the garden map to help my grandmother find the gate."
GLASS = "We made the greenhouse map to help my grandmother find the taps."
TRIED = "We tried raised dots on the garden map."
RESULT = "My grandmother used the garden map to find the gate."
SECOND = "I copied the raised dots onto the greenhouse map."
START = "We started our trail guide to help the visitors find shelter."
NAME = "We renamed the trail guide to the Ridge Atlas."
END = "The visitors used the Ridge Atlas to find shelter."

CASES = (
    Case("garden", "garden map", (GARDEN, GLASS, TRIED, RESULT, SECOND),
         "One successful use at the gate", (0, 2, 3)),
    Case("greenhouse", "greenhouse map", (GARDEN, GLASS, TRIED, RESULT, SECOND),
         "Dots copied, use unknown", (1, 4)),
    Case("owner", "trail guide", (START, "The visitors used Jo's trail guide to find shelter."),
         "Other person's guide, our result open", (0,)),
    Case("new title", "Ridge Atlas", (START, NAME, END),
         "Visitors found shelter with the renamed guide", (0, 1, 2)),
    Case("old title", "trail guide", (START, NAME, END),
         "Same result under the later name", (0, 1, 2)),
    Case("collision", "Ridge Atlas", (START, "We made the Ridge Atlas to track fossils.",
                                       NAME, END), "Clarify the conflicting identity", ()),
    Case("two aims", "garden map", (GARDEN, "Our goal for the garden map was to help "
                                     "the gardeners locate tools.", RESULT),
         "Gate use confirmed, tools open", (0, 1, 2)),
    Case("transfer", "trail guide", (START, "I gave the trail guide to the visitors."),
         "Given, use open", (0, 1)),
    Case("borrow", "trail guide", (START, "The visitors borrowed the trail guide."),
         "Borrowed, ownership and use open", (0, 1)),
    Case("sent", "trail guide", (START,
                                 "Our trail guide is finished. I mailed it to the visitors."),
         "Mailed, use open", (0, 1)),
    Case("other item", "trail guide", (START, "The visitors used the trail guide cover "
                                        "to find shelter."), "Only the cover", (0,)),
    Case("same purpose", "harbour plan", ("We created our harbour plan to help the crews "
                                           "locate fuel.", "The crews used the airport plan "
                                           "to locate fuel."), "Different plan, open", (0,)),
    Case("renamed tool", "Night Ledger", ("We made the shift log to help the nurses track stock.",
                                          "I renamed our shift log to Night Ledger.",
                                          "The nurses used the Night Ledger to track stock."),
         "One use tracking stock", (0, 1, 2)),
    Case("loan", "repair manual", ("We created our repair manual to help the riders fix flats.",
                                   "I lent the repair manual to the riders."),
         "Loan confirmed, use unknown", (0, 1)),
    Case("design", "music folder", ("We made the music folder to help the choir find songs.",
                                    "I added coloured tabs to the music folder.",
                                    "The choir used the rehearsal folder to find songs."),
         "Tabs added, use unknown", (0, 1)),
    Case("short name", "recipe book", ("We made the recipe book to help the kids bake rolls.",
                                       "The kids used my sister's recipe book to bake rolls."),
         "Different copy", (0,)),
    Case("reuse", "Sky Board", ("We created the star chart to help the campers follow Orion.",
                                "We renamed the star chart to Sky Board.",
                                "The campers used the Sky Board to follow Orion."),
         "Campers used it", (0, 1, 2)),
)


def seed(db, case):
    now = timephrase.utcnow()
    ids = []
    for i, text in enumerate(case.history):
        with timephrase.scoped_now(lambda day=i: now - timedelta(days=40 - day * 4)):
            ids.append(db.add_message(f"fiction:{i}", "user", text))
    return ids


def select(db, case):
    result = check_project_purpose(case.question, "", db, "fiction", "fiction:now", None)
    indices = tuple(i for i, row in enumerate(case.history) if row in result.guidance)
    return result, indices


def exercise(root, client, args, embedder):
    """Use the ordinary selected guidance or direct answer without other prompt providers."""
    with local_transport():
        for case in CASES:
            db = ChatDatabase(root / (case.name + ".db"))
            with closing(db._get_conn()):
                seed(db, case)
                result, indices = select(db, case)
                answer = result.reply
                finish = "direct"
                if not answer:
                    response = client.chat_with_tools([
                        {"role": "system", "content": timephrase.today_anchor() +
                         "\nYou are Aiko. Give a brief conversational answer from the supplied "
                         "history. Leave unknowns open.\n" + result.guidance},
                        {"role": "user", "content": case.question},
                    ], model=args.model, think=False, options={"temperature": 0, "seed": args.seed,
                                                               "num_predict": 192})
                    answer, finish = response.content, client.last_usage.done_reason
                print(json.dumps(dict(case=case.name, expected=case.expected, sources=indices,
                                      correct=indices == case.sources, finish=finish,
                                      answer=answer)), flush=True)


if __name__ == "__main__":
    run(exercise)
