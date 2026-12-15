import pytest

from app.core.conversation.curiosity_connection import clue_input, clue_reply, invited_clue


OLD = "Why did the notebook cover curl after drying?"
BLOCK = "Quiet curiosity:\n- notebook\n  Possible direction: " + OLD
ASK = "Does that remind you of anything?"
NEWS = "We tried another adhesive. The curl in its cover disappeared after drying."
READ = {"connect": True, "observation": 1, "feature": "curl", "question": OLD}


def test_invitation_uses_only_an_open_rendered_question_and_an_observed_change():
    assert invited_clue(NEWS + " " + ASK, BLOCK)
    assert not invited_clue(NEWS, BLOCK)
    assert not invited_clue(ASK, "Quiet curiosity:\n- notebook")
    questions, observations, _ = clue_input(NEWS + " " + ASK, BLOCK + "\n\nAnother block")
    assert len(observations) == 1
    reply = clue_reply(READ, questions, observations)
    assert "the notebook" in reply and "could be" in reply
    tentative = clue_reply(READ, [("my own notebook", OLD)], observations)
    assert "could be" in tentative and "my own" not in tentative
    for edit in ({"connect": False}, {"observation": True}, {"question": "An invented question?"}):
        assert "notebook" not in clue_reply({**READ, **edit}, questions, observations)


@pytest.mark.parametrize("news", [
    "I saw a notebook with a curl in its cover.",
    "Maybe the curl in its cover disappeared after drying.",
    "Did the curl in its cover disappear after drying?",
    "I fixed the broken pen. I liked the notebook cover.",
])
def test_resemblance_or_an_unrelated_change_supplies_no_explanation(news):
    questions, observations, _ = clue_input(news + " " + ASK, BLOCK)
    assert "notebook" not in clue_reply(READ, questions, observations)


def test_connect_a_prior_state_only_to_a_result_about_the_same_part():
    question = "Why was the cabinet door stiff?"
    block = BLOCK.replace("notebook", "cabinet").replace("Why did the cabinet cover curl "
                                                       "after drying?", question)
    before = "The door of my shed was stiff. "
    data = {**READ, "feature": "stiff", "question": question}
    report = "I adjusted the hinges and the door opened smoothly."
    questions, observations, _ = clue_input(before + report + " " + ASK, block)
    assert observations == [before + report]
    assert "cabinet" in clue_reply(data, questions, observations)
    for negative in (report.replace("door", "window"), report.replace("I adjusted", "I might try"),
                     "I adjusted the hinges.", "I adjusted the hinges and the door still stuck."):
        _, candidates, _ = clue_input(before + negative + " " + ASK, block)
        assert not candidates
        assert "cabinet" not in clue_reply(data, questions, [before + negative])
