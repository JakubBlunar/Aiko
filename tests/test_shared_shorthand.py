import json
from types import SimpleNamespace as NS

import numpy as np

from app.core.memory.shared_shorthand import admit_shorthand, shorthand_hits, sources_current
from app.core.memory.memory_store import MemoryStore
from app.core.memory.memory_extractor import MemoryExtractor
from app.core.infra.chat_database import ChatDatabase
from app.core.rag.rag_retriever import RagRetriever


def message(ident, role, content):
    return NS(id=ident, role=role, content=content, session_id="s",
              created_at="2026-10-01T12:00:00+00:00")


def candidate(definition, adopter, *, meaning="small experiments", scope="session", scope_quote=""):
    return {"content": "an adopted term", "kind": "shared_term", "salience": .6,
            "shorthand": {"term": "lab mode", "meaning": meaning,
                          "definition": {"message_id": definition.id, "quote": definition.content},
                          "adoption": {"message_id": adopter.id, "quote": adopter.content},
                          "scope": scope, "scope_quote": scope_quote}}


def test_suggestion_and_question_are_not_adoption_but_direct_agreement_is():
    definition = message(1, "assistant", "Call it lab mode: small experiments.")
    adopter = message(2, "user", "Yes, agreed.")
    good = admit_shorthand(candidate(definition, adopter), [definition, adopter],
                           session_key="s", owner="u")
    assert good is not None
    for content in ("No, not that.", "Could we?", "haha", "Let's pretend yes"):
        adopter.content = content
        assert admit_shorthand(candidate(definition, adopter), [definition, adopter],
                               session_key="s", owner="u") is None


def test_direct_naming_and_scope_require_literal_evidence():
    row = message(1, "user", "Let's always call small experiments lab mode.")
    cand = candidate(row, row, scope="relationship", scope_quote=row.content)
    assert admit_shorthand(cand, [row], session_key="s", owner="u")
    cand["shorthand"]["meaning"] = "a completely different thing"
    assert admit_shorthand(cand, [row], session_key="s", owner="u") is None


def test_rejection_reason_does_not_contain_private_definition():
    row = message(1, "user", "Let's call our private experiment lab mode.")
    cand = candidate(row, row, meaning="private experiment")
    cand["shorthand"]["definition"]["quote"] = "Invented private definition"
    reasons = []
    assert admit_shorthand(cand, [row], session_key="s", owner="u", rejections=reasons) is None
    assert reasons == ["quote"]
    assert "private" not in json.dumps(reasons)


def test_user_can_name_the_immediately_preceding_shared_approach():
    definition = message(1, "assistant", "We could try small experiments.")
    adopter = message(2, "user", "Let's call that lab mode.")
    assert admit_shorthand(candidate(definition, adopter), [definition, adopter],
                           session_key="s", owner="u")


def test_explicit_retirement_inherits_the_existing_relationship_scope(tmp_path):
    db = ChatDatabase(tmp_path / "memory.db")
    store = MemoryStore(tmp_path / "memory.db")
    source = message(1, "user", "Let's always call small experiments lab mode.")
    retire = message(2, "user", "Stop calling it lab mode.")
    reader = NS(get_message_row={1: source, 2: retire}.get)
    first = admit_shorthand(
        candidate(source, source, scope="relationship", scope_quote=source.content),
        [source], session_key="s", owner="u",
    )
    try:
        row = store.add(first["content"], kind="shared_term", embedding=np.array([1., 0.]),
                        metadata=first["metadata"], source_session="s", source_message_id=1)
        cand = candidate(retire, retire, meaning="")
        cand["shorthand"]["revises_memory_id"] = row.id
        value = admit_shorthand(cand, [retire], session_key="s", owner="u",
                                memories=store, db=reader)
        assert value["metadata"]["shared_shorthand"]["scope"] == "relationship"
        store.add(value["content"], kind="shared_term", embedding=np.array([1., 0.]),
                  metadata=value["metadata"], source_session="s", source_message_id=2,
                  skip_dedupe=True)
        retired = shorthand_hits(store, reader, RagRetriever,
                                 user_text="What does our lab mode mean?",
                                 session_key="other", owner="u")
        assert "Retired name" in retired[0].record.content
        assert "small experiments" not in retired[0].record.content
        assert not shorthand_hits(store, reader, RagRetriever,
                                  user_text="lab mode", session_key="other", owner="u")
    finally:
        store.close()
        db._get_conn().close()


