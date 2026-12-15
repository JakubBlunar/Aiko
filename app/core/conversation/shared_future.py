"""Answer an invitation to choose something from shared life to do again."""
import re
from datetime import timedelta

from app.core.conversation.perspective_sources import OWN_REASON, evidence, near, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase
from app.core.infra.time_expr import parse_time_window


_ASK = re.compile(
    r"\b(?:if we (?:could |were to )?(?:keep|kept|carry forward|bring back) (?:one|something)"
    r"\b.{0,120}\b(?:would you|your pick)|what would you (?:like|want) (?:us|the two of us) "
    r"to (?:keep|carry|bring|do again)|what (?:should we|would you) (?:carry forward|"
    r"bring back|keep) from (?:our|this|last)|what['’]s one thing you['’]d (?:like|want) "
    r"(?:us )?to (?:keep doing|carry forward))\b", re.I | re.S)
_SHARED = re.compile(r"\b(?:we|our|with you|together|each other)\b", re.I)
_HYPOTHETICAL = re.compile(r"\b(?:if we|we (?:could|might|should|will)|let['’]s|imagine "
                           r"(?:we|our)|wish we|we plan to|we (?:never|didn['’]t|did not))\b",
                           re.I)
_SEASON = re.compile(r"\b(winter|spring|summer|autumn|fall)\b", re.I)
_REASON = re.compile(r"^I (?:particularly |really )?(?:loved?|liked?|enjoy(?:ed)?|prefer(?:red)?)"
                     r" (?P<activity>[^.!?]{2,100}?) because (?P<reason>[^.!?]{2,160})[.!]?$",
                     re.I)
_DISSENT = re.compile(r"\bi(?:['’]d (?:rather|pick|choose)| (?:would (?:keep|pick|choose)|"
                      r"prefer))\b", re.I)
_RECONSIDER = re.compile(r"\bi (?:changed my mind|no longer|don['’]t want|wouldn['’]t "
                         r"(?:want|pick|choose))\b", re.I)
_COMMON = {"because", "month", "winter", "spring", "summer", "autumn", "fall", "each", "both",
           "season", "project", "finished", "shared", "worked", "built", "night", "doing"}


def _topic(row):
    return terms(row["content"]) - _COMMON


def _period_rows(text, db, owner, key, current_id):
    # Only the source side of "from this month for next month" bounds past activities.
    source = re.split(r"\b(?:into|for (?:next|spring|summer|winter|fall|autumn))\b", text,
                      maxsplit=1, flags=re.I)[0]
    now = timephrase.now()
    window = parse_time_window(source, now)
    season = _SEASON.search(source)
    rows = remarks(db, owner, key, current_id, start=window.start if window else None,
                   end=min(now, window.end) if window else now)
    if not season:
        return rows
    name = season[1].casefold()
    aliases = {"autumn", "fall"} if name in {"autumn", "fall"} else {name}
    marked = [r for r in rows if any(s.casefold() in aliases for s in _SEASON.findall(r["content"]))
              and _SHARED.search(r["content"]) and not _HYPOTHETICAL.search(r["content"])]
    # The speakers supply the seasonal reference. Avoid guessing their hemisphere.
    marked_ids = {m["message_id"] for m in marked}
    dates = {}
    for row in marked:
        for word in _topic(row):
            dates.setdefault(word, set()).add(timephrase.parse_iso(row["created_at"]).date())
    matching = []
    for row in rows:
        day = timephrase.parse_iso(row["created_at"]).date()
        if row["message_id"] in marked_ids or (not _SEASON.search(row["content"]) and any(
                abs(day - at) <= timedelta(days=92) for word in _topic(row)
                for at in dates.get(word, ()))):
            matching.append(row)
    return matching


