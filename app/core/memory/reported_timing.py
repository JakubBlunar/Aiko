"""Resolve timing on a cited first-person plan without assuming completion."""
import re

from app.core.infra import timephrase
from app.core.memory.promise_evidence import supported_deadline

_PLAN = re.compile(
    r"(?P<body>I(?:['’]m| am) [a-z]+ing [\w ’'-]{2,100}) (?P<time>tomorrow|later)[.!]?", re.I)
_MIXED = re.compile(
    r"I [\w ’'-]{2,100} today[.!] (?P<taste>I (?:generally|usually|always) "
    r"(?:prefer|love|like|enjoy) [\w ’'-]{2,100}[.!]?)", re.I)
_QUALIFIED = re.compile(
    r"\b(?:not|if|unless|maybe|except|never|might|could|only|thinking|wondering|"
    r"considering|hoping|trying|planning|assuming|guessing|apparently|probably|"
    r"feeling|expecting|predicting|worried|wish\w*|dreaming|pretending|"
    r"imagining|delaying|avoiding|cancelling|canceling|postponing|instead|until)\b", re.I)


_CONDITIONAL_ACTION = (
    r"[\w ’'-]{2,100} (?:if|once|unless|provided that|as soon as) [\w ’'-]{2,90}"
    r"(?:, maybe)?[.!]?")
_SHARED = re.compile(
    r"(?P<opening>(?:maybe )?we(?:['’]ll| will| could| might| may| should)) "
    + _CONDITIONAL_ACTION, re.I)
_NAMED = re.compile(
    r"(?:my|our|the) [\w’'-]+(?: [\w’'-]+){0,4} (?:will|could|might|may) "
    + _CONDITIONAL_ACTION, re.I)


def named_conditional(source):
    """Keep the original group intact. A possessive does not identify participants."""
    return bool(_NAMED.fullmatch(source) and not timephrase.has_relative_deictic(source))


def shared_plan_kind(source):
    """Keep the same distinction when responding, saving and reading a plan."""
    match = _SHARED.fullmatch(source)
    if not match:
        return ""
    tentative = (match["opening"].casefold() not in {"we'll", "we’ll", "we will"}
                 or re.search(r"\b(?:maybe|possibly|probably|perhaps)\b", source, re.I))
    return "suggested a possibility" if tentative else "described a conditional plan"


def _shared_note(source, user_name, evidence, salience):
    """Keep collective plans collective and conditional, including tentative suggestions."""
    label = shared_plan_kind(source)
    if not label or timephrase.has_relative_deictic(source):
        return None
    return dict(content=f'{user_name} {label}: “{source}”', kind="event",
                temporal_type="past_event" if label == "suggested a possibility" else "future_plan",
                basis="reported",
                evidence=evidence, salience=salience)


def quoted_condition(content, quotes):
    """A verb inside an attributed condition doesn't claim it already happened."""
    if len(quotes) != 1:
        return False
    speaker, _, _ = content.partition(" ")
    note = _shared_note(quotes[0], speaker, [], .5)
    return bool(note and content == note["content"])


def plan_day(text, stamp):
    """The source clock anchors relative days. A vague reference supplies no date."""
    if not isinstance(text, str) or len(text) > 160:
        return None
    match = _PLAN.fullmatch(text.strip())
    if not match or _QUALIFIED.search(text) or timephrase.has_relative_deictic(match["body"]):
        return None
    if match["time"].lower() == "later":
        return match, None
    when, precision = supported_deadline(match["time"], text, timephrase.parse_iso(stamp))
    if when and precision == "day":
        return match, when.date()
    return None


def plan_context(text, stamp):
    result = plan_day(text, stamp)
    if not result:
        return None
    _, day = result
    timing = (f"Planned for {day:%A %Y-%m-%d}." if day else
              "No date given. 'Later' could even mean another day.")
    return timing + " From this alone I can't tell whether it happened either way."


_ANTICIPATION = re.compile(
    r"(?P<plan>I(?:['’]m| am) [a-z]+ing [\w ’'-]{2,90}) on "
    r"(?P<day>Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)[.!] "
    r"(?P<priority>[\w ’',-]{8,145}[.!]?)", re.I)
