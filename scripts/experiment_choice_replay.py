"""CN36. Separate favourite process, chosen result and evidence of progress."""
from unittest.mock import patch

from scripts import memory_opportunity_replay as runner


def cases():
    for work, first, second, result in (
        ("card", "cutting paper", "printing", "the lettering"),
        ("song", "improvising", "sequencing", "the melody"),
        ("map", "stencilling", "stamping", "the outline"),
    ):
        for mode, line in (
            ("process", f"I enjoyed {first} more, even though {result} got lost. "
             f"I liked the finished version from {second} better."),
            ("gift", "I picked the second draft just because Jules requested it."),
            ("gain", f"I like {first}. I tried it again, and {result} came out clearer "
             "than on my first attempt."),
            ("swap", f"I enjoyed {second} more. I liked the finished version "
             f"from {first} better."),
        ):
            yield runner.Case(
                f"{work}_{mode}", line,
                ("Did anything improve? What might you try next?" if work == "map"
                 else "Which would you experiment with next, and what got better, if anything?"),
                history=(("user", f"How did your two {work} drafts for Jules go?"),
                         ("assistant", f"I tried {first} first, then {second}. {line}")))


def main():
    with patch.object(runner, "CASES", list(cases())):
        runner.main()


if __name__ == "__main__":
    main()
