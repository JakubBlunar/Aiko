"""D8 read-only brain tool: archive navigation and original message drill-down."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.core.conversation.archive import ConversationArchive, resolve_range
from app.llm.tools.base import ToolError, ToolSchema


log = logging.getLogger("app.tools.conversation_history")


def _topic_window(when: str) -> str:
    if not when:
        return "past 14 days"
    if re.fullmatch(r"(?:a (?:few|couple(?: of)?) days ago|several days ago|the other day|"
                    r"recently)", when.strip(), re.I):
        return "past 7 days"
    return when


class ConversationHistoryTool:
    def __init__(self, db: Any, user_id: str, tz_name: str = "system") -> None:
        self._db = db
        self._user_id = user_id
        self._tz_name = tz_name

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="conversation_history",
            description=(
                "Read retained conversations synchronously from the local archive, without "
                "an LLM or embedding call. Use for 'what did we talk about last week/month?', "
                "date recaps, and checking the time or wording of a past exchange, even when "
                "a memory retells it. To revisit a particular exchange, including a running "
                "joke, use mode=messages and a short distinctive topic from the request. "
                "Omit dates when the day is uncertain: a topic alone searches the past "
                "14 days and returns the surrounding dialogue. Read who said what. A report "
                "can establish an observation; a hypothetical or punchline establishes "
                "what was imagined. If the exchange leaves a detail open, keep it open. "
                "For a correction, search the relevant date and the user's "
                "reported action, then read the neighboring turns. Start "
                "with overviews for broad ranges: outlines contain selected quotes and may "
                "include a generated source-cited discussion summary. Summaries are navigation "
                "interpretations, not verified facts or proof that plans happened. Open cited "
                "message IDs before quoting or resolving a correction. Use messages to page "
                "chronologically, optionally with "
                "a literal topic filter; use message + message_id for exact quotes and full "
                "long-message character pages. For 'what changed since we talked about X?', "
                "use changes with a literal topic phrase. Supply after_message_id when you know "
                "the exact earlier exchange. Otherwise the tool can resolve a unique linked "
                "exchange. If the anchor is unresolved, ask one short clarification. "
                "Optional through_message_id ends the comparison there, inclusively. Changes "
                "returns selective later user reports, their message times, and linked earlier "
                "sources when available. Summarize the reports in your own words, using 'you' "
                "for the user. Preserve later corrections and the difference between "
                "when something was reported and when it happened. Check coverage before making "
                "a period-wide claim. Follow next_cursor using only cursor and mode. "
                "Missing overviews never prevent reading messages."
            ),
            parameters={
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "mode": {
                        "type": "string", "enum": ["messages", "overviews", "message", "changes"],
                        "description": "Use messages for a specific remembered exchange. "
                        "Overviews summarize dates; with a topic they return original excerpts.",
                    },
                    "when": {
                        "type": "string",
                        "description": "E.g. last week, last month, yesterday.",
                    },
                    "start": {"type": "string", "description": "Inclusive local date YYYY-MM-DD."},
                    "end": {"type": "string", "description": "Inclusive local date YYYY-MM-DD."},
                    "timezone": {"type": "string", "description": "IANA zone or system (default)."},
                    "session_id": {
                        "type": "string",
                        "description": "Optional full user:session key.",
                    },
                    "topic": {
                        "type": "string",
                        "description": "Short literal phrase for messages or changes. For an "
                        "earlier joke use its distinctive name, without extra words.",
                    },
                    "cursor": {
                        "type": "string",
                        "description": "Opaque next_cursor; omit other filters.",
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                    "message_id": {"type": "integer", "minimum": 1},
                    "after_message_id": {
                        "type": "integer", "minimum": 1,
                        "description": "Exact original exchange for changes, exclusive.",
                    },
                    "through_message_id": {
                        "type": "integer", "minimum": 1,
                        "description": "Optional final exchange for changes, inclusive.",
                    },
                    "content_offset": {"type": "integer", "minimum": 0},
                },
                "required": ["mode"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        mode = arguments.get("mode")
        allowed = {
            "messages": {
                "mode",
                "when",
                "start",
                "end",
                "timezone",
                "session_id",
                "topic",
                "cursor",
                "limit",
            },
            "overviews": {"mode", "when", "start", "end", "timezone", "cursor", "topic"},
            "message": {"mode", "message_id", "content_offset", "cursor"},
            "changes": {"mode", "after_message_id", "through_message_id", "topic", "limit"},
        }
        if not isinstance(mode, str) or mode not in allowed or set(arguments) - allowed[mode]:
            raise ToolError("conversation_history: unsupported mode or arguments.")
        integer_fields = {"limit", "message_id", "after_message_id", "through_message_id",
                          "content_offset"}
        for name in allowed[mode] - {"mode"} - integer_fields:
            if name in arguments and (
                not isinstance(arguments[name], str)
                or len(arguments[name]) > (5000 if name == "cursor" else 200)
            ):
                raise ToolError(f"conversation_history: {name} must be a bounded string.")
        for name, default, minimum, maximum in (
            ("limit", 20, 1, 20),
            ("message_id", 0, 1, 2**63 - 1),
            ("after_message_id", 0, 1, 2**63 - 1),
            ("through_message_id", 0, 1, 2**63 - 1),
            ("content_offset", 0, 0, 2**31 - 1),
        ):
            if name not in arguments:
                continue
            value = arguments.get(name, default)
            if type(value) is not int or not minimum <= value <= maximum:
                raise ToolError(
                    f"conversation_history: {name} must be an integer {minimum}-{maximum}."
                )
        cursor = arguments.get("cursor", "")
        if cursor and set(arguments) - {"mode", "cursor", "limit"}:
            raise ToolError("conversation_history: cursor already fixes the lookup filters.")
        if self._db is None:
            return json.dumps({"status": "store_unavailable"})
        try:
            archive = ConversationArchive(self._db, self._user_id)
            if mode == "message":
                if "message_id" not in arguments and not cursor:
                    raise ValueError("message_id is required for message drill-down.")
                result = archive.message(
                    arguments.get("message_id", 0),
                    arguments.get("content_offset", 0),
                    cursor=cursor,
                )
            elif mode == "changes":
                result = archive.changes(
                    arguments.get("after_message_id"), arguments.get("topic", ""),
                    through_message_id=arguments.get("through_message_id"),
                    limit=arguments.get("limit", 6),
                )
            else:
                topic = arguments.get("topic", "")
                when = arguments.get("when", "")
                if topic.strip() and not (arguments.get("start") or arguments.get("end")):
                    when = _topic_window(when)
                span = (
                    None
                    if cursor
                    else resolve_range(
                        when=when,
                        start=arguments.get("start", ""),
                        end=arguments.get("end", ""),
                        tz_name=arguments.get("timezone", self._tz_name),
                    )
                )
                if mode == "messages" or topic.strip():
                    result = archive.messages(
                        span,
                        session=arguments.get("session_id", ""),
                        topic=topic,
                        cursor=cursor,
                        limit=arguments.get("limit", 20),
                    )
                    if result.get("selection") == "literal_topic_matches":
                        result["reading"] = (
                            "Use each speaker's original words for what they observed, "
                            "suggested or imagined. If they left something for later, "
                            "leave it there. Report actions and details only as far as "
                            "this exchange supports them."
                        )
                    if mode == "overviews":
                        result["selection"] = "topic_excerpts_with_neighboring_messages"
                        if result.get("next_cursor"):
                            result["next_mode"] = "messages"
                else:
                    result = archive.overviews(span, cursor=cursor)
        except (ValueError, KeyError) as exc:
            raise ToolError(f"conversation_history: {exc}") from exc
        except Exception:
            log.warning("archive store unavailable", exc_info=True)
            result = {"status": "store_unavailable"}
        return json.dumps(result, ensure_ascii=False)
