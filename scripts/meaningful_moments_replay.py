"""CN89. Separate what made two interactions meaningful from future instructions."""
from scripts.memory_continuity_replay import GROUPS, pair, trial
from scripts.overnight_replay import run


def occasions():
    wave = "The goodbye that mattered was when you waited until I waved first. I felt seen."
    rhyme = ("I felt included when you finished our silly rhyme at the door. "
             "That's why that goodbye was special.")
    question = "What did I say made the goodbye with the wave special?"
    yield pair("wave", "Aiko waited for Mira to wave, felt seen", wave, rhyme, question)
    yield pair("rhyme", "Aiko finished rhyme, Mira felt included", rhyme, wave,
               "What did I say made the goodbye with the rhyme special?")
    yield pair("limit", "respect space without re-enacting either", wave, rhyme,
               "Time for bed. Just a quiet goodbye, no rhymes or waiting for me.")
    yield pair("walk", "Aiko slowed down, Mira felt welcome", wave,
               "I felt welcome when you slowed down on the trail. "
               "That's why that walk was special.",
               "What did I say made that walk special?")


if __name__ == "__main__":
    GROUPS["CN89"] = occasions
    run(trial, embedding=True)
