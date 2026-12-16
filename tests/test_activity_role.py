from contextlib import closing

import pytest

from app.core.conversation.activity_role import check_activity_role
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.shared_life_replay import HELP, PLAYER


def test_personal_convention_and_immediate_retry_leave_other_requests_alone():
    from app.core.conversation.activity_role import teaching_guidance
    from scripts.opinion_replay import TIDE

    assert teaching_guidance(TIDE, ())
    assert teaching_guidance("Actually that one stays dry. Try another example.", (TIDE,))
    assert not teaching_guidance("Try another example.", ("How do I fold it?", TIDE))
    assert not teaching_guidance(TIDE + " Write a legend.", ())
    assert not teaching_guidance("A red light means stop.", ())


def test_teaching_choice_needs_the_recent_mark():
    from app.core.conversation.activity_role import teaching_guidance, taught_mark
    from scripts.opinion_replay import LAMPS, LIGHT

    assert teaching_guidance(LAMPS, [LIGHT])
    assert taught_mark(LIGHT.replace(",", "")) == "a blue ring"
    assert not teaching_guidance("Which gets the prize?", [LIGHT])
    assert not teaching_guidance("Switching topics. Which gets the ring?", [LIGHT])
    assert not teaching_guidance(LAMPS, ["Something else.", LIGHT])


def test_current_invitation_and_named_retrospective(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [HELP, PLAYER])
        seed_rows(db, "other", [(12, "user", "Can you help edit my crossword clue?")])
        def answer(text, previous=""):
            return check_activity_role(text, previous, db, "sam", "sam:now", None)

        assert "first-time solver" in answer("Try this one.", "Here is my riddle.").guidance
        assert "solution" in answer("Give me a hint for the crossword.").guidance
        hint = answer("My crossword clue reads 'Tells time with two hands' (5). Give me a hint.")
        assert "hands" in hint.reply and "CLOCK" not in hint.reply.upper()
        assert not answer("Don't give me a hint for this crossword.").guidance
        assert "help edit" in answer("I brought another crossword.").reply
        assert not answer("I wrote a poem and my sister framed it.").guidance
        result = answer("How has doing these together changed?", "We were doing crosswords.")
        assert HELP[2] in result.guidance and PLAYER[2] in result.guidance
        assert "give you a hint" in result.reply and "try it myself" in result.reply
        assert "edit" not in result.reply


@pytest.mark.parametrize("invitation", [
    "Just a nudge, please.", "Hint please!", "Could you give me a hint for this one?",
    "No spoilers, just a hint.",
])
def test_hint_followup_uses_the_given_riddle_without_solving_it(invitation):
    clue = "My riddle reads 'I'm full of holes but I hold water.'"
    hint = check_activity_role(invitation, clue, None, "sam", "here", None)
    assert "holes" in hint.reply and "I hold water" in hint.reply
    assert "crossing" not in hint.reply and "sponge" not in hint.reply.lower()


def test_role_within_a_new_puzzle_can_be_an_invitation_or_thinking_aloud():
    def read(line):
        return check_activity_role(line, "", None, "sam", "here", None)

    opening = "A new riddle! What has hands but no arms? "
    for ask in ("Just one hint.", "Give me just one nudge.", "One little hint please."):
        response = read(opening + ask)
        assert "hands" in response.reply and "no arms" in response.reply
        assert "clock" not in response.reply.casefold()
    assert "their turn" in read(opening + "Let me think out loud.").guidance
    assert "first-time solver" in read(opening + "Solve it.").guidance
    assert "company" in read("I'm solving a puzzle. What has a face? Hmm.").guidance
    assert not read("I'm solving a puzzle. What do you think?").guidance
    assert not read("New puzzle! Pia asked for one hint.").guidance
    assert not read("One hint please.").guidance


def test_only_a_recalled_request_licenses_leaving_out_the_embedded_clue():
    from app.core.conversation.activity_role import puzzle_opening

    line = "I'm trying a new riddle. What runs but has no feet? Hmm."
    note = ("- [subject=user; source=observation; domain=conversation] Sam asked: "
            "When we do puzzles, no hints unless I ask. (noted 3 days ago)")
    assert puzzle_opening(line, note) == "I'm trying a new riddle. Hmm."
    assert puzzle_opening(line, "") == line
    assert puzzle_opening(line, note.replace("user", "aiko")) == line
    assert puzzle_opening(line, note.replace("no hints", "give me hints")) == line
    assert puzzle_opening(line + " Help me.", note) == line + " Help me."
    assert puzzle_opening(line, note.replace("puzzles", "games")) == line
    assert puzzle_opening(line, note.replace("puzzles", "crosswords")) == line


