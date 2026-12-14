"""Distinguish a changed arrangement from each recipient's last known instruction."""
import re

from app.core.conversation.practical_answer import PracticalAnswer


_NAME = r"[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?"
_DAYS = frozenset("Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split())
_VALUE = r"(?:the )?[\w'-]+(?: [\w'-]+){0,2}"
_PLAN = re.compile(
    rf"I told (?P<a>{_NAME}) and (?P<b>{_NAME}) "
    rf"(?P<setup>to meet at|the [\w'-]+ was) (?P<old>{_VALUE})[.] "
    rf"I (?:moved it|switched|changed it) to (?P<new>{_VALUE}) "
    rf"and (?:only told|told only) (?P<recipient>{_NAME})[.](?: (?P<update>.+))?"
)
_REPLACE = re.compile(
    rf"(?:Correction|Actually|Wait), I only told (?P<who>{_NAME}) about (?P<value>{_VALUE})[.]"
)
_INTENT = re.compile(
    rf"({_NAME}) (?:promised|was going|planned|offered) to tell ({_NAME})\.")
_SENT = re.compile(
    rf"({_NAME}) sent ({_NAME}) (?:a|the) (?:message|text|email) about ({_VALUE})\.")
_ACK = re.compile(
    rf"(?P<who>{_NAME}) (?:confirmed(?: (?:she|he|they) received the update to)?|"
    rf"received (?:a|the) (?:message|text|email) about|"
    rf"acknowledged|thanked (?P<sender>{_NAME}) for the update to|"
    rf"texted (?P<contact>{_NAME}) back confirming) (?P<value>{_VALUE})\.")
_ASK = re.compile(
    rf"(?P<query>(?:Which|What) day (?:is (?P<day>{_NAME}) expecting|"
    rf"would (?P<expect>{_NAME}) expect the (?P<event>[\w'-]+))|"
    rf"Where (?:would|will) (?P<place>{_NAME}) (?:go|think we meet)|"
    r"Where is the actual meeting|What is the actual meeting place|"
    r"What day is the actual [\w'-]+)\?$"
)


def check_recipients(text, recent):
    """Read only consecutive reports, newest first. Decline an unparsed handoff."""
    empty = PracticalAnswer()
    if not text or len(text) > 500 or not (ask := _ASK.search(text.strip())):
        return empty
    story = text.strip()[:ask.start()].strip()
    for turn in (*recent[:3], ""):
        if plan := _PLAN.fullmatch(story):
            break
        if not turn or len(turn) > 450:
            return empty
        story = (turn.strip() + " " + story).strip()
    else:
        return empty

    people = {plan["a"], plan["b"]}
    told = plan["recipient"]
    acknowledged = set()
    old, new = plan["old"], plan["new"]
    venue = plan["setup"] == "to meet at"
    if not venue:
        old, new = old.removeprefix("on "), new.removeprefix("on ")
        if ask["event"] and ask["event"] != plan["setup"].split()[1]:
            return empty
    if len(people) != 2 or told not in people or old == new:
        return empty
    if re.search(r"\b(?:or|if|unless|maybe|not|possibly)\b", old + " " + new, re.I):
        return empty
    updates = re.split(r"(?<=\.) ", plan["update"]) if plan["update"] else ()
    for update in updates:
        if intent := _INTENT.fullmatch(update):
            # A promised relay changes neither person's last known information.
            if set(intent.groups()) != people:
                return empty
            continue
        if sent := _SENT.fullmatch(update):
            # Sending alone gives no receipt. A prior acknowledgement still counts.
            if {sent[1], sent[2]} != people or sent[3] != new:
                return empty
            continue
        replacement = _REPLACE.fullmatch(update)
        report = replacement or _ACK.fullmatch(update)
        if not report or report["who"] not in people or report["value"] != new:
            return empty
        if replacement:
            # Revising whom the narrator told cannot undo an independent receipt.
            told = report["who"]
        else:
            contact = report["sender"] or report["contact"]
            if contact and {contact, report["who"]} != people:
                return empty
            acknowledged.add(report["who"])

    who = ask["day"] or ask["expect"] or ask["place"]
    if venue != ask["query"].startswith(("Where", "What is")):
        return empty
    if not venue and (old not in _DAYS or new not in _DAYS):
        return empty
    if not who:
        if not venue and ask["query"].split()[-1] != plan["setup"].split()[1]:
            return empty
        reply = f"The current plan is {new}."
    elif who not in people:
        return empty
    elif who == told or who in acknowledged:
        reply = f"Most likely {new}. {who} got the update."
    else:
        reply = f"Probably {old}. That's the last plan we know reached {who}."
    return PracticalAnswer("Keep the actual plan separate from each person's information.", reply)
