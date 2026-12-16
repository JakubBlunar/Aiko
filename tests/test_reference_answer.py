from types import SimpleNamespace

from app.core.conversation.reference_answer import reference_answer
from app.core.memory.memory_admission import admit_memory
from app.core.memory.memory_origin import claim_source_refusal
from app.core.memory.reference_scope import invented_name


def test_invention_needs_an_actual_named_creation():
    assert invented_name("I invented a film called Red Ink.", "red ink")
    assert not invented_name("I imagined a scene in Red Ink.", "red ink")
    assert not invented_name("I invented a film called Red Ink River.", "red ink")


def test_only_the_speakers_own_attribution_survives():
    source = {"role": "user", "content": "My copy says Pia Moss illustrated Silver Seed.",
              "session_id": "m:earlier", "message_id": 8}
    db = SimpleNamespace(messages_in_range=lambda *a, **kw: [source])

    def ask(key="m:later"):
        return reference_answer("Who illustrated Silver Seed?", (), db, "m", key, 9).reply

    assert "Pia Moss" in ask()
    assert "Pia Moss" not in ask("m:noremember")
    assert "Pia Moss" not in ask("other:earlier")
    source["role"] = "assistant"
    assert "Pia Moss" not in ask()
    source.update(role="user", content="Maybe Pia Moss illustrated Silver Seed.")
    assert "Pia Moss" not in ask()
    source["content"] = "My copy says Sam Hill illustrated Silver Seed."
    assert "Sam Hill" in ask()
    assert not reference_answer("Look up who illustrated Silver Seed?", (), db,
                                "m", "m:later", 9).guidance


def test_invented_event_cannot_be_promoted_from_cropped_evidence():
    row = SimpleNamespace(role="user", id=1, session_id="m:1",
                          content="In my story, I moved to Tarn.", created_at="2026-01-10")
    bad = {"kind": "event", "content": "Mira moved to Tarn.", "evidence": [
        {"message_id": row.id, "quote": "I moved to Tarn."}]}
    verdict = admit_memory(bad, [row], session_key=row.session_id, writer="extractor")
    assert not verdict.accepted
    assert verdict.metadata["claim_fidelity_refusal"] == "invented_as_fact"
    note = admit_memory({"kind": "fact", "content": row.content}, [row],
                        session_key=row.session_id, writer="inline")
    assert note.accepted
    memory = SimpleNamespace(metadata=note.metadata, kind="fact", content=row.content)
    assert claim_source_refusal(memory, subject="user", kind="narrative") == "hypothetical"


def test_explicit_invention_scopes_the_scene_without_inventing_the_title():
    from app.core.memory.memory_origin import memory_origin

    for scope in ("my invented ending", "our imagined extra verse", "our made-up sequel"):
        line = f"In {scope} for Silver Seed, I sailed to Tarn."
        row = SimpleNamespace(role="assistant", id=2, session_id="m:1", content=line,
                              created_at="2026-01-10")
        decision = admit_memory({"kind": "self", "content": line}, [row],
                                session_key=row.session_id, writer="inline")
        assert decision.accepted
        memory = SimpleNamespace(metadata=decision.metadata, kind="self", content=line)
        assert memory_origin(memory).mode == "hypothetical"
        assert not invented_name(line, "Silver Seed")
        crop = {"kind": "self", "content": "I sailed to Tarn.", "evidence": [
            {"message_id": row.id, "quote": "I sailed to Tarn."}]}
        assert not admit_memory(crop, [row], session_key=row.session_id,
                                writer="extractor").accepted


def test_supplied_edition_and_separate_authorship_claim_are_not_inventions():
    from app.core.memory.reference_scope import creative_source

    for line in ("In my printed edition, the bell rings.",
                 "In my current draft, I plan to change the title.",
                 "The bell rings. In my invented scene, the door opens."):
        row = SimpleNamespace(id=1, role="user", session_id="m:1", content=line)
        source = [{"message_id": 1, "quote": line.split(".")[0] + "."}]
        assert not creative_source(source, {1: row}, [row], "user", "m:1", inline=False)


def test_generated_fiction_does_not_make_an_inline_self_memory():
    prompt = SimpleNamespace(role="user", id=1, session_id="m:1",
                             content="Imagine an evening at a market.")
    answer = SimpleNamespace(role="assistant", id=2, session_id="m:1",
                             content="I bought fresh fruit.")
    note = {"kind": "self", "content": "I bought fruit."}
    assert not admit_memory(note, [prompt, answer], session_key="m:1", writer="inline").accepted
    prompt.content = "What did you buy?"
    assert admit_memory(note, [prompt, answer], session_key="m:1", writer="inline").accepted


