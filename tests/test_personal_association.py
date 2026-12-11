from contextlib import closing
from unittest.mock import Mock

import pytest

from app.core.conversation.personal_association import (
    accounts, association_reply, invites_association,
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


def test_normal_turn_delivers_one_sourced_response(tmp_path):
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
        reply = runner.run(key, "The hinge whistles. Does that remind you of anything?")
        assert reply.text == "Your brother heard the two-note whistle. He named it Cedar."
        assert db.get_message_row(reply.assistant_message_id).content == reply.text
        client.chat_stream.assert_called_once()
