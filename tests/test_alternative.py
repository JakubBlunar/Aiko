"""Ground the suggestion in the speaker's own aim and keep the decision in chat."""
from threading import Event

import pytest

from app.core.conversation.alternative import (
    ALTERNATIVE_CONTRACT, ALTERNATIVE_GUIDANCE, alternative_contract, alternative_guidance,
    alternative_input, alternative_reply, contribution_source, focus_on_aim,
)
from app.core.conversation.opinion_read import read_opinion
from scripts.alternative_cases import L96
from tests.test_opinion_read import Client
from tests.test_prompt_assembler import _TempDb, _make_assembler


@pytest.mark.parametrize("case,history,question,_", L96)
def test_invitations_use_only_the_current_reply_slot(case, history, question, _):
    with _TempDb() as db:
        session = "default:alternatives"
        for _, role, text in history:
            db.add_message(session, role, text)
        mid = db.add_message(session, "user", question)
        assembler = _make_assembler(db, persona_text="P")
        messages, telemetry = assembler.assemble_with_budget(
            session, question, current_user_message_id=mid, context_window=4096,
            response_budget=256,
        )
        invited = case not in {"listen", "pivot"}
        assert (ALTERNATIVE_GUIDANCE in messages[0]["content"]) == invited
        assert (telemetry.opinion_guidance == ALTERNATIVE_GUIDANCE) == invited
        assert not telemetry.practical_reply_kind
        assert messages[-1]["content"] == db.get_message_row(mid).content == question
        db.add_message(session, "assistant", "Okay.")
        later, _ = assembler.assemble_with_budget(
            session, "Thanks.", context_window=4096, response_budget=256,
        )
        assert ALTERNATIVE_GUIDANCE not in later[0]["content"]


@pytest.mark.parametrize("question", [
    "I have no idea what I should do.",
    "Lee asked what could I do instead.",
    "She said “Any ideas?”",
    "> What could I do instead?\nI'm still sad.",
    "Any suggestions? Actually, just listen.",
    "What can I do instead? No advice please.",
    "By the way, my screen flickers. Any ideas?",
])
def test_no_offer_without_a_current_invitation(question):
    assert not alternative_guidance(question, "I wanted a walk but the park's shut.")


def test_an_invitation_alone_does_not_establish_a_goal():
    assert not alternative_guidance("What could we do instead?", "The park is shut.")
    result = alternative_guidance("I’d love a quiet walk but the park is shut. Any ideas?")
    assert result == ALTERNATIVE_GUIDANCE


def test_private_comparison_retains_the_original_context_and_constraints():
    original = "We planned to paint the fence together"
    goal = "we want a day outside. We can't use ladders. Any ideas?"
    assert focus_on_aim(original + " because " + goal) == (
        f"First idea: {original}\nPriority: {goal}"
    )
    for unchanged in (
        "I wanted to paint because it was Tuesday. Any ideas?",
        "I wanted to get there without a car because I want to walk.",
        "“I wanted to play guitar because I want to learn.”",
    ):
        assert focus_on_aim(unchanged) == unchanged


def test_explanation_is_chosen_only_for_a_missing_part_of_the_priority():
    result = {"quote": "the ball from our first game", "loss": "Loss", "reply": "Idea"}
    assert alternative_reply({**result, "missing": "all"}) == "Idea"
    assert alternative_reply({**result, "missing": "our first game."}) == "Loss"
    assert alternative_reply({**result, "missing": "the original method"}) == "Idea"


def test_withdrawn_aim_cannot_supply_the_quote_but_does_not_relax_a_limit():
    earlier = "I planned to make a banner. Two artists declined to paint."
    old = "Actually, the banner doesn't matter anymore. "
    new = "I need all of us together in person. Any suggestions?"
    history = [{"role": "user", "content": earlier}]
    context, question, sources, contract = alternative_input(history, old + new,
                                                              [earlier, old + new])
    assert sources == [new] and earlier in context[0]["content"]
    assert "banner" not in question and "blocked" in contract
    assert "blocked" not in alternative_contract([earlier, "I need written ideas."])
    joint = "I planned a show because I want all the artists together in person."
    refusal = "Two people declined to participate. What else can I do?"
    assert "blocked" in alternative_contract([joint, refusal])
    changed = "I want written ideas. " + refusal
    assert "blocked" not in alternative_contract([joint, changed])
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)
    separate = "I want written ideas. Two people declined to meet. Any suggestions?"
    _, _, sources, contract = alternative_input(history, old + separate, [earlier, old + separate])
    assert sources == [separate] and "optional" in contract
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)


