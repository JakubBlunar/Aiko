from contextlib import closing
import json

import pytest

from app.core.conversation.personal_account import personal_account
from app.core.infra.chat_database import ChatDatabase
from app.core.rag.rag_store import MessageRecord, RagHit
from app.core.rag.recall_format import RecallLayout, format_block


KEY = "fiction:old"
LATER = "fiction:later"
WHY = "Did I say why I take the ferry?"
FACT = "I take the ferry."


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    # All lookups are by explicit message id, never a scan across examples.
    db = ChatDatabase(tmp_path_factory.mktemp("accounts") / "answer.db")
    with closing(db._get_conn()):
        yield db


def remember(db, words=FACT, key=KEY, role="user"):
    return db.add_message(key, role, words), key, words


def answer(db, *sources, question=WHY, tools=(), history=(), session=LATER):
    mid = db.add_message(session, "user", question)
    messages = [*history, {"role": "user", "content": question}, *tools]
    return personal_account(question, messages, sources, db, session, mid)


def tool(name, **page):
    return {"role": "tool", "name": name, "content": json.dumps(page)}


def test_guess_is_not_an_answer_and_personal_choice_is_separate(db):
    remember(db, "Do you take the ferry because traffic is bad?", role="assistant")
    report = remember(db)
    question = "The ferry or the bridge. Which would you choose, and " + WHY
    result = answer(db, report, question=question)
    assert result.choice == "The ferry or the bridge. Which would you choose?"
    assert result.answer == "I remember you take the ferry, but not why."
    stated = remember(db, "I take the ferry because I enjoy the breeze.")
    assert answer(db, stated).answer == (
        "You told me you take the ferry because you enjoy the breeze.")
    assert answer(db, report, stated) is None


@pytest.mark.parametrize(("words", "question", "expected"), [
    ("You waited until I bowed first. I felt welcome.",
     "What do you recall about the bow? Who bowed first and how did I feel?",
     "I waited until you bowed first. You felt welcome."),
    ("I waited until you bowed first. I felt welcome.",
     "Do you remember who bowed first?", "You waited until I bowed first. You felt welcome."),
    ("We bowed together.", "Do you remember who bowed first?",
     "We bowed together. I can't tell who went first."),
    ("I felt safe when you held my hand.",
     "What did I say made me feel safe?", "You felt safe when I held your hand."),
    ("You fastened my brooch to a scarf.", "Who fastened it, and whose brooch and scarf?",
     "I fastened your brooch to a scarf. I don't know whose scarf it was."),
    ("I stuck your stamp on my envelope.", "Whose stamp and envelope do you remember?",
     "You stuck my stamp on your envelope."),
])
def test_keep_each_role_separate(db, words, question, expected):
    assert answer(db, remember(db, words), question=question).answer == expected


def test_source_has_to_be_complete_shown_and_still_current(db):
    mid, key, words = remember(db)
    msg = db.get_message_row(mid)
    record = MessageRecord(str(mid), key, mid, "user", words, msg.created_at)
    spans = RecallLayout()
    text = format_block([RagHit("message", .8, record)], spans=spans, chat_db=db)
    assert words in text
    assert spans.accounts == {0: (mid, key, words)}
    assert spans.visible(0, [(0, len(text))]) == ((mid, key, words),)
    assert not spans.visible(0, [(0, spans[0][1] - 1)])
    assert not spans.visible(0, [])
    assert answer(db) is None
    assert answer(db, (mid, key, "I take the ferry because it is cheap.")) is None
    assert answer(db, (mid, LATER, words)) is None
    assert answer(db, remember(db, role="assistant")) is None
    assert answer(db, remember(db, key="fiction:old:noremember")) is None
    assert answer(db, remember(db, key="other:old")) is None
    assert answer(db, (mid, key, words), session=LATER + ":noremember") is None


@pytest.mark.parametrize("name", ["conversation_history", "recall"])
def test_fast_recall_is_the_same_evidence_not_an_extra_vote(db, name):
    mid, key, words = source = remember(db)
    row = dict(message_id=mid, source_id=str(mid), session_id=key, role="user",
               text=words, source="message", text_complete=True)
    data = {"hits" if name == "recall" else "messages": [row]}
    assert answer(db, tools=[tool(name, **data)]) == answer(db, source)
    assert answer(db, source, tools=[tool(name, **data)]) == answer(db, source)
    row["text_complete"] = False
    assert answer(db, tools=[tool(name, **data)]) is None
    row.update(text_complete=True, role="assistant")
    assert answer(db, tools=[tool(name, **data)]) is None


def test_fast_memory_needs_a_single_verified_report_not_inferred_prose(db):
    mid, key, words = source = remember(db)
    hit = dict(source="memory", text_complete=True, text="The ferry is faster.",
               source_session=key, source_message_ids=[mid], source_state="receipts_present")
    assert answer(db, tools=[tool("recall", hits=[hit])]) is None
    hit["original_report"] = dict(quote=words, speaker_role="user")
    assert answer(db, tools=[tool("recall", hits=[hit])]) == answer(db, source)
    hit["source_message_ids"] = [mid, mid + 1]
    assert answer(db, tools=[tool("recall", hits=[hit])]) is None


def test_empty_search_does_not_discard_visible_account(db):
    empty = tool("conversation_history", status="no_topic_match")
    source = remember(db)
    assert answer(db, source, tools=[empty]).answer == answer(db, source).answer
    assert answer(db, tools=[empty]) is None
    assert answer(db, source, tools=[tool("other")]) is None
    assert answer(db, source, tools=[tool("recall", hits=[None])]) is None
    assert answer(db, source, history=[{"role": "user", "content": "I never take the ferry."}]) \
        is None


@pytest.mark.parametrize(("words", "question"), [
    (FACT, "Why do you think I take the ferry?"),
    (FACT, "Did I say why I take the ferry? Can you guess?"),
    (FACT, "Did I say why I take the train?"),
    (FACT, "Did I tell you what time I take the ferry?"),
    ("I take the ferry if the bridge is closed.", WHY),
    ("I take the ferry. She said it was cheaper.", WHY),
    ("I take the ferry [[remember:other]].", WHY),
    ("I asked if I take the ferry.", WHY),
    ("I take the ferry today.", WHY),
    ("I might take the ferry.", WHY),
    ("I take the ferry with you.", WHY),
    ("I take the ferry?", WHY),
    ("I stuck your stamp on my envelope.", "Whose stamp and envelope are these?"),
    ("I leave concerts early.", "Did I say why I leave work early?"),
])
def test_leave_complex_or_unrelated_requests_to_conversation(db, words, question):
    assert answer(db, remember(db, words), question=question) is None
