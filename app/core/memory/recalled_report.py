"""A bounded, current first-hand report for ordinary conversational recall."""
from dataclasses import dataclass
from datetime import date
import json
import re
import sqlite3

from app.core.infra import timephrase
from app.core.memory.claim_fidelity import stated_pattern
from app.core.memory.activity_reports import (
    activity_update, personal_background, practical_feature, reason_report, specific_instance,
    stopped,
)
from app.core.memory.day_account import named_day
from app.core.memory.memory_origin import memory_origin
from app.core.concepts.concept_support import revision_hash
from app.core.memory.participant_observation import attachment_perspective, participant_words
from app.core.memory.observation_receipts import reference_sources_current
from app.core.memory.reported_timing import plan_context, shared_plan_kind
from app.core.memory.personal_response import response_to_moment


STALE_REPORT = object()

_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_UNKNOWN_DAY = re.compile(
    r"I (?:actually )?\w+ed [\w '’-]{2,100}\. I (?:forget|forgot|don['’]t remember) "
    r"(?:which|what) day[.!]?", re.I)
_WHEN = re.compile(r"\b(?:when|what (?:day|date|time)|which (?:day|date)|how long ago|"
                   r"how recently|how long (?:has it been|since)|same (?:day|time)|before|after|"
                   r"today|yesterday|(?:this|last) (?:morning|afternoon|evening|night|week)|"
                   rf"{_WEEKDAY})\b", re.I)
_EXCHANGE = re.compile(r"\b(?:told|tell|mention(?:ed)?|said|say|(?:brought|bring) (?:it |that )?up|"
                       r"talk(?:ed)?|discuss(?:ed)?|messaged?|conversation|chat(?:ted)?)\b", re.I)


def report_time_focus(question):
    if not _WHEN.search(question or ""):
        return ""
    # “Did I tell you what time I left?” and “Tell me when I left” are about leaving.
    words = re.sub(r"\b(?:tell me|(?:tell|told) you (?=(?:when|what time|what day)\b))",
                   " ", question or "", flags=re.I)
    return "message" if _WHEN.search(words) and _EXCHANGE.search(words) else "event"


@dataclass(frozen=True)
class RecalledReport:
    speaker: str
    quote: str
    said_at: str
    event_when: str
    event_day: date | None
    roles: dict

    def render(self, user_name, focus):
        speaker, listener = (user_name, "Aiko") if self.speaker == "user" else ("Aiko", user_name)
        lines = [f'Original words from {speaker}: {json.dumps(self.quote, ensure_ascii=False)}']
        if perspective := attachment_perspective(self.quote, self.speaker, user_name):
            if not focus:
                return perspective
            lines.append(perspective)
        elif self.roles:
            item = self.roles["item"]
            for role in ("actor", "owner"):
                if role == "owner" and self.roles["action"] in {"bought", "purchased"}:
                    # Preserve the purchase without inventing continued ownership.
                    continue
                value = self.roles.get(role)
                if not value:
                    lines.append(f"I can't identify who owned the {item} from those words."
                                 if role == "owner" else
                                 f"I can't identify who acted on the {item} from those words.")
                    continue
                if value.casefold() in {"my", "i", "me"}:
                    value = speaker
                elif value.casefold() in {"your", "you"}:
                    value = listener
                person = "I (Aiko)" if value == "Aiko" else value
                lines.append(f"{person} owned the {item}." if role == "owner" else
                             f"{person} performed the action.")
        sent = timephrase.parse_iso(self.said_at)
        if self.speaker == "user" and (plan := plan_context(self.quote, self.said_at)):
            if sent and focus == "message":
                lines.append(f"Message sent {_stamp(self.said_at)}.")
            lines.append(plan)
            return " ".join(lines)
        needs_anchor = not self.event_when and (timephrase.has_relative_deictic(self.quote)
                                                or re.search(rf"\b{_WEEKDAY}\b", self.quote, re.I))
        if self.event_when:
            lines.append(f"The action took place on {self.event_when}.")
        if sent and (focus == "message" or needs_anchor):
            relation = ""
            if self.event_day:
                delta = (sent.astimezone().date() - self.event_day).days
                unit = "day" if abs(delta) == 1 else "days"
                relation = (", on the same calendar day as the action" if not delta else
                            f", {abs(delta)} calendar {unit} {'later' if delta > 0 else 'earlier'}")
            lines.append(f"The conversation about it was on {_stamp(self.said_at)}{relation}.")
            if self.event_day:
                same = "yes" if sent.astimezone().date() == self.event_day else "no"
                lines.append(f"Action and conversation on the same calendar day: {same}.")
        if not self.event_when and focus:
            lines.append("The date and clock time of the action are unconfirmed." if self.roles else
                         "For the action's timing, I only have the original words above.")
        return " ".join(lines)


