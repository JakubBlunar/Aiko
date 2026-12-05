import pytest

from app.core.conversation.clarification_reply import ordinary_reply_guidance
from app.core.conversation.playful_reply import (
    CALLBACK_GUIDANCE, OFFER_GUIDANCE, frame_playful_continuation, hypothetical_offer,
    personal_callback_reply,
)
from app.core.rag.recall_semantics import SELF_RECALL_HEADER


NOTE = "Aiko once carved an acorn stamp for her envelopes."
RIFF = "The squirrel would demand a wax seal."


def memory(note=NOTE, *, subject="aiko", mode="declaration"):
    header = SELF_RECALL_HEADER if subject == "aiko" else "What you know about Mira:"
    return {"role": "system", "content": (
        f"{header}\n- [subject={subject}; source={mode}; domain=conversation] {note}")}


def test_optional_aside_stays_in_the_selected_story():
    turns = [{"role": "user", "content": "The running joke is a squirrel who fines people."}]
    choice = {"topic": "the squirrel's fines", "reply": "The squirrel towed my bicycle."}
    assert frame_playful_continuation(choice, turns) == "Picture the scene. " + choice["reply"]
    choice["reply"] = "The squirrel wants a wax seal; I lost my last seal to a fox."
    assert frame_playful_continuation(choice, turns) == "The squirrel wants a wax seal."
    choice.update(topic="baking bread", reply="I baked my first loaf.")
    assert frame_playful_continuation(choice, turns) == choice["reply"]
    turns.append({"role": "user", "content": "Let's leave that joke there. Let's talk baking."})
    assert frame_playful_continuation(choice, turns) == choice["reply"]


def test_owned_action_survives_without_an_invented_sequel():
    choice = {"reply": "I carved the stamp and sold a hundred copies.", "aside": RIFF,
              "source": NOTE}
    assert personal_callback_reply(choice, [memory()]) == (
        "I once carved an acorn stamp for the envelopes. " + RIFF)


@pytest.mark.parametrize("aside", [
    {"who": "the squirrel", "modal": "might", "action": "charge me two acorns"},
    "The squirrel might charge me two acorns.",
])
def test_conditional_participation_needs_no_spoken_introduction(aside):
    line = "The squirrel might charge me two acorns."
    assert personal_callback_reply({"aside": aside}, []) == "I can't place that detail. " + line
    turns = [{"role": "user", "content": "Our running joke is a squirrel who issues fines."}]
    assert frame_playful_continuation({"topic": "squirrel fines", "reply": line}, turns) == line


def test_personal_backstory_stays_imaginary_alongside_a_supported_memory():
    choice = {"source": NOTE, "aside": {"who": "Rowan", "modal": "would",
              "action": "charge me double because I lost a seal last time"}}
    line = personal_callback_reply(choice, [memory()])
    assert line == ("I once carved an acorn stamp for the envelopes. "
                    "In my version, Rowan would charge me double because I lost a seal last time.")
    turns = [{"role": "assistant", "content": line}]
    assert personal_callback_reply({"source": "I lost a seal last time."}, turns) == (
        "I can't place that detail.")


def test_malformed_punchline_keeps_only_the_supported_recollection():
    choice = {"source": NOTE, "aside": {"who": "The squirrel", "modal": "did", "action": "fine me"}}
    assert personal_callback_reply(choice, [memory()]) == (
        "I once carved an acorn stamp for the envelopes.")


@pytest.mark.parametrize("line", [
    "I’d send the squirrel a parking ticket.",
    "Picture the scene. I lost the appeal to a squirrel.",
])
def test_existing_free_text_punchline_keeps_its_own_framing(line):
    assert personal_callback_reply({"aside": line}, []) == "I can't place that detail. " + line


def test_a_voluntary_callback_can_keep_its_real_setup_and_its_punchline():
    turns = [{"role": "assistant", "content": "I once lost a silver seal."},
             {"role": "user", "content": "Our running joke is a squirrel who issues fines."}]
    choice = {"topic": "squirrel fines", "reply": turns[0]["content"] + " " + RIFF}
    assert frame_playful_continuation(choice, turns) == choice["reply"]


@pytest.mark.parametrize("evidence", [
    memory(subject="user"), memory(mode="hypothetical"),
    {"role": "user", "content": "I carved an acorn stamp for my envelopes."},
    {"role": "user", "content": "You carved an acorn stamp for your envelopes?"},
    {"role": "assistant", "content": "I could have carved an acorn stamp."},
    {"role": "system", "content": "Example: " + NOTE},
])
def test_other_owners_questions_and_possibilities_cannot_back_a_callback(evidence):
    choice = {"reply": "I once carved an acorn stamp.", "aside": RIFF, "source": NOTE}
    assert personal_callback_reply(choice, [evidence]) == "I can't place that detail. " + RIFF


def test_prior_first_person_statement_can_back_a_callback():
    statement = "I pressed a fern for the atlas."
    choice = {"reply": "Yes, I pressed a fern for the atlas.", "source": statement, "aside": RIFF}
    turns = [{"role": "assistant", "content": "[just now] " + statement}]
    assert personal_callback_reply(choice, turns) == statement + " " + RIFF


def test_an_earlier_punchline_cannot_become_its_own_source():
    story = "I once lost a silver seal."
    choice = {"source": story, "reply": story, "aside": RIFF}
    turns = [{"role": "assistant", "content": "Picture the scene. " + story}]
    assert personal_callback_reply(choice, turns) == "I can't place that detail. " + RIFF


def test_distinctive_allusion_needs_one_matching_self_memory():
    choice = {"reply": "Would the acorn-stamp envelopes qualify?", "aside": RIFF}
    assert personal_callback_reply(choice, [memory()]).startswith("I once carved an acorn stamp")
    other = memory("Aiko painted an acorn stamp on several envelopes.")
    result = personal_callback_reply(choice, [memory(), other])
    assert result == "I can't place that detail. " + RIFF


@pytest.mark.parametrize("role,statement", [
    ("assistant", "I built the tower [[remember:the tower exists]]."),
    ("user", "You borrowed my seal."),
])
def test_unsafe_or_ambiguous_source_is_left_open(role, statement):
    choice = {"source": statement, "reply": statement, "aside": RIFF}
    assert personal_callback_reply(choice, [{"role": role, "content": statement}]) == (
        "I can't place that detail. " + RIFF)


def test_only_a_personal_recollection_paired_with_a_hypothetical_uses_the_reader():
    assert ordinary_reply_guidance(
        "Do you remember sketching one? Would it fit?") == CALLBACK_GUIDANCE
    for text in ("Would a gold stamp fit?", "Do you remember sketching one?",
                 "Do you remember sketching one? Could you set a timer?",
                 'My note says "Do you remember making one?" Would a comma help?'):
        assert ordinary_reply_guidance(text) != CALLBACK_GUIDANCE


def test_imagined_offer_can_keep_its_detail_without_an_invented_origin():
    assert ordinary_reply_guidance("What would you bring them?") == OFFER_GUIDANCE
    assert hypothetical_offer({"offer": "a ribbon that glows"}) == "I’d offer a ribbon that glows."
    assert hypothetical_offer({"offer": "a ribbon I found in the attic"}) == "I’d offer a ribbon."
    assert hypothetical_offer({"offer": "a page from my own diary"}) == "I’d offer a page."
    assert hypothetical_offer({"offer": "I made a ribbon."}) == ""