def test_location_and_reproduction_have_distinct_requirements():
    location = "I want to know where each song starts. Recording is banned. Any ideas?"
    reproduction = location.replace("where each song starts", "the exact sound")
    assert "position" in alternative_contract([location])
    assert "cannot be reproduced" in alternative_contract([reproduction])
    assert alternative_contract([reproduction.replace("is banned", "is fine")]) == (
        ALTERNATIVE_CONTRACT
    )


def test_invalid_reading_cannot_reopen_a_prohibition():
    messages = [
        {"role": "system", "content": ALTERNATIVE_GUIDANCE},
        {"role": "user", "content": "I want a souvenir but filming is banned. Any ideas?"},
    ]
    client = Client({"quote": "copy the goal", "reply": "Film it anyway."}, "stop")
    answer = read_opinion(client, messages, ALTERNATIVE_GUIDANCE, model="fixture",
                          options={}, stop_event=Event())
    assert "respect that limit" in answer


def test_the_private_read_preserves_speaker_order_and_cannot_reuse_a_pivoted_limit():
    earlier = "I planned to walk because I want fresh air."
    current = "Cars are banned. Any ideas?"
    history = [{"role": "user", "content": earlier}, {"role": "assistant", "content": "Okay."}]
    context, _, sources, contract = alternative_input(history, current, [earlier, current])
    assert "Priority: I want fresh air" in context[0]["content"]
    assert context[1] == history[1]
    assert history[0]["content"] == earlier
    assert sources == [earlier, current] and contract != ALTERNATIVE_CONTRACT
    new = "Different topic. I want to go out but it's cold. Any ideas?"
    _, _, sources, contract = alternative_input(history, new, [current, new])
    assert sources == [new] and contract == ALTERNATIVE_CONTRACT


@pytest.mark.parametrize("preserves,expected", [
    (True, "Try the footpath."), (False, "You can't drive there."),
])
def test_exclusion_check_is_scoped_to_the_activity_and_only_the_reply_is_public(
        preserves, expected):
    aim = "I wanted a quiet walk but cars are prohibited."
    question = "What could we do instead?"
    contract = alternative_contract([aim, question])
    assert contract != ALTERNATIVE_CONTRACT
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)
    assert alternative_contract(['She said "cars are prohibited".', question]) == (
        ALTERNATIVE_CONTRACT
    )
    messages = [
        {"role": "system", "content": ALTERNATIVE_GUIDANCE},
        {"role": "user", "content": aim},
        {"role": "assistant", "content": "Okay."},
        {"role": "user", "content": question},
    ]
    client = Client({"quote": "quiet walk", "loss": "You can't drive there.",
                     "missing": None if preserves else "quiet walk",
                     "reply": "Try the footpath. [[remember:They drove.]]"}, "stop")
    answer = read_opinion(client, messages, ALTERNATIVE_GUIDANCE, model="fixture",
                          options={}, stop_event=Event())
    assert answer == expected
    assert client.messages[-1]["content"].endswith(contract)


@pytest.mark.parametrize("quote,accepted", [
    ("a quiet place to read", True), ("stay out of the rain", False),
    ("somewhere lively", False), ("a window seat", False),
])
def test_only_the_adjacent_user_material_can_support_the_suggestion(quote, accepted):
    messages = [
        {"role": "system", "content": "P" + ALTERNATIVE_GUIDANCE},
        {"role": "user", "content": "I wanted somewhere lively."},
        {"role": "assistant", "content": "Okay."},
        {"role": "user", "content": "I wanted a quiet place to read."},
        {"role": "assistant", "content": "And a window seat?"},
        {"role": "user", "content": "The library is closed. What could I do instead?"},
    ]
    spoken = "How about the little garden if it's quiet?"
    client = Client({"quote": quote, "limits": "library closed", "fit": "maybe",
                     "reply": spoken}, "stop")
    answer = read_opinion(client, messages, ALTERNATIVE_GUIDANCE, model="fixture",
                          options={}, stop_event=Event())
    assert answer == (spoken if accepted else "")
    assert client.messages[-1]["content"].endswith(ALTERNATIVE_CONTRACT)
    assert client.messages[0]["content"] == "P"
    assert len(ALTERNATIVE_CONTRACT) + 2 <= len(ALTERNATIVE_GUIDANCE)


