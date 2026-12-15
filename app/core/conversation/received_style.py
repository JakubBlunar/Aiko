"""L43. Contextual readings of explicit feedback about Aiko's self-expression."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta

from app.core.infra import timephrase

_PROJECT = (r"(?:projects?|work|hobbies|drawings?|stories|story|poems?|paintings?|"
            r"murals?|music|songs?|sketch(?:es)?|writing|designs?|crafts?|art)")
_SUBJECT = r"(?:books?|films?|movies?|music|games?|food|shows?)"
_INVITE = re.compile(
    r"\b(?:what's your favou?rite part of|what (?:do you think|would you (?:choose|pick)|"
    r"are you|have you)|"
    r"which (?:one )?(?:do|would) you|tell me about|how(?:'s| is| are)|"
    r"do you (?:like|prefer)|your (?:take|thoughts|opinion))\b")
_NOW = re.compile(
    r"\b(?:just|only|brief(?:ly)?|quick|quiet|short|tired|exhausted|overwhelmed|"
    r"bad day|not now|one word|one sentence|skip|no|don't|do not|actually|instead|"
    r"be serious|keep it|later|pretend|imagine|should i|help me|can you)\b")
_LIKE = r"(?:i (?:really )?(?:like|love|enjoy|appreciate)(?: it)?|i (?:don't|do not) like(?: it)?)"
_OWN = rf"your (?:own )?{_PROJECT}"
_GENERAL = r"(?:your (?:own )?(?:projects?|work|hobbies|art)|(?:the )?things you make)"
_PREFIX = r"(?:actually,? )?"
_REPORTS = {
    "spark": rf"{_LIKE} (?:how (?:excited|enthusiastic|animated) you get|"
             rf"(?:when|that) you (?:get (?:so )?(?:excited|enthusiastic)|light up)) "
             rf"about {_GENERAL}",
    "process": rf"{_LIKE} (?:how|when) you (?:talk|think|walk me) through "
               rf"(?:your choices|the choices you make) (?:on|in|for) {_GENERAL}",
    "opinion": rf"{_LIKE} (?:how|when) you (?:disagree with me|share your own opinion|"
               rf"make up your own mind) about (?P<subject>{_SUBJECT})",
}
_REPORT = re.compile(_PREFIX + "(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _REPORTS.items())
                     + r")[.!]?")
_REVISE = re.compile(_PREFIX + r"(?:it's |what i like is )how you (?:think|talk) through "
                     r"(?:the|your) choices(?: that i like)?[.!]?")
_WITHDRAW = re.compile(_PREFIX + r"(?:i take that back|forget (?:that|what i said)|"
                       r"i've changed my mind|that's not what i meant)[.!]?")
_DETAIL = (r"(?:i (?:just )?(?:get lost in (?:all )?the details|lose track when you "
           r"explain every step|lose the thread (?:in|during) long explanations)|"
           r"the details (?:lose|overwhelm) me)")
_DETAIL_ONLY = re.compile(rf"(?:but |though )?{_DETAIL}[.!]?")
_RESTORE = re.compile(_PREFIX + r"i (?:like|love|enjoy) the details(?: too)?[.!]?")
_TWO_PARTS = re.compile(
    r"(?P<praise>.+?)(?:[.!;,] | )(?:but |though )?"
    rf"(?:(?P<detail>{_DETAIL})|i'm (?:just )?tired (?:tonight|today|right now))[.!]?")
_UNSCOPED = re.compile(r"i (?:really )?(?:love|like|enjoy) (?:how (?:excited|enthusiastic) "
                        r"you get|when you light up)")
_GUIDANCE = {
    "brief_spark": "They've appreciated your excitement. Keep it easy to follow. "
                   "Give just your pick and one vivid detail in a single short line. "
                   "No comparison, backstory or follow-up. Stop right after that detail.",
    "spark": "They've appreciated your excitement about your own projects. "
             "If you feel it, show what excites you about a possibility in this choice.",
    "process": "They've appreciated hearing how you weigh a creative choice. "
               "You can start with your pick and compare the possibilities in the present "
               "tense. This question alone gives no history of mulling it over.",
    "restraint": "They've pushed back on intense enthusiasm in this setting. "
                 "You can keep this low-key without apologizing or hiding your own opinion.",
    "opinion": "They've welcomed your independent take on this subject. "
               "Give your own view freely, whether or not you agree.",
}


def _subject(word):
    return {"movies": "film", "movie": "film"}.get(word, word.removesuffix("s"))


def occasion(text):
    """Cheap gate before the history read. Current needs take priority."""
    line = text.lower()
    if not _INVITE.search(line) or _NOW.search(line) or len(line) > 280:
        return ""
    if re.search(rf"\b{_OWN}\b", line) and not re.search(rf"\bmy {_PROJECT}\b", line):
        return "project"
    subjects = {_subject(s) for s in re.findall(rf"\b{_SUBJECT}\b", line)}
    return subjects.pop() if len(subjects) == 1 else ""


@dataclass(frozen=True)
class Reading:
    kind: str
    sources: tuple[int, ...]

    def guidance(self):
        if self.kind == "brief_spark":
            return _GUIDANCE[self.kind]
        return ("One tentative impression from their feedback. " + _GUIDANCE[self.kind]
                + " Choose for yourself. Keep the feedback private. If asked to choose, pick "
                "one. Speak only about the idea now, as something you could imagine. "
                "No backstory or claims of work done. End on your thought, without a question.")


def _same_exchange(first, last):
    return (first["session_id"] == last["session_id"]
            and last["message_id"] - first["message_id"] in (1, 2)
            and timephrase.parse_iso(last["created_at"])
            - timephrase.parse_iso(first["created_at"]) <= timedelta(minutes=15))


def _paired_praise(text, mid, row, preceding):
    if not (pair := _TWO_PARTS.fullmatch(text)):
        return None
    report = _REPORT.fullmatch(pair["praise"])
    if report and report["spark"] and "not like" not in text and "n't like" not in text:
        sources = (mid,)
    elif _UNSCOPED.fullmatch(pair["praise"]) and len(preceding) == 2:
        question, answer = preceding
        if not (question["role"] == "user" and answer["role"] == "assistant"
                and _same_exchange(question, row) and _same_exchange(answer, row)
                and occasion(question["content"]) == "project"
                and re.search(r"\bi(?:'m| am) (?:excited|thrilled|enthusiastic)\b|\bi love\b",
                              answer["content"], re.I)):
            return None
        sources = (question["message_id"], answer["message_id"], mid)
    else:
        return None
    return Reading("brief_spark" if pair["detail"] else "spark", sources)


def received_style(rows, scope):
    """Newest applicable testimony wins. Bind an unscoped edit to its own exchange."""
    latest = None
    anchor = None
    ordered = list(reversed(rows))
    for index, row in enumerate(ordered):
        if row["session_id"].endswith(":noremember"):
            continue
        if row["role"] != "user":
            if anchor and (anchor["session_id"] != row["session_id"]
                           or "?" in row["content"] or len(row["content"]) > 80
                           or row["message_id"] != anchor["message_id"] + 1):
                anchor = None
            continue
        text = " ".join(row["content"].lower().replace("’", "'").split())
        mid = row["message_id"]
        if scope == "project" and (paired := _paired_praise(
                text, mid, row, ordered[max(0, index - 2):index])):
            latest = paired
            anchor = row
            continue
        if report := _REPORT.fullmatch(text):
            domain = _subject(report["subject"]) if report["subject"] else "project"
            if domain == scope:
                kind = next(k for k in _REPORTS if report[k])
                if "n't like" in text or "not like" in text:
                    kind = "restraint" if kind == "spark" else ""
                latest = Reading(kind, (mid,)) if kind else None
                anchor = row
                continue
        if anchor and _same_exchange(anchor, row):
            if _WITHDRAW.fullmatch(text):
                latest = None
            elif latest and latest.kind in {"spark", "brief_spark"} and (
                _DETAIL_ONLY.fullmatch(text) or _RESTORE.fullmatch(text)
            ):
                kind = "brief_spark" if _DETAIL_ONLY.fullmatch(text) else "spark"
                latest = Reading(kind, (*latest.sources, mid))
                anchor = row
                continue
            elif scope == "project" and _REVISE.fullmatch(text):
                latest = Reading("process", (anchor["message_id"], mid))
                anchor = row
                continue
        anchor = None
    return latest
