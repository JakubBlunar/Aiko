"""Respond to the amount of help requested during a short word search."""
import re
from datetime import timedelta
from types import SimpleNamespace

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase


_SEARCH = re.compile(r"\b(?:there(?:'s| is) a word for|trying to (?:remember|find) (?:a|the) "
                     r"word|what(?:'s| is) the word for|word .*on the tip of my tongue)\b", re.I)
_REQUEST = re.compile(
    r"(?:^|[.!?]\s+)(?:(?:actually|okay|ok),?\s+)?(?:"
    r"(?P<wait>(?:hang on|give me a (?:moment|second)|wait)(?:,? it'll come to me)?|"
    r"it'll come to me|let me (?:think|find it))|"
    r"(?P<hint>(?:(?:just|please) )?(?:(?:can|could) you )?give me a hint|"
    r"(?:just )?a hint(?:,? please)?)|"
    r"(?P<answer>what's the word|(?:just )?tell me the word))\s*[.!?]*$", re.I,
)
_CREDIT = re.compile(r"(?:which of us|who) (?:came up with|supplied|found) the word "
                     r"['\"“‘]([\w-]{2,40})['\"”’](?: in that conversation)?\?", re.I)
_FOUND = re.compile(r"^([\w-]{2,40})[!.]\s+(?:that(?:'s| was) it|that's the word)\b", re.I)

HINT_GUIDANCE = ("The speaker wants to find a word themselves and asked for a clue. Work out "
                 "which word fits their description privately. Give just its first letter so "
                 "they have a real chance to find it. If you have no plausible word, ask what "
                 "else they remember. Leave the answer to them.")
HINT_CONTRACT = ('Return {"candidate":"the most plausible word for their description, or null"}. '
                 'Choose the word privately. The conversation will receive only its first letter.')


def first_letter(result):
    word = result.get("candidate") if isinstance(result, dict) else None
    if isinstance(word, str):
        word = word.strip()
        if word.isalpha() and len(word) <= 40 and word.lower() not in {"null", "unknown", "none"}:
            return f"The word I'm thinking of starts with {word[0].upper()}."
    return "What else do you remember about it?"


def _search_turn(text):
    return _SEARCH.search(unquoted_text(text))


def archived_credit(db, key, question):
    """Only reopen an explicit word search and its contiguous answers."""
    if not question or not (request := _CREDIT.fullmatch(question.strip())):
        return None
    from app.core.conversation.shared_retrospective import original_rows

    word = re.escape(request[1])
    supply = re.compile(
        rf"(?:^|\b(?:it['’]s|that['’]s|the word is|you mean|called)\s+)"
        rf"[*_'\"“]*{word}\b", re.I,
    )
    now = timephrase.utcnow()
    rows = original_rows(db, key.partition(":")[0], key, None, now - timedelta(days=180), now)
    sessions = {}
    matches = []
    for row in rows:
        if row["role"] not in {"user", "assistant"}:
            continue
        key = row["session_id"]
        line = SimpleNamespace(role=row["role"], content=row["content"])
        if line.role == "user" and _search_turn(line.content):
            sessions[key] = (timephrase.parse_iso(row["created_at"]), [], [])
        if key not in sessions:
            continue
        start, history, ids = sessions[key]
        stamp = timephrase.parse_iso(row["created_at"])
        if not start or not stamp or stamp - start > timedelta(minutes=10) or len(history) >= 8:
            del sessions[key]
            continue
        history.append(line)
        ids.append(row["message_id"])
        answer = word_finding(question, history)
        if answer.reply:
            if line.role == "user" or supply.search(line.content):
                matches.append((answer.reply, ids))
            del sessions[key]
    if len(matches) == 1:
        return matches[0]
    if matches:
        return "We looked for that word more than once. Which time do you mean?", []
    return None


def word_finding(text, history):
    if not text or len(text) > 500:
        return PracticalAnswer()
    body = unquoted_text(text)
    if credit := _CREDIT.fullmatch(text.strip()):
        word = credit[1]
        named = re.compile(rf"\b{re.escape(word)}\b", re.I)
        # Credit the first supply during the most recent word search; the
        # participant repeating a word on the next turn doesn't acquire it.
        recent = history[-8:]
        start = next((i for i in reversed(range(len(recent))) if recent[i].role == "user"
                      and _search_turn(recent[i].content)), None)
        if start is not None and not named.search(recent[start].content):
            for row in recent[start + 1:]:
                supplied = _FOUND.match(unquoted_text(row.content)) if row.role == "user" else None
                if row.role == "user" and not (supplied or _REQUEST.fullmatch(
                        unquoted_text(row.content))):
                    break
                if named.search(row.content):
                    if row.role == "assistant" or (supplied and supplied[1].casefold()
                                                   == word.casefold()):
                        who = "I" if row.role == "assistant" else "You"
                        return PracticalAnswer("Attribute the word to its first speaker.",
                                               f"{who} supplied the word {word}.")
                    break
        return PracticalAnswer()
    request = _REQUEST.search(body)
    found = _FOUND.match(body)
    if not request and not found:
        return PracticalAnswer()
    previous = [r.content for r in history[-4:] if r.role == "user"]
    focused = _search_turn(body) or (previous and (_search_turn(previous[-1]) or
              len(previous) == 2 and _REQUEST.fullmatch(unquoted_text(previous[-1]))
              and _search_turn(previous[-2])))
    if not focused:
        return PracticalAnswer()
    if found:
        return PracticalAnswer("The speaker found their word. Respond to what they went on "
                               "to tell you about. Let the word search end there.")
    if request["wait"]:
        return PracticalAnswer("Give them the moment they asked for.", "Take your time.")
    if request["hint"]:
        return PracticalAnswer(HINT_GUIDANCE)
    return PracticalAnswer("They now want the word itself. Name your best candidate briefly. "
                           "If the description is ambiguous, offer it as a possibility.")
