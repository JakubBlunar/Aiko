from contextlib import closing
from types import SimpleNamespace
from unittest.mock import Mock

from app.core.conversation.shared_influence import (
    IMAGINED_TRIAL_GUIDANCE, OUTCOME_GUIDANCE, acknowledge_endpoint, check_influence,
    offered_directly, outcome_endpoint, reported_trial_sentences, separate_trial_result,
)
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import (
    AUTHOR, BORROWED, CARD, CONTRIBUTIONS, NOW, OFFER, START, TRIED, seed_rows,
)
from scripts.opinion_replay import FOLDING, MIXED, PRINTER, PROGRAMME


def test_shared_work_credit_after_reopening_each_history(tmp_path):
    expected = {
        "pitch": "I said, “We could", "corrected author": "Bea wrote", "editor": "Sol revised",
        "no correction": "I wrote", "no writer": "can't tell who wrote",
        "other project": "I wrote", "another medium": "Ren edited",
    }
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for owner, rows, question, _ in CONTRIBUTIONS:
            seed_rows(db, owner, rows)
            answer = check_influence(question, [], db, owner, owner + ":later", None).reply
            assert expected[owner] in answer
            if owner == "corrected author":
                assert "I wrote" not in answer


def test_credit_does_not_resolve_conflicts_by_recency_or_reuse_guesses(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(1, "user", "I wrote our welcome note."),
                              (2, "user", "Nia wrote the welcome note."),
                              (3, "assistant", "Actually, Jo wrote our welcome note."),
                              (4, "user", "Correction, Ben wrote our welcome note draft."),
                              (5, "user", "Maybe Bea wrote our welcome note.")])
        db.add_message("sam:other:noremember", "user", "Correction, Max wrote our welcome note.")
        answer = check_influence(AUTHOR, [], db, "sam", "sam:here", None).reply
        assert "more than one account" in answer and "Nia" in answer and "I wrote" in answer
        assert all(name not in answer for name in ("Jo", "Ben", "Max", "Bea"))
        assert not check_influence("Who wrote our note and why?", [], db, "sam",
                                   "sam:here", None).guidance


def test_volunteered_outcome_keeps_original_speaker_across_sessions(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        proposals = (("mine", "assistant", PROGRAMME), ("theirs", "user", PROGRAMME),
                     ("reported", "user", PRINTER))
        for owner, role, proposal in proposals:
            seed_rows(db, owner, [(4, role, proposal), (5, "assistant", "I like that idea.")])
            db.add_message(owner + ":private:noremember", "assistant", PROGRAMME)
            for news in (MIXED, FOLDING):
                result = check_influence(news, [], db, owner, owner + ":here", None)
                assert proposal in result.guidance and f'"speaker": "{role}"' in result.guidance
                assert result.reply == ""
        seed_rows(db, "mine", [(6, "user", PRINTER)])
        assert not check_influence(MIXED, [], db, "mine", "mine:here", None).guidance
        assert not check_influence(MIXED, [], db, "theirs", "theirs:here:noremember", None).guidance


def test_mixed_result_without_explicit_uptake_still_needs_one_supported_proposal(tmp_path):
    from scripts.proposal_cost_cases import IDEA, NEWS

    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(4, "assistant", IDEA)])
        assert IDEA in check_influence(NEWS, [], db, "sam", "sam:here", None).guidance
        assert not check_influence(NEWS, [], db, "other", "other:here", None).guidance
        seed_rows(db, "sam", [(7, "user", IDEA)])
        assert not check_influence(NEWS, [], db, "sam", "sam:here", None).guidance


