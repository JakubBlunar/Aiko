"""Preserve the scope of reported actions, recurrence and aspirations."""
import re

from app.core.infra import timephrase


_ACTION_WISH = re.compile(
    r"(?:I|We) [a-z]+ed [\w '’-]{2,100}[.!] "
    r"(?:I|We)(?:['’]d love| would (?:love|like)| hope| want) to [\w '’-]{2,90}[.!]?", re.I,
)
_EARLIER = re.compile(r"(?:I|We) used to [\w '’-]{2,100}[.!]?", re.I)
_RETURN = re.compile(
    r"(?:I|We) [a-z]+(?: [\w'-]+){0,6} every [a-z]+ again[.!]?", re.I,
)
_STEP = re.compile(r"(?:I|We) (?:borrowed|rented|tried|picked up) [\w '-]{2,90} again[.!]?", re.I)
_UNCERTAIN = re.compile(
    r"\b(?:not|never|might|may|could|would|should|can|will|hope|want|plan|if|unless|"
    r"wish|pretend|imagine|don['’]t|won['’]t|used to|no longer|didn['’]t)\b", re.I)
_STILL = re.compile(
    r"do I still ([\w '’-]{3,100})\?(?: What (?:have I (?:said|told you)|did I say) "
    r"about my plans\?)?", re.I)
_CHANGE = re.compile(r"(?:I|My) [\w '’-]{0,80}\bno longer [\w '’-]{2,90}[.!]?", re.I)
_INSTANCE = re.compile(r"(?:My [\w '’-]{2,100} after [\w '’-]+ another [\w '’-]{2,42}"
                       r"|I meant (?:that|the) same [\w '’-]{2,135})[.!]?", re.I)


def stopped(text):
    return bool(_CHANGE.fullmatch(text))


def specific_instance(text):
    return len(text) <= 180 and bool(_INSTANCE.fullmatch(text))


_PURPOSE = r"to (?!(?:the|my|a|an|our|your|his|her|their|that|this|some|another)\b)"
_REASON = re.compile(
    r"(?:(?:Actually |Correction, |Yes, )?I (?:also )?[\w ’'-]{2,85} because [\w ’'-]{2,90}"
    rf"|(?:Actually I |I also )[\w ’'-]{{2,85}} (?:{_PURPOSE}|so )[\w ’'-]{{2,90}}"
    rf"|I [a-z]+ (?:the|my) [\w ’'-]{{2,60}} {_PURPOSE}[a-z]+ [\w ’'-]{{2,60}})[.!]?", re.I)
_BACKGROUND = re.compile(
    r"(?:I(?:['’]ve| have) been (?:avoiding|putting off) [\w '-]{3,110}"
    r"|I(?:['’]m| am) (?:very )?used to [\w '-]{3,90}\. It['’]s part of my routine"
    r"|I felt [a-z-]+ about [\w '-]{3,90})[.!]?", re.I)
_STEP_REPORT = re.compile(
    r"I finally (?:drove|took|made|wrote|went|rode|ran|read|met|called|visited|tried|walked) "
    r"[\w '’-]{3,88}[.!]?", re.I)


def reason_report(words):
    return bool(_REASON.fullmatch(words) and not timephrase.has_relative_deictic(words))


_DECISION = re.compile(r"(?:(?:Yes|Correction), |Actually )?I (?:also )?"
                       r"(?:chose|picked|selected|decided|bought|took|opted|switched|went)\b")


def step_report(words):
    return bool(_STEP_REPORT.fullmatch(words))


def personal_background(words):
    return bool(_BACKGROUND.fullmatch(words) and not timephrase.has_relative_deictic(words))


_FEATURE = re.compile(
    r"The (?:[\w-]+ ){1,7}(?:has (?:no )?[\w-]+(?: [\w-]+)?|"
    r"is (?:very |quite |partly |fully )?[\w-]+)[.!]?")


def place_label(words):
    return bool(re.search(r"\b(?:walk|path|route|lane|trail|hall|studio|terrace|deck|"
                          r"room|way|street|space|section|floor|entrance|stretch|garden|"
                          r"park|cafe|library|pool|lounge|venue|court|road|beach)\b", words, re.I))


def practical_feature(words):
    """A short, stand-alone description with a named subject and no comparison."""
    return bool(len(words) <= 144 and _FEATURE.fullmatch(words) and place_label(words)
                and not re.search(r"\b(?:I|you|he|she|they|my|our|your|his|her|their|"
                                  r"that|it|this|one|if|unless|but|when|who|and|or|"
                                  r"another|better|worse|more|less|than|been|just|"
                                  r"probably|maybe|might|always|usually)\b", words, re.I)
                and not timephrase.has_relative_deictic(words))


def feature_reminder(rows):
    if any(row.role == "user" and practical_feature(row.content) for row in rows):
        return ("A concrete feature of a named place or option can inform a later choice. "
                "Keep a useful description with its subject and any limit in one reported "
                "fact. Cite the complete line. Don't infer a preference or extend a part "
                "to the whole.")
    return ""