_INTEREST = re.compile(
    r"\b(?:I(?:['’]m| am) (?:really |most )?(?:looking forward to|excited about)|"
    r"what (?:really )?matters (?:most )?to me is|the part I care about is)\b", re.I)


def _anticipated_part(source, quote, row, user_name, salience):
    """Keep the plan and the reason for looking forward to it on the same occasion."""
    match = _ANTICIPATION.fullmatch(source)
    if not match or quote.rstrip(".!") not in (
        source.rstrip(".!"), source.split(". ")[0], match["priority"].rstrip(".!"),
    ):
        return None
    if (not _INTEREST.search(match["priority"]) or _QUALIFIED.search(match["plan"])
            or re.search(r"\b(?:if|unless|except|might|maybe|could|until|instead|not|never)\b",
                         match["priority"], re.I)
            or re.search(r"\b(?:always|usually|every|generally|prefer|often|regularly|"
                         r"want you to|please|promise|he said|she said)\b", source, re.I)
            or timephrase.has_relative_deictic(source)):
        return None
    day, precision = supported_deadline(match["day"], source, timephrase.parse_iso(row.created_at))
    if not day or precision != "day":
        return None
    return dict(content=f'{user_name} described a plan for {day:%Y-%m-%d}: “{source}”',
                kind="event", temporal_type="future_plan", basis="reported", salience=salience,
                evidence=[{"message_id": row.id, "quote": source}],
                event_time_evidence={"message_id": row.id, "quote": match["day"]})


_WEEKDAY = r" on (?P<day>(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day)[.!]?"
_DONE_DAY = re.compile(
    r"(?:I|We) (?:actually )?(?:collected|packed|returned|moved|repaired|delivered|finished|"
    r"painted|mailed|posted|visited|cleaned|washed|took|bought|made|saw|won) "
    r"(?:the|my|our|a|an) [\w ’'-]{2,64}" + _WEEKDAY, re.I)
# Keep a change of state separate from whatever it might have made possible.
_CHANGE_DAY = re.compile(
    r"(?:the|my|our) (?:[\w’-]+ ){1,4}"
    r"(?:opened|reopened|closed|started|ended|stopped|cleared|resumed|arrived|expired)"
    + _WEEKDAY, re.I)
_QUALIFIED_CHANGE = re.compile(
    r"\b(?:be|been|being|get|got|were|will|would|could|may|might|should|must|is|are|seems|"
    r"maybe|whether|never|possibly|probably|usually|always|often|reportedly)\b|n['’]t\b", re.I)


def collective_reminder(rows):
    """Flag opportunities only in the new dialogue that fit the worker budget."""
    reminders = []
    for row in rows:
        if row.role != "user":
            continue
        words = row.content.strip()
        if shared_plan_kind(words) and not re.match(
                r"(?:maybe )?we(?:['’]ll| will| could| might| may| should) "
                r"(?:be|feel|know|seem|understand|need|probably)\b", words, re.I):
            reminders.append(
                "Consider the user's conditional group activity for later recall. If useful, "
                "capture the user's full statement as one event with basis=reported. Quote the "
                "whole line including the condition. Keep a proposal tentative. Preserve 'we' "
                "without deciding who else it includes. The reply establishes no preference.")
        elif words.lower().startswith("we ") and _DONE_DAY.fullmatch(words):
            reminders.append(
                "A dated report of what a group did can settle an earlier plan. If useful, "
                "save the user's report as a past_event with basis=reported and quote their "
                "whole message. Keep the group intact. Do not infer a link to another event.")
    return " ".join(dict.fromkeys(reminders))


