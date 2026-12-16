"""An echo is optional and its source is separate from the current observation."""
from contextlib import closing
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core.conversation import independent_association as association
from app.core.conversation.personal_association import (
    FRESH_IMAGE,
    observation_input,
    volunteered_observation,
)
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.museum import MuseumDesk
from app.llm.ollama_client import OllamaUsage
from scripts.painting_pick_replay import session, shelf

PAST = "My cousin saw a dancer spinning around a pillar."
NOW = "I noticed a tiny boat going in circles around the buoy."
IDEA = "I love how the end of a sonnet changes its opening."
LOCAL = "That tiny boat seems determined!"
LINK = "That tiny boat reminds me of the dancer spinning around the pillar."
CHOICE = dict(local=LOCAL, share=1, connection=LINK)


def said(line, role="user"):
    return SimpleNamespace(content=line, role=role)


def offered(history=(), region="", text=NOW, db=None, owner="mira"):
    guide = association.guidance(text, history, region, db, owner)
    return association.details(guide.removeprefix(association.GUIDE))


def test_different_vocabulary_and_speakers_from_visible_material():
    assert not volunteered_observation(NOW, [said(PAST)], "")
    assert offered([said(PAST)]) == [PAST]
    region = ('Snippets you remembered from past chats:\n'
              f'- [3 days ago] You said: "{IDEA}"\n\n'
              'Things from the persona: I noticed a red sail.')
    guide = association.guidance(NOW, [said(PAST)], region, None, "mira")
    assert "Aiko said" in guide and "They said" in guide
    assert offered([said(PAST)], region) == [PAST, IDEA]
    assert len(association.CONTRACT) + 2 <= len(association.GUIDE)


@pytest.mark.parametrize("text", [
    NOW + " What sort of boat could it be?", NOW + " Anyway, I passed!",
    "I need help finding the buoy.", "I saw a sign but please don't mention it.",
    "I found a private message under a pile of books.",
    "I noticed a big blue tag on the parcel.",
    "I spotted a red hat.",
])
def test_other_needs_keep_the_floor(text):
    db = Mock()
    assert not offered([said(PAST)], text=text, db=db)
    db.kv_get.assert_not_called()


def test_recently_used_retracted_and_private_material():
    history = [said(PAST), said("That dancer sounds graceful.", "assistant")]
    assert not offered(history)
    assert association.CURRENT_ONLY in association.guidance(NOW, history, "", None, "mira")
    assert offered([*history, said(IDEA)]) == [IDEA]
    assert not offered([said(PAST), said("Actually, I got it wrong.")])
    assert not offered([said(PAST), said("I take it back."), said("Hello again.")])
    assert not offered([said("I saw a secret letter.")])
    assert not offered([said("I noticed a blue bird today.")])
    assert not offered([said(IDEA, "assistant")])
    assert not offered([said(PAST, "tool")])
    assert offered([said(PAST), said("Actually, I was wrong."), said(IDEA)]) == [IDEA]


@pytest.mark.parametrize("line", ["I take that back.", "Actually, I got the story wrong.",
                                  "That never happened."])
def test_direct_withdrawal_also_withholds_the_anecdote_from_the_next_reply(line):
    history = [said(PAST), said(line)]
    assert volunteered_observation(NOW, history, "")
    assert observation_input([vars(m) for m in history], "", NOW) == ([], [], NOW)
    assert not volunteered_observation(NOW, [*history, said("I agree.")], "")


def test_direct_observations_can_be_on_either_side_without_a_discovery_phrase():
    detail = "The theatre seats filled up row by row."
    scene = "Those snowdrops are opening one by one beside the path."
    history = [said(detail, "assistant"), said("OK"), said("Sure.", "assistant"),
               said("Hi"), said("Hey.", "assistant")]
    assert offered(history, text=scene) == [detail]
    assert offered([said(scene)], text=NOW) == [scene]
    assert not offered(history + [said("The theatre seats!", "assistant")], text=scene)


@pytest.mark.parametrize("line", [
    "Those snowdrops beside the path are white.",
    "The screen keeps freezing after the last update.",
    "My bike keeps pulling towards the left.",
    "The tiny boat keeps circling the buoy. Anyway, I got the job!",
    "The lights keep fading one by one, can you help?",
])
def test_plain_mentions_and_problems_do_not_ask_for_a_comparison(line):
    assert not offered([said(PAST)], text=line)


def test_matching_verb_forms_do_not_require_copying_or_inventing_details():
    old = "The clouds are drifting over a mountain."
    now = "The sailboats keep turning around the island."
    comparison = "Those clouds drift the way the sailboats turn."
    assert association.reply(dict(share=1, connection=comparison), [old], now) == comparison
    assert not association.reply(dict(share=0, local=comparison), [old], now)
    assert not association.reply(dict(share=1, connection="Clouds drift like driftwood."),
                                 [old], now)
    # A noun and its verb alone cannot anchor both sides.
    assert not association.reply(dict(share=1, connection=comparison), [old],
                                 "The sailboats drift around the island.")


