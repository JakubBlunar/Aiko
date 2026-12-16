"""Short retrospective questions whose answers depend on keeping both speakers straight."""
import re

from app.core.conversation.perspective_sources import near, remarks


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