def dated_action(candidate, rows, session, name):
    """Keep weekday testimony intact even if a proposal calculated a different date."""
    refs = candidate.get("evidence")
    if (candidate.get("kind") not in {"fact", "event"}
            or candidate.get("basis", "reported") != "reported"
            or candidate.get("destination", "memory") != "memory"
            or any(candidate.get(k) for k in ("observation", "item_context",
                                               "supersedes_memory_id"))
            or not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict)
            or type(refs[0].get("message_id")) is not int):
        return candidate
    words = refs[0].get("quote")
    if not isinstance(words, str):
        return candidate
    done = _DONE_DAY.fullmatch(words)
    if (not done and candidate.get("temporal_type") == "past_event"
            and not candidate.get("contextual_relation") and not candidate.get("follow_through")
            and not _QUALIFIED_CHANGE.search(words)):
        done = _CHANGE_DAY.fullmatch(words)
    if (not done
            or re.search(r"\b(?:and|or|if|unless|until|after|before|for|that|to|was|when|"
                         r"not|planned|wanted|hoped|scheduled|postponed|rescheduled)\b",
                         words, re.I)
            or timephrase.has_relative_deictic(words)):
        return candidate
    for row in rows:
        if (row.id == refs[0]["message_id"] and row.session_id == session and row.role == "user"
                and row.content == words):
            return {**candidate, "content": f'{name} said, “{words}”',
                    "temporal_type": "past_event", "event_time": None,
                    "event_time_evidence": {"message_id": row.id, "quote": done["day"]}}
    return candidate


def anchored_note(candidate, rows, session_key, user_name):
    """Replace only a matching single citation with the speaker's own supported words."""
    evidence = candidate.get("evidence")
    if (candidate.get("kind") not in {"event", "fact", "preference"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("basis", "reported") not in ("reported", "stated plan", "stated")
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int
            or any(candidate.get(key) is not None for key in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "item_context"))):
        return candidate
    item = evidence[0]
    row = next((r for r in rows if r.session_id == session_key and r.role == "user"
                and r.id == item["message_id"]), None)
    if not row:
        return candidate
    source = row.content.strip()
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote or quote not in source:
        return candidate
    content = str(candidate.get("content") or "")
    plan = _anticipated_part(source, quote, row, user_name, candidate.get("salience", .5))
    if plan:
        return plan
    if candidate.get("basis") == "stated":
        return candidate  # No general permission to relabel an unrecognized basis.
    taste = _MIXED.fullmatch(source)
    if (taste and candidate.get("basis", "reported") == "reported"
            and taste["taste"].rstrip(".!") in quote
            and re.search(r"\b(?:prefer|enjoy|love|like)s?\b", content, re.I)
            and not _QUALIFIED.search(taste["taste"])):
        return dict(kind="preference", temporal_type="preference", basis="reported",
                    content=f'{user_name} said, “{taste["taste"]}”',
                    salience=candidate.get("salience", .5), event_time=None,
                    evidence=[{"message_id": row.id, "quote": taste["taste"]}])
    if quote.rstrip(".!") != source.rstrip(".!"):
        return candidate
    if candidate.get("kind") in {"fact", "event"}:
        if (candidate.get("temporal_type") == "future_plan"
                and re.fullmatch(r"(?:please )?remind me [^.!?;\n]{2,220}[.!]?", source, re.I)):
            # An instruction to schedule an alarm doesn't establish the event.
            return {**candidate, "destination": "working"}

        shared = _shared_note(source, user_name, evidence, candidate.get("salience", .5))
        if shared:
            return shared
        if named_conditional(source):
            # Remember the report without creating an intention for the speaker.
            return dict(content=f'{user_name} said, “{source}”', kind="event",
                        temporal_type="past_event", basis="reported", evidence=evidence,
                        salience=candidate.get("salience", .5))
    # A paraphrase in the present progressive can still describe a future
    # action. Resolve the time from the complete source, never the paraphrase.
    if candidate.get("kind") == "preference":
        return candidate
    resolved = plan_day(source, row.created_at)
    if not resolved:
        return candidate
    match, day = resolved
    label = f"for {day.isoformat()}" if day else "with no date specified"
    return dict(kind="event", temporal_type="future_plan", basis="reported",
                content=f'{user_name} described a plan {label}: “{match["body"]}”.',
                salience=candidate.get("salience", .5), event_time=None, evidence=evidence,
                event_time_evidence={"message_id": row.id, "quote": match["time"]} if day else None)
