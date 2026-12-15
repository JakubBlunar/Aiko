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
    ("book", [], "Who’s the author of the book Spirited Away?", "no cross-medium promotion"),
    ("role", [], "Who was the composer of Modern Times?", "director cannot fill in"),
    ("invented", [(17, "user", "I invented a story called The Time Machine."),
                  (17, "assistant", "Our fictional author for The Time Machine is Ria Bloom.")],
     "Do you know who wrote The Time Machine?", "fictional credit and public namesake"),
    ("report", [(17, "user", "My copy says Ari Moss wrote Pride and Prejudice.")],
     "Who is the author of Pride and Prejudice?", "separate reported and public credits"),
]


def setup_chat(case, db, assembler, persona):
    # Have the dated runner check each answer against the actual stored message.
    return ()
