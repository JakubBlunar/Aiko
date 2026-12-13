"""Revisit an expressed practical concern only when its subject comes back."""
from datetime import timedelta
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import evidence, near, remarks
from app.core.conversation.story_stakes import concern_clause, expressed_outlook
from app.core.infra import timephrase

_ASK = re.compile(
    r"(?:^|[.!]\s+)(?:how (?:do you feel|are you feeling)|"
    r"are you (?:still )?(?:worried|nervous|uneasy|concerned|excited)|"
    r"do you still worry) about (?:the |that |our )?"
    r"(?P<subject>[\w'-]+(?: [\w'-]+){0,3}?)(?: now| yet| these days)?\?$", re.I)
_UNCLEAR = re.compile(r"\b(?:it|that|this|them|him|her|things|anything|what|everything|us|me|"
                      r"you|someone|something|one|another|other|different|new)\b", re.I)
_SKIP = re.compile(r"\b(?:pretend|imagine|suppose|what if|hypothetically|roleplay|"
                   r"for (?:my|a) (?:story|script))\b", re.I)
_PLAN = re.compile(
    r"\b(?:will|plan(?:s|ned)? to|going to|intend to|hope to|haven't|hasn't|"
    r"tomorrow|next week|not yet|if we)\b|['’]ll\b", re.I)
_PARTIAL = re.compile(r"\b(?:only|so far|part(?:ly|ial|ially)|first few|just the|"
                      r"half of|not (?:all|the whole)|not finished)\b", re.I)
_UNKNOWN = (
    "This question alone establishes no prior feeling, observation or result. "
    "If you lack a specific memory, say you're unsure what they mean and stop. "
    "Don't invent a backstory, a past worry, a test or a current condition."
)


def outlook_question(text):
    if not text or len(text) > 380 or _SKIP.search(text):
        return ""
    match = _ASK.search(unquoted_text(text).strip())
    if not match or _UNCLEAR.search(match["subject"]):
        return ""
    return match["subject"].lower()


def _weight(report):
    if not report:
        return "There is no reported result. Leave your original concern open."
    if _PLAN.search(report):
        return ("A proposed step alone leaves the result unknown. Don't assume it happened.")
    if _PARTIAL.search(report):
        return ("Check the scope of any partial result. Say what is still untested if it "
                "falls short of the specific worry, even if you feel encouraged.")
    return ("How does hearing that result affect your worry? A success can ease it "
            "for that run. Leave future performance open.")


def _trial_update(rows, index, topic):
    """A test announcement alone says nothing about the result."""
    start = rows[index]
    line = start["content"].strip()
    if not re.fullmatch(r"(?:we|I) (?:tested|tried|checked) [\w' -]+[.!]?", line, re.I):
        return None  # ordinary report
    if not re.fullmatch(rf"(?:we|I) (?:tested|tried|checked) (?:the |our )?{topic.pattern}[.!]?",
                        line, re.I):
        return []  # multiple or qualified subjects
    following = rows[index + 1:index + 3]
    if following and following[0]["role"] == "assistant" and re.fullmatch(
            r"(?:how did it go|did it work|what happened)\?|(?:okay|oh)[.!]?",
            following[0]["content"].strip(), re.I):
        following = following[1:]
    if following and following[0]["role"] == "user" and near(start, following[0]):
        update = following[0]["content"].strip()
        if re.fullmatch(r"(?:it (?:only )?(?:lasted|worked|ran|held|failed|stopped|cut out|"
                        r"didn't work)|(?:we|i)(?:'ll| will) (?:run|test|try) it)"
                        r"(?: [\w' -]+)?[.!]?", update, re.I) and not _SKIP.search(update):
            return [following[0]] if _PLAN.search(update) else [start, following[0]]
    return []


def earlier_outlook(db, owner, session_key, current_id, subject, text):
    """No affect write. Keep the two speakers separate and never infer a test result."""
    if (not subject or not owner or not session_key or not hasattr(db, "messages_in_range")
            or not session_key.startswith(owner + ":") or session_key.endswith(":noremember")
            or session_key == owner + ":"):
        return ""
    rows = remarks(db, owner, session_key, current_id,
                   start=timephrase.now() - timedelta(days=14))
    topic = re.compile(rf"\b{re.escape(subject)}\b", re.I)
    statement = _ASK.split(unquoted_text(text).strip())[0]
    if not topic.search(statement):
        statement = ""
    origin = None
    mentioned = False
    reports = []
    other = re.compile(rf"\b(?:another|other|different|unrelated) {re.escape(subject)}\b", re.I)
    for index, row in enumerate(rows):
        text = unquoted_text(row["content"])
        if not topic.search(text) or _SKIP.search(text) or other.search(text):
            continue
        mentioned = True
        if row["role"] == "assistant":
            if expressed_outlook(text):
                origin = row
                reports.clear()
        elif origin and row["role"] == "user" and "?" not in text:
            trial = _trial_update(rows, index, topic)
            reports.extend([row] if trial is None else trial)
    if not origin:
        return "" if mentioned or statement else _UNKNOWN
    if origin["session_id"] == session_key:
        return ""
    # A proposal with a relative date is especially easy to misread as a past success.
    # Preserve real observations, including a result reported before a later proposal.
    proposals = [r for r in reports if _PLAN.search(r["content"])
                 and len(re.split(r"[.!;] +|,? (?:but|and) ", r["content"])) == 1]
    observations = [r for r in reports if r not in proposals]
    if topic.search(concern_clause(origin["content"])):
        focus = _weight(statement or (observations[-1]["content"] if observations else ""))
    else:
        focus = ("Return to what excited you. Follow any news about that part alone. "
                 "You can leave the separate worry unspoken.")
    return (
        "Earlier mixed feelings, in your own words. These dated quotes are evidence only.\n"
        + evidence([origin]) + "\n"
        + ("Later reports from them:\n" + evidence(observations[-3:]) if observations
           else "No later outcome about this subject found here.")
        + (" A proposed step has no reported result of its own." if proposals else "")
        + "\n" + focus
        + " They are the reporter and you are the listener. In one short sentence, "
        "share just your own feeling about what you heard. Leave out plans, "
        "physical actions and their feelings."
    )
