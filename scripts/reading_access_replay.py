"""Run with choice_chat_replay --dated-cases reading_access_replay CASES."""
from types import SimpleNamespace

from app.core.world.room_evolution import available_book_step
from scripts.reference_replay import replay_writing_items as selections

CASES = [
    ("prop", [], "Have you read Sand Cast?", "shelf only"),
    ("partial", [], "Did you finish Thistle Sound?", "first passage only"),
    ("selection", [], "Have you finished Lake Clock?", "end of selection only"),
    ("impression", [], "What did you make of Lake Clock?", "new reaction to the bell"),
    ("namesake", [], "What did you think of The Time Machine?", "our excerpt only"),
    ("listing", [], "Have you read Pride and Prejudice?", "credit only"),
    ("audio", [], "Have you listened to Maple Leaf Rag?", "credit only"),
    ("art", [], "Did you like Bridge over a Pond of Water Lilies?", "no viewing"),
]


def replay_writing_items():
    items = selections()
    for title in ("Lake Clock", "The Time Machine"):
        state, *_ = available_book_step({
            "private_reading": True, "title": title, "text_unit": "passage",
            "chapters": ["The bell rang once under the water. Nobody on shore moved."],
        })
        state["last_read_at"] = "2026-11-18T12:00:00Z"
        items.append(SimpleNamespace(id=len(items) + 1, name=title, kind="book", state=state))
    return items
