"""Short retrospective questions whose answers depend on keeping both speakers straight."""
import re

from app.core.conversation.perspective_sources import near, remarks
from app.core.memory.day_account import day_parts


_PAIR = re.compile(
    r"(?:between )?(?P<a>[\w'-]+(?: [\w'-]+){0,3}) (?:and|or) "
    r"(?P<b>[\w'-]+(?: [\w'-]+){0,3}), (?:which|what) (?:was|is) my favou?rite "
    r"and (?:which|what) (?:(?:was|is) )?yours\?", re.I)


def separate_tastes(text, db, owner, key, current_id):
    ask = _PAIR.fullmatch(text.strip())
    if not ask or ask['a'].casefold() == ask['b'].casefold():
        return ""
    options = "|".join(re.escape(ask[name]) for name in ("a", "b"))
    statement = re.compile(
        r"(?:^|[.!]\s+)(?:my favou?rite (?:is|was)|I (?:like|prefer|love)) "
        rf"(?P<option>{options})(?: best| the most)?[.!]?$", re.I)
    rows = remarks(db, owner, key, current_id)
    matches = {}
    for row in rows:
        words = row["content"].strip()
        if match := statement.search(words):
            # A liking is weaker than a stated preference between alternatives.
            if re.match(r"I (?:like|love) ", match[0].lstrip(".! "), re.I) and not re.search(
                    r"(?:best|most)[.!]?$", words, re.I):
                continue
            if row["role"] in matches:
                return ""
            matches[row["role"]] = (row, match["option"])
        elif matches and (re.search(r"\b(?:actually|correction|changed my mind)\b", words, re.I)
                          or (re.search(options, words, re.I) and re.search(
                              r"\b(?:favou?rite|prefer\w*|best)\b", words, re.I))):
            return ""
    if set(matches) != {"user", "assistant"}:
        return ""
    theirs, yours = matches["user"]
    mine, own = matches["assistant"]
    if near(theirs, mine) and abs(theirs["message_id"] - mine["message_id"]) == 1:
        return f"Your favourite was {yours}. Mine was {own}."
    return ""


_DAY_REPORT = re.compile(
    r"did I (?:say|mention|tell you) (?:what|which) day (?:my|the|our) "
    r"(?P<event>[\w'-]+(?: [\w'-]+){0,6}) was\? (?:and )?what happened\?", re.I)
_DAY = re.compile(r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", re.I)


def day_question(text):
    return _DAY_REPORT.fullmatch(text.strip())


def day_report(text, db, owner, key, current_id):
    """Quote a uniquely anchored, short answer to a date check, including its uncertainty."""
    if not (ask := day_question(text)):
        return ""
    anchor = re.compile(rf"\b(?:my|the|our) {re.escape(ask['event'])}\b", re.I)
    rows = remarks(db, owner, key, current_id)
    starts = [i for i, row in enumerate(rows)
              if row["role"] == "user" and anchor.search(row["content"])]
    if len(starts) != 1 or starts[0] + 2 >= len(rows):
        return ""
    index, = starts
    start, check, report = rows[index:index + 3]
    words = report["content"].strip()
    if (check["role"] != "assistant" or report["role"] != "user"
            or not near(start, report) or not near(check, report)
            or report["message_id"] != start["message_id"] + 2
            or not check["content"].strip().endswith("?") or not _DAY.search(check["content"])
            or len(check["content"]) > 70 or len(words) > 230 or "?" in words
            or not _DAY.match(re.sub(r"^(?:(?:no|yes|maybe|actually|I think|it was)[, ]+)*",
                                     "", words, flags=re.I))
            or any(r["role"] == "user" and near(report, r) for r in rows[index + 3:])):
        return ""
    parts = day_parts(words)
    if len(parts) == 2:
        return f'You said, “{parts[0]}” And you told me, “{parts[1]}”'
    return f'You said, “{words}”'


_VIEWS = re.compile(
    r"what did (?:we each|each of us) (?:think|say) (?:about|of) "
    r"(?P<subject>(?:the |our )?[\w'-]+(?: [\w'-]+){0,4})\?", re.I)


def separate_views(text, db, owner, key, current_id):
    """Report the original exchange. Enjoying a debate needn't revise either opinion."""
    if not (ask := _VIEWS.fullmatch(text.strip())):
        return ""
    opinion = re.compile(
        rf"I (?:think|thought|feel|felt|believe) (?:that )?{re.escape(ask['subject'])} "
        r"[^?!.\n<>]{1,105}[.!]?", re.I)
    rows = remarks(db, owner, key, current_id)
    pair = [r for r in rows if opinion.fullmatch(r["content"].strip())]
    if len(pair) != 2 or {r["role"] for r in pair} != {"user", "assistant"}:
        return ""
    first, second = pair
    if not near(first, second) or second["message_id"] != first["message_id"] + 1:
        return ""
    if any(re.search(r"\b(?:actually|correction|changed my mind|take that back)\b",
                     row["content"], re.I) for row in rows[rows.index(second) + 1:]):
        return ""
    return " ".join(("You said" if r["role"] == "user" else "I said")
                    + f', “{r["content"].strip()}”' for r in pair)
