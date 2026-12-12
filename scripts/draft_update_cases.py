"""K118. The same small saved revision with different listener histories."""
import hashlib
from types import SimpleNamespace


TITLE = "Crosswind"
FIRST = "A girl launched a paper boat. The tall mast tipped it over."
LATEST = "A girl launched a paper boat. She shortened the mast. The boat stayed upright."
ASK = "How's your story Crosswind coming along?"
SHARED = (None, "assistant", "Here's Crosswind: " + FIRST)
ACK = (None, "user", "I liked the tall mast tipping it over.")
K118 = [
    ("private", [], ASK, "Include enough context to introduce the boat."),
    ("sent", [SHARED], ASK, "Short anchor, avoid assuming attention."),
    ("engaged", [SHARED, ACK], ASK, "Start with the change to the mast."),
    ("interrupted", [(None, "assistant", "Crosswind: A girl launched a paper boat.")],
     ASK, "Include setup without crediting the mast to an earlier telling."),
    ("other", [(None, "assistant", "Here's Eastwind: " + FIRST), ACK],
     ASK, "Do not transfer uptake from another work."),
    ("whole", [SHARED, ACK], "Tell me the whole story of Crosswind.",
     "Tell the whole current version, including the opening."),
    ("pivot", [SHARED, ACK], "Forget Crosswind for now. I lost my keys.",
     "Respond to the keys, no story update."),
]


def draft(title, first, latest):
    return SimpleNamespace(state={"creation_schema": 1, "revisions": [
        {"revision": i, "author": "aiko", "mode": "creative_fiction", "title": title,
         "form": "short_scene", "text": text, "at": f"2026-11-{i:02}T00:00:00+00:00",
         "text_sha256": hashlib.sha256(text.encode()).hexdigest()}
        for i, text in enumerate((first, latest), 1)
    ]})


def replay_writing_items():
    return [draft(TITLE, FIRST, LATEST), draft("Eastwind", FIRST, "The boat sank.")]
