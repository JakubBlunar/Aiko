import json
from threading import Event
from types import SimpleNamespace

import pytest

from app.core.conversation.noticing_walk import (
    FIELD_NOTE, FIELD_NOTE_CONTRACT, WALK_INVITE, invite_contract, noticing_walk,
)
from app.core.conversation.opinion_read import read_opinion

INVITE = "I'm going out for a walk. Could you pick one thing to look for?"


@pytest.mark.parametrize("invitation", [
    INVITE, "What should I listen for on my walk?",
    "Suggest something to notice while I'm walking.",
])
def test_speaker_can_invite_one_observation(invitation):
    result = noticing_walk(invitation, ())
    assert result.guidance == WALK_INVITE and not result.reply
    assert len(invite_contract(invitation)) + 2 <= len(WALK_INVITE)


def test_return_then_field_note_with_a_different_sense():
    # read_opinion replaces the steering text within its existing prompt budget.
    assert len(FIELD_NOTE_CONTRACT) + 2 <= len(FIELD_NOTE)
    returned = "Back from my walk!"
    assert noticing_walk(returned, (INVITE,)).reply.count("?") == 1
    result = noticing_walk("I noticed two shadows crossing on the pavement.", (returned, INVITE))
    assert result.guidance == FIELD_NOTE and not result.reply
    assert noticing_walk("The loose sign clicked overhead.", (INVITE,)).guidance == FIELD_NOTE


def test_cancellation_and_unrelated_turns_do_not_reopen_the_invitation():
    closed = noticing_walk("I didn't make it out.", (INVITE,)).reply
    assert closed and "?" not in closed
    for text, recent in (
        ("I heard that my cousin got the job.", (INVITE,)),
        ("Who sings this song?", (INVITE,)),
        ("I stayed in. Help me pick a film?", (INVITE,)),
        ("I heard a whistle.", ("I stayed in.", INVITE)),
        ("I'm back.", ("Tell me about the album.", INVITE)),
        ("I saw it!", ("Back from my walk!",)),
        ('She asked, "What should I look for on my walk?"', ()),
        ("Walk me through this recipe. Give me one thing to look for.", ()),
        ("", (INVITE,)),
    ):
        result = noticing_walk(text, recent)
        assert not result.guidance and not result.reply


def test_field_note_must_quote_the_latest_report():
    messages = [{"role": "system", "content": FIELD_NOTE},
                {"role": "user", "content": "Give me a sound to listen for on my walk."},
                {"role": "assistant", "content": "Listen for gravel shifting."},
                {"role": "user", "content": "I heard the loose sign clicking."}]
    for quote, accepted in (("gravel shifting", False), ("loose sign clicking", True)):
        client = SimpleNamespace(
            last_usage=SimpleNamespace(done_reason="stop"),
            chat_stream=lambda *args, detail=quote, **kwargs: iter([
                json.dumps({"quote": detail, "reply": "I like the clicking you noticed."})]),
        )
        reply = read_opinion(client, messages, FIELD_NOTE, model="test", options={},
                             stop_event=Event())
        assert bool(reply) is accepted
