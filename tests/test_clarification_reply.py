from app.core.conversation.clarification_reply import (
    ARGUMENT_GUIDANCE, REVISION_GUIDANCE, choice_guidance, comparison_basis,
    literal_subject_question, ordinary_reply_guidance,
)
from scripts.cognition_independence_cases import L79, L82, L85


def test_a_named_change_revisits_the_concern_about_that_idea():
    for _, rows, variation, _ in L79:
        idea, concern = rows[0][2], rows[1][2]
        assert ordinary_reply_guidance(variation, idea, concern) == ARGUMENT_GUIDANCE
        assert ordinary_reply_guidance(variation, idea, "") != ARGUMENT_GUIDANCE
        other = variation.replace("timeline", "recipe")
        assert ordinary_reply_guidance(other, idea, concern) != ARGUMENT_GUIDANCE


def test_a_serious_pivot_can_carry_the_noun_without_the_joke():
    previous = L82[0][1][0][2]
    assert not literal_subject_question(L82[0][2], previous)
    assert literal_subject_question(L82[1][2], previous) == "can the piano really get bored?"
    assert literal_subject_question(L82[2][2], previous) == "can the piano record what I play?"
    assert not literal_subject_question("Seriously, can it sing in the story?", previous)
    assert not literal_subject_question(L82[2][2], "My piano and recorder need cleaning.")


def test_control_and_question_must_be_about_the_original_comparison():
    from scripts.reasoning_evidence_replay import L85 as original

    for _, rows, question, _ in original:
        assert choice_guidance(question, [rows[0][2]]) == REVISION_GUIDANCE
    for _, rows, question, _ in L85:
        earlier = [rows[0][2]]
        assert choice_guidance(question, earlier) == REVISION_GUIDANCE
        assert choice_guidance(question, ["I sold apples."]) != REVISION_GUIDANCE
        other = question.replace("Which print", "Which fruit")
        assert choice_guidance(other, earlier) != REVISION_GUIDANCE
        assert not comparison_basis(other, earlier[0])
    prior = "The small poster got more votes than the large one."
    ask = "Both posters had the same layout. Which poster was more appealing?"
    assert prior in comparison_basis(ask, prior)
    assert not comparison_basis(ask, "Maybe " + prior)
    assert not comparison_basis(ask, "Both signs got more attention.")
    assert not comparison_basis(ask, prior + " Actually, I remembered it backwards.")
