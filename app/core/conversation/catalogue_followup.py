"""Resolve short chains of catalogue questions from the current chat window only."""
from dataclasses import dataclass
import re

from app.core.conversation.public_works import medium


_RETURN = re.compile(
    r"(?:back to|about|as for|going back to) (?:that|the) "
    r"(?P<kind>book|novel|movie|film|anime(?: film)?|song|composition|recording|painting|artwork)"
    r" you (?:picked|chose|recommended|suggested)(?: for me)?(?: earlier)?"
    r"(?:[,.:!?]\s*|\s*[-–—]\s*|\s+)(?P<question>[^?]+\?)", re.I)


@dataclass(frozen=True)
class _Question:
    """The question within a previous explicit return, for local matching only."""
    content: str
    role: str = "user"


def resume(text, history, request_kind, is_followup, identity=None):
    """Only an explicit return can cross a detour in the last five exchanges.

    Preserve the original pick and all subsequent answers since the return
    for the usual source checks. An empty window means an unresolved callback.
    """
    anchor = _RETURN.fullmatch(text)
    question = anchor["question"] if anchor else text
    if not is_followup(question):
        return None
    if not history:
        return (question, []) if anchor else None
    tail, matches = [], []
    for offset in range(2, min(len(history), 10) + 1, 2):
        user, assistant = history[-offset], history[1 - offset]
        if user.role != "user" or assistant.role != "assistant":
            break
        line = user.content.strip()
        if not anchor:
            if len(line) > 250:
                return None
            anchor = _RETURN.fullmatch(line)
            if anchor:
                line = anchor["question"]
            if not is_followup(line):
                return None
            tail[0:0] = [_Question(line), assistant]
            continue
        if len(line) <= 250 and request_kind(line) == medium(anchor["kind"].casefold()):
            matches.append([user, assistant])
    if not anchor:
        return None
    if len(matches) > 1 and identity:
        # Distinct descriptions (including imagined images) can refer to
        # the same work. Only collapse independently verified recommendations.
        keys = {identity(Pick(u.content.strip(), a.content, a.created_at))
                for u, a in matches}
        if len(keys) == 1 and None not in keys:
            matches = matches[:1]
    return question, matches[0] + tail if len(matches) == 1 else []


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