def check_shared_future(text, history, db, owner, key, current_id):
    if not _ASK.search(text):
        if (_DISSENT.match(text) and "?" not in text and len(history) >= 2
                and history[-2].role == "user" and _ASK.search(history[-2].content)
                and history[-1].role == "assistant"):
            return PracticalAnswer("Acknowledge the user's own choice. Your earlier answer was "
                                   "your preference. Keep both distinct. A different pick alone "
                                   "does not settle a plan or change your earlier preference.")
        return PracticalAnswer()
    rows = _period_rows(text, db, owner, key, current_id)
    shared = [r for r in rows if _SHARED.search(r["content"]) and "?" not in r["content"]
              and not _HYPOTHETICAL.search(r["content"])]
    if not shared:
        reply = ("Which things we did together are you choosing between? I'd like to pick one, "
                 "and I don't have a shared activity I can place in that stretch.")
        return PracticalAnswer(reply, reply)
    subjects = set().union(*(_topic(r) for r in shared))
    reasons = [r for r in rows if (OWN_REASON.search(r["content"])
                                   or _RECONSIDER.search(r["content"]))
               and (_topic(r) & subjects or any(near(r, s) for s in shared[-8:]))
               and not _HYPOTHETICAL.search(r["content"])]
    own = [r for r in reasons if r["role"] == "assistant"]
    selected = {r["message_id"]: r for r in [*shared[:2], *shared[-2:], *reasons[-3:], *own[-2:]]}
    ordered = sorted(selected.values(), key=lambda r: (r["created_at"], r["message_id"]))
    # A present choice can have a new reason. Offer bounded alternatives
    # without leaking either person's past enthusiasm into that reason.
    reconsidered = own and _RECONSIDER.search(own[-1]["content"])
    if not own or reconsidered:
        candidates = [r for r in shared if not OWN_REASON.search(r["content"])
                      and not _RECONSIDER.search(r["content"])
                      and re.search(r"\b(?:we|together)\b", r["content"], re.I)]
        if candidates and (reconsidered or
                           (len(candidates) >= 2 and not (terms(text) - _COMMON) & subjects)):
            records = candidates[-3:] + ([own[-1]] if reconsidered else [])
            return PracticalAnswer(
                "Answer with one short sentence about the future. Pick one of these shared "
                "activities and say what you'd try together next time. Your idea is the reason "
                "for your choice. Skip the backstory. Respect any change of mind. "
                "These are dated records, assistant is you.\n" + evidence(records))
    if not own:
        # Without a recorded reason, show observed joint activities. Exposing the user's
        # emotional appraisal here can make it reappear in first person as Aiko's own.
        activities = [r for r in shared if not OWN_REASON.search(r["content"])] or shared
        named = terms(text) - _COMMON
        current = next((r for r in reversed(activities) if _topic(r) & named), activities[-1])
        guidance = ("Make a present choice grounded in this shared activity. "
                    "The dated quote establishes the activity only.\n" + evidence([current]))
        subject = re.search(r"\bour ([\w'-]+(?: [\w'-]+){0,5}?) together\b",
                            current["content"], re.I)
        if subject:
            pick = f"I'd come back to our {subject[1]}."
        else:
            speaker = "you" if current["role"] == "user" else "I"
            pick = f'My pick would be the activity {speaker} described here: “{current["content"]}”'
        return PracticalAnswer(guidance, pick + " I'm curious what we'd notice the next time.")
    guidance = (
        "Choose one shared activity you would like to carry forward. This is an invitation to "
        "express your preference now. An unfinished activity is optional. The user's favourite "
        "belongs to them. Ground any account of what you have enjoyed in your own dated remarks. "
        "With no reason from you, make a present choice and give a present reason without claiming "
        "a past wish. Leave room for a different pick. Neither pick is an agreement to act. "
        "The following are quoted records.\n" + evidence(ordered))
    if own and (reason := _REASON.fullmatch(own[-1]["content"])):
        activity = reason["activity"]
        if not re.search(r"\b(?:but|except|although|never|until)\b", own[-1]["content"], re.I):
            opening = "My pick would be" if _DISSENT.search(text) else "I'd pick"
            return PracticalAnswer(guidance, f"{opening} {activity}. I liked it because "
                                   f"{reason['reason']}.")
    return PracticalAnswer(guidance)