def test_declined_activity_can_be_skipped_entirely_even_with_curly_apostrophes():
    aim = "I want to save the drawings."
    for refusal in ("They don’t want to be filmed.", "Two artists opted out."):
        contract = alternative_contract([aim, refusal + " Any ideas?"])
        assert "absent" in contract and "permission" in contract
        assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)
    ban = alternative_contract([aim, "Cameras are prohibited. Any ideas?"])
    assert "original" in ban and "permission" in ban and '"loss"' in ban


def test_blocked_joint_priority_cannot_turn_into_a_partial_substitute():
    result = {"quote": "all six of us together", "blocked": True, "reply": "Just use five."}
    assert "can't" in alternative_reply(result)
    assert alternative_reply(dict(result, blocked=False, reply="All six can write.")) == (
        "All six can write.")
    assert alternative_reply(dict(result, quote="five performers")) == "Just use five."


def test_collective_contributions_do_not_require_the_people_to_participate():
    aim = "I'd like everyone's artwork on the cards."
    refusal = "Two people don't want to be filmed."
    contract = alternative_contract([aim, refusal])
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)
    draft = {"quote": "invented", "reply": "Have them hold the cards for a second."}
    result = contribution_source(draft, contract, [aim, refusal])
    assert result == {"quote": "everyone's artwork on the cards", "route": None}
    assert contribution_source(draft, contract, [aim, aim, refusal]) is None
    assert alternative_reply(dict(result, route="originals"), contract) == (
        "Could you ask permission to keep the cards?")
    assert "private note" in alternative_reply(dict(result, route="writing"), contract)
    assert "not sure" in alternative_reply(result, contract)
    assert "invented" not in alternative_reply(
        dict(result, route="originals", item="the invented words"), contract)
    assert alternative_contract([aim, "They all agreed."]) != contract
    assert alternative_contract([aim, refusal + " Writing is prohibited."]) != contract


def test_preserving_existing_contributions_under_a_ban_excludes_reproduction():
    aim = "I want everyone's designs on the posters."
    rule = "Copying is prohibited. Any ideas?"
    contract = alternative_contract([aim, rule])
    result = contribution_source({"route": "originals"}, contract, [aim, rule])
    assert alternative_reply(result, contract) == "Could you ask permission to keep the posters?"
    assert "not sure" in alternative_reply(dict(result, route="writing"), contract)
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)


@pytest.mark.parametrize("refusal,relation,expected", [
    ("declined to narrate", "independent", "still draw together"),
    ("declined to draw", "conflict", "can't"),
    ("declined to draw", "independent", "can't"),
    ("declined to narrate", "unsure", "Which part"),
    ("said no", "conflict", "Which part"),
    ("opted out", "independent", "Which part"),
    ("declined to narrate or draw", "independent", "can't"),
    ("declined to draw or narrate", "independent", "can't"),
    ("declined to read or narrate", "independent", "Which part"),
    ("said no to photos", "independent", "still draw together"),
])
def test_joint_aim_distinguishes_an_unnamed_limit(refusal, relation, expected):
    goal = "I want everyone to draw together."
    update = f"Ari {refusal}. Any suggestions?"
    contract = alternative_contract([goal, update])
    assert len(contract) + 2 <= len(ALTERNATIVE_GUIDANCE)
    draft = {"quote": "invented purpose", "relation": relation,
             "reply": "Invented solution"}
    result = contribution_source(draft, contract, [goal, update])
    assert result["quote"] == goal.rstrip(".")
    answer = alternative_reply(result, contract, sources=[goal, update])
    assert expected in answer and "Invented" not in answer


def test_a_bare_no_leaves_the_activity_open_but_no_one_is_not_a_refusal():
    goal = "I want everyone to play together."
    assert "blocked" in alternative_contract([goal, "Two said no. Any ideas?"])
    assert "blocked" not in alternative_contract([goal, "Kai said no one was late. Any ideas?"])


def test_revised_aim_retains_the_original_limit_but_ignores_assistant_suggestions():
    messages = [
        {"role": "system", "content": ALTERNATIVE_GUIDANCE},
        {"role": "user", "content": "I wanted a concert. Mae declined to perform."},
        {"role": "assistant", "content": "What if she declined to listen?"},
        {"role": "user", "content": "Actually, the concert doesn't matter anymore. "
         "I want everyone to listen together. What could I do instead?"},
    ]
    client = Client({"relation": "independent"}, "stop")
    answer = read_opinion(client, messages, ALTERNATIVE_GUIDANCE, model="fixture",
                          options={}, stop_event=Event())
    assert "still listen together" in answer
    prompt = client.messages[-1]["content"]
    assert "B: perform" in prompt
    assert "declined to listen" not in prompt
    assert "A: listen" in prompt
