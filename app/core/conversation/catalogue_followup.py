"""Resolve short chains of catalogue questions from the current chat window only."""
from dataclasses import dataclass
import re


def question_text(text):
    return re.sub(r"^(?:and|so)\s+", "", text.strip().replace("’", "'"), flags=re.I)


@dataclass(frozen=True)
class Pick:
    request: str
    line: str
    at: str
    followups: tuple[tuple[str, str], ...] = ()

    def confirmed_by(self, answer):
        """Each intervening answer must still follow from this exact catalogue record."""
        return all(answer(topic) == line for topic, line in self.followups)


def find_pick(history, recent, prior, prior_at, topic_for):
    """Stop at the first other exchange. Never skip a topic change to find an older pick."""
    if not history:
        return Pick(recent[0], prior, prior_at) if recent else None
    if history[-1].role == "user":
        # A cancelled or truncated pick can leave only its request in history.
        return Pick(history[-1].content.strip(), "", "")
    followups = []
    # Same five exchanges as the reference reader's recent-user window.
    for offset in range(2, min(len(history), 10) + 1, 2):
        user, assistant = history[-offset], history[1 - offset]
        if user.role != "user" or assistant.role != "assistant":
            return None
        text = user.content.strip()
        if len(text) > 250:
            return None
        topic = topic_for(text)
        if not topic:
            return Pick(text, assistant.content, assistant.created_at, tuple(followups))
        followups.append((topic, assistant.content))
    return None