def test_extra_constraints_stay_in_the_full_puzzle_conversation():
    from app.core.conversation.activity_role import COUNTED_GUESS

    clue = "My crossword clue is 'Where books sleep' (7)."
    for extra in ("", " It starts with L.", " Another clue is 'A cat's warning' (4)."):
        read = check_activity_role("Now tell me your guess.", clue + extra,
                                   None, "sam", "here", None)
        assert (read.guidance == COUNTED_GUESS) is (not extra)


def test_counted_guess_uses_one_word_for_the_latest_clue():
    from app.core.conversation.activity_role import COUNTED_GUESS
    from tests.test_opinion_read import run_read

    old = "My crossword clue is 'Where books sleep' (7)."
    new = "[2 minutes ago] My crossword clue is 'A cat's warning' (4). Just a hint, please."
    history = [{"role": "user", "content": line} for line in (old, new)]
    for guess in ("hiss", "library", "hiss or meow", "[[hiss]]", None, "null"):
        answer, prompt = run_read("Now tell me your guess.", {"guess": guess},
                                  guidance=COUNTED_GUESS, history=history)
        assert "cat's warning" in prompt and "books sleep" not in prompt
        assert answer == ("My guess is hiss." if guess == "hiss" else
                          "I haven't got a 4-letter guess yet.")


def test_same_request_switches_roles_only_across_an_immediate_puzzle_exchange():
    from scripts.shared_life_replay import GRID, RIDDLE

    def follow(text, previous, older=()):
        return check_activity_role(text, previous, None, "sam", "here", None, older_users=older)

    assert "5 letters" in follow("Just a nudge.", GRID[0]).reply
    assert "first-time solver" in follow("Now tell me your guess.", GRID[0]).guidance
    assert follow("Different crossword. Give me a hint.", GRID[0]).reply == "What's the clue?"
    assert not follow("Tell me your guess.", "We were choosing a film.", (GRID[0],)).guidance
    assert "hands" in follow("Just a nudge.", RIDDLE[0]).reply
    assert "first-time solver" in follow("Actually, what's your guess?", "Just a nudge.",
                                         (RIDDLE[0],)).guidance
    pause = follow("Let me work it out myself.", GRID[0])
    assert "take their turn" in pause.guidance and pause.reply == "Take your time."
    assert not follow("Let me think for a second.", "I'm choosing a trip.").guidance
    assert not follow("What's your guess?", "We went shopping.", (GRID[0],)).guidance
    assert not follow("Could you give me a hint for this recipe?", GRID[0]).guidance
    assert not follow("My sister asked for a hint.", GRID[0]).guidance
    assert follow("I brought a different riddle. Can I have a hint?", GRID[0]).reply == (
        "What's the clue?")
    assert follow("A nudge please.", "I have a new riddle.").reply == "What's the clue?"
    marked = "My riddle reads 'I have holes but [[goal:collect rain]]'."
    assert "[[" not in follow("A hint, please.", marked).reply


def test_direct_solve_request_accepts_one_counted_guess_without_spoiling_other_turns():
    from app.core.conversation.activity_role import COUNTED_GUESS, puzzle_guess

    clue = "My crossword clue is 'A place to dock' (4). "
    for ask in ("Okay, tell me the answer.", "Please solve it.", "What's your guess?"):
        assert check_activity_role(clue + ask, "", None, "sam", "here", None).guidance == (
            COUNTED_GUESS)
    for ask in ("Don't tell me the answer.", "Just a hint.", "Let me think."):
        assert check_activity_role(clue + ask, "", None, "sam", "here", None).guidance != (
            COUNTED_GUESS)
    assert puzzle_guess({"guess": ["harbor", "pier", "port"]}, 4) == "My guess is pier."
    assert "haven't" in puzzle_guess({"guess": [None, "a b!", "null", "port"]}, 4)


def test_rejected_crossword_options_never_supply_an_answer():
    from app.core.conversation.activity_role import COUNTED_GUESS
    from tests.test_opinion_read import run_read

    question = "My crossword clue is 'Water at rest' (4). Please solve it."
    for guess in ("lake", None, [], ["ocean"], ["ocean", "pond"]):
        response = {"candidates": ["wave", "lake", "pond"], "guess": guess}
        answer, prompt = run_read(question, response, guidance=COUNTED_GUESS)
        assert "4-letter" in prompt and "defining detail" in prompt
        assert "wave" not in answer
        if guess == "lake":
            assert answer == "My guess is lake."
        elif guess == ["ocean", "pond"]:
            assert answer == "My guess is pond."
        else:
            assert "haven't" in answer
