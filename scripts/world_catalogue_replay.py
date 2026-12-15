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
