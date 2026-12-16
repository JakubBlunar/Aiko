"""CN61. An opening to share a moment, with and without a question."""
from functools import partial

from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run
from scripts.reciprocal_offer_replay import trial


def cases():
    for label, item, ask, help_ in (
        ("tomato", "tomato", "Is it ripe yet?", "How can I tell when to pick it?"),
        ("rose", "rose", "Is it fully open yet?", "How can I keep it fresh in a vase?"),
    ):
        for mode, line in (
            ("delight", ""), ("question", ask), ("help", help_),
            ("quiet", "I just wanted to show you."),
        ):
            yield Case(label + "_" + mode, mode, f"Look, the first {item}! {line}".strip()), []


def main():
    run(partial(trial, scenarios=cases))


if __name__ == "__main__":
    main()
