"""Choose the starting point of a requested update from a verified short draft."""
import re

from app.core.conversation.practical_answer import PracticalAnswer

_ASK = re.compile(
    r"(?:(?:how['’]s|how is) your (?:story|poem|draft) (.{2,92}?) coming along|"
    r"(?:tell me|can I hear|read me) the whole (?:story of|poem|draft) (.{2,92}?))[.?!]*", re.I)
_PICKUP = re.compile(r"\b(?:I (?:liked?|loved?|noticed|remember|enjoyed)|"
                     r"what happened to|why did|that bit about)\b", re.I)
_GUIDE = "Answer from the verified saved writing and this conversation's last shared passage."


def _units(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if s.strip()]


def _words(text):
    return set(re.findall(r"[^\W\d_]{4,}", text.casefold()))


def _heard(title, earlier, history):
    # A display alone cannot show attention. Match an intact, named passage and
    # a specific response directly following it, never a private revision alone.
    window = history[-16:]
    named = re.compile(r"(?:^|here['’]s |my (?:story|draft|poem) |[“\"])"
                       + re.escape(title) + r"[”\"]?\s*[:.\n—-]", re.I)
    for i in reversed(range(len(window))):
        row = window[i]
        if row.role != "assistant" or not (mention := named.search(row.content)):
            continue
        if earlier not in row.content[mention.end():]:
            continue
        if i + 1 == len(window):
            return False
        reply = window[i + 1]
        return bool(reply.role == "user" and _PICKUP.search(reply.content)
                    and len(_words(earlier) & _words(reply.content)) >= 2)
    return False


def _earlier_readers(archive, title, passage):
    if not archive:
        return False
    from types import SimpleNamespace

    from app.core.conversation.perspective_sources import near

    rows = archive()
    for before, after in zip(rows, rows[1:], strict=False):
        if (before["role"] == "assistant" and after["role"] == "user"
                and before["message_id"] + 1 == after["message_id"] and near(before, after)
                and _heard(title, passage, [SimpleNamespace(**before), SimpleNamespace(**after)])):
            return True
    return False


def draft_update(text, histories, history, archive=None):
    if not text or len(text) > 160 or not (ask := _ASK.fullmatch(text.strip())):
        return PracticalAnswer()
    title = (ask[1] or ask[2]).strip(" “\"”*")
    matches = [rows for rows in histories() if rows
               and rows[-1]["title"].casefold() == title.casefold()]
    if len(matches) > 1:
        return PracticalAnswer(_GUIDE, "Which draft with that title do you mean?")
    if not matches:
        return PracticalAnswer(_GUIDE, "I can't find a saved draft under that title.")
    rows = matches[0]
    latest = rows[-1]["text"].strip()
    if not latest or "[[" in latest or "<" in latest or len(latest) > 580:
        return PracticalAnswer()
    if ask[2]:
        return PracticalAnswer(_GUIDE, latest)
    archived = None

    def load_archive():
        nonlocal archived
        if archived is None:
            archived = archive() if archive else []
        return archived

    for older in reversed(rows[:-1]):
        then, now = _units(older["text"]), _units(latest)
        common = 0
        for before, after in zip(then, now, strict=False):
            if before != after:
                break
            common += 1
        if not common or common >= len(now) or then[-1] == now[-1]:
            continue
        if older["title"].strip() and (_heard(older["title"], then[-1], history)
                                      or _earlier_readers(load_archive, older["title"], then[-1])):
            return PracticalAnswer(_GUIDE, "I changed the ending. " + " ".join(now[common:]))
    return PracticalAnswer(_GUIDE, "Here's how it reads now. " + latest)
