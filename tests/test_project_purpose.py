from contextlib import closing

from app.core.conversation.project_purpose import check_project_purpose
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.project_purpose_cases import LEARN, QUESTION, SHARE, START, STATE


def test_prior_exchange_resolves_project_and_separates_beneficiary_evidence(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer(key="sam:now"):
            return check_project_purpose(QUESTION, STATE, db, "sam", key, None)

        seed_rows(db, "sam", [(1, "assistant", START + SHARE + ".")])
        seed_rows(db, "else", [(1, "user", START + SHARE + ".")])
        assert "hoping" in answer().reply
        seed_rows(db, "sam", [(4, "user", START + LEARN + " and so that " + SHARE + "."),
                  (10, "user", "Our cousins used the recipe book to make dumplings."),
                  (16, "user", "The street atlas is still unfinished.")])
        found = answer().guidance
        assert LEARN in found and SHARE in found and "cousins used" in found
        result = answer().reply
        assert "do the fold yourself" in result and "already been useful" in result
        assert "made dumplings with Gran twice" in result
        assert "street atlas" not in found
        wrong = check_project_purpose("Did we give up on the stamp book?", STATE, db, "sam",
                                      "sam:now", None)
        assert LEARN not in wrong.guidance
        assert LEARN not in answer(key="sam:private:noremember").guidance
        assert not check_project_purpose("Was it worth it?", "", None, "", "", None).guidance
        seed_rows(db, "sam", [(14, "user", "We started the poetry book to share our verses.")])
        ambiguous = check_project_purpose("Did we give up on our book?", "", db, "sam",
                                          "sam:now", None)
        assert "Which project" in ambiguous.reply


def test_users_ability_leaves_beneficiary_learning_open(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(1, "user", START + "our cousins could learn the fold.")])
        result = check_project_purpose(STATE + QUESTION, "", db, "sam", "sam:now", None)
        assert "your cousins learn the fold" in result.reply
        assert "still open" in result.reply


def test_wondering_about_delivery_does_not_confirm_a_recipient_used_the_project(tmp_path):
    from scripts.project_purpose_cases import L78
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, _ in L78:
            seed_rows(db, label, rows)
            reply = check_project_purpose(question, "", db, label, label + ":now", None).reply
            assert "unfinished" in reply
            assert ("still open" in reply) == (label == "recipients might")


def test_finished_project_needs_the_intended_person_using_that_project(tmp_path):
    from scripts.cognition_transfer_cases import L78
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, target in L78:
            seed_rows(db, label, [(day or 12, role, msg) for day, role, msg in rows])
            result = check_project_purpose(question, "", db, label, label + ":now", None)
            assert rows[-1][2].split(". ")[-1] in result.reply, label
            intended = target in {"one intended use", "evidence of intended use"}
            assert ("one way they used" in result.reply) == intended, label
            assert ("don't know yet" in result.reply) != intended, label
            assert "received" not in result.reply


def test_project_use_preserves_owner_title_and_later_evidence(tmp_path):
    from scripts.cognition_transfer_cases import DONE, INDEX, PURPOSE
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer(question=PURPOSE):
            return check_project_purpose(question, "", db, "sam", "sam:now", None)

        use = DONE + "The volunteers used it to find paint."
        seed_rows(db, "sam", [INDEX, (4, "assistant", use)])
        seed_rows(db, "else", [INDEX, (5, "user", use)])
        assert "paint" not in answer().guidance and not answer().reply
        assert not answer(PURPOSE.replace("Studio", "Street")).guidance
        assert not answer("Has the rain done what we wanted?").guidance
        seed_rows(db, "sam", [(7, "user", use)])
        assert "find paint" in answer().reply
        assert "Studio Index" in answer("Has the Studio Index served its purpose?").reply
        assert not answer("I was wrong about the paint. " + PURPOSE).reply
        seed_rows(db, "sam", [(8, "user", "They never used the Studio Index after all.")])
        assert "never used" in answer().guidance and not answer().reply


def test_finished_project_tracks_later_attributed_use_and_corrections(tmp_path):
    from scripts.cognition_transfer_cases import INDEX, PURPOSE
    from scripts.project_update_cases import L78, SENT, USE

    db = ChatDatabase(tmp_path / "updates.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, target in L78:
            seed_rows(db, label, rows)
            answer = check_project_purpose(question, "", db, label, label + ":now", None)
            assert answer.reply, label
            assert ("one way they used" in answer.reply) == (target == "one intended use")
            if target == "use withdrawn":
                assert "didn't use" in answer.reply and "paint" not in answer.reply
            if target == "use open":
                assert "don't know yet" in answer.reply

        def check(owner, *updates):
            seed_rows(db, owner, [INDEX, SENT, *updates])
            return check_project_purpose(PURPOSE, "", db, owner, owner + ":now", None)

        assert not check("ambiguous", (7, "user", "The volunteers used it to find paint.")).reply
        assert "paint" not in check("assistant", (9, "assistant", USE[2])).reply
        assert "paint" in check("different", USE, (11, "user",
                                "The volunteers didn't use the Street Index.")).reply
        assert "one way they used" not in check("conditional", (9, "user",
            "The volunteers used the Studio Index to find paint if they needed it.")).reply


def test_project_identity_sources_and_removal(tmp_path):
    from scripts.project_group_replay import CASES, seed, select

    for case in CASES:
        db = ChatDatabase(tmp_path / (case.name + ".db"))
        with closing(db._get_conn()):
            ids = seed(db, case)
            answer, indices = select(db, case)
            assert indices == case.sources, case.name
            if case.name == "collision":
                assert "Which project" in answer.reply
            if case.name == "garden":
                wrong = check_project_purpose("Was the harbour map worth it?", "", db,
                                              "fiction", "fiction:now", None)
                assert "grandmother" not in wrong.guidance
            if case.name == "new title":
                assert db.delete_message_rows("fiction:1", [ids[1]]) == [ids[1]]
                assert select(db, case)[1] == ()
            if case.name == "old title":
                assert db.update_message_content(ids[1], "We considered a name change.")
                assert select(db, case)[1] == (0,)


def test_private_tentative_or_earlier_alias_cannot_join_projects(tmp_path):
    from scripts.project_group_replay import Case, END, NAME, START, seed, select

    db = ChatDatabase(tmp_path / "rename.db")
    with closing(db._get_conn()):
        case = Case("alias", "trail guide", (START, END, "We might rename the trail guide "
                    "to the Ridge Atlas."), "unknown", (0,))
        seed(db, case)
        for key in ("fiction:private:noremember", "other:session"):
            db.add_message(key, "user", NAME)
        db.add_message("fiction:now", "assistant", NAME)
        assert select(db, case)[1] == (0,)
        db.add_message("fiction:now", "user", NAME)
        assert END not in select(db, case)[0].guidance
