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
    "a person or establish what the news concerns. Leave any unreported outcome open. "
    "Respond naturally without interrupting for clarification."
)
_ASK = re.compile(
    r"(?i:who (?:was I talking about|did I mean) when I (?:said|mentioned) )"
    r"(?P<report>[^?.!\n]{4,165})\?")


def check_name(text, history, db, owner, key, current_id):
    message = text.strip()
    if message.endswith("!"):
        report = name_report(message)
        if report:
            accounts = (r.content for r in history[-20:] if r.role == "user")
            if len(descriptions(report["name"], accounts)) > 1:
                return PracticalAnswer(NEWS)
    ask = _ASK.fullmatch(message)
    if not ask or not (report := name_report(ask["report"])) or report["role"]:
        return PracticalAnswer()
    now = timephrase.now()
    rows = original_rows(db, owner, key, current_id, now - timedelta(days=180), now)
    accounts = [r["content"] for r in rows if r["role"] == "user"]
    name = report["name"]
    roles = descriptions(name, accounts)
    if len(roles) < 2:
        return PracticalAnswer()
    matches = [m for line in accounts if (m := name_report(line))
               and m["name"] == name and m["event"].casefold() == report["event"].casefold()]
    if not matches:
        return PracticalAnswer()
    stated = {m["role"] for m in matches}
    if len(stated) == 1 and None not in stated:
        answer = f'You said, “{matches[0][0]}”'
    elif stated == {None}:
        answer = f"You said {name}. I can't tell which {name} you meant."
    else:
        answer = f"I found more than one mention. Which {name} do you mean?"
    return PracticalAnswer("Keep the speaker's own description of this person.", answer)