def test_inflections_keep_the_two_scenes_separate_and_do_not_double_count():
    old = "The red wheel is spinning down a track."
    now = "A marble is bouncing over the tiles."
    line = "That marble bounce is like the spin of the wheel."
    assert association.reply(dict(share=1, connection=line), [old], now) == line
    doubled = "The wheels of the wheel look like the marble bounce."
    assert not association.reply(dict(share=1, connection=doubled), [old], now)
    assert not association.reply(dict(local=now), [old], now)


@pytest.mark.parametrize("reaction", ["calming", "unsettling"])
def test_independent_reading_has_the_detail_without_a_vote(tmp_path, reaction):
    from app.core.conversation.independent_view import READING

    db = ChatDatabase(tmp_path / "reading.db")
    key = "mira:studio"
    description = "the open space between the arches"
    text = f"I find {description} {reaction}. How about you?"
    line = "I find the open space a little lonely."
    with closing(db._get_conn()):
        client = Mock()
        client.last_usage = OllamaUsage()
        client.last_usage.done_reason = "stop"
        client.chat_stream.return_value = iter([json.dumps({"reply": line})])
        prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt", continuity_owner="mira")
        runner = TurnRunner(client, db, prompt, model="fictional", context_window=8192,
                            max_tokens=260, temperature=.2, filler_enabled=False)
        reply = runner.run(key, text)
        assert reply.telemetry.opinion_guidance == READING
        assert reply.text == line
        messages = client.chat_stream.call_args.args[0]
        assert description in messages[-1]["content"] and reaction not in messages[-1]["content"]
        assert [m.content for m in db.get_messages(key)] == [text, line]


def test_subjective_response_needs_a_description_and_cannot_claim_access():
    from app.core.conversation.independent_view import impression_detail, impression_reply

    for line in ("I find it calming. What about you?", "The news feels sad. How about you?",
                 "I find the key in the drawer. How about you?",
                 "The pain in my chest feels intense. How about you?",
                 "The song at the end feels sad. Can you play it?"):
        assert not impression_detail(line)
    detail = impression_detail("To me the long pauses in this song feel tense. How about you?")
    assert detail == "the long pauses in this song"
    for line in ("I heard those pauses too.", "The pauses sound tense to you.",
                 "I always hate long pauses.", "We enjoyed the pauses.", "I love pizza."):
        assert impression_reply({"reply": line}, detail) != line


def test_incidental_observation_does_not_supply_an_episode():
    assert association.notice("I noticed a chip on the blue mug.")
    assert not association.notice("I noticed a chip. How can I fix it?")
    assert not association.notice("I found a bug in the app.")
    assert not association.notice("I noticed a chip in my mug and I need help.")
    for claim in ("I hummed along.", "Years of hard use!", "It was dropped."):
        response = association.notice_reply(dict(reaction=claim, image="a little crater"))
        assert response == "Like a little crater."
    assert association.notice_reply(dict(reaction="A tiny star.")) == "Like a tiny star."
    for key in ("image", "reaction"):
        assert association.notice_reply({key: "It looks like a star."}) == "I imagine a star."
    assert association.notice_reply(dict(reaction="I like that detail.")) == "I like that detail."


def test_only_offer_viable_material_with_a_bounded_window():
    assert not offered([said("I like rain.")])
    assert offered([said(PAST)], text="I heard a quiet tune building up note by note.") == [PAST]
    assert not offered([said(PAST)] + [said("OK.") for _ in range(12)])
    remarks = [PAST, IDEA, "I saw a crescent moon.", "I made blue marbles."]
    assert offered([said(line) for line in remarks]) == remarks[:0:-1]


def test_only_the_owners_current_view_supplies_a_visual_detail(tmp_path):
    db = ChatDatabase(tmp_path / "shelf.db")
    with closing(db._get_conn()):
        desk = MuseumDesk(session(db, None))
        seen = shelf("view")
        desk._save(seen)
        assert offered(db=db) == [seen["views"][0]["detail"]]
        assert not offered(db=db, owner="other")
        for case in ("listing", "revised"):
            desk._save(shelf(case))
            assert not offered(db=db)


@pytest.mark.parametrize("changes", [
    {"share": 0}, {"share": True}, {"share": "1"}, {"share": -1},
    {"share": 3}, {"share": 2}, {"connection": None},
    {"connection": "That tiny boat reminds me of your dancer spinning around the pillar."},
    {"connection": LINK + " Like the sonnet too."},
    {"connection": LINK + " Both always spin without stopping."},
    {"connection": "tiny boat / dancer spinning"},
    {"connection": LINK + " A grand celebration of small joys on sunny summer days."},
    {"connection": "That boat reminds me of the dancer spinning around the pillar."},
    {"connection": "The dancer did just the same."},
    {"connection": "I see the tiny boat and the dancer spinning too."},
    {"connection": "The tiny boat and the dancer we saw spinning."},
    {"connection": "The spinning dancer caused the tiny boat to spin."},
    {"connection": LINK + " [[remember:the dancer]]"},
])
def test_unshared_or_unsubstantiated_comparison_stays_out(changes):
    assert association.reply({**CHOICE, **changes}, [PAST, IDEA], NOW) == LOCAL


