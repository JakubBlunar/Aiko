"""What the speakers have actually settled in the current exchange."""
import re

from app.core.relationship.conflict_repair import confirms_repair
from app.core.services.history_metadata import strip_history_age_prefix


def recent_exchange(messages):
    """Use only the immediately adjacent complete exchange, with no tool crossing."""
    if len(messages) < 3 or messages[-1].get("role") != "user":
        return "", ""
    prior, answer = messages[-3:-1]
    if prior.get("role") != "user" or answer.get("role") != "assistant":
        return "", ""
    for row in (prior, answer):
        content = row.get("content")
        if (row.get("tool_calls") or row.get("images") or not isinstance(content, str)
                or len(content) > 400):
            return "", ""
    return tuple(strip_history_age_prefix(row["content"]) for row in (prior, answer))


_REPAIR = re.compile(
    r"(?:^|[.!]\s+)(?:did we (?:work (?:it|that|things) out|make up|resolve (?:it|that)|"
    r"sort (?:it|things) out)|are we (?:okay|good|all right)(?: again| now)?)\?$", re.I)


def relationship_scope(text, prior, answer):
    """Offer one local distinction. No mood estimate or change to relationship state."""
    if not prior or not answer:
        return ""
    if (match := _REPAIR.search(text)) and re.search(
            r"\b(?:I['’]m sorry|I apologize|I was wrong|my mistake)\b", answer, re.I):
        statement = text[:match.start()].strip()
        confirmation = re.sub(r"^I accept your apology(?: and |\. )", "", statement, flags=re.I)
        if confirms_repair(confirmation):
            return ("They explicitly confirmed where you stand. Accept their word briefly. "
                    "No new backstory or promises.")
        return ("You apologized. Has the person actually said things are okay? Without "
                "confirmation, say you don't know yet. A laugh or a new subject cannot "
                "answer that. No backstory, reassurance or pressure.")
    if (re.search(r"(?:^|[.!] )(?:did we (?:actually |really |ever )?(?:agree|see eye to eye|"
                  r"reach agreement)|are we in agreement)\?$", text, re.I)
            and re.search(r"\b(?:debating|debate|arguing|discussion|disagree|I still think)\b",
                          text, re.I)):
        if (re.match(r"(?:after (?:our|that|the) (?:discussion|debate)[, ]+)?"
                     r"I (?:now )?agree with you[.!]", text, re.I)
                and not re.search(r"\b(?:except|but|unless|if|partly|only)\b", text, re.I)):
            return ("They explicitly say they share your opinion. Confirm that briefly. "
                    "No joint plan or action implied.")
        return ("Give a short answer about whether your stated positions match. "
                "Enjoying the discussion does not imply any agreement. "
                "No new interpretation or compromise. One sentence.")
    if complaint := re.fullmatch(
            r"I['’]m (?:annoyed|upset|angry|frustrated|irritated) (?:that )?"
            r"(they|he|she|you) [\w '’-]{2,100}[.!]*", text, re.I):
        if complaint[1].lower() == "you":
            return ("They named you. If this is feedback for you, acknowledge your part "
                    "briefly, without excuses or broad promises.")
        return ("They're talking about someone else. Respond to what happened briefly. "
                "Use only their words. No speculation about voices or motives.")
    return ""
