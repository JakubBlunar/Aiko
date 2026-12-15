from contextlib import closing

from app.core.conversation.shared_creation import check_shared_creation
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.shared_creation_cases import ASK, DOORS, INSIDE, MEET, REVISED, TRACES


def test_named_project_speakers_revisions_and_hard_conflict(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [DOORS, MEET, (10, "assistant", "I love the real station cafe."),
                  (12, "assistant", "In our library story I want a late supper.")])
        seed_rows(db, "other", [(15, "user", "I want a fire in our station story.")])
        def answer(text=ASK):
            return check_shared_creation(text, "", db, "sam", "sam:now", None)

        base = answer()
        assert DOORS[2] in base.guidance and MEET[2] in base.guidance and not base.reply
        assert not any(word in base.guidance for word in ("cafe", "supper", "fire"))
        seed_rows(db, "sam", [(13, "assistant", INSIDE[2])])
        assert "Which" in answer().reply
        revision = answer("I've changed my mind. The doors can open. " + ASK)
        assert not revision.reply and "Stage the scene outside" not in revision.guidance
        seed_rows(db, "sam", [(16, "assistant", TRACES[2])])
        assert answer().reply
        seed_rows(db, "sam", [(17, "assistant", REVISED[2])])
        assert not answer().reply and INSIDE[2] not in answer().guidance
        assert not answer("What would you add to our station timetable?").guidance
        assert not check_shared_creation(ASK, "", db, "sam", "sam:x:noremember", None).guidance


def test_suggested_access_keeps_a_locked_meeting_playable(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        condition = "In our tower story I want the doors to remain shut."
        scene = "For the tower story the two spies must meet inside. Nobody is inside yet."
        for owner, route in (("open", ""), ("known", " They can slip through a window.")):
            seed_rows(db, owner, [(1, "user", condition), (2, "assistant", scene + route)])
            result = check_shared_creation("What would you add to the tower story?", "", db,
                                           owner, owner + ":now", None)
            assert bool(result.reply) == (owner == "open")
            if route:
                assert "window" in result.guidance


def test_intervening_routes_and_edits(tmp_path):
    from scripts.access_route_cases import CASES, setup_chat

    for case, history, question, _ in CASES:
        db = ChatDatabase(tmp_path / (case + ".db"))
        with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
            seed_rows(db, "replay", history)
            setup_chat(case, db, None, None)
            answer = check_shared_creation(question, "", db, "replay", "replay:now", None)
            assert bool(answer.reply) == (case in {"other", "possible", "edited"})
            if not answer.reply:
                assert ("side window" if case == "archive" else "service tube") in answer.guidance
                assert "cargo tube" not in answer.guidance


def test_route_for_sound_and_revoked_routes_do_not_move_a_character():
    from app.core.conversation.shared_creation import _available_routes
    clauses = ["They can hear the other pilots through a vent.",
               "Both can climb in through the tube.", "The tube is now blocked."]
    rows = [dict(content=line, created_at="2026-06-01", message_id=i)
            for i, line in enumerate(clauses)]
    assert _available_routes(rows[:1]) == []
    assert _available_routes(rows[:2]) == [clauses[1]]
    assert _available_routes(rows) == []


def test_composed_story_uses_one_read_and_only_current_matching_evidence(tmp_path):
    from unittest.mock import patch

    from app.core.conversation import shared_creation
    from app.core.session.prompt_assembler import PromptAssembler
    from scripts.combined_reasoning_replay import ASK, CHOICE, CLUE, NEW, WISH

    db = ChatDatabase(tmp_path / "period.db")
    persona = tmp_path / "persona.txt"
    persona.write_text("Tell the story.", encoding="utf-8")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [(1, "user", WISH), (2, "user", CLUE),
                  (3, "user", CLUE.replace("station", "quarry")),
                  (4, "user", CHOICE), (5, "user", NEW),
                  (6, "user", "I want a submarine in our station story.")])
        seed_rows(db, "other", [(1, "user", CLUE.replace("danger", "peace"))])
        key = "sam:now"
        mid = db.add_message(key, "user", ASK)

        def prompt():
            assembler = PromptAssembler(db, persona_path=persona, continuity_owner="sam",
                                        continuity_max_messages=0)
            with patch.object(shared_creation, "remarks", wraps=shared_creation.remarks) as read:
                messages, tel = assembler.assemble_with_budget(
                    key, ASK, current_user_message_id=mid, context_window=8192, response_budget=240)
            assert read.call_count == 1
            assert not tel.decision_reply and not tel.opinion_guidance
            return messages[0]["content"]

        block = prompt()
        assert WISH in block and CLUE in block
        assert not any(word in block for word in ("quarry", "submarine", "peace", "all clear"))
        db._get_conn().execute("DELETE FROM messages WHERE content=?", (CLUE,))
        db._get_conn().commit()
        assert CLUE not in prompt()


def test_period_qualification_requires_one_creative_task():
    from app.core.conversation.shared_creation import period_scene
    from scripts.combined_reasoning_replay import ASK

    assert period_scene(ASK)
    assert period_scene(ASK.replace("station story", "sunken garden novel"))
    assert not period_scene("Given what we knew, were we wrong to choose that ending?")
    assert not period_scene(ASK + " Was it reasonable?")
    assert not period_scene(ASK.replace("story", "story or our forest tale"))
    assert not period_scene("What would you add to our station story?")