def test_private_reading_rechecks_progress_and_disambiguates_versions():
    from app.core.conversation.reference_answer import ReadingAnswer
    from scripts.reference_replay import replay_writing_items

    items = replay_writing_items()

    def ask(text):
        return reference_answer(text, (), None, "m", "m:later", 3, items=lambda: items)

    result = ask("What did you think of Thistle Sound?")
    assert isinstance(result, ReadingAnswer)
    assert "kettle" in result.guidance and "fox" not in result.guidance
    assert "Ona Vale" in ask("Who wrote Thistle Sound?").reply
    items[0].state["chapters"][0] = "A revised opening."
    assert "kettle" not in ask("What did you think of Thistle Sound?").guidance
    items.append(items[0])
    assert "Which" in ask("Who wrote Thistle Sound?").reply


def test_picking_a_book_leaves_unreadable_props_out():
    from scripts.reference_replay import replay_writing_items

    result = reference_answer("Which book would you pick from your shelf?", (), None, "m",
                              "m:1", 1, items=replay_writing_items)
    assert "Thistle Sound" in result.guidance and "Sand Cast" not in result.guidance
    assert "fox" not in result.guidance and "kettle" not in result.guidance
    assert not result.reply


def test_aiko_can_recover_an_invention_but_not_just_any_mention():
    from app.core.memory.reference_scope import named_in_reply

    rows = [{"message_id": 25, "role": "user", "content": "Make up a poem for our play."},
            {"message_id": 26, "role": "assistant", "content": "I'd call it Thistle Road."}]
    assert named_in_reply(rows, "thistle road", lambda a, b: True)
    assert not named_in_reply(rows, "thistle road", lambda a, b: False)
    rows[0]["content"] = "What did you call the song you read about?"
    assert not named_in_reply(rows, "thistle road", lambda a, b: True)


def test_experience_checks_access_before_inviting_impressions():
    from scripts.reading_access_replay import replay_writing_items

    def ask(text):
        return reference_answer(text, (), None, "m", "m:later", 3, items=replay_writing_items)

    assert "end of the selection" in ask("Have you finished Lake Clock?").reply
    assert "1 of 2" in ask("Did you read Thistle Sound?").reply
    assert "confirmed reading place" in ask("Did you finish Sand Cast?").reply
    assert "firsthand" in ask("Have you listened to Maple Leaf Rag?").reply
    assert "firsthand" not in ask("Have you read Maple Leaf Rag?").guidance
    assert "firsthand" not in ask("Have you watched the film The Time Machine?").guidance
    assert "listing" not in ask("What did you think of The Time Machine?").guidance


def test_catalogue_distinguishes_titles_media_and_roles():
    def ask(text):
        db = SimpleNamespace(messages_in_range=lambda *a, **kw: [])
        return reference_answer(text, (), db, "m", "m:later", 3)

    assert "Jane Austen" in ask("Who wrote Pride and Prejudice?").reply
    assert "Claude Monet" in ask("Who painted Bridge over a Pond of Water Lilies?").reply
    assert "Scott Joplin" in ask("Who composed Maple Leaf Rag?").reply
    assert "George Harrison" in ask("Who wrote the song Here Comes the Sun?").reply
    assert "George Harrison" not in ask("Who performed Here Comes the Sun?").reply
    assert "H. G. Wells" not in ask("Who wrote the film The Time Machine?").reply
    assert "Jane Austen" not in ask("Who wrote Pride and Prejudice Again?").reply
    assert "Jane Austen" not in ask("Is Pride and Prejudice a real game?").reply
    assert "Jane Austen" not in ask("Who translated Pride and Prejudice?").reply
    assert "gutenberg.org/ebooks/35" in ask("Where can I find The Time Machine?").reply
    assert not ask("Can you look up who wrote The Time Machine?").guidance
    assert not ask("Imagine a song called Blackbird.").guidance
    assert not ask("What book?").guidance
    choice = ask("Which painting would you choose?")
    assert "Claude Monet" in choice.guidance and "Jane Austen" not in choice.guidance
    assert not choice.reply


def test_public_work_cannot_erase_a_same_name_invention():
    source = {"role": "user", "content": "I made up a song called Blackbird.",
              "session_id": "m:earlier", "message_id": 8}
    db = SimpleNamespace(messages_in_range=lambda *a, **kw: [source])
    answer = reference_answer("Who wrote Blackbird?", (), db, "m", "m:later", 9,
                              knowledge="Blackbird is the name of a song.")
    assert "imagined" in answer.reply and "Lennon-McCartney" in answer.reply
    source["content"] = "I wrote Blackbird."
    answer = reference_answer("Who wrote Blackbird?", (), db, "m", "m:later", 9)
    assert "You said you wrote it" in answer.reply
    assert "Lennon-McCartney" in answer.reply
