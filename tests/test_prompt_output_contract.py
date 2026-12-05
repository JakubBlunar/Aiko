"""A small golden contract across prompt assembly, streaming and storage."""
from contextlib import closing
from unittest.mock import Mock

import pytest

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.ollama_client import OllamaUsage


@pytest.mark.parametrize("offer_cue", [False, True])
@pytest.mark.parametrize("tagged", [False, True])
def test_one_turn_from_optional_context_to_delivery(tmp_path, offer_cue, tagged):
    persona = tmp_path / "persona.txt"
    identity = "You are Aiko, speaking with Robin."
    persona.write_text(identity, encoding="utf-8")
    cue = "Quiet curiosity: how the ticket printer works."
    handling = "Share the thought if it fits the conversation."
    (tmp_path / "conditional_handling.txt").write_text(
        f"Quiet curiosity:\n- {handling}\n", encoding="utf-8",
    )
    visible = "The ticket reads 1234567."
    spoken = "The ticket reads a large number."
    user = "I found the ticket from the fair."
    chunks = (["[[reac", "tion:warm]]", visible, "[[remem", "ber:Robin kept the ticket.]]"]
              if tagged else [visible])
    model = Mock(last_usage=OllamaUsage())
    model.chat_stream.return_value = iter(chunks)
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()):
        assembler = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
        assembler.set_inner_life_providers(curiosity_seeds=lambda: cue if offer_cue else "")
        runner = TurnRunner(model, db, assembler, model="contract", context_window=8192,
                            max_tokens=256, temperature=0, filler_enabled=False)
        ui, speech = [], []
        result = runner.run(session_key="test:fair", user_text=user, on_token=ui.append,
                            on_tts_chunk=lambda text, mood: speech.append((text, mood)))
        model.chat_stream.assert_called_once()
        messages = model.chat_stream.call_args.args[0]
        system = messages[0]["content"]
        assert messages[0]["role"] == "system" and identity in system
        assert messages[-1] == {"role": "user", "content": user}
        assert (cue in system, handling in system) == (offer_cue, offer_cue)
        if offer_cue:
            assert system.index(identity) < system.index(cue) < system.index(handling)
        assert result.reaction == ("warm" if tagged else "neutral")
        assert ("[[remember:Robin kept the ticket.]]" in result.raw_text) == tagged
        assert "".join(ui) == result.text == visible
        assert speech == [(spoken, result.reaction)]
        assert [(row.role, row.content) for row in db.get_messages("test:fair")] == [
            ("user", user), ("assistant", visible),
        ]