def test_definition_can_use_the_compact_route_without_also_counting_a_fact():
    from app.core.memory.pattern_extraction import definition_candidate, naming_only_plan

    row = message(3, "user", "Actually, by lab mode I mean careful trials.")
    assert definition_candidate(row.content)
    assert not definition_candidate("By lab mode I mean careful trials only during exams.")
    assert not definition_candidate("By noon I mean twelve.")
    proposal = {"content": "Robin defines lab mode as careful trials.",
                "evidence": [{"message_id": 3, "quote": row.content}]}
    assert naming_only_plan(proposal, {3: row}, ["lab mode"])
    assert not naming_only_plan(proposal, {3: row})


def test_suggesting_a_name_and_changing_the_definition_are_separate(tmp_path):
    from contextlib import closing

    original = message(1, "assistant", "Call it lab mode: small experiments.")
    agreed = message(2, "user", "Yes, agreed.")
    change = message(3, "user", "By lab mode I mean careful trials.")
    rows = {r.id: r for r in (original, agreed, change)}
    reader = NS(get_message_row=rows.get)
    path = tmp_path / "name.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(MemoryStore(path)) as store:
        def remember(definition, adopter, meaning):
            proposal = candidate(definition, adopter, meaning=meaning)
            value = admit_shorthand(proposal, list(rows.values()), session_key="s", owner="u")
            store.add(value["content"], kind="shared_term", embedding=np.array([1., 0.]),
                      source_session="s", source_message_id=adopter.id,
                      metadata=value["metadata"], skip_dedupe=True)

        def read(text="Who suggested lab mode and what does it mean now?"):
            hit, = shorthand_hits(store, reader, RagRetriever, user_text=text,
                                  session_key="s", owner="u")
            return hit.record.content

        remember(original, agreed, "small experiments")
        remember(change, change, "careful trials")
        assert "Aiko" in read() and "careful trials" in read()
        assert "small experiments" not in read()
        assert "Naming record" not in read("Let's use lab mode.")
        original.content = "I don't know."
        assert "doesn't establish" in read() and "careful trials" in read()
        rows.pop(1)
        assert "doesn't establish" in read()


def test_reuse_correction_source_edit_deletion_and_session_scope(tmp_path):
    db = ChatDatabase(tmp_path / "memory.db")
    store = MemoryStore(tmp_path / "memory.db")
    source = message(1, "user", "Let's call small experiments lab mode.")
    current = {1: source}
    reader = NS(get_message_row=current.get)

    def add(row, meaning):
        value = admit_shorthand(candidate(row, row, meaning=meaning), [row],
                                session_key="s", owner="u")
        assert value
        return store.add(value["content"], kind="shared_term", embedding=np.array([1., 0.]),
                         source_session="s", source_message_id=row.id,
                         metadata=value["metadata"], skip_dedupe=True)

    try:
        first = add(source, "small experiments")
        args = dict(user_text="Try lab mode", session_key="s", owner="u")
        assert len(shorthand_hits(store, reader, RagRetriever, **args)) == 1
        assert not shorthand_hits(store, reader, RagRetriever, **{**args, "session_key": "other"})
        assert not shorthand_hits(store, reader, RagRetriever, **{**args, "owner": "other"})
        changed = message(2, "user", "Let's call careful trials lab mode instead.")
        current[2] = changed
        second = add(changed, "careful trials")
        hits = shorthand_hits(store, reader, RagRetriever, **args)
        assert len(hits) == 1 and "careful trials" in hits[0].text
        assert hits[0].record.id == str(second.id)
        assert first.id != second.id
        current.pop(2)
        assert not shorthand_hits(store, reader, RagRetriever, **args)
        assert not sources_current(second.metadata["shared_shorthand"], reader)
    finally:
        store.close()
        db._get_conn().close()


def test_extractor_preserves_specialized_metadata_in_pending_batch():
    source = message(1, "user", "Let's call small experiments lab mode.")
    cand = candidate(source, source)
    extractor = object.__new__(MemoryExtractor)
    extractor._user_display_name_provider = lambda: "Jacob"
    validated = extractor._validate_entries([cand])
    assert validated[0]["shorthand"] == cand["shorthand"]
    assert json.loads(json.dumps(validated))[0]["kind"] == "shared_term"


