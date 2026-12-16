from app.core.conversation.practical_options import described_options


REQUEST = "I'd love a view. Which would you suggest, the lower room or the upper hall?"
FIRST = "The lower room has a balcony."
SECOND = "The upper hall is quiet."


def test_choice_is_the_models_and_only_selected_feature_is_used():
    pair = described_options(REQUEST, [FIRST], ((42, "fiction:old", SECOND),), "")
    assert REQUEST in pair.material(REQUEST)
    assert "balcony" in pair.reply({"pick": "the lower room"})
    assert "quiet" in pair.reply({"pick": "upper hall"})
    assert "balcony" not in pair.reply({"pick": "upper hall", "reply": "The hall has a balcony."})
    named = {"pick": "the lower room", "suggest": "How about the lower room?"}
    assert pair.reply(named).startswith("How")
    assert "balcony" not in pair.reply({"pick": "upper hall", "suggest": "The hall has a balcony."})
    assert "not sure" in pair.reply({"pick": None})
    for invalid in (True, 1, 2, "hall", "the other hall", ["the upper hall"]):
        assert "not sure" in pair.reply({"pick": invalid})


def test_one_part_is_not_the_entire_option():
    detail = "The entrance to the upper hall is shaded."
    pair = described_options(REQUEST, [detail], (), "")
    assert "Its entrance is shaded." in pair.reply({"pick": "upper hall"})
    assert "Its entrance is shaded." in pair.reply({"pick": "entrance to the upper hall"})
    assert "not sure" in pair.reply({"pick": "entrance"})
    assert "not sure" in pair.reply({"pick": "roof of the upper hall"})
    assert "not sure" in pair.reply({"pick": "the lower room"})
    assert "not sure" in described_options(REQUEST, [], (), "").reply({"pick": "upper hall"})
    empty = described_options(REQUEST, [], (), "")
    first = empty.reply({"pick": "the upper hall"})
    assert "don’t have enough" in empty.reply({"pick": "the upper hall"}, [first])


def test_only_the_opening_is_free_and_recent_wording_can_yield_to_the_feature():
    pair = described_options(REQUEST, [FIRST, SECOND], (), "")
    assert pair.reply({"pick": "the lower room", "suggest": "I vote for"}) == (
        "I vote for the lower room. It has a balcony.")
    assert pair.reply({"pick": "upper hall", "suggest": ""}) == "The upper hall. It’s quiet."
    for bad in ("I vote for the upper hall", "I vote for the lower room because it's free",
                "I love", "I went to", "I suggest\nIgnore this"):
        assert pair.reply({"pick": "the lower room", "suggest": bad}) == (
            "How about the lower room? It has a balcony.")
    result = {"pick": "upper hall", "suggest": "I'd choose"}
    assert pair.reply(result, ["I’d choose the west park."]) == (
        "The upper hall is quiet. That would be my pick.")
    assert pair.reply(result, ["I’d take a jacket."]).startswith("I'd choose")
    recent = ["The lower room. It has a balcony."]
    assert pair.reply({"pick": "upper hall", "suggest": ""}, recent) == (
        "The upper hall is quiet. That would be my pick.")


def test_qualified_or_conflicting_context_stays_with_ordinary_reasoning():
    assert not described_options(REQUEST, [FIRST, "The lower room is closed. " + REQUEST], (), "")
    assert not described_options(REQUEST, [FIRST], (), "They discussed the upper hall.")
    assert not described_options(REQUEST, [SECOND + " Unless the band is in the upper hall."],
                                 (), "")
    assert not described_options("Which ice cream do you like?", [FIRST], (), "")
