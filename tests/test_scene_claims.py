from types import SimpleNamespace

import pytest

from app.core.relationship.moment_evidence import admit
from app.core.relationship.shared_moment_extractor import SharedMomentCandidate, inline_for_exchange


def propose(user, reply, claims, scope="exchange"):
    rows = [SimpleNamespace(id=i, role=role, content=words, session_id="fiction:a",
                            created_at=f"2026-01-03T19:00:0{i}+00:00")
            for i, (role, words) in enumerate([("user", user), ("assistant", reply)], start=1)]
    candidate = SharedMomentCandidate("A discarded summary", "warm", source="llm", evidence={
        "event_scope": scope,
        "claims": [{"text": text, "evidence": [
            {"message_id": mid, "quote": rows[mid - 1].content} for mid in ids]}
            for text, ids in claims],
    })
    return candidate if admit(candidate, rows, speaker_name="Mira") else None


@pytest.mark.parametrize("scope", ["exchange", "shared_virtual", "recalled_event"])
def test_a_reaction_cannot_certify_the_scene(scope):
    assert not propose("I changed something!", "I saw the light coming in at a new angle.",
                       [("Aiko noticed a new angle of light.", [1, 2])], scope)


def test_keep_only_reveal_and_its_receipt_and_date():
    item = propose("I rebuilt the apartment.", "The gate is closer!",
                   [("Mira rebuilt the apartment.", [1]),
                    ("Aiko noticed changes to the light and gate angles.", [2])])
    assert item.summary == "Mira rebuilt the apartment."
    assert item.source_message_ids == [1]
    assert item.when == "2026-01-03T19:00:01+00:00"
    assert len(item.evidence["claims"]) == 1
    assert [s["message_id"] for s in item.evidence["sources"]] == [1]


def test_preserve_original_account_without_extra_details():
    user = "I installed the shelf as a surprise. I wanted to make you happy."
    item = propose(user, "That new shelf behind the door is lovely.",
                   [("Mira installed the shelf behind the door.", [1, 2])])
    assert item.summary == "Mira told Aiko: " + user
    assert item.source_message_ids == [1]
    assert item.evidence["sources"][0]["quote"] == user


@pytest.mark.parametrize("words", [
    "Did I move the lamp above the desk?", "I never moved the lamp above the desk.",
    "If I moved the lamp above the desk, would that help?", "The desk is above the lamp.",
    "The lamp might be above the desk.", "I could move the lamp above the desk.",
    "I think the lamp is above the desk.",
])
def test_questions_conditions_and_reversed_positions_do_not_confirm(words):
    assert not propose(words, "Wow!", [("The lamp is above the desk.", [1])])


def test_inline_uses_current_testimony_and_can_keep_explicit_imagination():
    raw = ("[[moment:warm:Mira put the lamp beside the desk]] "
           "[[moment:gift:Aiko saw the desk by the door]] "
           "[[moment:playful:We imagined a castle above the clouds]] "
           "[[moment:warm:We felt closer after talking]]")
    rows = inline_for_exchange(raw, "I put the lamp beside the desk.", "Mira")
    assert [r.vibe for r in rows] == ["warm", "playful", "warm"]
    rows = inline_for_exchange(raw, "I wanted a change.", "Mira")
    assert [r.vibe for r in rows] == ["playful", "warm"]


def test_user_confirmation_versus_assistant_guess():
    words = "I moved the bench beside the fence."
    assert propose(words, "Perfect!", [("Mira moved the bench beside the fence.", [1])])
    assert not propose("Surprise!", words, [("Mira moved the bench beside the fence.", [2])])