def test_shortened_name_needs_the_meaning_and_one_current_definition(tmp_path):
    db = ChatDatabase(tmp_path / "names.db")
    store = MemoryStore(tmp_path / "names.db")

    def adopt(name, meaning):
        mid = db.add_message("s", "user", f"Let's call {meaning} the {name}.")
        source = db.get_message_row(mid)
        value = candidate(source, source, meaning=meaning)
        value["shorthand"]["term"] = name
        admitted = admit_shorthand(value, [source], session_key="s", owner="u")
        store.add(admitted["content"], kind="shared_term", source_session="s",
                  embedding=np.array([1., 0.]), source_message_id=mid, skip_dedupe=True,
                  metadata=admitted["metadata"])
        return mid

    def hits(text, session="s", owner="u"):
        return shorthand_hits(store, db, RagRetriever, user_text=text, session_key=session,
                              owner=owner)

    try:
        adopt("quiet table", "a place to leave unfinished ideas")
        assert not hits("I wiped the quiet table after dinner.")
        short = "Put that thought on the table."
        assert len(hits(short)) == 1
        assert not hits(short, session="another") and not hits(short, owner="another")
        assert not hits("I booked us a quiet table for dinner.")
        assert hits("I booked a quiet table for unfinished ideas.")
        assert not hits("Leave the forks on the table.")
        assert not hits("An interesting thought. The table seats six.")
        adopt("work table", "a place for the ideas we want to discuss")
        assert not hits(short)
        assert len(hits("Put that thought on the quiet table.")) == 1
        adopt("quiet table", "a list of discarded scripts")
        assert "work table" in hits(short)[0].text
        assert "discarded scripts" in hits("Add these scripts to our table.")[0].text
    finally:
        store.close()
        db._get_conn().close()


def test_redefinition_can_supply_both_fields_when_old_definition_was_also_cited():
    from app.core.memory.pattern_extraction import align_name_receipts

    old = message(1, "user", "Let's call small experiments lab mode.")
    revised = message(3, "user", "Actually, by lab mode I mean careful trials.")
    proposal = candidate(old, revised, meaning="careful trials")
    fixed, = align_name_receipts([proposal], [revised])
    assert fixed["shorthand"]["definition"] == proposal["shorthand"]["adoption"]
    assert admit_shorthand(fixed, [revised], session_key="s", owner="u")
    for bad in (candidate(old, revised, meaning="failed trials"),
                candidate(old, message(3, "user", "Yes."), meaning="careful trials")):
        assert align_name_receipts([bad], [revised]) == [bad]


def test_recover_only_cited_single_explicit_user_definition():
    from app.core.memory.pattern_extraction import align_name_receipts

    row = message(7, "user", "Let's call alternate endings the spare shelf.")
    proposal = {"kind": "shared_term", "content": "the spare shelf",
                "evidence": [{"message_id": 7, "quote": row.content}]}
    fixed, = align_name_receipts([proposal, proposal], [row])
    assert fixed["shorthand"]["adoption"] == proposal["evidence"][0]
    assert fixed["shorthand"]["meaning"] == "alternate endings"
    for role, line in [("assistant", row.content), ("user", "Maybe " + row.content),
                       ("user", "Let's call only alternate endings the spare shelf.")]:
        other = message(7, role, line)
        assert align_name_receipts([proposal], [other]) == [proposal]
    for evidence in [None, [{}], [{"message_id": 8, "quote": row.content}],
                     [{"message_id": 7, "quote": "shelf"}]]:
        bad = {**proposal, "evidence": evidence}
        assert align_name_receipts([bad], [row]) == [bad]


def test_existing_extraction_call_writes_an_adopted_meaning(tmp_path):
    db = ChatDatabase(tmp_path / "memory.db")
    store = MemoryStore(tmp_path / "memory.db")
    source = message(1, "user", "Let's call small experiments lab mode.")
    reply = message(2, "assistant", "Lab mode it is.")
    kv = {}
    reader = NS(kv_get=kv.get, kv_set=lambda k, v: kv.update({k: v}),
                get_messages=lambda *a, **k: [source, reply],
                get_message_row=lambda ident: {1: source, 2: reply}.get(ident))
    calls = []
    identity = {"owner": "u"}

    def chat(messages, **kwargs):
        calls.append(messages)
        identity["owner"] = "other"
        return json.dumps({"memories": [candidate(source, source)]}), NS(
            prompt_tokens=30, completion_tokens=50, done_reason="stop")

    extractor = MemoryExtractor(
        reader, store, NS(embed=lambda _: np.array([1., 0.])), NS(chat_json=chat),
        model="test", think=False, min_window_messages=2, context_window=lambda: 8192,
        user_id_provider=lambda: identity["owner"], user_display_name_provider=lambda: "Jacob",
    )
    try:
        assert extractor.extract_for_session("s") == 1
        assert len(calls) == 1
        row = store.list_recent(kind="shared_term")[0]
        assert row.metadata["shared_shorthand"]["owner"] == "u"
        assert row.tier == "long_term"
        assert "small experiments" in row.content
        assert json.loads(kv["concept.pattern_intake:u"])["shorthand_admitted"] == 1
    finally:
        store.close()
        db._get_conn().close()
