from contextlib import closing

from app.core.conversation.taste_development import check_taste
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from scripts.longitudinal_reasoning_replay import NOW, seed_rows
from scripts.perspective_replay import EXCEPTION, LETTER, NEW_ENDINGS, TIDY


def test_newer_scoped_taste_only_applies_to_matching_work(tmp_path):
    from scripts.perspective_replay import FERRY, FRAMES, FRAME_PICK

    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [TIDY, (8, "assistant", LETTER), *FRAMES])
        def choose(question):
            return check_taste(question, "", db, "sam", "sam:now", None)

        assert FRAMES[1][2] in choose(FRAME_PICK).guidance
        colour = choose(FRAME_PICK.replace("monochrome", "full-colour")).guidance
        assert FRAMES[0][2] in colour and FRAMES[1][2] not in colour
        choice = choose(FERRY)
        assert LETTER in choice.guidance and "frame" not in choice.guidance
        assert not choice.reply  # The two actual passages are hers to weigh.
        assert not choose("Which would you keep for the picnic, lemonade or cider?").guidance


def test_celebrating_a_win_leaves_room_for_a_separate_personal_reason(tmp_path):
    from scripts.perspective_replay import CHEER, ENCORE, PRIZE, REPLAY, SUPPORT, TRIO

    db = ChatDatabase(tmp_path / "festival.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def choose(question=REPLAY):
            return check_taste(question, "", db, "sam", "sam:now", None).guidance

        seed_rows(db, "sam", [SUPPORT, PRIZE, (11, "assistant", CHEER)])
        assert not choose()
        seed_rows(db, "sam", [TRIO, (12, "user", ENCORE)])
        assert TRIO[2] in choose() and CHEER not in choose() and ENCORE not in choose()
        seed_rows(db, "other", [(12, "assistant", ENCORE)])
        assert ENCORE not in choose()
        mixed = "I love seeing your favourite win, but " + ENCORE + " Only this encore, though."
        seed_rows(db, "sam", [(13, "assistant", mixed)])
        assert mixed in choose() and TRIO[2] not in choose()
        assert not choose("Can you replay that set?")


def test_enjoying_a_win_for_someone_is_distinct_from_a_feature_winning_her_over():
    from app.core.conversation.taste_development import _taste_remark

    assert not _taste_remark("I love how happy you are about the prize.")
    assert not _taste_remark("I liked seeing your pick win.")
    general = "I love seeing the underdog win."
    assert _taste_remark(general) == general
    reason = "I love that the quiet ending won me over."
    assert _taste_remark(reason) == reason


def test_passage_choice_checks_the_scene_and_the_speaker_independently():
    import json

    from app.core.conversation.taste_development import grounded_taste_pick, paired_passages
    from scripts.perspective_replay import FERRY

    passages = paired_passages(FERRY)
    basis = "I like leaving a character's next choice open"
    pick = {"pick": 1, "basis": basis}
    def rows(speaker):
        return json.dumps({"sent": "2026-06-02", "speaker": speaker, "quote": LETTER})

    reply = grounded_taste_pick(pick, passages, rows("assistant"))
    assert "first version" in reply and basis in reply
    swapped = grounded_taste_pick({**pick, "pick": 2}, passages[::-1], rows("assistant"))
    assert "second version" in swapped and passages[0] in swapped
    assert basis not in grounded_taste_pick(pick, passages, rows("user"))
    assert not grounded_taste_pick({**pick, "pick": 3}, passages, rows("assistant"))
    assert "first version" in grounded_taste_pick({**pick, "basis": None}, passages, "")
    assert not paired_passages("Which would you keep?")


def test_factual_difference_preserves_order_and_abstains_on_other_questions():
    from app.core.conversation.taste_development import answer_states, paired_passages
    from scripts.perspective_replay import FERRY

    passages = paired_passages(FERRY)
    assert answer_states(passages) == ("answered", "open")
    assert answer_states(passages[::-1]) == ("open", "answered")
    assert answer_states(("Nia wonders who wrote the letter", passages[1])) == ("open", "open")
    assert not answer_states(("Nia might learn who wrote the letter", passages[1]))
    assert not answer_states(("Nia fails to learn who wrote the letter", passages[1]))
    assert not answer_states((passages[0], "she never learns who painted the sign"))


def test_refinement_belongs_to_speaker_with_original_scope(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [TIDY, (12, "user", LETTER), (15, "assistant", EXCEPTION),
                  (17, "assistant", "I prefer oak for the kitchen.")])
        seed_rows(db, "other", [(16, "assistant", "I like unhappy endings.")])
        db.add_message("sam:else:noremember", "assistant", "I prefer bleak endings.")
        mid = db.add_message("sam:now", "user", NEW_ENDINGS)
        result = check_taste(NEW_ENDINGS, "", db, "sam", "sam:now", mid)
        assert TIDY[2] in result.guidance and EXCEPTION in result.guidance
        assert LETTER not in result.guidance and "the kitchen" not in result.guidance
        assert "unhappy" not in result.guidance and "bleak" not in result.guidance
        assert not check_taste(NEW_ENDINGS, "", db, "sam", "sam:x:noremember", mid).guidance
        assert not check_taste("Translate this ending", "", None, "", "", None).guidance


def test_new_choice_follows_the_qualified_reason_across_swapped_labels(tmp_path):
    db = ChatDatabase(tmp_path / "fiction.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        seed_rows(db, "sam", [TIDY, (12, "assistant", LETTER)])
        def answer(q):
            return check_taste(q, "", db, "sam", "sam:now", None).reply

        assert "pick B" in answer(NEW_ENDINGS)
        assert "pick A" in answer(NEW_ENDINGS.replace("In A", "In B").replace("B stops", "A stops"))
        assert not answer(NEW_ENDINGS.replace("both reveal", "don't reveal"))

        seed_rows(db, "sam", [(13, "assistant", "I like wool for winter hats because it is warm.")])
        question = "Which fabric would you pick for a winter hat, cotton or wool?"
        assert "choose wool" in answer(question)
        assert not answer(question.replace("winter", "summer"))


def test_named_reading_traces_speakers_and_effect_separately(tmp_path):
    from scripts.cognition_transfer_cases import LIGHT, OBS, TAKE

    db = ChatDatabase(tmp_path / "reading.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        def read(owner, rows):
            seed_rows(db, owner, rows)
            return check_taste(LIGHT, "", db, owner, owner + ":now", None).reply

        for speaker, label in (("user", "yours"), ("assistant", "mine")):
            reply = read(speaker, [(3, speaker, OBS[2]), TAKE])
            assert label in reply and OBS[2] in reply and TAKE[2] in reply
        for index, wrong in enumerate((
            "Is there a reflection in Last Light?", "Maybe a reflection in Last Light.",
            "The reflection in Last Light Returns is a clue.",
            "Jo said the reflection in Last Light is strange.",
        )):
            reply = read(str(index), [(3, "user", wrong), TAKE])
            assert wrong not in reply and "can't tell" in reply and TAKE[2] in reply
        assert TAKE[2] not in read("only", [OBS])
        assert OBS[2] not in read("after", [TAKE, (8, "user", OBS[2])])
        assert OBS[2] not in check_taste(LIGHT, "", db, "user", "other:now", None).reply


def test_natural_question_keeps_credit_separate_from_a_reaction(tmp_path):
    from scripts.cognition_transfer_cases import L86, MOON, REED, WIND

    db = ChatDatabase(tmp_path / "source.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (name, rows, _, _) in enumerate(L86):
            if not name.startswith("reed "):
                continue
            owner = f"reader{i}"
            seed_rows(db, owner, rows)
            answer = check_taste(REED, "", db, owner, owner + ":now", None).reply
            if name == "reed reported":
                assert "can't tell" in answer and "yours" not in answer
                assert "You said" in answer and "Jo noticed" in answer
            else:
                assert WIND in answer
                assert ("mine" if name == "reed mine" else "yours") in answer
            assert (MOON in answer) == (name not in {"reed uncertain", "reed sequel"})


def test_only_the_speakers_own_applicable_soundtrack_reason_is_selected(tmp_path):
    from scripts.judgment_boundary_cases import L70

    db = ChatDatabase(tmp_path / "sound.db")
    with closing(db._get_conn()), timephrase.scoped_now(lambda: NOW):
        for i, (label, rows, ask, _) in enumerate(L70[:3]):
            owner = f"listener{i}"
            seed_rows(db, owner, rows)
            choice = check_taste(ask, "", db, owner, owner + ":current", None)
            assert ("carries the beat" in choice.guidance) == (label == "specific")
            assert ("room for voices" in choice.guidance) == (label != "specific")
            assert bool(choice.reply) == (label == "specific")


def test_simple_taste_pick_keeps_the_model_choice_and_rejects_bad_fields():
    from app.core.conversation.taste_development import named_options, personal_pick

    names = named_options("Which would you choose, plain or bright red?")
    assert personal_pick({"pick": 2, "quality": "warmth"}, names) == (
        "I'd choose bright red for the warmth.")
    assert personal_pick({"pick": 1, "quality": "soft blue"}, named_options(
        "Which would you choose, blue or pink?")) == "I'd go with the soft blue."
    for quality in (None, "null", "none", "<tag>", "the people in the room", []):
        assert personal_pick({"pick": 1, "quality": quality}, names) == "I'd choose plain."
    for pick in (0, 3, True, "2", None):
        assert not personal_pick({"pick": pick}, names)
    assert not named_options("Which one, A or B or C?")
    assert not named_options("Really? Which one, A or B?")
