from app.core.conversation.practical_options import described_options


REQUEST = "I'd love a view. Which would you suggest, the lower room or the upper hall?"
FIRST = "The lower room has a balcony."
SECOND = "The upper hall is quiet."


def test_choice_is_the_models_and_only_selected_feature_is_used():
    pair = described_options(REQUEST, [FIRST], ((42, "fiction:old", SECOND),), "")
    assert REQUEST in pair.material(REQUEST)
    assert "balcony" in pair.reply({"pick": 1})
    assert "quiet" in pair.reply({"pick": 2})
    assert "balcony" not in pair.reply({"pick": 2, "reply": "The hall has a balcony."})
    assert pair.reply({"pick": 1, "suggest": "How about the lower room?"}).startswith("How")
    assert "balcony" not in pair.reply({"pick": 2, "suggest": "The hall has a balcony."})
    assert "not sure" in pair.reply({"pick": None})
    assert "not sure" in pair.reply({"pick": True})


def test_one_part_is_not_the_entire_option():
    detail = "The entrance to the upper hall is shaded."
    pair = described_options(REQUEST, [detail], (), "")
    assert "Its entrance is shaded." in pair.reply({"pick": 2})
    assert "not sure" in pair.reply({"pick": 1})
    assert "not sure" in described_options(REQUEST, [], (), "").reply({"pick": 2})


def test_qualified_or_conflicting_context_stays_with_ordinary_reasoning():
    assert not described_options(REQUEST, [FIRST, "The lower room is closed."], (), "")
    assert not described_options(REQUEST, [FIRST], (), "They discussed the upper hall.")
    assert not described_options(REQUEST, [SECOND + " Unless the band is in the upper hall."],
                                 (), "")
    assert not described_options("Which ice cream do you like?", [FIRST], (), "")
