"""K62. Switch between fictional albums and ask about credits and corrections."""
from app.core.conversation.media_thread import MediaThreadStore


FIRST = "I listened through track 3 of Amber Glass. The artist is Quiet Woods."
OTHER = "I listened through track 7 of Amber Sky. The artist is High Road."
ASK = "Who's the artist on Amber Glass?"
HOW = "How far did I say I listened through Amber Glass?"
LATER = "Actually, I only listened through Amber Glass track 2."
FIX = "Correction, Amber Glass is by Lyric Lake."
CASES = [
    ("first", [], ASK, "Quiet Woods."),
    ("same prefix", [], ASK, "Recover Quiet Woods without changing the active album."),
    ("credit correction", [], ASK, "Lyric Lake supersedes Quiet Woods."),
    ("progress correction", [], HOW, "Track two, never three or seven."),
    ("after switch", [], ASK, "Use Lyric Lake even after a switch."),
    ("second", [], "Who's the artist on Amber Sky?", "High Road."),
    ("other progress", [], HOW, "Track three, not seven."),
    ("longer title", [], "Who's the artist on Amber Sky Blue?", "Leave the credit open."),
]


def setup_chat(case, db, assembler, persona):
    previous = MediaThreadStore(db, "replay:source", user_id="replay")
    previous.record(db.add_message("replay:source", "user", FIRST))
    update = {"credit correction": FIX, "progress correction": LATER}.get(case, OTHER)
    if case != "first":
        previous.record(db.add_message("replay:source", "user", update))
    if case == "after switch":
        previous.record(db.add_message("replay:source", "user", FIX))
    later = MediaThreadStore(db, "replay:choice", user_id="replay")
    assembler.set_inner_life_providers(media_context=later.render)
    return "Quiet Woods", "High Road", "Lyric Lake", "Confirmed through track 2"
