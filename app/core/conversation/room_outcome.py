"""Use confirmed room changes to inform the next choice and ground the reply."""
from collections import Counter, deque
from datetime import timedelta
import json
import re

from app.core.infra import timephrase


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


# A cue for what evidence to check, never a veto on an accompanying action.
_QUANTITY = re.compile(
    r"\b(?:how (?:many|much)\b[^.?!\n]{0,60}\b(?:left|remain(?:ing)?|in stock)|"
    r"what(?:['’]s| is) (?:left|remaining)|"
    r"(?:the|a|current|remaining) (?:count|quantity)|count (?:them|the|what))\b", re.I,
)


class RoomChoices:
    """Short-lived receipts for deliberation. Never infer a change from the dialogue."""

    def __init__(self):
        self._session = None
        self._recent = deque(maxlen=32)
        self.only_changes = False
        self._mixed = False

    def enter(self, session):
        if not session or session != self._session or session.endswith(":noremember"):
            self._recent.clear()
        self._session = session
        now = timephrase.utcnow()
        if self._recent and self._recent[-1][0] > now:
            self._recent.clear()
        while self._recent and now - self._recent[0][0] >= timedelta(hours=1):
            self._recent.popleft()
        if not self._recent:
            self.only_changes = False

    def start_pass(self):
        self.only_changes = self._mixed = False

    def observe(self, result):
        data = None
        if result.ok and result.name in _CHANGES:
            try:
                data = json.loads(result.content)
            except (TypeError, ValueError):
                pass
        if _outcome(result.name, data) != "confirmed":
            self._mixed = True
            self.only_changes = False
            return
        label = result.name
        units = 1
        remaining = None
        if result.name == "consume_item":
            units = data.get("ate")
            if type(units) is not int or units <= 0:
                self._mixed = True
                self.only_changes = False
                return
            name = data.get("name")
            if isinstance(name, str):
                name = " ".join(name.split())
                label += " " + name[:48]
                count = data.get("remaining")
                if len(name) <= 48 and type(count) is int and count >= 0:
                    remaining = count
        if self._session and not self._session.endswith(":noremember"):
            self._recent.append((timephrase.utcnow(), label, units, remaining))
        self.only_changes = not self._mixed

    def last_count(self, question):
        """Only echo a named item's last observation, never infer a running balance."""
        if not self._recent or not _QUANTITY.search(question):
            return ""
        for _, label, _, remaining in reversed(self._recent):
            if not label.startswith("consume_item "):
                continue
            name = label.removeprefix("consume_item ")
            if not name or remaining is None or not re.search(
                r"(?<!\w)" + re.escape(name) + r"s?(?!\w)", question, re.I,
            ):
                return ""
            return json.dumps({"item": name, "left_after_last_use": remaining}, ensure_ascii=False)
        return ""

    def guidance(self, offered, *, indirect=False, question=""):
        if not self._recent or not _CHANGES.intersection(offered):
            return ""
        if _QUANTITY.search(question) and "consume_item" in offered:
            read = ("Use inspect_item for an exact count." if "inspect_item" in offered else
                    "Use respond_directly for a count.")
            return (
                "Your earlier room actions are complete. " + read +
                " Checking what remains or saving it for later changes nothing. If also "
                "asked to use some now, decide separately whether to do that. One call "
                "for the intended amount already returns what's left."
            )
        if indirect:
            # A quiet turn shouldn't re-advertise the very objects she can leave alone.
            return (
                "Your earlier room actions are complete. No more action is pending. "
                "Decide what the speaker means now. Concern, a request to stop or a "
                "reminder of a limit calls for respond_directly. Even in play, don't do "
                "it once more to make the joke. Act only for a fresh purpose you choose."
            )
        counts = Counter()
        for _, name, units, _ in reversed(self._recent):
            counts[name] += units
        data = json.dumps(dict(list(counts.items())[:5]), ensure_ascii=False)
        return (
            "Already done by you in this chat in the past hour (data, units consumed or "
            "calls completed): " + data + ". "
            "Decide what the speaker means now. Concern about a repeat, a request to "
            "stop or a reminder of your promise to stop calls for respond_directly. "
            "Even in play, don't do it once more to make the joke. An earlier invitation "
            "isn't a standing request. For a fresh request to act now, call the matching "
            "tool once for the requested amount if you agree. Otherwise repeat only for "
            "a new purpose of your own. It's fine to simply talk."
        )


def exploration_hint(question, offered):
    """Make checking possible without resolving an ambiguous question to the room."""
    if "look_around" not in offered:
        return ""
    if not re.search(
            r"\b(?:notice(?:d)? (?:anything|something) (?:new|different)(?: too)?(?=[?!. ]*$)|"
            r"(?:changed?|different|new|rebuilt|renovated|explore|look around|overhaul)\b"
            r".{0,55}\b(?:room|home|app?artment|kitchen|around you)|"
            r"(?:room|app?artment|home|kitchen)\b.{0,55}\b(?:changed?|rebuilt|overhaul|"
            r"different|new|renovated)|what about (?:your |the )?(?:kitchen|reading corner))\b",
            question, re.I):
        return ""
    return ("Decide what they mean in context. If curious about your surroundings you can "
            "check look_around once without moving. A hint might concern something else. "
            "Use respond_directly when you know enough, would rather ask or don't want to "
            "explore. No visit is expected.")