def _stamp(value):
    stamp = timephrase.parse_iso(value)
    return stamp.astimezone().strftime("%A %Y-%m-%d %H:%M") if stamp else ""


REPORT_HEADER = "My recollection as Aiko, in my own perspective:"
REPORT_GUIDANCE = (
    "Keep each action, feeling and possession with its speaker. Check each part of the "
    "question separately. An action can be known while its reason, owner or order stays "
    "open. My guesses, questions and preferences are not their testimony. Use a reason "
    "they actually gave. A correction changes only the detail it addresses. Keep conditions "
    "and additional reasons. A later example needn't replace a preference. Leave unresolved "
    "conflicts, missing details and dates open."
)


def report_section(lines):
    return "\n".join([REPORT_HEADER, *lines, REPORT_GUIDANCE])


def recalled_message(record, db, focus):
    """Keep the original perspective and time of a short recalled chat message."""
    if db is None or len(record.content) > 240:
        return None
    roles = participant_words(record.content)
    if not roles and (not focus or re.search(r"[.!?]\s+\S", record.content)):
        return None
    try:
        row = db.get_message_row(record.message_id)
    except (AttributeError, sqlite3.Error):
        return STALE_REPORT
    if (row is None or row.session_id != record.session_id or row.role != record.role
            or row.content != record.content or row.role not in {"user", "assistant"}):
        return STALE_REPORT
    return RecalledReport(row.role, row.content, row.created_at, "", None, roles)


def has_report_receipt(memory):
    fidelity = (getattr(memory, "metadata", None) or {}).get("claim_fidelity")
    return isinstance(fidelity, dict) and fidelity.get("basis") == "reported"


def _personal_reason(quote):
    """Keep the difference between a correction and an additional reason visible."""
    if isinstance(quote, str) and reason_report(quote):
        return True
    return bool(isinstance(quote, str) and len(quote) <= 200
                and re.fullmatch(r"(?:Actually |Correction, )?I [A-Za-z -]{2,100}"
                                 r"(?: because | so | to )[A-Za-z -]{2,100}[.!]?", quote)
                and not timephrase.has_relative_deictic(quote))


