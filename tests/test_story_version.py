from contextlib import closing

from app.core.conversation.shared_creation import check_shared_creation
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.story_version_cases import KEEP, OTHER, PITCH, RESUME


def test_continue_with_the_kept_detail_without_printing_the_brief():
    from app.core.conversation.story_version import continue_version

    brief = "the red ribbon. The tower stays here."
    assert continue_version(brief, "a red ribbon flickers.") == "A red ribbon flickers."
    assert continue_version(brief, "A blue ribbon falls.") == (
        "The red ribbon. A blue ribbon falls.")
    assert not continue_version(brief, "[[remember:a ribbon]]")


def test_reconstruct_only_the_named_branch_and_recheck_after_deletion(tmp_path):
    db = ChatDatabase(tmp_path / "works.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def answer(text=RESUME, key="sam:new"):
            return check_shared_creation(text, "", db, "sam", key, None)

        seed_rows(db, "sam", [PITCH, KEEP, OTHER])
        seed_rows(db, "other", [PITCH, (8, "user", "Use that ending.")])
        assert not answer(key="sam:private:noremember").guidance
        assert not answer("I saw a tower today.").guidance
        chosen = answer()
        assert "footsteps in the waves" in chosen.guidance
        assert "cliff" in chosen.guidance
        assert not any(w in chosen.guidance for w in ("walks away", "rocks", "thunder"))
        assert "walks away" in answer("What was the rejected ending of our Beacon story?").reply
        db.execute_commit("DELETE FROM messages WHERE content=?", (KEEP[2],))
        assert answer().reply.endswith("?")
        seed_rows(db, "sam", [(13, "user", "For our Beacon story, let's use that ending.")])
        assert "walks away" in answer().guidance
        assert "footsteps in the waves" not in answer().guidance


def test_unrelated_or_assistant_decision_does_not_accept_a_proposal(tmp_path):
    db = ChatDatabase(tmp_path / "works.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [PITCH, (8, "assistant", "Let's use that ending."),
                              (8, "user", "Use that ending.")])
        answer = check_shared_creation(RESUME, "", db, "sam", "sam:new", None)
        assert answer.reply.endswith("?")


def test_harbor_scene_uses_only_the_accepted_detail_and_keeps_supplied_characters(tmp_path):
    from scripts.creative_boundary_cases import L97

    db = ChatDatabase(tmp_path / "drafts.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (case, rows, request, _) in enumerate(L97):
            owner = f"author{i}"
            seed_rows(db, owner, rows)
            answer = check_shared_creation(request, "", db, owner, owner + ":now", None)
            assert "silver bird" not in answer.guidance
            if case in {"drop", "open"}:
                assert answer.reply.endswith("?")
            elif case == "recover":
                assert "dropped" in answer.reply and "floats away" in answer.reply
            else:
                assert not answer.reply
                assert ("floats away" in answer.guidance) == (case == "use")
                assert ("Jo rings" in answer.guidance) == (case == "named character")
                assert ("I ring" in answer.guidance) == (case == "narrator")
                if case == "keep":
                    assert "golden awning" in answer.guidance and "quay" in answer.guidance


def test_a_retained_part_is_the_only_source_after_an_unrelated_detour(tmp_path):
    from scripts.story_version_cases import branch_cases

    db = ChatDatabase(tmp_path / "branches.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for name, (dialogue, question) in branch_cases():
            pitch, focus = name.split("_")
            seed_rows(db, name, [(8, role, text) for role, text in dialogue])
            chosen = check_shared_creation(question, "", db, name, name + ":now", None)
            assert chosen.guidance
            if focus == "none":
                assert chosen.reply.endswith("?")
                continue
            assert not chosen.reply
            scene = chosen.guidance
            who, place, noise = (("queen", "greenhouse", "bells") if pitch == "Cirrus"
                                 else ("thief", "lodge", "thunder"))
            assert (who in scene) == (focus == "all")
            assert (place in scene) == (focus in {"all", "place", "setting"})
            assert (noise in scene) == (focus in {"all", "named", "sound"})
            assert "kettle" not in scene


def test_uncertain_parts_do_not_reintroduce_the_rest_of_a_scene():
    from app.core.conversation.story_version import _KEEP, _selected_part

    assert _KEEP.fullmatch("keep that sound.")[1] == "that sound."
    assert not _KEEP.fullmatch("keep that other one.")

    assert not _selected_part("a man waves in a park and dances in a shed", "setting")
    assert not _selected_part("a bird flies to the sound of pipes and leaves", "sound")
    assert not _selected_part("a bird sings", "sound")
    assert not _selected_part("the doors close in a room where a boy waits", "setting")
    assert _selected_part("a door closes inside the gallery", "setting") == "the gallery"
