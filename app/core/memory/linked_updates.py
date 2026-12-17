"""Separate a short new report from the earlier note it might qualify."""
import re

from app.core.infra import timephrase


_ACTION = re.compile(
    r"(?:I (?:heard|think) (?:that )?)?(?:I|[A-Z][a-z]+) (?:never )?"
    r"(?:finished|completed|submitted|sent|started|cancelled|canceled|postponed|"
    r"rescheduled) [\w '’-]+[.!]?"
)
_CHOICE = re.compile(
    r"I (?:(?:now )?(?:prefer|like) [\w '’-]+|was wrong about [\w -]+, "
    r"I meant [\w -]+)[.!]?"
)


def anchor_update(candidate, rows, session_key, user_name, intentions, references):
    """Use only the complete new utterance for a single proposed observation.

    An offered plan can bias the generated object even without a proposed edge.
    Don't salvage incomplete citations, invented prose or a rejected basis.
    """
    refs = candidate.get("evidence")
    if (candidate["kind"] not in {"preference", "fact", "event"}
            or candidate.get("basis") != "reported" or candidate.get("destination") != "memory"
            or candidate.get("event_time") or candidate.get("event_time_evidence")
            or candidate.get("observation") or candidate.get("item_context")
            or not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], dict)):
        return candidate
    mid, quote = refs[0].get("message_id"), refs[0].get("quote")
    if (type(mid) is not int or not isinstance(quote, str) or not 8 <= len(quote) <= 240
            or not any(r.id == mid and r.role == "user" and r.session_id == session_key
                       and r.content.strip() == quote for r in rows)
            or timephrase.has_relative_deictic(quote)):
        return candidate
    if candidate["kind"] == "preference":
        if not _CHOICE.fullmatch(quote) or not (
            candidate.get("contextual_relation")
            or re.search(r"\b(?:when|while|during|except|instead|now|meant)\b", quote)
        ):
            return candidate
    elif not _ACTION.fullmatch(action_form(quote.rstrip(".!"))) or not (
        intentions or candidate.get("follow_through")
        or any(getattr(r["row"], "temporal_type", None) == "future_plan"
               for r in references.values())
    ):
        return candidate
    temporal = "preference" if candidate["kind"] == "preference" else "past_event"
    if re.match(r"I (?:rescheduled|postponed) ", quote):
        temporal = "future_plan"
    return {**candidate, "content": f"{user_name} said, “{quote}”", "temporal_type": temporal,
            "supersedes_memory_id": None, "literal_update": True}


# Restrict automatic suggestions to explicit constructions. Admission still
# verifies the report and target. Never resolve a pronoun or infer a synonym.
_PLAN = re.compile(r"I (?:plan|intend) (?:to (\w+) )?(a|an|the|my) (.+)")
_REPORT = re.compile(r"I (\w+) (the|my) (.+)")
_MAKING = {"make", "sew", "knit", "build", "draw", "paint", "weave", "craft", "design"}
_RECIPIENT = re.compile(r"(.+) for (?:my [a-z]+|[A-Z][a-z]+)")
_TRANSPORT = re.compile(r"(.+) by (train|rail|bus|coach|car|bike|bicycle|boat|ferry|plane)")
_STATUS = {
    "finished": ("reported_completed", {"finish", "complete"}),
    "completed": ("reported_completed", {"finish", "complete"}),
    "submitted": ("reported_completed", {"submit"}),
    "sent": ("reported_completed", {"send"}),
    "started": ("reported_action", {"start", "finish", "complete"}),
    "cancelled": ("cancelled", {None}),
    "canceled": ("cancelled", {None}),
    "rescheduled": ("changed_plan", {None}),
    "postponed": ("changed_plan", {None}),
}
_UNCLEAR = re.compile(
    r"\b(?:or|and|but|not|never|other|another|different|if|unless|maybe|might|"
    r"would|could|probably|instead|only|except|before|after|almost|nearly)\b", re.I,
)


def action_form(text):
    """Canonical grammar for comparison only. Keep the actual words as evidence."""
    result = re.fullmatch(r"I (?:finally )?got ((?:the|my) [\w -]+) (finished|completed)", text)
    if result:
        return f"I {result[2]} {result[1]}"
    result = re.fullmatch(
        r"I (?:finally )?managed to (finish|complete|submit|send) ((?:the|my) [\w -]+)", text)
    if result:
        past = {"finish": "finished", "complete": "completed", "submit": "submitted",
                "send": "sent"}
        return f"I {past[result[1]]} {result[2]}"
    return re.sub(r"^I(?:['’]ve| have)? (?:finally |just |already )?(?=\w+ (?:the|my) )",
                  "I ", text)


