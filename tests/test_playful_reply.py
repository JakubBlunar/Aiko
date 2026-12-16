import pytest

from app.core.conversation.clarification_reply import ordinary_reply_guidance
from app.core.conversation.playful_reply import (
    CALLBACK_GUIDANCE, OFFER_GUIDANCE, frame_playful_continuation, hypothetical_offer,
    personal_callback_reply,
)
from app.core.rag.recall_semantics import SELF_RECALL_HEADER


def test_old_joke_is_optional_and_a_request_to_stop_matters():
    from app.core.conversation.clarification_reply import KIND_REPLY
    from scripts.free_time_replay import jokes

    for case, _ in jokes():
        guide = ordinary_reply_guidance(case.message, case.history[-2][1], case.history[-1][1])
        assert (guide == KIND_REPLY) == (case.expected != "play")
    for line in ('He said "Please do not tease me."', "I'm upset. Can you call the venue?",
                 "I still think that was funny."):
        assert ordinary_reply_guidance(line, "I laughed.") != KIND_REPLY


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


@pytest.mark.parametrize("detail", [
    memory("Aiko embroidered stars on her own sleeve."),
    {"role": "assistant", "content": "I noticed stars on my sleeve."},
    {"role": "user", "content": "You saw some stars on your sleeve."},
])
def test_a_separate_owned_observation_can_ground_the_feature_in_a_joke(detail):
    choice = {"source": NOTE, "aside": {"who": "The moth", "modal": "might",
              "action": "count the stars on my sleeve"}}
    assert personal_callback_reply(choice, [memory(), detail]) == (
        "I once carved an acorn stamp for the envelopes. "
        "The moth might count the stars on my sleeve.")


@pytest.mark.parametrize("detail", [
    memory("Aiko saw stars on her sleeve."),  # whose sleeve is open
    memory("Aiko saw stars on her own sleeve.", mode="hypothetical"),
    memory("Mira saw stars on her own sleeve.", subject="user"),
    {"role": "user", "content": "I saw stars on my sleeve."},
    {"role": "user", "content": "You saw stars on my sleeve."},
    {"role": "user", "content": "You saw stars on your sleeve?"},
    {"role": "assistant", "content": "I looked for stars on my sleeve."},
    {"role": "assistant", "content": "I saw no stars on my sleeve."},
    {"role": "assistant", "content": "Picture the scene. I saw stars on my sleeve."},
    {"role": "assistant", "content": "I saw stars on my collar."},
    {"role": "assistant", "content": "I stitched my sleeve."},
])
def test_another_owner_or_unverified_feature_stays_in_the_joke(detail):
    choice = {"aside": {"who": "The moth", "modal": "might",
                        "action": "count the stars on my sleeve"}}
    assert "In my version" in personal_callback_reply(choice, [detail])


def test_existing_feature_does_not_establish_a_new_property_or_survive_a_denial():
    turns = [{"role": "assistant", "content": "I saw stars on my sleeve."}]
    choice = {"aside": {"who": "The moth", "modal": "might",
                        "action": "count the silver stars on my sleeve"}}
    assert "In my version" in personal_callback_reply(choice, turns)
    choice["aside"]["action"] = "count the stars on my sleeve"
    turns.append({"role": "assistant", "content": "I didn't see stars on my sleeve."})
    assert "In my version" in personal_callback_reply(choice, turns)


def test_a_proposed_action_needs_no_history_and_cannot_create_it():
    choice = {"aside": {"who": "The moth", "modal": "might",
                        "action": "let me in if I whistle a tune"}}
    line = personal_callback_reply(choice, [])
    assert line == "I can't place that detail. The moth might let me in if I whistle a tune."
    assert personal_callback_reply({"source": "I whistled a tune."}, [
        {"role": "assistant", "content": line}]) == "I can't place that detail."


@pytest.mark.parametrize("move", ["squint at the monogram", "inspect the scarf's monogram"])
def test_implied_owner_needs_independent_evidence_beyond_the_question(move):
    question = "Do you remember knitting the scarf? Would our moth inspect it for a monogram?"
    aside = {"who": "our moth", "modal": "might", "action": move}
    turns = [{"role": "assistant", "content": "I knitted a scarf."},
             {"role": "user", "content": "I saw a monogram on my scarf."}]
    choice = {"source": turns[0]["content"], "aside": aside}
    assert "In my version" in personal_callback_reply(choice, turns, question=question)
    turns.append(memory("Aiko saw a monogram on her own scarf."))
    assert personal_callback_reply(choice, turns, question=question) == (
        f"I knitted a scarf. Our moth might {move}.")


def test_observation_fragment_can_recall_only_the_full_supported_statement():
    choice = {"source": "ink on her own ticket", "reply": "I saw an enormous emerald ink blot."}
    assert personal_callback_reply(choice, [memory("Aiko spotted ink on her own ticket.")]) == (
        "I spotted ink on my own ticket.")


def test_embedded_actor_keeps_reflexive_ownership_open():
    note = "Aiko saw Mira draw stars on her own sleeve."
    choice = {"source": note, "aside": {"who": "The moth", "modal": "might",
              "action": "watch Mira draw stars on my sleeve"}}
    reply = personal_callback_reply(choice, [memory(note)])
    assert reply.startswith("I saw Mira draw stars on the sleeve. In my version,")


def test_missing_observation_leaves_room_to_search_or_imagine_the_feature():
    question = "Do you remember seeing a mark on your pass? Would the owl inspect it?"
    aside = {"who": "the owl", "modal": "would", "action": "inspect the pass for a seal"}
    assert personal_callback_reply({"aside": aside}, [], question=question) == (
        "I can't place that detail. The owl would inspect the pass for a seal.")
    aside["action"] = "inspect the seal"
    assert "In my version" in personal_callback_reply({"aside": aside}, [], question=question)


def test_keep_the_move_when_only_the_quoted_dialogue_contains_a_second_sentence():
    aside = {"who": "the owl", "modal": "might",
             "action": "tap the seal and mutter, 'Royalty? Surely not.'"}
    assert personal_callback_reply({"aside": aside}, []) == (
        "I can't place that detail. The owl might tap the seal.")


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