def literal_update(candidate, rows, session, name):
    """Keep the original scope of an ordinary observation, then run normal admission."""
    evidence = candidate.get("evidence")
    if (candidate.get("kind") not in {"fact", "event", "preference"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("basis", "reported") not in ("reported", "stated")
            or any(candidate.get(k) is not None for k in (
                "event_time", "event_time_evidence", "follow_through", "observation",
                "item_context", "supersedes_memory_id", "contextual_relation"))
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int):
        return candidate
    cite = evidence[0]
    for row in rows:
        words = row.content
        if (row.id != cite["message_id"] or row.session_id != session or row.role != "user"
                or words != cite.get("quote") or timephrase.has_relative_deictic(words)):
            continue
        explanation = reason_report(words)
        decision = explanation and _DECISION.match(words)
        # A mislabelled basis can only recover the speaker's full words.
        if candidate.get("basis") == "stated" and not (step_report(words) or decision):
            return candidate
        if personal_background(words) or decision:
            kind, temporal = "event", "past_event"
        elif candidate["kind"] == "preference":
            # A taste in the explanation does not turn a decision into a preference.
            if not explanation:
                return candidate
            if re.match(r"(?:Yes, |Actually |Correction, )?I (?:also )?"
                        r"(?:prefer|enjoy|love|like|dislike|hate)\b", words, re.I):
                kind, temporal = "preference", candidate.get("temporal_type", "durable")
            else:
                kind, temporal = "fact", "durable"
        elif specific_instance(words) or step_report(words):
            kind, temporal = "event", "past_event"
        elif explanation or practical_feature(words):
            kind, temporal = "fact", candidate.get("temporal_type", "durable")
        else:
            return candidate
        if temporal not in {"durable", "ongoing", "past_event"} and not (
                kind == "preference" and temporal == "preference"):
            return candidate
        return dict(kind=kind, content=f'{name} said, “{words}”',
                    temporal_type=temporal, salience=candidate.get("salience", .5),
                    basis="reported", evidence=evidence, destination="memory")
    return candidate


def former_activity(question):
    match = _STILL.fullmatch(question or "")
    return "i used to " + match[1].casefold() if match else ""


def regular_return(text):
    return bool(_RETURN.fullmatch(text) and not _UNCERTAIN.search(text))


def activity_update(text):
    return bool(regular_return(text) or _STEP.fullmatch(text) or _ACTION_WISH.fullmatch(text))


def separate_aspirations(candidates, rows, session, name):
    """Expand a proposed link only into the independent reports it actually cites."""
    if not any(activity_update(r.content) for r in rows if r.role == "user"):
        return candidates
    available = {r.id: r.content for r in rows if r.role == "user" and r.session_id == session}
    result = []
    used = set()
    for note in candidates:
        evidence = note.get("evidence")
        if (note.get("kind") not in {"event", "fact", "preference"}
                or note.get("basis", "reported") != "reported"
                or note.get("destination", "memory") != "memory"
                or any(note.get(key) for key in ("supersedes_memory_id", "contextual_relation",
                                                "observation", "follow_through", "item_context"))
                or not isinstance(evidence, list) or not 1 <= len(evidence) <= 2):
            result.append(note)
            continue
        direct = {}
        for item in evidence:
            if not isinstance(item, dict) or type(item.get("message_id")) is not int:
                break
            mid = item["message_id"]
            text = available.get(mid)
            quote = item.get("quote")
            if (not text or not isinstance(quote, str) or len(quote) < 6 or quote not in text
                    or timephrase.has_relative_deictic(text)
                    or not (activity_update(text) or _EARLIER.fullmatch(text))):
                break
            direct[mid] = text
        if len(direct) != len(evidence) or not any(map(activity_update, direct.values())):
            result.append(note)
            continue
        for mid, text in direct.items():
            if mid in used:
                continue
            used.add(mid)
            result.append(dict(
                kind="event", content=f'{name} said, “{text}”',
                temporal_type="ongoing" if regular_return(text) else "past_event",
                salience=note.get("salience", .5), basis="reported", event_time=None,
                evidence=[{"message_id": mid, "quote": text}], destination="memory",
            ))
    return result


def adjacent_update(former, matched, store):
    """Nominate one admitted follow-up. Storage proximity alone supplies no link."""
    from app.core.conversation.topic_memory_policy import topic_member_eligible
    from app.core.memory.recalled_report import RecalledReport, recalled_report

    def report(memory):
        if not topic_member_eligible(memory):
            return None
        account = recalled_report(memory, store)
        if isinstance(account, RecalledReport) and account.speaker == "user":
            return account.quote

    anchors = [m for m in matched.values() if "used to " in m.content.casefold()
               and (report(m) or "").casefold().rstrip(".!") == former]
    if len(anchors) != 1:
        return None
    anchor = anchors[0]
    key = anchor.source_session
    if not key or key.endswith(":noremember"):
        return None
    # Look only in a small range of the in-memory mirror, before normal
    # relevance, temporal, deduplication and prompt-budget filtering.
    for candidate in store.get_many(range(anchor.id + 1, anchor.id + 7)).values():
        if (candidate.source_session == key
                and candidate.source_message_id == anchor.source_message_id + 2
                and activity_update(report(candidate) or "")):
            return anchor, candidate
    return None
