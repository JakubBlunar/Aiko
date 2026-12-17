"""An offered object and a remembered interest have different sources."""
import json
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.conversation import independent_association as association
from app.core.conversation.exchange_context import gift_scope
from app.core.conversation.opinion_read import read_opinion
from app.core.conversation.recall_question import with_recall_scope


@pytest.mark.parametrize("text", [
    "I got you wrong.", "I sent an invitation.", "I bought her a camera.",
    "I bought you the camera, but I took it back.", "I sent you a cable. Can you use it?",
    "Pretend I made you this.", "I ordered you a top if you want it.",
])
def test_gift_news_is_not_an_instruction_for_other_turns(text):
    assert not gift_scope(text)


def test_current_intent_needs_its_own_words():
    text = "I brought you some chalk for drawing."
    assert gift_scope(text)
    assert gift_scope(text) != gift_scope(
        "I remembered you like drawing, so I brought you some chalk.")
    assert gift_scope(text) != gift_scope(
        "I brought you some chalk because I remembered you like drawing.")
    messages = [dict(role="system", content="- Possible personal connection. "
                     "Earlier commitment only."), dict(role="user", content=text)]
    assert "earlier intention" in with_recall_scope(messages, text)[-1]["content"]


@pytest.mark.parametrize("source,personal", [
    ("- Possible personal connection. Aiko (you) said", True),
    ("- Possible personal connection. Mira said", False),
    ("", False),
])
def test_only_a_visible_self_interest_can_inform_a_discovery(source, personal):
    captured = []

    def send(messages, **kwargs):
        captured.extend(messages)
        yield json.dumps({"reaction": "I love watching the migration!"})

    client = SimpleNamespace(chat_stream=send, last_usage=SimpleNamespace(done_reason="stop"))
    messages = [{"role": "system", "content": source + "\n" + association.NOTICE},
                {"role": "user", "content": "I found a book about the migration."}]
    answer = read_opinion(client, messages, association.NOTICE, model="test",
                          options={}, stop_event=Event())
    assert answer == "I love watching the migration!"
    assert (association.INTEREST_CONTRACT in captured[-1]["content"]) == personal
    assert len(association.INTEREST_CONTRACT) <= len(association.NOTICE)


def test_complete_opinion_about_the_reported_object_is_not_a_simile():
    observation = "I found a book about fossils."
    for sentence in ("A book on fossils is perfect.", "A book sounds lovely!",
                     "That sounds like a wonderful discovery."):
        assert association.notice_reply({"reaction": sentence}, observation=observation) == sentence
    assert association.notice_reply({"reaction": "A tiny star."},
                                    observation=observation) == "Like a tiny star."
    for unsupported in ("A book I read is perfect.", "I saw those fossils.",
                        "I love the way you described the fossils."):
        assert association.notice_reply({"reaction": unsupported},
                                        observation=observation) != unsupported
