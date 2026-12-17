"""A reported event need not disambiguate a first name."""
import re
from datetime import timedelta

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.shared_retrospective import original_rows
from app.core.infra import timephrase
from app.core.memory.name_scope import descriptions, name_report

NEWS = (
    "This name has appeared with different descriptions. React to the news in their latest "
    "message. Use only a relationship they specify there. The name alone cannot identify "
    "a person or establish what the news concerns. Keep the feeling on your side. "
    "The event alone cannot establish what it means to them. "
    "Respond naturally without interrupting for clarification."
)
_ASK = re.compile(
    r"(?i:who (?:was I talking about|did I mean) when I (?:said|mentioned) )"
    r"(?P<report>[^?.!\n]{4,165})\?")


def name_question(text):
    ask = _ASK.fullmatch(text.strip())
    report = name_report(ask["report"]) if ask else None
    return report if report and not report["role"] else None


def event_identity(report, accounts):
    """Keep the description supplied with the event. Never transfer one by name alone."""
    name = report["name"]
    matches = [m for line in accounts if (m := name_report(line))
               and m["name"] == name and m["event"].casefold() == report["event"].casefold()]
    if not matches:
        return ""
    stated = {m["role"] for m in matches}
    if len(stated) == 1 and None not in stated:
        return f'You said, “{matches[0][0]}”'
    if stated == {None}:
        return f"You said {name}. I can't tell which {name} you meant."
    return f"I found more than one mention. Which {name} do you mean?"


def check_name(text, history, db, owner, key, current_id):
    message = text.strip()
    if message.endswith("!"):
        report = name_report(message)
        if report:
            accounts = [r.content for r in history[-20:] if r.role == "user"]
            name = report["name"]
            if len(descriptions(name, accounts)) > 1:
                return PracticalAnswer(NEWS)
            if accounts:
                # Two introductions can share a turn. "From" distinguishes
                # descriptions without asserting how many people there are.
                lines = re.split(r"(?<=[.!])\s+", accounts[-1])
                if descriptions(name, lines) and any(
                        re.match(re.escape(name) + r" from [\w-]+ ", line) for line in lines):
                    return PracticalAnswer(NEWS)
    report = name_question(message)
    if not report:
        return PracticalAnswer()
    now = timephrase.now()
    rows = original_rows(db, owner, key, current_id, now - timedelta(days=180), now)
    accounts = [r["content"] for r in rows if r["role"] == "user"]
    name = report["name"]
    roles = descriptions(name, accounts)
    if len(roles) < 2:
        return PracticalAnswer()
    answer = event_identity(report, accounts)
    if not answer:
        return PracticalAnswer()
    return PracticalAnswer("Keep the speaker's own description of this person.", answer)