def test_purpose_clause_does_not_make_an_earlier_action_a_suggestion(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    news = "The room booking came through and we played the whole duet!"
    with closing(db._get_conn()):
        for earlier, offered in (("I reserved the room so that we could play the duet.", False),
                                 ("We could reserve the room so we could play the duet.", True)):
            history = [SimpleNamespace(role="user", content=earlier, created_at=NOW.isoformat())]
            assert bool(check_influence(news, history, db, "sam", "sam:here", None).guidance
                        ) == offered


def test_volunteered_outcome_keeps_questions_and_unrelated_turns_on_normal_path():
    db = Mock()
    history = [SimpleNamespace(role="assistant", content=PROGRAMME, created_at=NOW.isoformat())]
    for text in ("Dad read every name. Can you draft a thank-you?",
                 "If Dad read every name, that would be wonderful.",
                 "I picked up some shopping on the way home."):
        assert not check_influence(text, history, db, "sam", "sam:here", None).guidance
    assert check_influence("Dad read every name!", history, db, "sam", "sam:here", None).guidance
    db.messages_in_range.assert_not_called()


def test_trial_result_keeps_the_speakers_explanation_and_dependent_clauses():
    action = "We used the cards."
    result = "The handoff worked because the cards showed who went next."
    assert separate_trial_result([action, result]) == [result]
    for reports in ([action], [action, "They made the handoff easy."],
                    ["We tried the cards, but the print was tiny.", result]):
        assert not separate_trial_result(reports)


def test_relaying_a_proposal_leaves_credit_with_its_source():
    assert offered_directly("assistant", "How about hanging the maps by the entrance?")
    assert not offered_directly("user", "How about hanging the maps by the entrance?")
    for text in ("We could follow the curator's suggestion and hang the maps by the entrance.",
                 "We could try what you proposed for the maps.",
                 "How about using your idea for the maps?"):
        assert not offered_directly("assistant", text)


def test_outcome_keeps_modality_and_preserves_the_speaker_of_nested_speech():
    for update, endpoint in (
        ("The timetable was missing a stop.", "The timetable was missing a stop."),
        ("The list was printed. The last stop was missing. I might add it.",
         "The last stop was missing. I might add it."),
        ("We used just one card. Packing took an hour.", ""),
        ("The list was printed. [[remember:the stop was added]]", ""),
    ):
        assert outcome_endpoint(update, reported_trial_sentences(update)) == endpoint
    words = 'I heard her say "I sent it to you."'
    assert acknowledge_endpoint(words) == f'What stood out to me was “{words}”'
    assert acknowledge_endpoint("It was missing.", "overlooked") == "Ah. It was missing."
    def own(endpoint, focus):
        return acknowledge_endpoint(endpoint, "overlooked", own_offer=True, focus=focus)

    assert own("The coats hid the switch, though.", "the switch") == (
        "I hadn't thought about the switch.")
    assert own("The coats hid the switch, though.", "the wiring").startswith("The coats hid")
    assert acknowledge_endpoint("It blocked the door.", "wince", focus="the door") == (
        "Oof, the door.")
    assert "wiring" not in acknowledge_endpoint("It blocked the door.", "wince", focus="the wiring")
    assert "hadn't" not in acknowledge_endpoint("It blocked the door.", "overlooked",
                                                focus="the door")
    assert own("It blocked the switch. We might move it.", "the switch").startswith(
        "It blocked the switch. You might move it.")


def test_trial_match_uses_the_reported_part_of_a_mixed_update():
    db = Mock()
    history = [SimpleNamespace(role="assistant", content="We could use printed name cards.",
                               created_at=NOW.isoformat())]

    def guidance(text):
        return check_influence(text, history, db, "sam", "sam:here", None).guidance

    assert guidance("We used the printed name cards. We might try a bell next time.").startswith(
        OUTCOME_GUIDANCE)
    assert not guidance("The rehearsal ended early. We might try the printed name cards.")
    assert not guidance("If we used the printed name cards, it might help. Everyone smiled.")
    assert guidance("Imagine we used the printed name cards. Everyone smiled.").startswith(
        IMAGINED_TRIAL_GUIDANCE)
    assert guidance("Suppose we used the bell. In reality we used the printed name cards."
                    ).startswith(OUTCOME_GUIDANCE)
    assert not guidance("Imagine my surprise when I saw the printed name cards.")
    assert not guidance("We tried the printed name cards. Could you draft a thank-you?")
    db.messages_in_range.assert_not_called()


def test_followup_resolves_current_topic_to_original_roles_and_dates(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [CARD, OFFER, TRIED, BORROWED,
                  (9, "user", "I tried your pottery idea."), (10, "user", "A postcard question?")])
        seed_rows(db, "elsewhere", [(7, "user", "My secret postcard project.")])
        db.add_message("sam:x:noremember", "user", "My secret postcard idea.")
        mid = db.add_message("sam:here", "user", "Whose idea was it?")
        history = [SimpleNamespace(role="user", content=START)]
        result = check_influence("Whose idea was it?", history, db, "sam", "sam:here", mid)
        assert OFFER[2] in result.guidance and TRIED[2] in result.guidance
        assert '"speaker": "assistant"' in result.guidance and "2026-06-08" in result.guidance
        assert "pottery" not in result.guidance and "secret" not in result.guidance
        missing = check_influence("Whose idea was it?", [], db, "sam", "sam:here", mid)
        assert "unclear" in missing.guidance
        unrelated = check_influence("Did I ever try coffee?", [], db, "sam", "sam:here", mid)
        assert not unrelated.guidance


def test_attribution_changes_with_evidence_and_specific_contribution(tmp_path):
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def reply():
            return check_influence("Did I ever try your one-line postcard idea?", [],
                                   db, "sam", "sam:here", None).reply

        seed_rows(db, "sam", [CARD, OFFER, (4, "user", "I used your dating idea for postcards.")])
        assert "haven't found" in reply()
        seed_rows(db, "sam", [(8, "user", "I tried your one-line idea.")])
        assert "You said" in reply() and "haven't found" not in reply()
        seed_rows(db, "sam", [(5, "assistant", "We could add one line to the menu.")])
        assert "haven't found" in reply()
        seed_rows(db, "sam", [(10, "user", "I didn't try the one-line postcard idea.")])
        assert "didn't try" in reply()


def test_reading_origin_preserves_roles_and_isolates_unrelated_histories(tmp_path):
    from app.core.conversation.taste_development import check_taste
    from scripts.longitudinal_reasoning_replay import LAST_LINE, READING

    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for owner, rows, _, _ in READING:
            seed_rows(db, owner, rows)
            result = check_taste(LAST_LINE, "", db, owner, owner + ":current", None)
            if owner == "origin missing":
                assert "can't trace" in result.reply and "Friday" not in result.guidance
            else:
                assert ("You said" if owner == "your observation" else "I said") in result.reply
                speaker = "user" if owner == "your observation" else "assistant"
                assert any('"speaker": "' + speaker + '"' in line and "Friday" in line
                           for line in result.guidance.splitlines() if '"sent"' in line)
        owner = READING[0][0]
        seed_rows(db, owner, [(14, "assistant", "On rereading the last line of the clock poem "
                               "I noticed it rhymes with midnight.")])
        def read(question):
            return check_taste(question, "", db, owner, owner + ":current", None)
        assert "Which scene" in read(LAST_LINE).reply
        assert "midnight" in read("What won you over on the clock poem?").guidance
        assert not read("Who noticed the lights were on?").guidance


def test_feature_questions_link_the_specific_proposal_and_project(tmp_path):
    from scripts.cognition_transfer_cases import L69
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for label, rows, question, _ in L69:
            seed_rows(db, label, [(day or 12, role, msg) for day, role, msg in rows])
            reply = check_influence(question, [], db, label, label + ":now", None).reply
            if label in {"other source", "gap", "only other work"}:
                assert "can't trace" in reply, label
                continue
            speaker = "You said" if ("user" in label or label in {"L69a", "reversed"}) else "I said"
            assert reply.startswith(speaker), (label, reply)
            assert "wrote" not in reply and "Hill Book Two" not in reply


def test_feature_reference_needs_an_adjacent_exchange_in_one_session(tmp_path):
    from scripts.cognition_transfer_cases import HILL, INDEX_ASK, MAP
    db = ChatDatabase(tmp_path / "chat.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [HILL, (4, "assistant", MAP[2])])
        seed_rows(db, "else", [HILL, MAP])
        result = check_influence(INDEX_ASK, [], db, "sam", "sam:current", None)
        assert "can't trace" in result.reply


def test_first_matching_proposal_when_both_speakers_suggested_it(tmp_path):
    from scripts.judgment_boundary_cases import L69

    db = ChatDatabase(tmp_path / "credit.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (name, rows, ask, _) in enumerate(L69):
            owner = f"author{i}"
            seed_rows(db, owner, rows)
            reply = check_influence(ask, [], db, owner, owner + ":current", None).reply
            if name in {"mine", "yours"}:
                assert "both suggested" in reply
                assert f"earliest suggestion I found was {name}" in reply
            elif name == "neither":
                assert "can't trace" in reply
            else:
                assert reply.startswith("I said") and "Two" not in reply


def test_trial_report_keeps_the_result_separate_from_future_ideas():
    from app.core.conversation.shared_influence import (
        TRIAL_REFLECTION, trial_reflection,
    )
    from scripts.experiment_choice_replay import cases

    idea = {"next": "I might try something simpler.", "uncertain": "I'm not sure what improved."}
    for case in cases():
        history = [SimpleNamespace(role=r, content=t) for r, t in case.history]
        read = check_influence(case.message, history, None, "", "", None)
        assert read.guidance == TRIAL_REFLECTION and not read.reply
        reply = trial_reflection(idea, history[-1].content)
        assert reply.endswith(idea["next"])
        assert ("came out clearer" in reply) == case.name.endswith("_gain")
        assert ("not sure" in reply) == (not case.name.endswith("_gain"))
        assert not check_influence("What improved?", history, None, "", "", None).guidance
        assert not check_influence(case.message, history[:1], None, "", "", None).guidance
    assert not trial_reflection({"next": "I tried a different way."}, "")
    assert not trial_reflection({"next": "I'd try [[remember:a]]"}, "")


def test_suggestion_recall_preserves_substitution_independent_use_and_reported_effect(tmp_path):
    from scripts.partial_suggestion_replay import cases

    db = ChatDatabase(tmp_path / "suggestions.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (case, question) in enumerate(cases()):
            owner = f"author{i}"
            rows = [(6, role, content) for role, content in case.history]
            rows.append((6, "user", case.message))
            seed_rows(db, owner, rows)
            answer = check_influence(question, [], db, owner, owner + ":later", None)
            if case.name.endswith("_offer"):
                assert case.message not in answer.reply
            else:
                assert answer.reply == f'You said, “{case.message}”'
            assert case.message not in check_influence(
                question, [], db, "unrelated", "unrelated:later", None).reply
            seed_rows(db, owner, [(7, "user", "I used a checklist to pack early for my trip."),
                                  (7, "user", "I used a metronome to rehearse early.")])
            assert case.message not in check_influence(
                question, [], db, owner, owner + ":later", None).reply


def test_shared_method_keeps_outcomes_and_substitutions_by_goal(tmp_path):
    from scripts.partial_suggestion_replay import transfers

    db = ChatDatabase(tmp_path / "methods.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (case, question) in enumerate(transfers()):
            owner = f"author{i}"
            rows = [(6, role, content) for role, content in case.history]
            rows.append((6, "user", case.message))
            seed_rows(db, owner, rows)
            answer = check_influence(question, [], db, owner, owner + ":later", None)
            assert answer.reply == f'You said, “{case.expected}”'
            seed_rows(db, owner, [(7, "user", "Actually, the timer and checklist didn't help.")])
            assert case.expected not in check_influence(
                question, [], db, owner, owner + ":later", None).reply


def test_only_the_two_original_first_person_favourites_can_settle_the_pair(tmp_path):
    from app.core.conversation.separate_accounts import separate_tastes

    db = ChatDatabase(tmp_path / "pair.db")
    ask = "Between folk and jazz, which was my favourite and which was yours?"
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def read(owner="sam", key="sam:later"):
            return separate_tastes(ask, db, owner, key, None)

        seed_rows(db, "sam", [(7, "user", "I like jazz best.")])
        assert not read()
        seed_rows(db, "sam", [(7, "assistant", "My favourite is folk.")])
        assert read() == "Your favourite was jazz. Mine was folk."
        assert not read("someone")
        assert not read(key="sam:hidden:noremember")
        seed_rows(db, "sam", [(8, "user", "Actually, I changed my mind about jazz.")])
        assert not read()
        seed_rows(db, "mira", [(7, "user", "I like jazz."),
                               (7, "assistant", "My favourite is folk.")])
        assert not read("mira", "mira:later")


def test_day_report_keeps_qualifiers_and_does_not_bridge_other_sessions(tmp_path):
    ask = "Did I mention which day our boat ride was? And what happened?"
    report = "Maybe Sunday. I spotted some seals!"
    pair = [(7, "user", "About our boat ride last week..."), (7, "assistant", "Was it Friday?")]
    db = ChatDatabase(tmp_path / "report.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer(owner):
            return check_influence(ask, [], db, owner, owner + ":later", None).reply

        seed_rows(db, "sam", [*pair, (7, "user", report)])
        assert answer("sam") == f'You said, “{report}”'
        seed_rows(db, "sam", [(7, "user", "Wait, I'm mixing two days up.")])
        assert not answer("sam")
        seed_rows(db, "pat", [*pair, (8, "user", report)])
        assert not answer("pat")
        seed_rows(db, "rae", [*pair, (7, "user", "Maybe Sunday?")])
        assert not answer("rae")


def test_two_views_retain_original_speakers_and_require_shared_subject(tmp_path):
    ask = "What did each of us think about our new logo?"
    first = "I thought our new logo felt dated."
    second = "I think our new logo looks classic."
    db = ChatDatabase(tmp_path / "views.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer():
            return check_influence(ask, [], db, "sam", "sam:later", None).reply

        seed_rows(db, "sam", [(7, "assistant", first), (7, "user", second)])
        assert answer() == f'I said, “{first}” You said, “{second}”'
        seed_rows(db, "sam", [(9, "user", "I take that back.")])
        assert not answer()
        seed_rows(db, "ria", [(7, "user", first), (7, "assistant", second.replace("logo", "ad"))])
        assert not check_influence(ask, [], db, "ria", "ria:later", None).reply


def test_direct_offer_and_later_named_trial_need_separate_evidence(tmp_path):
    question = "Who suggested early walks? Did we try them, and do we both want to keep them?"
    for label, between, report, valid in (
        ("named", "Let's try that once.", "We tried early walks this week.", True),
        ("pronoun", "Let's try that once.", "We tried them this week.", False),
        ("different", "Let's try that once.", "We tried early walks with Jo.", False),
        ("retracted", "Actually, forget that.", "We tried early walks this week.", False),
        ("competing", "How about early walks?", "We tried early walks this week.", False),
    ):
        db = ChatDatabase(tmp_path / (label + ".db"))
        with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
            seed_rows(db, "sam", [(4, "assistant", "How about early walks instead?"),
                                  (4, "user", between),
                                  (4, "assistant", "I'll be ready for early walks."),
                                  (7, "user", report),
                                  (7, "assistant", "I liked early walks."),
                                  (7, "user", "That was convenient once.")])
            seed_rows(db, "other", [(3, "user", "How about early walks?")])
            reply = check_influence(question, [], db, "sam", "sam:later", None).reply
            assert reply.startswith("I suggested it.") == valid
            if valid:
                assert "convenient once" in reply and "keep" not in reply
                seed_rows(db, "sam", [(8, "user", "I changed my mind about early walks.")])
                assert not check_influence(question, [], db, "sam", "sam:later", None).reply


def test_shared_trial_distinguishes_proposal_experiment_and_two_reactions(tmp_path):
    ask = "Who suggested early walks? Did we try them, and do we want to keep them?"
    db = ChatDatabase(tmp_path / "practice.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def read():
            return check_influence(ask, [], db, "sam", "sam:later", None)

        seed_rows(db, "sam", [(7, "user", "How about early walks?")])
        assert not read().reply
        seed_rows(db, "sam", [(7, "assistant", "We tried early walks on Monday."),
                              (7, "user", "I liked early walks."),
                              (7, "assistant", "That was convenient once.")])
        assert read().reply == (
            'You suggested it. I said, “We tried early walks on Monday.” '
            'You said, “I liked early walks.” I said, “That was convenient once.”')
        assert not check_influence(ask.replace("early", "late"), [], db,
                                   "sam", "sam:later", None).reply.startswith("You suggested")
        seed_rows(db, "sam", [(9, "user", "How about early walks instead?")])
        assert not read().reply