def test_two_writers_can_combine_adjacent_ideas_without_mixing_stories(tmp_path):
    from app.core.conversation.shared_creation import JOINT_LINES, joint_input
    from scripts.cognition_transfer_cases import MARSH, SCENE, TRACE

    db = ChatDatabase(tmp_path / "brief.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def read(owner, text=SCENE):
            return check_shared_creation(text, "", db, owner, owner + ":now", None)

        seed_rows(db, "sam", [MARSH, TRACE])
        assert all(r[2] in read("sam").guidance for r in (MARSH, TRACE))
        sources = read("sam").guidance.removeprefix(JOINT_LINES)
        request, rest = joint_input(SCENE, sources + "\nKeep this in the system.")
        assert request.startswith(SCENE + sources + "\n")
        assert request.endswith('"an approaching storm."')
        assert rest == "\nKeep this in the system."
        assert joint_input(SCENE, "\nSomething else.") == (SCENE, "\nSomething else.")
        assert not read("sam").reply
        assert not read("sam", SCENE.replace("both our ideas", "a rhyme")).guidance
        assert "two ideas" in read("other").reply
        seed_rows(db, "other", [MARSH, (6, "assistant", "I want a hint for the crossword.")])
        assert "mine" in read("other").reply
        assert "two ideas" in read("other", SCENE.replace("Low Marsh", "Low")).reply
        for owner, rows in (
            ("other_title", [(6, "assistant", "For our High Marsh story I want a rainbow.")]),
            ("gap", [(6, "user", "I also have another project."), TRACE]),
            ("late", [(7, "assistant", TRACE[2])]),
            ("question", [(6, "assistant", TRACE[2].replace(".", "?"))]),
            ("mundane", [(6, "assistant", "I'd like a cup of tea.")]),
        ):
            seed_rows(db, owner, [MARSH, *rows])
            assert "mine" in read(owner).reply
        seed_rows(db, "sam", [(7, "assistant", "I changed my mind about our Low Marsh story.")])
        assert "mine" in read("sam").reply


def test_two_lines_keep_the_model_images_without_allowing_extra_directions():
    from app.core.conversation.shared_creation import JOINT_CONTRACT, JOINT_LINES, joint_lines

    assert len(JOINT_CONTRACT) + 2 <= len(JOINT_LINES)
    opening = "The gate stood alone."
    closing_line = "Fresh oil shone on its hinges."
    assert joint_lines(dict(first=opening, second=closing_line)) == opening + "\n" + closing_line
    for extra in (None, {}, "", " ", opening, "contrasting line", "more\ntext",
                  "[[remember:fiction]]"):
        assert not joint_lines(dict(first=opening, second=extra))


def test_two_wishes_keep_the_event_direction_in_either_author_order(tmp_path):
    import json

    from app.core.conversation.shared_creation import JOINT_CONTRACT, JOINT_LINES, joint_input
    from scripts.cognition_independence_cases import L75

    db = ChatDatabase(tmp_path / "direction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for name, history, request, _ in L75:
            seed_rows(db, name, history)
            brief = check_shared_creation(request, "", db, name, name + ":now", None)
            assert brief.guidance.startswith(JOINT_LINES)
            latest, tail = joint_input(request, brief.guidance.removeprefix(JOINT_LINES))
            assert not tail
            question, *wishes, focus = latest.splitlines()
            clue = next(quote for _, _, quote in history if "sign " in quote)
            assert focus.endswith('"' + clue.split("sign ")[1].split(" ", 1)[1] + '"')
            assert len(focus) + len(JOINT_CONTRACT) + 3 <= len(JOINT_LINES)
            assert question == request
            quotes = [json.loads(row) for row in wishes]
            assert [r["speaker"] for r in quotes] == ["user", "assistant"]
            assert {r["speaker"]: r["quote"] for r in quotes} == {
                speaker: quote for _, speaker, quote in history}
            assert all(r["sent"] for r in quotes)


def test_foregrounding_a_clue_never_splits_a_qualification_or_invents_priority():
    import json

    from app.core.conversation.shared_creation import joint_input

    def sources(first, second):
        return "".join("\n" + json.dumps(dict(sent="a day ago", speaker=role, quote=quote))
                       for role, quote in (("user", first), ("assistant", second)))

    mood = "I want it to feel solemn."
    for pair in (
        (mood, "I want no hint of a wedding."),
        (mood, "I want a sign of spring. Except the flowers."),
        (mood, "I want a hint of " + "an elaborate procession " * 10),
        ("I want a trace of wind.", "I want a hint of rain."),
    ):
        original = sources(*pair)
        assert joint_input("Request", original) == ("Request" + original, "")
    qualified = "I want a sign that the ceremony is not over yet."
    request, _ = joint_input("Request", sources(mood, qualified))
    assert request.endswith('"the ceremony is not over yet."')
    assert "seconds after" not in request
    for phrase, target in [
        ("a festival about to start", "seconds before"),
        ("a festival just finished", "seconds after"),
        ("a festival that isn't just over", "clearly depict"),
        ("a festival just over or about to start", "clearly depict"),
    ]:
        quote = "I want a trace of " + phrase + "."
        for pair in ((mood, quote), (quote, mood)):
            request, _ = joint_input("Request", sources(*pair))
            assert target in request.splitlines()[-1]
            assert request.endswith('"' + phrase + '."')
    for prompt in ("Nobody is present.", "Keep everyone offstage."):
        text, _ = joint_input(prompt, sources(mood, "I want a sign of a race just over."))
        assert "objects only" in text
    assert "objects only" not in request
