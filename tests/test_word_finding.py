from types import SimpleNamespace

from app.core.conversation.word_finding import HINT_GUIDANCE, first_letter, word_finding


def row(role, text):
    return SimpleNamespace(role=role, content=text)


def test_last_request_changes_help_level_only_in_a_word_search():
    setup = "There's a word for a baby swan. Let me think."
    assert word_finding(setup, []).reply == "Take your time."
    history = [row("user", setup), row("assistant", "Take your time.")]
    assert word_finding("Actually, give me a hint.", history).guidance == HINT_GUIDANCE
    history += [row("user", "Actually, give me a hint."), row("assistant", "It starts with C.")]
    assert "Name your best candidate" in word_finding("Okay, tell me the word.", history).guidance
    assert not word_finding("Just give me a hint.", []).guidance
    assert not word_finding('She wrote, "There is a word for it. Let me think."', []).guidance
    assert not word_finding("Don't give me a hint.", history).guidance
    assert not word_finding("Actually, give me a hint.", history + [
        row("user", "Now for a crossword."), row("assistant", "Sure.")]).guidance


def test_first_letter_keeps_the_candidate_private_and_uncertainty_open():
    assert first_letter({"candidate": "cygnet"}).endswith(" C.")
    assert first_letter({"candidate": "c"}).endswith(" C.")
    for candidate in (None, "null", "C or S", ["cygnet"]):
        assert first_letter({"candidate": candidate}) == "What else do you remember about it?"


def test_speaker_credit_requires_a_linked_exchange():
    question = "Which of us came up with the word 'cygnet'?"
    history = [row("user", "There's a word for a baby swan. Hang on."),
               row("assistant", "Take your time.")]
    assert not word_finding(question, history).reply
    assert not word_finding(question, history + [row("user", "Let's change the subject."),
                                                 row("assistant", "Cygnet.")]).reply
    solved = history + [row("user", "Cygnet! That was it."), row("assistant", "Cygnet, yes.")]
    assert word_finding(question, solved).reply.startswith("You supplied")


def test_archived_credit_requires_an_original_contiguous_search(tmp_path):
    from contextlib import closing

    from app.core.conversation.word_finding import archived_credit
    from app.core.infra.chat_database import ChatDatabase

    db = ChatDatabase(tmp_path / "credit.db")
    question = "Who supplied the word 'cygnet'?"
    with closing(db._get_conn()):
        for key in ("other:a", "r:noremember", "r:old"):
            start = db.add_message(key, "user", "There's a word for a baby swan. Give me a hint.")
            hint = db.add_message(key, "assistant", "It starts with C.")
            answer = db.add_message(key, "user", "Cygnet! That was it.")
            db.add_message(key, "assistant", "Cygnet, exactly.")
        assert not archived_credit(db, "r:noremember", question)
        assert not archived_credit(None, "r:new", "A cygnet!")
        assert archived_credit(db, "r:new", question) == (
            "You supplied the word cygnet.", [start, hint, answer])
        db.add_message("r:later", "user", "What's the word for a baby swan?")
        db.add_message("r:later", "assistant", "I saw a cygnet yesterday.")
        assert archived_credit(db, "r:new", question)[1] == [start, hint, answer]
        db.add_message("r:later", "user", "What's the word for a baby swan?")
        db.add_message("r:later", "assistant", "It's cygnet.")
        assert "Which time" in archived_credit(db, "r:new", question)[0]
