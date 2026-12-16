"""Preserve the user's evaluation of an experiment without filling in a replacement."""
from datetime import timedelta
import re

from app.core.infra import timephrase

_TRIAL = re.compile(r"We (?:tried|tested|used) ([\w '-]{3,55}?)"
                    r"(?: this week| this time)?[.!]?", re.I)


def _reaction(activity, words):
    topic = re.escape(activity)
    if re.fullmatch(rf"I(?:'d|’d| would) like us to stop (?:doing )?{topic}[.!]?", words, re.I):
        return words
    if re.fullmatch(rf"I (?:love|like|enjoy) {topic}(?: too)?[.!] "
                    r"Let['’]s (?:keep doing that|continue)[.!]?", words, re.I):
        return words
    # Keep a time-limited success in the past without a rolling date.
    if match := re.fullmatch(r"(?:That|It) worked (?:this week|this time|that time)\."
                             r"(?: (I (?:was|had) [\w '-]{2,52}[.!]))?", words, re.I):
        return "It worked on that occasion." + (f' They said, “{match[1]}”' if match[1] else "")
    return ""


def _supports(note, block, trial, reply, topic):
    items = note.get("evidence")
    if (note.get("kind") not in {"preference", "event", "fact"}
            or note.get("basis") not in {"reported", "stated", "explicit agreement"}
            or note.get("destination", "memory") != "memory"
            or any(note.get(k) is not None for k in (
                "follow_through", "supersedes_memory_id", "contextual_relation",
                "observation", "item_context", "event_time_evidence"))
            or not isinstance(items, list) or not items):
        return False
    if not all(isinstance(item, dict) and type(item.get("message_id")) is int
               and isinstance(item.get("quote"), str) and item["quote"].strip()
               and any(item["message_id"] == r.id and item["quote"] in r.content for r in block)
               for item in items):
        return False
    if any(item["message_id"] in (trial.id, reply.id) for item in items):
        return True
    # An earlier role in the activity is not a preference for its old form.
    return (note["kind"] == "preference" and len(items) == 1 and block[0].role == "user"
            and items[0]["message_id"] == block[0].id
            and re.fullmatch(r"I used to [\w '-]{2,70}[.!]?", block[0].content)
            and topic.lower() in str(note.get("content", "")).lower())


def prepare_trials(candidates, rows, session_key, user_name):
    result = list(candidates)
    for i, trial in enumerate(rows[:-2]):
        if not i or trial.role != "user":
            continue
        match = _TRIAL.fullmatch(trial.content)
        if not match:
            continue
        activity = match[1]
        offer, _, response, reply = rows[i-1:i+3]
        exchange = (offer, trial, response, reply)
        if (any(r.session_id != session_key or r.id != offer.id + j
                for j, r in enumerate(exchange))
                or (offer.role, response.role, reply.role) != ("assistant", "assistant", "user")
                or not re.fullmatch(rf"How about {re.escape(activity)}(?: instead)?\?",
                                    offer.content, re.I)
                or activity.lower() not in response.content.lower()
                or not (evaluation := _reaction(activity, reply.content))
                or timephrase.has_relative_deictic(activity + " " + evaluation)):
            continue
        times = [timephrase.parse_iso(getattr(r, "created_at", None)) for r in exchange]
        if (not all(times) or times != sorted(times)
                or times[-1] - times[0] > timedelta(minutes=15)):
            continue
        block = [r for r in rows[max(0, i-2):i+4] if r.session_id == session_key]
        eligible = [n for n, note in enumerate(result)
                    if _supports(note, block, trial, reply, activity)]
        if not eligible:
            continue
        first, *extra = eligible
        account = (f'{user_name} said, “{evaluation}”' if evaluation == reply.content
                   else evaluation)
        action = trial.content.removesuffix(".").removesuffix("!")
        action = re.sub(r" this (?:week|time)$", "", action, flags=re.I)
        result[first] = dict(
            content=f'{user_name} said, “{action}”. {account}',
            kind="event", temporal_type="past_event", basis="reported",
            salience=result[first].get("salience", .5),
            evidence=[dict(message_id=r.id, quote=r.content) for r in (trial, reply)])
        for n in reversed(extra):
            result.pop(n)
    return result


def trial_sources(memory, store, text):
    """Only allow both spans when their verified note survived the prompt budget."""
    from app.core.memory.observation_receipts import receipt_sources_current

    meta = memory.metadata or {}
    fidelity = meta.get("claim_fidelity") or {}
    sources = fidelity.get("sources")
    if (meta.get("content_versions") or memory.kind != "event" or text != memory.content
            or not isinstance(sources, list) or len(sources) != 2 or not all(
                isinstance(s, dict) and s.get("session_id") == memory.source_session
                and s.get("role") == "user" and isinstance(s.get("quote"), str)
                and type(s.get("message_id")) is int for s in sources)):
        return ()
    trial, reply = sources
    match = _TRIAL.fullmatch(trial["quote"])
    if (not match or reply["message_id"] != trial["message_id"] + 2
            or not (reaction := _reaction(match[1], reply["quote"]))
            or reaction not in text or not re.search(
                rf"“We (?:tried|tested|used) {re.escape(match[1])}”", text, re.I)
            or not receipt_sources_current(fidelity, store)):
        return ()
    return tuple((s["message_id"], s["session_id"], s["quote"]) for s in sources)


def partial_trial(topic, accounts):
    if len(accounts) != 2 or not (match := _TRIAL.fullmatch(accounts[0])):
        return ""
    if match[1].casefold() != topic.casefold() or not _reaction(topic, accounts[1]):
        return ""
    opening = f"I don't remember who suggested it. You told me we tried {match[1]}."
    words = accounts[1]
    if "stop " in words.lower():
        return opening + f' You said, “{words}”'
    if words.lower().startswith(("it worked", "that worked")):
        return opening + " You said it worked that time. I can't tell if we agreed to keep it."
    return opening + f' You said, “{words}” I can’t confirm my own answer.'