def _guidance(question, offered, outcomes, *, later_read=False):
    if exploration_hint(question, offered) and not outcomes:
        return ("No walk was made. For an ambiguous hint, it's fine to ask what they mean. "
                "A current layout alone cannot tell you what changed or stayed the same. "
                "Respond in a sentence or two without inventing a past visit.")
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
    summary = "Room results this turn (" + ". ".join(facts) + "). Existing means earlier. "
    if "confirmed" not in outcomes:
        return summary + "No new completion is confirmed. Keep tool names private."
    boundary = ("Use only the later check's exact observations about that target. "
                "Leave its overall condition and the cause open." if later_read else
                "No follow-up observation. I can't tell yet whether anything looks, sounds "
                "or feels different.")
    return (summary + "Report the action briefly in past tense. " + boundary +
            " If you add an image or prediction, introduce it as imagination or hope "
            "before the detail. Keep that distinction in memory. Keep tool names private.")


def _quantity_note(name, data):
    """The tool already applied the change. Never derive stock from the running tally."""
    if name == "consume_item" and _outcome(name, data) == "confirmed":
        count = data.get("remaining")
    elif name == "inspect_item" and not data.get("error") and data.get("ok") is not False:
        count = data.get("quantity")
    else:
        return ""
    if type(count) is not int or count < 0:
        return ""
    return (f" This item's current count is exactly {count}. All prior use has already "
            "been deducted. If asked what's left, give this number as is. Otherwise "
            "skip the tally. Don't infer a physical effect from the count.")


def ground_room_reply(messages, start, question, offered, *, followup=False, last_count=""):
    """Keep the original dispatch results intact for listeners and subsequent decisions."""
    outcomes = {}
    last_result = None
    stock = None
    later_read = None
    target = None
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
            if name in {"consume_item", "inspect_item"}:
                stock = index, data, _quantity_note(name, data)
        outcome = _outcome(name, data)
        if outcome != "inspection":
            outcomes.setdefault(outcome, []).append(name)
            later_read = None
            target = data if outcome == "confirmed" else None
        elif (target and name == "inspect_item" and isinstance(data, dict)
              and not data.get("error") and data.get("ok") is not False
              and type(data.get("item_id")) is int and data["item_id"] == target.get("item_id")):
            later_read = index, data
    note = _guidance(question, offered, outcomes, later_read=later_read is not None)
    if followup and start == len(messages):
        note = "Nothing new was done this turn. Your earlier action is over. "
        if _QUANTITY.search(question):
            note += ("For a count, quote the current amount for the requested item exactly. "
                     "Previous actions are already reflected. If unknown, leave it open.")
            if last_count:
                note += (" Last observation (data): " + last_count +
                         ". Prefer a fresher observation. Otherwise qualify it as the last count.")
        else:
            note += ("Follow the person's message. If they're asking you to stop or worried "
                     "you'll keep going, take that seriously even in a playful exchange. "
                     "You've already stopped. Let that stand without teasing about doing it "
                     "again. If asked about quantities, use the unchanged room state.")
    if last_result:
        index, data = later_read or last_result
        if (not outcomes and not followup and messages[index].get("name") == "look_around"
                and data.get("home_changes") and exploration_hint(question, offered)):
            # The decision pass already saw the inventory. Keep the comparison
            # distinct from incidental possessions when composing the reply.
            here = data.get("here") or {}
            data = {"home_changes": data["home_changes"], "spot": here.get("name"),
                    "layout_here": data.get("layout_here")}
            note = ("Inspection finished. Speak directly in one or two sentences. Use only "
                    "these recorded changes. You can be curious about what you haven't "
                    "explored yet. No walk, sensory details or further calls.")
        if stock and stock[2]:
            # A second action (e.g. sitting down) mustn't erase the first receipt
            # or make its quantity look like a property of the second result.
            at, item, quantity = stock
            if at == index:
                note += quantity
            else:
                body = json.dumps({**item, "reply_guidance": quantity}, ensure_ascii=False)
                messages[at] = {**messages[at], "content": body}
        if not note:
            return bool(stock and stock[2])
        if ("confirmed" in outcomes and data.get("moved_to") and data.get("discovery")
                and set(outcomes["confirmed"]) == {"move_to"}):
            note = ("Your visit and its recorded discovery are confirmed. If you like, "
                    "react to that detail. Other changes remain open.")
        elif "confirmed" in outcomes and (data.get("moved_to") or data.get("arrived")):
            note += (" I moved there myself. This records my location. "
                     "It tells me nothing about a change in the surroundings.")
        body = json.dumps({**data, "reply_guidance": note}, ensure_ascii=False)
        messages[index] = {**messages[index], "content": body}
        if "confirmed" in outcomes and start and messages[start - 1].get("role") == "user":
            evidence = ("Quote only the specific observation from the later check."
                        if later_read else "No later observation is available. Both change "
                        "and lack of change are unknown.")
            messages.insert(start - 1, {"role": "system", "content": (
                "Answer in one or two sentences. Distinguish the confirmed action from any "
                "after-effect. " + evidence + " Mark anything imagined as such, including "
                "in stage directions.")})
        return True
    if note and start and messages[start - 1].get("role") == "user":
        if (not followup and exploration_hint(question, offered)
                and messages[start - 1].get("content") == question
                and not messages[start - 1].get("images")):
            user = messages[start - 1]
            messages[start - 1] = {**user, "content": question + "\n\n[" + note + "]"}
            return True
        messages.insert(start - 1, {"role": "system", "content": note})
        return True
    return False
