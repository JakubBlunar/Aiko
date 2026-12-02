"""A reversible conversation view over goals; each journal retains its own history."""
import re
from dataclasses import replace
from datetime import timedelta

from app.core.goals.goal_progress_view import progress_view
from app.core.infra import timephrase


def _terms(text):
    stop = {"a", "an", "the", "of", "to", "at", "with", "and", "for", "my", "our",
            "i", "me", "keep", "on", "in", "that", "it"}
    return tuple(word.removesuffix("ing") if len(word) > 5 else word
                 for word in re.findall(r"[\w']+", text.casefold()) if word not in stop)


def _same_direction(left, right):
    if left == right:
        return True
    if not left or not right or left[0] != right[0]:
        return False
    polarity = {"not", "never", "avoid", "stop", "without", "less", "more"}
    if set(left) & polarity != set(right) & polarity:
        return False
    short, long = sorted((left, right), key=len)
    remaining = iter(long)
    return len(short) >= 2 and all(word in remaining for word in short)


def goal_families(rows):
    """Keep the oldest direction as the stable id; display in newest-family order."""
    groups = []
    for row in sorted(rows, key=lambda g: g.id):
        terms = _terms(row.content)
        for root, family in groups:
            if _same_direction(terms, root):
                family.append(row)
                break
        else:
            groups.append((terms, [row]))
    return sorted((family for _, family in groups), key=lambda group: group[-1].id, reverse=True)


def invitations(store, kv_get, now, days, acted=None):
    """Only new goals or concrete developments can reopen an unsolicited offer."""
    offers = {}
    for family in goal_families(store.list_active()):
        root = family[0]
        ref = f"goal:{root.id}"
        at = timephrase.parse_iso(getattr(root, "created_at", None))
        wording = root.content
        step = progress_view(store, family, now).get("step")
        if step and (not at or step[0] > at):
            at, label, detail = step
            wording = f"{root.content}. {label}: {detail}"
        handled = [timephrase.parse_iso(kv_get(f"goal_invitation.handled.goal:{g.id}"))
                   for g in family]
        handled.extend(timephrase.parse_iso((acted or {}).get(f"goal:{g.id}")) for g in family)
        if any(stamp and (not at or stamp >= at) for stamp in handled):
            continue
        if at and not timedelta(0) <= now - at <= timedelta(days=days):
            continue
        offers[ref] = wording
    return offers


def project_goal_wants(state, offers):
    if offers is None:
        return state
    cooldown = tuple((ref, at) for ref, at in state.recently_acted if ref not in offers)
    return replace(state, recently_acted=cooldown, wants=tuple(
        replace(w, text=offers[w.source_ref]) if w.source == "goal" else w
        for w in state.wants if w.source != "goal" or w.source_ref in offers
    ))