def recalled_report(memory, store):
    """None keeps the ordinary rendering. A changed source withholds the old hit."""
    meta = getattr(memory, "metadata", None) or {}
    if not reference_sources_current(meta, store):
        return STALE_REPORT
    if (getattr(memory, "kind", "") not in {"event", "fact", "self", "self_tagged", "preference"}
            or meta.get("content_versions") or meta.get("follow_through")
            or meta.get("contextual_relation") or meta.get("pursuit_evidence")
            or meta.get("hypothesis_answer") or meta.get("memory_repair_ask")):
        return None
    fidelity = meta.get("claim_fidelity") or {}
    if (not isinstance(fidelity, dict) or fidelity.get("basis") != "reported"
            or fidelity.get("version") != 1):
        return None
    origin = memory_origin(memory)
    if origin.domain != "conversation":
        return None
    sources = fidelity.get("sources")
    if not isinstance(sources, list) or not sources or not isinstance(sources[0], dict):
        return None
    src = sources[0]
    mid, quote = src.get("message_id"), src.get("quote")
    if (not isinstance(quote, str) or not 1 <= len(quote) <= 240
            or type(mid) is not int or mid != getattr(memory, "source_message_id", None)
            or any(not isinstance(s, dict) or s.get("message_id") != mid for s in sources)):
        return None
    personal = (src.get("role") == "user" and memory.temporal_type in {"durable", "preference"}
                and (_personal_reason(quote) or stated_pattern(quote) or re.fullmatch(
                    r"I (?:prefer|like|love|dislike|enjoy) [\w '’-]{2,180}[.!]?", quote)))
    change = src.get("role") == "user" and stopped(quote)
    background = src.get("role") == "user" and personal_background(quote)
    if memory.kind == "preference" and not (personal or change or background):
        return None
    activity = src.get("role") == "user" and (
        activity_update(quote) or re.fullmatch(r"I used to [\w '’-]{3,110}[.!]?", quote, re.I))
    plan = src.get("role") == "user" and shared_plan_kind(quote)
    if (origin.mode not in {"observation", "declaration"}
            and not (plan and origin.mode == "intention" and origin.subject == "user")):
        return None
    instance = src.get("role") == "user" and (specific_instance(quote) or practical_feature(quote))
    if (not (personal or activity or change or plan or instance or background)
            and getattr(memory, "temporal_type", "") != "past_event"
            and not participant_words(quote)):
        return None
    observation = meta.get("observation") or {}
    if observation and (not isinstance(observation, dict) or observation.get("earlier_context")
                        or not isinstance(observation.get("sources", []), list)
                        or any(not isinstance(s, dict) or s.get("message_id") != mid
                               for s in observation.get("sources", []))):
        return None
    try:
        row = store._get_conn().execute(
            "SELECT role, session_id, content, created_at FROM messages WHERE id=?", (mid,),
        ).fetchone()
    except (AttributeError, sqlite3.Error):
        return STALE_REPORT
    if row is None or row[0] not in {"user", "assistant"} or row[1] != memory.source_session:
        return STALE_REPORT
    revision = revision_hash([row[0], row[2], row[1]])
    if any(s.get("revision") != revision or s.get("role") != row[0]
           or s.get("session_id") != row[1] or not isinstance(s.get("quote"), str)
           or s["quote"] not in row[2] or s.get("source_at") and s["source_at"] != str(row[3])
           for s in sources):
        return STALE_REPORT
    if row[2].strip().rstrip(".!") != quote.strip().rstrip(".!") or re.search(r"[.!?]\s+\S", quote):
        if (row[0] == "user" and _UNKNOWN_DAY.fullmatch(row[2])
                and row[2].startswith(quote) and not timephrase.has_relative_deictic(row[2])):
            return RecalledReport("user", row[2], str(row[3]), "", None, {})
        if (row[0] == "user" and row[2] == quote
                and (activity or background or named_day(quote)
                     or response_to_moment(quote, "Speaker"))):
            return RecalledReport("user", quote, str(row[3]), "", None, {})
        if (meta.get("source_note_fallback") == "artifact_account" and len(row[2]) <= 240
                and row[2].isprintable() and not re.search(r"[<>\[\]]", row[2])):
            # An action and its referent can occupy different sentences. Carry the
            # complete verified account without deriving a common owner or event time.
            return RecalledReport(row[0], row[2], str(row[3]), "", None, {})
        return None  # A fragment can omit the very qualifier that matters.
    clause = quote
    event_when, event_day = "", None
    precision = fidelity.get("precision")
    stamp = timephrase.parse_iso(fidelity.get("event_time"))
    anchor = fidelity.get("quote")
    if (stamp and precision in {"day", "minute"}
            and stamp == timephrase.parse_iso(memory.event_time)
            and fidelity.get("message_id") == mid and isinstance(anchor, str) and anchor
            and anchor in quote and any(s.get("quote") == anchor for s in sources)):
        event_when = (stamp.strftime("%A %Y-%m-%d (time of day unspecified)")
                      if precision == "day" else _stamp(memory.event_time))
        event_day = (stamp if precision == "day" else stamp.astimezone()).date()
        # Only remove a verified leading/trailing time adjunct for role parsing.
        # Keep the whole original sentence for recall and deduplication.
        adjunct = rf"(?:(?:on|at)\s+)?{re.escape(anchor)}"
        clause = re.sub(rf"^{adjunct},\s*|\s+{adjunct}[.!]?$", "", quote, flags=re.I)
    roles = participant_words(clause)
    # A real timing phrase can belong to a condition, a different action or
    # a comparison ("I repaired it before Friday"). Keep its literal wording.
    if not roles:
        event_when, event_day = "", None
    return RecalledReport(row[0], quote, str(row[3]), event_when, event_day, roles)
