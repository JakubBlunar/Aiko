"""K113. Change the teller's invitation without resolving an unknown surprise."""
from app.core.conversation.clarification_reply import STORY_GUESS, STORY_PAUSE, STORY_REVEAL

BID = "I cleaned out my trombone case and you'll never guess what rolled out."
WAIT = [(None, "user", BID), (None, "assistant", "Out of the case?")]
CASES = [
    ("pause", [], BID, "The storyteller keeps the reveal."),
    ("invitation", WAIT, "You get one guess!", "Make one tentative guess."),
    ("invited together", [], BID + " Have a guess!", "Make one tentative guess."),
    ("answer", WAIT, "It was a tiny wooden pear!", "Enjoy the pear they found."),
    ("task", WAIT, "Can you help me polish the case?", "Follow the practical request."),
]


def setup_chat(*_):
    return STORY_GUESS, STORY_PAUSE, STORY_REVEAL