def plan_role(original, update):
    original = re.sub(r"^I(?:['’]m going to | am going to |['’]ll | will )",
                      "I plan to ", original)
    update = action_form(update)
    plan, action = _PLAN.fullmatch(original), _REPORT.fullmatch(update)
    if (not plan or not action or action[1] not in _STATUS
            or _UNCLEAR.search(original) or _UNCLEAR.search(update)):
        return None
    status, verbs = _STATUS[action[1]]
    making = plan[1] in _MAKING and action[1] in {"finished", "completed"}
    if (not making and plan[1] not in verbs) or (plan[2] == "my") != (action[2] == "my"):
        return None
    target, actual = plan[3], action[3]
    if making and (gift := _RECIPIENT.fullmatch(target)) and " for " not in actual:
        # Completion of the named work says nothing about delivery to its recipient.
        target = gift[1]
    if plan[1] is None:
        target = re.split(r" on (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)$",
                          target)[0]
        # Allow a mode of travel to move before an otherwise identical trip.
        # Never sort arbitrary words, which can reverse roles and destinations.
        travel = _TRANSPORT.fullmatch(target)
        if travel and actual.startswith(travel[2] + " "):
            target = f"{travel[2]} {travel[1]}"
    if status == "changed_plan":
        moved = re.fullmatch(r"(.+) (?:until|to) ([A-Z]\w+|\d[\d-]*)", actual)
        if not moved:
            return None
        actual = moved[1]
    if (re.fullmatch(r"[\w-]+(?: [\w-]+){1,5}", target)
            and target.casefold() == actual.casefold()):
        return status
    return None


_CONTEXT = re.compile(r"I prefer ([\w -]+?) (when|during|while) ([\w -]+)")
# A common last word alone could join two different compound nouns.
_QUALITIES = tuple(set(group.split()) for group in (
    "short brief concise compact quick long detailed extensive thorough precise",
    "soft quiet gentle calm peaceful slow lively loud energetic fast upbeat",
    "soft dim warm cool bright strong muted subtle vivid",
    "cold cool warm hot mild",
    "small narrow light large heavy wide big",
))


def preference_role(original, update):
    if not original.startswith(("I prefer ", "I like ")) or _UNCLEAR.search(original):
        return None
    if update.startswith(original + " except "):
        return "counterexample"
    if not original.startswith("I prefer "):
        return None
    old, new = _CONTEXT.fullmatch(original), _CONTEXT.fullmatch(update)
    if old or new:
        if old and new and not _UNCLEAR.search(update) and old[3] != new[3]:
            a, b = old[1].split(), new[1].split()
            if (len(a) == len(b) == 2 and a[-1] == b[-1] and a[0] != b[0]
                    and any({a[0], b[0]} <= scale for scale in _QUALITIES)):
                return "different_context"
        return None
    target = original.removeprefix("I prefer ")
    if len(target.split()) < 2:
        return None
    if update.startswith(f"I was wrong about {target}, I meant "):
        return "correction"
    changed = re.fullmatch(r"I now prefer (.+?) instead(?: of (.+))?", update)
    if not changed or _UNCLEAR.search(changed[1]) or changed[1] == target:
        return None
    if changed[2] is not None:
        if changed[2] == target:
            return "changed_preference"
    elif len(target.split()) >= 3 and target.split()[-2:] == changed[1].split()[-2:]:
        return "changed_preference"
    return None


def suggest_link(candidate, intentions, references, *, session, owner, db, store):
    """Match one independently admitted update to one current, offered source."""
    from app.core.memory.plan_reports import plan_progress
    from app.core.memory.recall_records import source_state

    if (not candidate.get("literal_update") or not isinstance(owner, str) or not owner
            or ":" in owner
            or not session.startswith(owner + ":")):
        return candidate
    choice = candidate["kind"] == "preference"
    offered = references if choice else intentions
    field = "contextual_relation" if choice else "follow_through"
    label = "relation" if choice else "status"
    role_for = preference_role if choice else plan_role
    evidence = candidate["evidence"][0]
    quote = evidence["quote"].rstrip(".!")
    matches = []
    for mid, entry in offered.items():
        row = entry["row"]
        if choice and row.kind != "preference":
            continue
        meta = row.metadata or {}
        sources = (meta.get("claim_fidelity") or {}).get("sources")
        if (not sources or len(sources) != 1 or meta.get("content_versions")
                or not (row.source_session or "").startswith(owner + ":")):
            continue
        source = sources[0]
        if (source.get("role") != "user" or source.get("session_id") != row.source_session
                or source.get("message_id") != row.source_message_id
                or not isinstance(source.get("quote"), str)):
            continue
        role = role_for(source["quote"].rstrip(".!"), quote)
        if not role or source_state(row, store, db, owner) != "receipts_present":
            continue
        original = db.get_message_row(row.source_message_id)
        if not original or original.content.strip() != source["quote"]:
            continue
        if not choice and plan_progress(row, store)["status"] not in {"planned", "reported_action"}:
            continue
        matches.append({"prior_memory_id": mid, label: role, "report": evidence})

    # A rejected proposal cannot be redirected to a different target.
    explicit = candidate.get(field)
    result = dict(candidate)
    result.pop("contextual_relation", None)
    result.pop("follow_through", None)
    if len(matches) == 1 and (explicit is None or explicit == matches[0]):
        result[field] = matches[0]
    return result
