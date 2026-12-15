"""Synchronous user-requested reminders on the brain tool lane."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from typing import Any

from app.core.goals.reminders import ReminderStore
from app.llm.tools.base import ToolError, ToolSchema


def requested_clock(source: str, due_at: str) -> str:
    """Preserve an explicit wall clock when the tool copied the hour with the wrong offset."""
    if not isinstance(due_at, str) or not re.match(r"^(?:please )?remind me ", source, re.I):
        return due_at
    header, sep, _ = source.lower().partition(" to ")
    if not sep or len(header) > 125:
        return due_at
    # Match the scheduling portion only. A second time in the activity is unrelated.
    match = re.fullmatch(
        r"(?:please )?remind me (?:on [a-z]+ )?at ([01]?\d|2[0-3]):([0-5]\d)"
        r"(?: on [a-z]+ \d{1,2},? \d{4})? (local time|\([+-]\d\d:\d\d\))", header)
    if not match:
        return due_at
    stamp = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.second or stamp.microsecond:
        return due_at  # Existing store validation still requires an offset.
    if (stamp.hour, stamp.minute) != (int(match[1]), int(match[2])):
        return due_at  # The tool may already have converted the requested time to UTC.
    wall = stamp.replace(tzinfo=None)
    if match[3] != "local time":
        return wall.isoformat() + match[3][1:-1]
    # Use the offset on the requested date. A skipped or repeated local hour
    # cannot be resolved by assuming today's offset.
    choices = set()
    for fold in (0, 1):
        instant = wall.replace(fold=fold).astimezone(timezone.utc)
        local = instant.astimezone()
        if local.replace(tzinfo=None) == wall:
            choices.add(local.isoformat())
    if len(choices) != 1:
        raise ValueError("Ask for an explicit UTC offset for this local reminder time.")
    return choices.pop()


class RemindersTool:
    def __init__(self, db, user_id: str, session_id: str) -> None:
        self.store = ReminderStore(db, user_id)
        self.session_id = session_id

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="reminders",
            description=(
                "Set, list, or cancel one-shot LOCAL reminders explicitly requested by the user. "
                "A reminder is an alarm at its due time, not a calendar appointment. "
                "Use get_time to resolve relative dates; ask about ambiguous dates, timezone "
                "offsets, or intended reminder rather than guessing. Set requires a future "
                "ISO-8601 date/time with explicit offset. List first to find an ID to cancel. "
                "Never set a reminder for a hypothetical or inferred plan. No recurrence, "
                "external notifications, or delivery when Aiko is not running."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["set", "list", "cancel"]},
                    "text": {"type": "string", "description": "Set: reminder text (1-500 chars)."},
                    "due_at": {"type": "string", "description": "Set: ISO time with offset."},
                    "reminder_id": {
                        "type": "integer", "description": "Cancel: ID returned by list.",
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        try:
            action = arguments.get("action")
            if action == "set":
                rows = self.store.db.get_messages(self.session_id, limit=1)
                source = rows[-1].content if rows and rows[-1].role == "user" else ""
                result = self.store.create(
                    arguments.get("text"), requested_clock(source, arguments.get("due_at")),
                    source_session=self.session_id,
                )
            elif action == "list":
                result = self.store.list_pending()
            elif action == "cancel":
                reminder_id = arguments.get("reminder_id")
                if not isinstance(reminder_id, int) or isinstance(reminder_id, bool):
                    raise ValueError("List reminders first and supply a reminder_id.")
                result = self.store.cancel(reminder_id)
            else:
                raise ValueError("Unknown reminder action.")
        except (ValueError, TypeError, OverflowError) as exc:
            raise ToolError(str(exc)) from None
        return json.dumps({"local_only": True, "result": result})
