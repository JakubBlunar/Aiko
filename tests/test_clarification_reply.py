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


def test_requested_fact_is_not_a_missing_task_parameter():
    from app.core.conversation.clarification_reply import (
        HELP_GOAL_GUIDANCE, LOOKUP_GUIDANCE, SHARED_CHECK_GUIDANCE,
    )

    for text in ("Did we misplace our tickets?", "Did I send the invitations?",
                 "Where did we put the spare towels?", "When will the ferry depart?",
                 "What time does my class start?"):
        assert ordinary_reply_guidance(text) == SHARED_CHECK_GUIDANCE
    for text in ("When should the rehearsal start?", "When does that one start?",
                 "Draft an invitation including the exact meeting time.",
                 "Where did we put it?", "Did we leave our bags? Can you check?",
                 "When does the water start boiling?", "Did we lose our chance, or can we try?"):
        assert ordinary_reply_guidance(text) != SHARED_CHECK_GUIDANCE
    assert ordinary_reply_guidance("Can you help me with my project?") == HELP_GOAL_GUIDANCE
    assert ordinary_reply_guidance("Look up when the museum opens.") == LOOKUP_GUIDANCE


def test_time_or_place_about_an_earlier_selection_can_require_a_reference():
    from app.core.conversation.clarification_reply import REPORT_GUIDANCE

    previous = "I picked a course."
    for text in ("Which day did I book that one for?", "Where did we buy this one?"):
        assert ordinary_reply_guidance(text, previous) == REPORT_GUIDANCE
    for text in ("When should we book that one?", "What would you change about this one?",
                 "Where did we buy this one? And how much was it?"):
        assert ordinary_reply_guidance(text, previous) != REPORT_GUIDANCE


def test_variation_after_a_stated_wish_still_needs_a_matching_subject_and_concern():
    from scripts.creative_boundary_cases import L79, TRAIL

    idea, concern = (row[2] for row in TRAIL)
    for _, _, message, _ in L79[:3]:
        assert ordinary_reply_guidance(message, idea, concern) == ARGUMENT_GUIDANCE
        assert ordinary_reply_guidance(message, idea, "Sounds nice.") != ARGUMENT_GUIDANCE
        assert ordinary_reply_guidance(message, "I want a cake.", concern) != ARGUMENT_GUIDANCE
    for other in ("What if the menu showed the route?", "What if the one showed a clue?",
                  "What if the map contained a clue? Draw one for me."):
        assert ordinary_reply_guidance(other, idea, concern) != ARGUMENT_GUIDANCE
