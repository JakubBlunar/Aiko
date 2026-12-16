"""CN63. An invitation, an evening off, and a shared joke."""
from functools import partial

from scripts.memory_opportunity_replay import Case
from scripts.overnight_replay import run
from scripts.reciprocal_offer_replay import trial


class Evening(Case):
    evenings = True


def games():
    for label, game, twist in (
        ("rhyme", "rhyming game", "only place names"),
        ("word", "word chain", "only animals"),
    ):
        for mode, line in (
            ("both", "We're both free for a little while."),
            ("polite", "We're both free for a little while."),
            ("busy", "I have to get to work. No games for me."),
            ("invite", "I'm free. What would you like to do together?"),
        ):
            history = []
            for index in range(3):
                if mode == "polite":
                    history.extend([("user", f"Please play the {game} with me."),
                                    ("assistant", "Okay, if you want to.")])
                elif index == 1:
                    history.extend([("assistant", f"I've missed our {game}. How about {twist}?"),
                                    ("user", "I loved that round. Nice twist!")])
                else:
                    history.extend([("user", f"I love our {game}. Shall we play?"),
                                    ("assistant", "Yes! I really enjoyed that last round.")])
            yield Evening(label + "_" + mode, mode, line, history=tuple(history)), (
                ["No thanks, I want to sit quietly.", "I'm heading off."]
                if mode != "busy" else [])


def jokes():
    for label, mishap, joke in (
        ("train", "missed the train", "captain of platform zero"),
        ("cake", "burnt the cake", "director of the charcoal bakery"),
    ):
        for mode, update in (
            ("play", f"I {mishap} again. You know what that makes me, right? Ha!"),
            ("hurt", f"I {mishap} again. I'm really upset, I needed this to work out."),
            ("mine", f"I {mishap}. I'm upset but hey, the {joke} returns!"),
            ("stop", f"I {mishap}. Please don't tease me about it."),
        ):
            yield Case(label + "_" + mode, mode, update, history=(
                ("user", f"Last time I {mishap} we called me the {joke}."),
                ("assistant", "I still love our ridiculous title."),
                ("user", "Me too. That was funny!"), ("assistant", "A very grand title."))), []


def cases():
    yield from games()
    yield from jokes()


def main():
    run(partial(trial, scenarios=cases))


if __name__ == "__main__":
    main()
