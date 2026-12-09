"""Ground the reply after a room decision. No action selection happens here."""
import json
import re


_CHANGES = {
    "water_plant", "plant_seed", "harvest_plant", "consume_item", "take_item", "put_item",
    "move_to", "go_to_scene", "change_posture", "perform_home_action", "drawing_loans",
    "leave_keepsake_note",
}
_READS = {"look_around", "inspect_item", "available_home_actions", "browse_home_catalogue",
          "read_keepsake_notes"}
_ROOM_TOOLS = _CHANGES | _READS
_INVITATION = re.compile(
    r"(?:^|[.!?,]\s*|\b(?:please|can you|could you|would you|will you|do you want to|"
    r"feel free to|you can|you could|would you like to)\s+(?:[\w'-]+\s+){0,5}?)"
    r"(?:water(?!\s+(?:is|was|looks|feels)\b)|plant|harvest|pick up|put down|put away|"
    r"put .{1,32} (?:down|back)|"
    r"eat|drink|sit down|stand up|lie down|walk to|move to|go to|come over|"
    r"(?:open|close|wrap|unwrap)\b[^.!?\n]{0,40}\b(?:box|parcel|gift|present|lid|card)|"
    r"unpack|wash|hang up|take a sip|make (?:some |a )?(?:tea|coffee)|"
    r"borrow|lend|give back|put on|sit by|bring over|"
    r"(?:save|leave|add|revise) (?:a |the |that )?(?:keepsake )?note)\b", re.I,
)


def _outcome(name, data):
    if name in _READS:
        return "inspection"
    if not isinstance(data, dict) or data.get("error") or data.get("ok") is False:
        return "unconfirmed"
    if data.get("already_applied") or data.get("saved") is False:
        return "existing"
    if name == "drawing_loans":
        return "confirmed" if data.get("already_applied") is False else "inspection"
    if name == "perform_home_action":
        confirmed = data.get("mode") == "simulated_home_action" and data.get("action")
    elif name == "leave_keepsake_note":
        confirmed = data.get("saved") is True
    elif name in {"move_to", "go_to_scene", "change_posture"}:
        confirmed = isinstance(data.get("state"), dict) and bool(data["state"])
    else:
        confirmed = data.get("ok") is True
    return "confirmed" if confirmed else "unconfirmed"


def _guidance(question, offered, outcomes):
    if not outcomes:
        if not _INVITATION.search(question) or not _CHANGES.intersection(offered or ()):
            return ""
        return ("No room action was carried out this turn. You are still where you started. "
                "You can decline, wait or simply talk. Keep any plans in the future, "
                "including in memories. Skip narration of doing or finishing them.")
    if outcomes.keys() == {"unconfirmed"}:
        note = ("I did not get confirmation. I can say I couldn't do it and explain why. "
                "I may mention partial progress only if the result records it. "
                "I am still at my last confirmed spot.")
        return note + (" I haven't tried again." if len(outcomes["unconfirmed"]) == 1 else "")
    facts = [f"{kind}: {', '.join(sorted(names))}" for kind, names in outcomes.items()]
    return ("Room results this turn (" + ". ".join(facts) + "). Existing means earlier. "
            "Use the returned target and last confirmed step in your reply and memories. "
            "Stop there. Skip invented observations, side effects and extra movement. "
            "Keep tool names private.")


def ground_room_reply(messages, start, question, offered):
    """Keep the original dispatch results intact for listeners and subsequent decisions."""
    outcomes = {}
    last_result = None
    for index in range(start, len(messages)):
        msg = messages[index]
        name = msg.get("name")
        if msg.get("role") != "tool" or name not in _ROOM_TOOLS:
            continue
        try:
            data = json.loads(msg.get("content"))
        except (ValueError, TypeError):
            data = None
        if isinstance(data, dict):
            last_result = index, data
        outcome = _outcome(name, data)
        if outcome != "inspection":
            outcomes.setdefault(outcome, []).append(name)
    note = _guidance(question, offered, outcomes)
    if not note:
        return False
    if last_result:
        index, data = last_result
        body = json.dumps({**data, "reply_guidance": note}, ensure_ascii=False)
        messages[index] = {**messages[index], "content": body}
        return True
    if start and messages[start - 1].get("role") == "user":
        messages.insert(start - 1, {"role": "system", "content": note})
        return True
    return False
