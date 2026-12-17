"""Select support guidance from the user's retained requests and response feedback."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from app.core.conversation import response_feedback
from app.core.conversation.implicit_need import (
    MODE_NEUTRAL,
    MODE_PROBLEM_SOLVE,
    MODE_REASSURE,
    MODE_WITNESS,
    explicit_reply_mode,
    unquoted_text,
)
from app.core.infra import timephrase


_WHEN_VENT = (r"(?:(?:when|next time) i vent|(?:when|while) i(?:'m| am) venting)"
              r"(?P<work> about work)?")
_LISTEN = r"(?:please )?(?:just )?(?:listen(?: first)?|hear me out)"
_ASK_FOR_IDEAS = r"i (?:actually |do )?(?:want|prefer) (?:ideas|advice|suggestions)"
_PREFERENCE = re.compile(
    rf"(?:actually, )?{_WHEN_VENT},? (?P<response>{_LISTEN}|{_ASK_FOR_IDEAS})",
)
_RESPONSE_FIRST = re.compile(
    rf"(?:from now on,? )?(?P<response>{_LISTEN}|(?:please )?(?:offer|suggest|give me) "
    rf"(?:ideas|options|advice|suggestions)) {_WHEN_VENT}",
)
_FEEDBACK_ONLY = re.compile(r"(?:just )?listening first (?:helped|didn't help|did not help)")
_WORK_PREFERENCE = re.compile(
    rf"(?:actually, )?for work(?: (?:things|stuff|problems|issues))?,? {_ASK_FOR_IDEAS}",
)
_WORK_QUESTION = re.compile(
    r"when you vent(?: about work)?,? do you want me to listen first\?",
)
_CORRECTION = re.compile(
    r"(?:i (?:just |only )?(?:wanted|needed) (?:company|someone to listen|you to listen)"
    r"(?:,? not (?:advice|solutions))?|"
    r"i was (?:just |only )?(?P<vent>venting)(?P<work> about work)?,? not asking for advice)",
)
_OFFER = re.compile(
    r"(?:(?:i'm sorry(?: i jumped in with advice)?|sorry|i jumped in with advice)\. )?"
    r"(?:next time(?P<vent> you(?: need to)? vent(?P<work> about work)?)?,? "
    r"i(?:'ll| will) (?:just )?listen first|i(?:'ll| will) listen first next time)",
)
_ENDORSEMENT = re.compile(
    r"(?:yes,? please|yes,? let's do that|yes,? that's what i want(?: next time)?)",
)
_VENT_SCOPE = r"i was venting(?: about (?P<scope>work|home))?"
_APPRAISAL = r"it (?P<effect>helped|did(?:n't| not) help) when you listened first"
_REPORTED_REASON = r"(?: because (?P<reason>[^.!?;]+))?"
_OUTCOME = re.compile(rf"{_APPRAISAL} (?:while|when) {_VENT_SCOPE}{_REPORTED_REASON}")
_OUTCOME_FRONTED = re.compile(rf"(?:while|when) {_VENT_SCOPE},? {_APPRAISAL}{_REPORTED_REASON}")
_TRIAL = (r"(?:when i vented|while i was venting)(?: about (?P<scope>work|home))?,? "
          r"you listened first")
_SEPARATE_RESULT = re.compile(
    _TRIAL + r"[.!] (?:it|that) (?:really )?"
    r"(?P<effect>helped|didn't help|did not help)" + _REPORTED_REASON
)
_TRIAL_ONLY = re.compile(_TRIAL + r"(?:[.!] (?:it|that) (?P<doubt>might|may) have helped)?")
_PAST_REQUEST = r"what did i (?:ask (?:you to do|for)|want you to do)"
_VENT_CONTEXT = r"when i vent(?:ed)?(?: about (?:work|home))?"
_REQUEST_AND_RESULT = re.compile(
    rf"(?:{_PAST_REQUEST} {_VENT_CONTEXT}|{_VENT_CONTEXT},? {_PAST_REQUEST})"
    r"(?:\? |,? and )did (?:i (?:say|tell you) (?:that )?)?(?:it|that) "
    r"(?:help(?:ed)?|work(?:ed)?)\?", re.I)
_OCCASION = re.compile(
    r"(?:it|that|(?P<named>you listening(?: first)?)|(?:just )?listening(?: first)?) "
    r"(?P<effect>helped|did(?:n't| not) help)(?: me)? this time" + _REPORTED_REASON
)
_LISTENING_REPLY = re.compile(
    r"(?:(?:i hear you|that sounds (?:frustrating|rough|hard))[.!] )?"
    r"(?:i(?:'m| am) (?:just |here and )?listening|i(?:'m| am) here to listen|"
    r"did (?:listening first help|it help to have me listen(?: first)?)\?)"
)
_ASK_RESULT = (r"did (?:i (?:say|tell you) (?:that )?)?listening first "
               r"(?:help(?:ed)?|work(?:ed)?)")
_HISTORY_QUESTION = re.compile(
    rf"\b(?:what did we agree|did we agree|(?P<outcome>did (?:it|that) help|{_ASK_RESULT}))\b",
    re.I,
)
_SUPPORT_TOPIC = re.compile(r"\b(?:vent(?:ing|ed)?|listen(?:ing|ed)?|advice|ideas)\b", re.I)
_PLAIN_OUTCOME = re.compile(
    rf"(?:what helped when i vented\? )?{_ASK_RESULT}"
    r"(?: (?:when i vented|(?:when|while) i was venting)(?: about (?:work|home))?)?\??", re.I,
)
_VENT_OPENING = re.compile(
    r"^(?:ugh[,!.] *|hey[, ]+)?(?:i (?:really )?(?:need|want) to vent|"
    r"i(?:'m| am) (?:just )?venting|just venting|can i vent)\b", re.I,
)
_WORK_TOPIC = re.compile(
    r"\b(?:(?:at|about|from|for) work|my (?:job|boss|manager))\b", re.I,
)
_WORK_VENT = re.compile(r"^\s+about (?:work|my (?:job|boss|manager))\b", re.I)
_PAST_FRAME = re.compile(
    r"\b(?:for (?:a|the) (?:story|scene|script|role.?play)|as an example|"
    r"hypothetically|pretend|imagine)\b", re.I,
)
_LOOKBACK = timedelta(days=30)
_MAX_ROWS = 400


@dataclass(frozen=True, slots=True)
class SupportContext:
    mode: str
    prompt: str
    source_message_ids: tuple[int, ...] = ()
    reason: str = "support_history"
    reply: str = ""


@dataclass(frozen=True, slots=True)
class _Preference:
    mode: str
    scope: str
    sources: tuple[dict, ...]

    @property
    def message_id(self) -> int:
        return self.sources[-1]["message_id"]


def _statement(row: dict) -> str:
    text = row["content"]
    if len(text) > 220 or "\n" in text:
        return ""
    return " ".join(text.lower().replace("’", "'").split()).rstrip(".!")


def _in_one_exchange(rows: tuple[dict, ...]) -> bool:
    first, last = (timephrase.parse_iso(row["created_at"]) for row in (rows[0], rows[-1]))
    return (
        first is not None and last is not None
        and timedelta() <= last - first <= timedelta(minutes=10)
    )


def _read_candidates(rows: list[dict], *, include_trials=False):
    sessions = defaultdict(list)
    for row in reversed(rows):
        sessions[row["session_id"]].append(row)
    preferences, outcomes = [], []
    for dialog in sessions.values():
        for index, row in enumerate(dialog):
            if row["role"] != "user":
                continue
            statement = _statement(row)
            # A report and a separately stated request can arrive in the same message.
            parts = re.split(r"(?<=[.!])\s+", statement, maxsplit=1)
            feedback = parts[0].rstrip(".!") if len(parts) == 2 else statement
            if (len(parts) == 2 and (_OCCASION.fullmatch(feedback)
                                     or _FEEDBACK_ONLY.fullmatch(feedback))
                    and (_PREFERENCE.fullmatch(parts[1]) or _RESPONSE_FIRST.fullmatch(parts[1]))):
                statement = parts[1]
            else:
                feedback = statement
            stated = _PREFERENCE.fullmatch(statement) or _RESPONSE_FIRST.fullmatch(statement)
            if stated:
                mode = MODE_WITNESS if re.fullmatch(_LISTEN, stated["response"]) else (
                    MODE_PROBLEM_SOLVE
                )
                preferences.append(_Preference(mode, "work" if stated["work"] else "vent", (row,)))
            elif (_WORK_PREFERENCE.fullmatch(statement) and index > 0
                  and dialog[index - 1]["role"] == "assistant"
                  and _WORK_QUESTION.fullmatch(_statement(dialog[index - 1]))
                  and _in_one_exchange((dialog[index - 1], row))):
                preferences.append(_Preference(
                    MODE_PROBLEM_SOLVE, "work", (dialog[index - 1], row),
                ))
            elif outcome := (_OUTCOME.fullmatch(statement) or _OUTCOME_FRONTED.fullmatch(statement)
                             or _SEPARATE_RESULT.fullmatch(statement)):
                outcomes.append((outcome["scope"] or "vent", (row,), outcome["effect"],
                                 outcome["reason"]))
            elif include_trials and (trial := _TRIAL_ONLY.fullmatch(statement)):
                effect = "might have helped" if trial["doubt"] else ""
                outcomes.append((trial["scope"] or "vent", (row,), effect, None))
            if index >= 2 and (outcome := _OCCASION.fullmatch(feedback)):
                vent, reply = dialog[index - 2:index]
                sources = (vent, reply, row)
                opening = _VENT_OPENING.match(vent["content"])
                if (vent["role"] == "user" and reply["role"] == "assistant" and opening
                        and not _PAST_FRAME.search(vent["content"])
                        and _in_one_exchange(sources) and
                        (outcome["named"]
                         or _LISTENING_REPLY.fullmatch(_statement(reply)))):
                    topic = vent["content"][opening.end():]
                    scope = ("work" if _WORK_VENT.match(topic) else "home"
                             if re.match(r"\s+about home\b", topic, re.I) else "vent")
                    outcomes.append((scope, sources, outcome["effect"], outcome["reason"]))
            elif _ENDORSEMENT.fullmatch(statement) and index >= 2:
                correction, offer = dialog[index - 2:index]
                clarified = _CORRECTION.fullmatch(_statement(correction))
                offered = _OFFER.fullmatch(_statement(offer))
                sources = (correction, offer, row)
                if (correction["role"] == "user" and offer["role"] == "assistant"
                        and clarified and offered and (clarified["vent"] or offered["vent"])
                        and _in_one_exchange(sources)):
                    scope = "work" if clarified["work"] or offered["work"] else "vent"
                    preferences.append(_Preference(
                        MODE_WITNESS, scope, sources,
                    ))
    return sorted(preferences, key=lambda item: item.message_id), outcomes


def _source_line(row: dict, now) -> str:
    return f"[Message {row['message_id']}] " + timephrase.format_transcript([row], now)


def _support_history(preferences, outcomes, scope, now, *, asks_outcome, plain) -> SupportContext:
    relevant = [item for item in preferences if item.scope == scope or scope == "all"]
    if scope != "all" and not relevant:
        relevant = [item for item in preferences if item.scope == "vent"]
    reports = {}
    for name, sources, effect, reason in sorted(
        outcomes, key=lambda item: item[1][-1]["message_id"],
    ):
        if scope == "all" or name == scope:
            reports[name] = sources, effect, reason
    if asks_outcome:
        if not reports:
            return SupportContext(MODE_NEUTRAL,
                "The outcome of listening first is unconfirmed. Answer in one sentence "
                "saying you don't know whether it helped. Leave the experience and reason open.",
                reply="I don't know whether listening first helped that time." if plain else "",
            )
        lines = ["Answer the factual question with the applicable statements below. They already "
                 "use your perspective. Give just the reported outcome for each occasion. "
                 "It is a complete answer. Feelings, reasons and what happened next are unknown "
                 "unless an explicit reason follows that report."]
        statements = []
        for name, (sources, effect, reason) in reports.items():
            row = sources[-1]
            occasion = "venting" if name == "vent" else f"venting about {name}"
            statement = f"You said it {effect} when I listened first while you were {occasion}."
            if reason:
                # Preserve the person's own explanation and names when quoting their words.
                quote = re.split(r"\bbecause\s+", row["content"], maxsplit=1, flags=re.I)[-1]
                quote = re.split(r"(?<=[.!])\s+", quote, maxsplit=1)[0].strip().rstrip(".!")
                plain = plain and bool(re.fullmatch(r"[\w ,'’\-]+", quote))
                statement += f" Your reason was “{quote}”."
            statements.append(statement)
            lines.append(f"[Message {row['message_id']}] {statement}")
        if not plain:
            lines.append("Original user reports with message times:")
            lines.extend(_source_line(row, now) for sources, _, _ in reports.values()
                         for row in sources)
        return SupportContext(MODE_NEUTRAL, "\n".join(lines),
                              tuple(row["message_id"] for sources, _, _ in reports.values()
                                    for row in sources),
                              reply=" ".join(statements) if plain else "")
    if not relevant and not reports:
        return SupportContext(MODE_NEUTRAL,
            "The bounded support-history lookup found no explicit preference, agreement or "
            "reported outcome for this question. Briefly say you can't verify an agreement. "
            "Leave past behavior and usual habits unspecified."
        )
    lines = [
        "Use these original, dated messages as quoted evidence for the question.",
        "Separate a stated preference, an accepted offer, and a user-reported outcome.",
    ]
    for name in dict.fromkeys(item.scope for item in relevant):
        matching = [item for item in relevant if item.scope == name]
        latest = matching[-1]
        agreement = next((item for item in reversed(matching) if len(item.sources) == 3), None)
        selected = (agreement, latest) if agreement is not None and agreement != latest else (
            latest,
        )
        for item in selected:
            label = "Accepted offer" if len(item.sources) == 3 else "User's stated preference"
            lines.append(f"{label} for {'work vents' if name == 'work' else 'venting'}:")
            lines.extend(_source_line(row, now) for row in item.sources)
    for sources, _, _ in reports.values():
        lines.append("User-reported outcome about listening:")
        lines.extend(_source_line(row, now) for row in sources)
    lines.append(
        "If an agreement or outcome lacks explicit evidence here, say what is unknown. "
        "Keep reported effects at the level the user gave. If they only said it helped, "
        "say it helped and leave the reason open."
    )
    return SupportContext(MODE_NEUTRAL, "\n".join(lines))


def _request_and_result(preferences, outcomes, scope):
    """Keep the request distinct from a later trial or appraisal in the same setting."""
    matching = [p for p in preferences if p.scope == scope]
    if not matching and scope != "vent":
        matching = [p for p in preferences if p.scope == "vent"]
    request = matching[-1] if matching else None
    sources = list(request.sources) if request else []
    if not request:
        first = "I don't recall a specific request."
    elif len(sources) == 3:
        first = "You agreed to my offer to listen first."
    else:
        words = re.split(r"(?<=[.!])\s+", sources[-1]["content"].strip(), maxsplit=1)[-1]
        first = f'You asked, “{words}”'

    after = request.message_id if request else 0
    reports = [(group, effect) for name, group, effect, _ in outcomes
               if name == scope and group[0]["message_id"] > after]
    second = "I don't know whether it helped."
    if reports and (not request or request.mode == MODE_WITNESS):
        group, effect = max(reports, key=lambda report: report[0][-1]["message_id"])
        sources.extend(group)
        if effect:
            second = f"You said it {effect} when I listened first."
        else:
            second = "You said I listened first. I don't know how that went for you."
    reply = (first + " " + second if sources else
             "I don't recall what you asked for or how it went.")
    return SupportContext(MODE_NEUTRAL, "Report the request and outcome separately. " + reply,
                          tuple(row["message_id"] for row in sources), reply=reply)


def support_context(db, session_key: str, user_text: str) -> SupportContext | None:
    """Resolve guidance from the owner's retained dialogue on relevant turns."""
    user_id, separator, session = session_key.partition(":")
    if db is None or not user_id or not separator or not session:
        return None
    text = unquoted_text(user_text)
    if _PAST_FRAME.search(text):
        return None
    if acknowledgment := response_feedback.acknowledgment(user_text):
        return SupportContext(MODE_WITNESS, acknowledgment, reason="direct_response_feedback")
    pair = _REQUEST_AND_RESULT.fullmatch(user_text.strip())
    if pair and session_key.endswith(":noremember"):
        return None
    history = pair or (_HISTORY_QUESTION.search(text) if _SUPPORT_TOPIC.search(text) else None)
    opening = _VENT_OPENING.match(text)
    pre_event = opening is None and not history and response_feedback.pre_event_nerves(text)
    if (not history and opening is None and not pre_event
            and not session_key.endswith(":noremember")):
        from app.core.conversation.received_style import occasion, received_style

        if (scope := occasion(text)) and not explicit_reply_mode(text):
            now = timephrase.utcnow()
            rows = db.messages_in_range(
                (now - _LOOKBACK).isoformat(), now.isoformat(), limit=_MAX_ROWS, user_id=user_id,
            )
            if reading := received_style(rows, scope):
                return SupportContext(MODE_NEUTRAL, reading.guidance(), reading.sources,
                                      reason="received_style_" + reading.kind)
    if not history and ((opening is None and not pre_event) or explicit_reply_mode(text)):
        return None
    now = timephrase.utcnow()
    rows = db.messages_in_range(
        (now - _LOOKBACK).isoformat(), now.isoformat(), limit=_MAX_ROWS, user_id=user_id,
    )
    if pre_event:
        feedback = response_feedback.received_response(rows)
        if feedback is None:
            return None
        act, sources = feedback
        return SupportContext(
            MODE_WITNESS if act == "company" else MODE_REASSURE,
            response_feedback.GUIDANCE[act] + " Respond to the present moment. "
            "Keep the earlier feedback implicit and leave the user free to respond.",
            sources, reason="response_feedback",
        )
    preferences, outcomes = _read_candidates(rows, include_trials=bool(pair))
    if pair:
        scope = "work" if _WORK_TOPIC.search(text) else (
            "home" if re.search(r"\babout home\b", text, re.I) else "vent")
        return _request_and_result(preferences, outcomes, scope)
    if history:
        scope = "work" if _WORK_TOPIC.search(text) else "all"
        if scope == "all" and re.search(r"\bvent(?:ed|ing)? about\b", text, re.I):
            scope = "home" if re.search(r"\bvent(?:ed|ing)? about home\b", text, re.I) else "other"
        return _support_history(preferences, outcomes, scope, now,
                                asks_outcome=bool(history["outcome"]),
                                plain=bool(_PLAIN_OUTCOME.fullmatch(user_text.strip())))
    scope = "work" if _WORK_VENT.match(text[opening.end():]) else "vent"
    by_scope = {item.scope: item for item in preferences}
    current = by_scope.get(scope) or by_scope.get("vent")
    if current is None:
        return None
    reply = (
        "Listen first and acknowledge what the user is dealing with. Stay with listening "
        "on this turn. Wait for a direct request before offering solutions or brainstorming."
        if current.mode == MODE_WITNESS else
        "Acknowledge what the user is dealing with and offer one practical idea if it fits. "
        "Build on their actual details. Leave the timing open unless the user gave a date."
    )
    return SupportContext(
        current.mode,
        f"Response preference for this kind of vent (message {current.message_id}). {reply} "
        "Bring up the earlier conversation only if the user asks. Follow any direct request in "
        "the current message.",
    )
