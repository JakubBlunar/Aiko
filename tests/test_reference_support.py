from app.core.memory.research_evidence import admitted_passage
from app.core.memory.reference_support import missing_requested_credit


def accepts(claim, quote, snippet=None):
    item = dict(text=claim, answers_question=True, claim_scope="stable", supporting_quote=quote)
    return admitted_passage(item, [dict(url="https://example.invalid", snippet=snippet or quote)],
                            (0,))


def test_credits_keep_subject_role_and_direction():
    quote = "Tess Varo translated Twelve Windows for a Heron. Lio Reed wrote the novel."
    assert accepts("Lio Reed wrote Twelve Windows for a Heron.", quote)
    assert accepts("Twelve Windows for a Heron was written by Lio Reed.", quote)
    assert not accepts("Tess Varo wrote Twelve Windows for a Heron.", quote)
    assert not accepts("Lio Reed wrote Seven Little Beacons.", quote)
    assert not accepts("Lio Reed is the author of Seven Little Beacons.", quote)
    assert not accepts("Lio Reed translated Twelve Windows for a Heron.", quote)
    assert not accepts("Lio Reed composed Wind.", "Lio Reed composed Wind.",
                       "It is not true that Lio Reed composed Wind.")


def test_separate_recording_roles_and_model_limits():
    quote = "Jo Venn performed Gray Tide. Sam Cora composed Gray Tide."
    assert accepts("Gray Tide was composed by Sam Cora.", quote)
    assert not accepts("Jo Venn composed Gray Tide.", quote)
    assert missing_requested_credit("Check who composed Gray Tide", "Jo Venn sang Gray Tide.")
    assert not missing_requested_credit("Who composed Gray Tide?", quote)
    assert missing_requested_credit("Who composed Gray Tide?", "Jo Venn performed Gray Tide. "
                                    "Sam Cora composed Grey Light.")
    assert missing_requested_credit("Who composed Gray Tide?", "Jo never composed Gray Tide.")
    assert not missing_requested_credit("Who composed Gray Tide?", "Jo performed Gray Tide. "
                                        "Sam composed it.")
    assert not missing_requested_credit("Who painted Pale Harbour?", "Nora painted Pale Harbour.")
    manual = "The X21 timer lasts 3 hours. The X22 timer lasts 6 hours."
    assert accepts("The X21 timer lasts 3 hours.", manual)
    assert not accepts("The X21 timer lasts 6 hours.", manual)
    assert not accepts("The X23 timer lasts 3 hours.", manual)


def test_brain_cannot_promote_a_translation_as_an_authorship_lookup():
    from threading import Event
    from types import SimpleNamespace

    from app.core.conversation.lookup_request import LookupReport

    client = SimpleNamespace(
        last_usage=SimpleNamespace(done_reason="stop"),
        chat_stream=lambda *a, **k: ['{"index":0,"coverage":"answer"}'])
    for verb in ("translated", "wrote"):
        source = ("The catalogue", f"Em Ward {verb} Pale Harbour.")
        report = LookupReport([source], "Unverified.", {source: ("catalogue", source[1])})
        answer = report.answer(client, "Check who wrote Pale Harbour?", model="fixture",
                               stop_event=Event())
        assert (report.answer_source is None) == (verb == "translated")
        assert ("open" in answer) == (verb == "translated")
