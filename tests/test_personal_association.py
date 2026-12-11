from contextlib import closing
from unittest.mock import Mock

import pytest

from app.core.conversation.personal_association import (
    accounts, association_reply, invites_association, observation_accounts, observation_input,
    volunteered_observation,
)


@pytest.mark.parametrize("text", [
    "I turned the block sideways. Does that remind you of anything?",
    "The brass lid rings in thirds. Anything spring to mind?",
    "The pale shape keeps moving. It makes me think of a moth.",
])
def test_open_association_can_use_a_fresh_image(text):
    assert invites_association(text)


@pytest.mark.parametrize("text", [
    "Does that remind you of anything I told you?",
    "How do I fix it? Does that remind you of anything?",
    "Explain how the hinge works. Does that remind you of anything?",
    "Translate 'Does that remind you of anything?'",
    "I need to pack. Remind me of that.",
])
def test_other_requests_keep_their_own_routing(text):
    assert not invites_association(text)


def test_current_analogy_has_no_personal_episode_or_inline_write():
    assert association_reply({"source": 1, "image": "a hinge singing scales"}, []) == (
        "Like a hinge singing scales.")
    for image in ("my first violin", "a hinge I replaced", "a bell. We fixed one",
                  "[[remember:Aiko used to play violin]]", "null", None):
        assert association_reply({"image": image}, []) == "Nothing specific comes to mind."


@pytest.mark.parametrize("text", [
    "I noticed marks on the door. Can you come and look?",
    "The seam looks like a zipper. Anyway, the dress arrived!",
    "Translate 'it looks like a row of teeth'.",
    "I noticed a letter at the door.",
    "I noticed the arrangement. I need advice.",
    "I noticed a pale crescent; please just listen.",
])
def test_observation_leaves_other_needs_and_routine_news_alone(text):
    assert not volunteered_observation(text, [], "")


def test_plain_observation_can_use_a_matching_account_already_in_view():
    region = ('Snippets you remembered from past chats:\n'
              '- [6 days ago] You said: "We saw a copper spiral together on the cliff."')
    assert volunteered_observation("There was a copper spiral in the frost.", [], region)
    assert not volunteered_observation("There was a copper kettle in the window.", [], region)
    assert volunteered_observation("The frost looked like a little spiral.", [], "")


def test_spontaneous_choice_excludes_unrelated_and_already_voiced_accounts():
    account = ("user", "You and I saw a copper spiral. You called it Pepper.")
    context = [account, ("user", "My father polished his copper kettle.")]
    text = "There was a copper spiral in the frost."
    assert observation_accounts(context, text, []) == [account]
    said = "Oh! We saw a copper spiral. I called it Pepper. Such a funny name."
    assert not observation_accounts(context, text, [said])
    assert association_reply({"source": 99, "image": "my first kettle"}, [],
                             unsolicited=True) == "I can picture that."


def test_sequence_connection_needs_more_than_the_name_of_its_source():
    current = "The ticket machine rang two short notes, then one long note."
    topic = ("assistant", "We found the ticket machine near the ferry ramp.")
    detail = ("user", "You and I heard two short notes on the pier.")
    assert observation_accounts([topic, detail], current, []) == [detail]


def test_read_keeps_later_qualifications_with_a_numbered_account():
    turns = [{"role": "user", "content": "You and I saw a copper spiral over the door."},
             {"role": "user", "content": "Although I'm unsure who actually noticed it first."}]
    text = "There was a copper spiral in the frost."
    sources, labelled, latest = observation_input(turns, "", text)
    assert sources == [("user", turns[0]["content"])]
    assert labelled[0]["content"] == "Account 1: " + turns[0]["content"]
    assert labelled[1] == turns[1] and latest == text


def test_participant_correction_withholds_the_earlier_claim_only_after_it_is_made():
    original = {"role": "user", "content": "You and I saw a copper spiral over the door."}
    correction = {"role": "user", "content": "Actually, you weren't there with me."}
    request = "There was a copper spiral in the frost."
    assert not observation_input([original, correction], "", request)[0]
    assert observation_input([correction, original], "", request)[0]
    elsewhere = {"role": "user", "content": "You weren't at the wedding though."}
    assert observation_input([original, elsewhere], "", request)[0]


@pytest.mark.parametrize(("speaker", "line", "expected"), [
    ("user", "You and I saw the red lantern. You named it Pip.",
     "We saw the red lantern. I named it Pip."),
    ("user", "My aunt saw the red lantern. She named it Pip.",
     "Your aunt saw the red lantern. She named it Pip."),
    ("user", "We went with Jo.", "You told me, “We went with Jo.”"),
    ("user", "I imagined the two of us there.", "You told me, “I imagined the two of us there.”"),
    ("assistant", "We saw the lantern. I named it Pip.", "We saw the lantern. I named it Pip."),
    ("assistant", "I wanted to go yesterday.", "I said, “I wanted to go yesterday.”"),
])
def test_retelling_preserves_speaker_participants_and_scope(speaker, line, expected):
    assert association_reply({"source": 1}, [(speaker, line)]) == expected


def test_only_spoken_accounts_can_supply_a_story():
    system = ('An example from the persona: I saw a lighthouse.\n\n'
              'Snippets you remembered from past chats:\n'
              '- [3 days ago] You said: "I saw a bell."\n'
              '- [3 days ago] Mira said: "My uncle rang it."\n\n'
              'From your notes:\n- A bell rings in the story.')
    rows = accounts([{"role": "tool", "content": "I installed the bell."},
                     {"role": "user", "content": "Could you ring it?"},
                     {"role": "assistant", "content": "I saw a bell."}], system)
    assert rows == [("assistant", "I saw a bell."), ("user", "My uncle rang it.")]
    assert association_reply({"source": True}, rows) == "Nothing specific comes to mind."


def test_original_words_in_verified_reports_exclude_commentary_and_clipped_sources():
    system = ('My recollection as Aiko, in my own perspective:\n'
              '- Original words from Mira: "My sister saw the shadow." Mira owned the lantern.\n'
              '- Original words from Aiko: "I imagined the crescent."\n\n'
              'Snippets you remembered from past chats:\n- You said: "I thought it was done…"')
    assert accounts([], system) == [("user", "My sister saw the shadow."),
                                    ("assistant", "I imagined the crescent.")]


@pytest.mark.parametrize("text", [
    "The hinge whistles. Does that remind you of anything?",
    "There was a two-note whistle from the kettle.",
])
def test_normal_turn_delivers_one_sourced_response(tmp_path, text):
    from app.core.infra.chat_database import ChatDatabase
    from app.core.session.prompt_assembler import PromptAssembler
    from app.core.session.turn_runner import TurnRunner
    from app.llm.ollama_client import OllamaUsage

    db = ChatDatabase(tmp_path / "chat.db")
    key = "fiction:studio"
    with closing(db._get_conn()):
        db.add_message(key, "user", "My brother heard the two-note whistle. He named it Cedar.")
        prompt = PromptAssembler(db, persona_path=tmp_path / "persona.txt")
        client = Mock()
        client.last_usage = OllamaUsage()
        client.last_usage.done_reason = "stop"
        client.chat_stream.return_value = iter(['{"source":1,"image":null}'])
        runner = TurnRunner(client, db, prompt, model="fictional", context_window=8192,
                            max_tokens=260, temperature=.2, filler_enabled=False)
        reply = runner.run(key, text)
        assert reply.text == "Your brother heard the two-note whistle. He named it Cedar."
        assert db.get_message_row(reply.assistant_message_id).content == reply.text
        client.chat_stream.assert_called_once()
