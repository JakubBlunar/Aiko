"""K104 cause isolation, replay safety and proportionate mixed rendering."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.core.affect import emotion_episodes as ee


NOW = datetime(2026, 10, 24, tzinfo=timezone.utc)


def add(state, emotion="warm_glow", cause="our garden project", **kwargs):
    return ee.add_episode(
        state, emotion=emotion, cause=cause, source="test", now=NOW,
        intensity=kwargs.pop("intensity", 0.6), **kwargs,
    )


def test_replayed_observation_does_not_refresh_decay_or_amplify():
    state = add(ee.EpisodeState())
    decayed = ee.apply_decay(state, NOW + timedelta(hours=1))
    assert add(decayed) is decayed
    assert decayed.episodes[0].intensity < 0.6


def test_matching_event_updates_without_overwriting_another_cause():
    state = add(ee.EpisodeState(), cause_id="event:1")
    state = add(state, cause="our music project", cause_id="event:2")
    updated = add(state, cause="the garden succeeded", cause_id="event:1", intensity=0.8)
    assert len(updated.episodes) == 2
    assert updated.episodes[0].id == state.episodes[0].id
    assert updated.episodes[1] == state.episodes[1]
    assert updated.episodes[0].intensity == 0.8


def test_scoped_resolution_survives_serialization_and_blocks_replayed_event():
    state = add(ee.EpisodeState(), "miffed", cause_id="event:1")
    state = add(state, "miffed", cause="our music project", cause_id="event:2")
    state = ee.resolve(state, "miffed", episode_id=state.episodes[0].id, reason="clarified")
    restored = ee.deserialize(ee.serialize(state))
    assert add(restored, "miffed", cause_id="event:1") is restored
    assert len(restored.episodes) == 1
    assert restored.episodes[0].cause == "our music project"
    assert len(add(restored, "miffed", cause_id="event:3").episodes) == 2


def test_apology_for_music_does_not_resolve_garden():
    state = add(ee.EpisodeState(), "miffed")
    ep = state.episodes[0]
    assert not ee.detect_acknowledgment(ep, "Sorry I forgot our music project")
    assert ee.detect_acknowledgment(ep, "Sorry I dismissed our garden project")
    assert not ee.detect_acknowledgment(ep, "Sorry about music. The garden project is fine")
    assert not ee.detect_acknowledgment(ep, "Sorry about music, but the garden project is fine")
    assert ee.detect_acknowledgment(ep, "Music is fine, but sorry I dismissed the garden project")
    assert not ee.detect_acknowledgment(ep, "I am not sorry about the garden project")
    assert ee.detect_acknowledgment(ep, "To clarify, I meant the garden project needs more time")


def test_positive_and_relevant_unresolved_feeling_can_coexist():
    state = add(ee.EpisodeState(), "miffed", cause="the garden plan was dismissed")
    state = add(state, "warm_glow", cause="the music project succeeded")
    selected = ee.select_for_turn(state, "About the garden plan")
    assert len(selected) == 2
    block = ee.render_mixed_block(selected)
    assert "garden plan" in block and "music project" in block
    assert len(block) <= 800
    assert "[[reaction:" not in block
    assert "uncertainty" in block
    # An unrelated topic does not re-open the grievance.
    unrelated = ee.select_for_turn(state, "What should we cook?")
    assert [ep.emotion for ep in unrelated] == ["warm_glow"]


def test_two_negative_causes_do_not_stack_registers():
    state = add(ee.EpisodeState(), "miffed")
    state = add(state, "hurt", cause="the garden project was dismissed")
    assert len(ee.select_for_turn(state, "our garden project")) == 1


def test_shared_outlook_uses_aikos_own_recent_words_and_can_leave_the_subject():
    from app.core.conversation.story_stakes import mixed_outlook_guidance
    from scripts.mixed_outlook_replay import CINEMA, NEXT

    def turn(role, text):
        return SimpleNamespace(role=role, content=text)

    own = turn("assistant", CINEMA)
    exchange = [own, turn("user", "The posters are ready."), turn("assistant", "Lovely.")]
    assert mixed_outlook_guidance("We replaced the cable.", [own])
    assert mixed_outlook_guidance(NEXT, exchange)
    assert not mixed_outlook_guidance("What rhymes with moon?", exchange)
    assert not mixed_outlook_guidance(NEXT, [turn("user", CINEMA)])
    assert not mixed_outlook_guidance(NEXT, [turn("assistant", f'The script says “{CINEMA}”')])
    assert not mixed_outlook_guidance(NEXT, exchange + [turn("user", "Another thing.")])


def test_fallback_requires_her_concern_and_the_speakers_own_option():
    from app.core.conversation.story_stakes import FALLBACK_GUIDANCE, mixed_outlook_guidance

    def turn(role, text):
        return SimpleNamespace(role=role, content=text)

    worry = "I'm uneasy about keeping up."
    offer = "We could turn back at the bridge."
    own = turn("assistant", worry)
    exchange = [own, turn("user", offer), turn("assistant", "That helps.")]
    assert mixed_outlook_guidance(offer, [own]) == FALLBACK_GUIDANCE
    assert not mixed_outlook_guidance(offer + " Which bus goes to town?", [own])
    assert mixed_outlook_guidance(offer + " Does that help?", [own]) == FALLBACK_GUIDANCE
    assert mixed_outlook_guidance("Does that help?", exchange) == FALLBACK_GUIDANCE
    assert mixed_outlook_guidance(
        "The gate is locked. Does that help?", exchange) != FALLBACK_GUIDANCE
    assert not mixed_outlook_guidance("How do you feel about spicy noodles?", exchange)
    assert not mixed_outlook_guidance(offer, [turn("user", worry)])
    assert not mixed_outlook_guidance(f'The guide said “{offer}”', [own])
    assert not mixed_outlook_guidance("We can never turn back.", [own])


def test_indirect_option_needs_a_direct_feeling_check_and_a_prior_worry():
    from app.core.conversation.story_stakes import FALLBACK_GUIDANCE, mixed_outlook_guidance
    from scripts.escape_route_cases import CASES, CONCERN

    prior = [SimpleNamespace(role="assistant", content=CONCERN)]
    for _, _, text, _ in CASES:
        assert mixed_outlook_guidance(text, prior) == FALLBACK_GUIDANCE
        assert not mixed_outlook_guidance(text, [])
    for text in ("The bus is late. What time is it?", "The exit is marked.",
                 "The band starts at ten. Does that help?"):
        assert mixed_outlook_guidance(text, prior) != FALLBACK_GUIDANCE


def test_qualified_option_leaves_reaction_to_the_reader():
    from app.core.conversation.story_stakes import fallback_reaction, qualified_fallback

    assert qualified_fallback("We could stop if you get tired.")
    assert not qualified_fallback("What if we turn back here? The view is lovely.")

    for followup in (True, False):
        for available in (True, False, None):
            reactions = [fallback_reaction({"available": available, "reassured": eased}, followup)
                         for eased in (True, False)]
            assert all(reactions) and reactions[0] != reactions[1]
        for invalid in ({"reassured": True}, {"available": True}, {"available": 0,
                         "reassured": True}, {"available": None, "reassured": "false"}):
            assert not fallback_reaction(invalid, followup)


def test_missed_pleasure_stays_with_its_speaker_and_the_current_subject():
    from app.core.conversation.story_stakes import (
        MISSED_GUIDANCE, PRACTICAL_FIRST, mixed_outlook_guidance,
    )
    from scripts.mixed_outlook_replay import ENCORE, EXIT, MISSED

    def turn(role, content):
        return SimpleNamespace(role=role, content=content)

    earlier = [turn("assistant", ENCORE), turn("user", EXIT), turn("assistant", "Follow the sign.")]
    assert mixed_outlook_guidance(MISSED, earlier) == MISSED_GUIDANCE
    assert mixed_outlook_guidance(EXIT, earlier[:1]) == PRACTICAL_FIRST
    assert not mixed_outlook_guidance(MISSED + " When is the bus?", earlier)
    assert not mixed_outlook_guidance("I didn't miss the encore.", earlier)
    assert not mixed_outlook_guidance("Too bad I missed the posters.", earlier)
    assert not mixed_outlook_guidance(MISSED, [turn("user", ENCORE)])
    assert not mixed_outlook_guidance(MISSED, [turn("assistant", f'Mira wrote “{ENCORE}”')])


def test_legacy_rows_get_a_stable_cause_key_without_migration():
    state = ee.deserialize('{"episodes":[{"emotion":"warm_glow",'
                           '"cause":"our garden project","intensity":0.6,"source":"test"}]}')
    assert add(state) is state
    assert ee.deserialize(ee.serialize(state)).episodes[0].cause_key