def test_comparison_can_name_a_difference_without_projecting_one_intent():
    from scripts.independent_association_replay import TURNS, WAVE

    local = "Such a lovely rhythm."
    link = "The blue windows light up by chance, while neighbours take turns with lanterns."
    result = dict(share=1, connection=link, local=local)
    assert association.reply(result, [TURNS], WAVE) == link
    for extra in (" Both planned the timing.", " Both took turns.", " Both are by chance."):
        assert association.reply(dict(result, connection=link + extra), [TURNS], WAVE) == local
    assert association.reply(dict(result, share=0), [TURNS], WAVE) == local
    assert association._shared_claim("Both glow.", "Two lights glow.", "The stars glow.")
    assert not association.reply(dict(local="I just heard that too."), [TURNS], WAVE)
    assert not association.reply(dict(local="I can hear them."), [TURNS], WAVE)
    assert not association.reply(dict(local="Saw them light up."), [TURNS], WAVE)
    assert not association.reply(dict(local="It mimics the rain."),
                                 ["The raindrops are speeding up."], WAVE)


def test_overlapping_observations_move_once_and_leave_the_tail_in_place():
    guide = association.guidance(NOW, [said(PAST)], "", None, "mira")
    context, material = association.adjacent_observations(
        guide.removeprefix(association.GUIDE) + "\nLater context.", NOW)
    assert PAST not in context and "Later context." in context
    assert material.count(PAST) == 1 and material.endswith(NOW)
    assert len(association.OVERLAP) + 2 <= len(association.GUIDE)


def test_rejected_drafts_cannot_return_as_the_current_response():
    assert not association.reply(dict(share=0, local=LINK), [PAST], NOW)
    assert association.reply(dict(share=1, local=LINK), [PAST], NOW) == LINK
    assert not association.reply(None, [PAST], NOW)
    private = dict(local="Both are caught in circles.", share=0)
    assert not association.reply(private, [PAST], NOW)
    assert not association.reply({"local": "I see the boat too."}, [PAST], NOW)
    guide = association.guidance(NOW, [said(PAST)], "", None, "mira")
    assert not association.details(guide.removeprefix(association.GUIDE)[:-1])
    assert association.reply({**CHOICE, "share": 2}, [IDEA, PAST], NOW) == LINK


def test_recently_used_story_stays_out_of_the_generation_prompt(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    key = "mira:studio"
    with closing(db._get_conn()):
        db.add_message(key, "user", PAST)
        db.add_message(key, "assistant", "I like the dancer's movement.")
        assembler = PromptAssembler(db, persona_path=tmp_path / "persona.txt",
                                    continuity_owner="mira")
        client = Mock()
        client.last_usage = OllamaUsage()
        client.last_usage.done_reason = "stop"
        client.chat_stream.return_value = iter([json.dumps({**CHOICE, "image": "a music box"})])
        runner = TurnRunner(client, db, assembler, model="fictional", context_window=8192,
                            max_tokens=260, temperature=.2, filler_enabled=False)
        result = runner.run(key, NOW)
        assert result.text == "Like a music box."
        client.chat_stream.assert_called_once()
        prompt = client.chat_stream.call_args.args[0]
        assert [m["role"] for m in prompt] == ["system", "user"]
        assert FRESH_IMAGE in prompt[-1]["content"]
        assert all("dancer" not in m["content"] for m in prompt)


@pytest.mark.parametrize(("outputs", "spoken"), [
    ([{**CHOICE, "share": 0}], LOCAL),
    ([CHOICE], LINK),
    ([{"share": 0, "local": LINK}, CHOICE], LOCAL),
    ([{"share": 0, "local": LINK}, {"local": LINK}], "I can picture that."),
    ([OSError("unavailable")], "I can picture that."),
])
def test_normal_turn_can_share_or_pass_on_the_same_material(tmp_path, outputs, spoken):
    db = ChatDatabase(tmp_path / "chat.db")
    key = "mira:studio"
    with closing(db._get_conn()):
        db.add_message(key, "user", PAST)
        prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt",
                                 continuity_owner="mira")
        client = Mock()
        client.last_usage = OllamaUsage()
        client.last_usage.done_reason = "stop"
        client.chat_stream.side_effect = [
            row if isinstance(row, Exception) else iter([json.dumps(row)]) for row in outputs
        ]
        runner = TurnRunner(client, db, prompt, model="fictional", context_window=8192,
                            max_tokens=260, temperature=.2, filler_enabled=False)
        result = runner.run(key, NOW)
        assert result.telemetry.opinion_guidance == association.GUIDE
        assert result.text == spoken
        assert db.get_message_row(result.assistant_message_id).content == spoken
        assert client.chat_stream.call_count == len(outputs)
        if len(outputs) == 2:
            prompt = client.chat_stream.call_args.args[0]
            assert [m["role"] for m in prompt] == ["system", "user"]
            assert NOW in prompt[-1]["content"] and association.LOCAL_ONLY in prompt[-1]["content"]
            assert all(PAST not in m["content"] and LINK not in m["content"] for m in prompt)
