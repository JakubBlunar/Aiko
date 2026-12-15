"""Chat recommendations share the museum's source checks, never its network access."""
from contextlib import closing
from datetime import timedelta
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.conversation import painting_choice as pick
from app.core.conversation.reference_answer import reference_answer
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.museum import MuseumDesk
from app.llm.chat_client import ChatUsage
from scripts.painting_pick_replay import KEPT, SEEN, session, shelf


@pytest.fixture
def desk(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        yield MuseumDesk(session(db, None))


def ask(desk, text=SEEN, previous="", prior="", owner="mira", at=None):
    return reference_answer(text, (previous,), desk.db, owner, "mira:art", 1,
                            prior_assistant=prior,
                            prior_assistant_at=at or timephrase.utcnow().isoformat())


def test_view_is_not_a_save_and_suggestions_are_not_recommendations(desk):
    state = shelf("two")
    state["views"].pop()
    state["pending"] = state.pop("saved")
    desk._save(state)
    assert ask(desk, KEPT).reply
    assert [c.title for c in ask(desk).cards] == ["Rain on a Window"]
    assert ask(desk, "Could you suggest a painting you've seen from your saved listings?").reply
    assert ask(desk, owner="other").reply
    choices = ask(desk, "Which painting would you pick for me?")
    assert "Claude Monet" in choices.guidance and "Rain on a Window" in choices.guidance
    assert "The Silent Orchestra" not in choices.guidance
    assert not pick.choose("What painting have you seen?", (), "", desk.db, "mira", "")
    assert "Rain on a Window" not in ask(desk, "Could you recommend a book?").guidance
    assert not ask(desk, "Can you look up a painting for me?").guidance


def test_revalidate_exact_source_and_time(desk):
    desk._save(shelf("detail"))
    earlier = timephrase.utcnow().isoformat()
    said = pick.reply({"pick": 1}, ask(desk).cards)

    def follow():
        return ask(desk, "Who painted it?", SEEN, said, at=earlier).reply

    assert "Attributed to Ava Merle" in follow()
    assert "Attributed" not in ask(desk, "Who painted it?", SEEN, "A story.", at=earlier).reply
    with timephrase.scoped_now(lambda: timephrase.parse_iso(earlier) + timedelta(days=31)):
        assert "Attributed" not in follow()
        assert ask(desk).reply
        desk._save(shelf("detail"))  # Even a new same-title viewing came after the pick.
        assert "Attributed" not in follow()
    desk._save(shelf("revised"))
    assert ask(desk).reply
    assert "amber" not in ask(desk, "Which painting did you see?").reply
    assert all(not c.detail for c in ask(desk, KEPT).cards)


def test_followups_require_adjacent_verified_pairs_and_original_view(desk):
    desk._save(shelf("two"))
    card = ask(desk).cards[1]
    now = timephrase.utcnow().isoformat()

    def pair(question, response):
        return [SimpleNamespace(role="user", content=question, created_at=now),
                SimpleNamespace(role="assistant", content=response, created_at=now)]

    first = pair(SEEN, card.describe("listing"))
    link = pair("Where can I find it?", card.url)
    credit = pair("And who painted it?", card.answer("credit"))
    other = pair("I made a kite.", "I love the idea.")

    def follow(rows):
        return pick.choose("And what did you notice about it?", (), "", desk.db, "mira", "",
                           history=rows)

    assert "blue arcs" in follow(first + link + credit).reply
    assert "not sure" in follow(first + pair("Where can I find it?", "Not a link.")).reply
    assert follow(first + other + link) is None

    def resume(owner="mira"):
        return reference_answer("About the artwork you picked, what did you see in it?",
                                (), desk.db, owner, "mira:art", 1, history=first + other).reply

    assert "blue arcs" in resume()
    assert "not sure" in resume("other")
    assert follow(first + link + [credit[1]]) is None
    assert follow(first + link * 5) is None
    assert "blue arcs" in follow(first + link * 4).reply
    # A newer request takes precedence even if its answer was a pass.
    assert "not sure" in follow(first + link + pair(SEEN, "I'll pass.")).reply
    with timephrase.scoped_now(lambda: timephrase.parse_iso(now) + timedelta(days=1)):
        desk._save(shelf("two"))
        assert "not sure" in follow(first + link).reply
        assert "not sure" in resume()


def test_same_title_does_not_bind_two_identities(desk):
    state = shelf("detail")
    state["saved"][0]["title"] = state["saved"][1]["title"]
    desk._save(state)
    assert "same title" in ask(desk).reply and "same title" in ask(desk, KEPT).reply
    assert "Which one" in ask(desk, "Who painted Rain on a Window?").reply
    assert "Rain on a Window" not in ask(desk, "Could you recommend a painting?").guidance


@pytest.mark.parametrize("number", [0, -1, 3, True, 1.0, "1", None, {}, []])
def test_pass_or_invalid_number_never_invents_a_title(desk, number):
    desk._save(shelf("two"))
    line = pick.reply({"pick": number, "reply": "I went to a gallery."}, ask(desk).cards)
    assert "pass" in line and "gallery" not in line


def test_accept_only_exact_excerpt_from_the_selected_card(desk):
    desk._save(shelf("two"))
    cards = ask(desk).cards

    def share(value):
        return pick.reply({"pick": 2, "share": value}, cards)

    assert "stillness" in share(cards[1].reaction)
    assert "Three blue arcs" in share(cards[1].detail)
    assert "unsettling" not in share(cards[0].reaction)
    assert "arcs" not in share(cards[1].detail + " I painted those arcs.")


def test_reaction_is_optional_and_is_not_sight(desk):
    desk._save(shelf("open"))
    said = pick.reply({"pick": 1, "share": "reaction"}, ask(desk).cards)
    assert "reproduction" in said
    assert "left that open" in ask(desk, "Did you like it?", SEEN, said).reply
    assert "amber" in ask(desk, "What did you notice in it?", SEEN, said).reply
    desk._save(shelf("listing"))
    said = pick.reply({"pick": 1, "share": "detail"}, ask(desk, KEPT).cards)
    assert "listing" in said
    assert "listing" in ask(desk, "Have you actually seen it?", KEPT, said).reply


@pytest.mark.parametrize("finish", ["stop", "length"])
def test_normal_turn_uses_one_choice_and_no_external_tools(desk, tmp_path, finish):
    desk._save(shelf("two"))
    persona = tmp_path / "persona.txt"
    persona.write_text("Talk naturally.", encoding="utf-8")
    prompt = PromptAssembler(desk.db, persona_path=persona, continuity_owner="mira")
    client, registry = MagicMock(), MagicMock()
    registry.__len__.return_value = 1

    def stream(messages, *, surface, **kwargs):
        assert surface == "opinion_read" and kwargs["format_json"]
        assert messages[-1]["content"].endswith(pick.CONTRACT)
        assert pick.GUIDE not in messages[0]["content"]
        assert "Three blue arcs" in messages[0]["content"]
        client.last_usage = ChatUsage(done_reason=finish)
        return iter([json.dumps(dict(pick=2, share="reaction", reply="An imaginary visit"))])

    client.chat_stream.side_effect = stream
    runner = TurnRunner(client, desk.db, prompt, model="fixture", context_window=8192,
                        tool_registry=registry, max_tokens=192, temperature=0, filler_enabled=False)
    tokens = []
    line = runner.run("mira:art", SEEN, on_token=tokens.append).text
    assert "".join(tokens) == line
    next_line = runner.run("mira:art", "What did you notice in it?").text
    if finish == "stop":
        assert "Silent Orchestra" in line and "stillness" in line and "arcs" not in line
        assert "Three blue arcs" in next_line and "amber" not in next_line
    else:
        assert "pass" in line and "not sure" in next_line
    assert "imaginary" not in line and "pick" not in next_line
    assert client.chat_stream.call_count == 1
    assert not registry.method_calls
    # Ordinary turn policy withholds incomplete model turns from durable history.
    stored = [m.content for m in desk.db.get_messages("mira:art", limit=6)
              if m.role == "assistant"]
    assert stored == ([line, next_line] if finish == "stop" else [next_line])
