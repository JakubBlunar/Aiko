from contextlib import closing

from app.core.conversation.audience_draft import brief, draft_prompt
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from scripts.audience_draft_replay import captions


def test_public_copy_does_not_consume_or_expose_private_context(tmp_path):
    db = ChatDatabase(tmp_path / "draft.db")
    with closing(db._get_conn()):
        persona = tmp_path / "persona.txt"
        persona.write_text("Secret nickname", encoding="utf-8")
        db.add_message("fiction:here", "user", "Secret earlier story")
        prompt = PromptAssembler(db, persona_path=persona, continuity_owner="fiction")
        calls = []
        prompt.set_relevant_context_provider(lambda *a, **k: calls.append(a) or "Secret evidence")
        for case, question in captions():
            if case.expected == "private":
                assert not brief(question)
                continue
            for retry in (True, False):
                messages, report = prompt.assemble_with_budget(
                    "fiction:here", question, context_window=8192, response_budget=256,
                    aggressive=retry)
                assert [m["role"] for m in messages] == ["system", "user"]
                assert messages[-1]["content"] == question
                assert "Secret" not in str(messages)
                assert report.practical_reply_kind == "audience_draft"
                assert not report.history_tokens and not report.rag_tokens
                assert 0 < report.prompt_tokens_estimate < report.budget_tokens
        assert not calls


def test_public_copy_is_a_writing_request_and_does_not_cut_a_brief_in_half():
    assert brief("Could you draft an announcement for our newsletter?")
    assert not brief('She said "Write a public caption for my photo."')
    assert not brief("Write a private description for my journal.")
    assert not brief("What did I say about the public announcement?")
    messages, _ = draft_prompt("lengthy " * 2048, 1024, 256)
    assert "shorter brief" in messages[-1]["content"]


def test_release_only_the_detail_the_recipient_is_reported_to_have_seen(tmp_path):
    db = ChatDatabase(tmp_path / "draft.db")
    ask = ("Draft a note to Dana about the trip. You can mention the gift "
           "if they know about it. Just the note.")
    with closing(db._get_conn()):
        def prompt(text=ask, key="fiction:return"):
            return brief(text, db, "fiction", key)

        source = "I made a red journal for Dana. It's a surprise."
        reveal = "I gave it to Dana and she unwrapped it."
        db.add_message("other:earlier", "user", source)
        db.add_message("other:earlier", "user", reveal)
        assert "journal" not in prompt()
        db.add_message("fiction:earlier", "user", source)
        db.add_message("fiction:earlier", "assistant", "Nice!")
        assert "journal" not in prompt() and "gift" not in prompt()
        db.add_message("fiction:earlier", "user", reveal)
        assert "red journal" in prompt()
        assert "surprise" not in prompt()
        assert "journal" not in prompt(key="fiction:x:noremember")
        assert "journal" not in prompt(ask.replace("they know", "Jon knows"))
        assert "journal" not in prompt("Write a letter to Dana.")
        db.add_message("fiction:earlier", "user", "Correction, Dana hasn't opened it.")
        assert "journal" not in prompt()


def test_proximity_alone_is_not_a_reveal():
    from scripts.audience_draft_replay import surprises

    for _case, question in surprises():
        assert "present" not in brief(question)
        assert "surprise" not in brief(question)
        assert "atlas" not in brief(question)
        assert "scarf" not in brief(question)
