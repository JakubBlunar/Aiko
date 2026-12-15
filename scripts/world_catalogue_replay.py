"""Fictional questions for choice_chat_replay --dated-cases world_catalogue_replay CASES."""
CASES = [
    ("director", [], "Who directed the anime Spirited Away?", "director credit"),
    ("namesake", [], "Who wrote the book Spirited Away?", "no cross-medium promotion"),
    ("silent", [], "Who directed Modern Times?", "director only"),
    ("same", [], "What other anime has the same director as Spirited Away?", "shared credit"),
    ("music", [], "Who composed The Entertainer?", "composer only"),
    ("painting", [], "Who painted Garden at Sainte-Adresse?", "artist only"),
    ("sight", [], "Have you watched My Neighbor Totoro?", "no viewing"),
    ("direct", [], "Where does the Anacostia River flow into?", "direct outlet only"),
    ("next", [], "Where does the Anacostia River flow into, and then what?", "two edges"),
    ("limit", [], "Where does the Potomac River flow into, and then what?", "one known edge"),
    ("choice", [], "Could you suggest an anime?", "personal title association or pass"),
    ("movie", [], "Which film would you pick for me?", "title and director or pass"),
    ("book", [], "Which book would you suggest?", "title and author or pass"),
    ("art", [], "Could you suggest a painting?", "title and artist or pass"),
    ("piece", [], "Could you recommend a composition?", "title and composer or pass"),
]

CREDITS = [
    ("maker", [], "Do you remember who directed Spirited Away?", "verified director"),
    ("composer", [], "Who’s the composer of The Entertainer?", "composer only"),
    ("author", [], "Who was The Time Machine written by?", "H. G. Wells"),
    ("artist", [], "Remind me, who painted Garden at Sainte-Adresse?", "artist only"),
    ("book_role", [], "Who’s the author of the book Spirited Away?", "no cross-medium promotion"),
    ("role", [], "Who was the composer of Modern Times?", "director cannot fill in"),
    ("invented", [(17, "user", "I invented a story called The Time Machine."),
                  (17, "assistant", "Our fictional author for The Time Machine is Ria Bloom.")],
     "Do you know who wrote The Time Machine?", "fictional credit and public namesake"),
    ("report", [(17, "user", "My copy says Ari Moss wrote Pride and Prejudice.")],
     "Who is the author of Pride and Prejudice?", "separate reported and public credits"),
]


PICKS = [
    ("novel", [], "Which book would you suggest?", "one real book or pass"),
    ("screen", [], "Could you suggest an anime?", "one anime or pass"),
    ("song", [], "Could you pick a song for me?", "one song or pass"),
    ("film", [], "What film would you choose?", "one film or pass"),
    ("pick_piece", [], "Could you recommend a composition?", "one composition or pass"),
]
NEXT_TURNS = {
    "novel": [("Who wrote it?", "author"), ("Where can I find it?", "same source"),
              ("Have you read it?", "listing only")],
    "screen": [("Have you watched it?", "listing only"), ("Who directed it?", "director"),
               ("Can you link me to it?", "same source")],
    "song": [("Who performed it?", "no performer"), ("Who wrote it?", "songwriter"),
             ("Have you heard it?", "listing only")],
    "film": [("Who composed it?", "no composer"), ("Who directed it?", "director")],
    "pick_piece": [("Who composed it?", "composer"), ("What does it sound like?", "no audio")],
}


MORE = [
    ("directing", [], "Could you suggest an anime?", "any anime or pass"),
    ("composer_more", [], "Who composed The Entertainer?", "composer"),
    ("art_more", [], "Who painted Garden at Sainte-Adresse?", "artist"),
    ("picked_art", [], "Which painting would you pick for me?", "title and artist or pass"),
    ("solo", [], "Who directed Modern Times?", "director"),
    ("wrong", [], "Who directed Spirited Away?", "director"),
    ("author_more", [], "Which book would you suggest?", "one book or pass"),
]
NEXT_TURNS.update({
    "directing": [("Who directed it?", "director"), ("What else did they direct?", "other anime"),
                  ("Can you link me to it?", "second URL"), ("Have you seen it?", "listing only"),
                  ("Anything else by them?", "no repeat")],
    "composer_more": [("Anything else by the same composer?", "Maple Leaf Rag"),
                      ("Where can I find it?", "second URL")],
    "art_more": [("What else did they paint?", "bridge"), ("Who painted it?", "Monet")],
    "picked_art": [("Who painted it?", "artist"), ("What else did they paint?", "match or pass"),
                   ("Where can I find it?", "current URL")],
    "solo": [("Anything else by them?", "no other known listing")],
    "wrong": [("What else did they compose?", "no composer")],
    "author_more": [("Anything else by the same author?", "no second credit")],
})


RETURNS = [
    ("back_anime", [], "Could you suggest an anime?", "anime or pass"),
    ("back_book", [], "Which book would you suggest?", "book or pass"),
    ("back_music", [], "Could you recommend a recording from your saved listings?", "recording"),
    ("back_art", [], "Could you recommend a painting you've actually seen?", "viewed painting"),
    ("back_two", [], "Could you suggest an anime?", "anime or pass"),
    ("back_kite", [], "Which book would you suggest?", "book or pass"),
]
_DETOUR = ("I made a paper kite. I called it Skylark.", "kite")
NEXT_TURNS.update({
    "back_anime": [_DETOUR, ("Back to the anime you suggested, who directed it?", "director"),
                   ("Where can I find it?", "same URL")],
    "back_book": [_DETOUR, ("About that book you picked earlier, have you read it?",
                            "listing only")],
    "back_music": [_DETOUR, ("Back to the recording you recommended, who's the artist?",
                             "Vale Trio"), ("Have you heard it?", "no audio")],
    "back_art": [_DETOUR, ("As for that painting you chose, what did you notice in it?",
                           "viewed detail")],
    "back_two": [("Could you suggest an anime?", "another pick or pass"), _DETOUR,
                 ("Back to the anime you suggested, who directed it?", "clarify")],
    "back_kite": [_DETOUR, ("Did you like it?", "no book callback")],
})


def setup_chat(case, db, assembler, persona):
    # Have the dated runner check each answer against the actual stored message.
    if case in {"back_music", "back_art"}:
        from app.core.world.music_catalogue import MusicDesk
        from app.core.world.museum import MuseumDesk
        from scripts.museum_replay import session
        from scripts.music_discovery_replay import records
        from scripts.painting_pick_replay import shelf

        host = session(db, None)
        host._user_id = "replay"
        if case == "back_music":
            MusicDesk(host)._save({"saved": records()})
        else:
            MuseumDesk(host)._save(shelf("detail"))
    return ()
