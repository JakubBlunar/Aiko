"""Reconcile explicit corrections with matching facts already shown to the collector."""
import re

from app.core.infra import timephrase
from app.core.memory.fact_check_queue import claim_revision
from app.core.memory.memory_relations import reference_revision
from app.core.memory.observation_receipts import receipt_sources_current

_CHANGE = re.compile(
    r"(?:A correction:|Correction[.:]) [Mm]y (?P<item>[\w'-]+(?: [\w'-]+){0,5}) "
    r"(?:deadline is (?P<day>\d{4}-\d\d-\d\d)|"
    r"moved from (?P<old>[A-Z][\w'-]*(?: [A-Z][\w'-]*){0,3}) "
    r"to (?P<new>[A-Z][\w'-]*(?: [A-Z][\w'-]*){0,3}))[.!]?")
_UNCERTAIN = re.compile(
    r"\b(?:tentative|new|possible|proposed|maybe|if|unless|probably|second|another)\b", re.I)


def _prior(old, source, owner, user_name, match, db):
    if (old.kind not in {"self_tagged", "event", "fact"} or old.pinned or old.tier == "archive"
            or old.metadata.get("superseded_by") or old.metadata.get("consolidated_into")
            or old.metadata.get("content_versions") or old.metadata.get("memory_repair")
            or not old.source_message_id or old.source_message_id >= source.id
            or not old.source_session or not old.source_session.startswith(owner + ":")):
        return False
    original = db.get_message_row(old.source_message_id)
    if not original or original.role != "user" or original.session_id != old.source_session:
        return False
    if match["day"]:
        suffix = re.escape(match["item"]) + r" deadline is (\d{4}-\d\d-\d\d)[.!]?"
        prior = re.fullmatch(re.escape(user_name + "'s ") + suffix, old.content)
        if not prior or prior[1] == match["day"]:
            return False
    else:
        # Both the paraphrase and the original must name the same subject
        # and starting point without an additional qualification.
        subject = re.escape(user_name + "'s ")
        suffix = (re.escape(match["item"]) + r" is (?:located |held )?at "
                  + re.escape(match["old"]) + r"[.!]?")
        return bool(re.fullmatch(subject + suffix, old.content)
                    and re.fullmatch(r"(?:My |" + subject + ")" + suffix, original.content))
    return original.content in {old.content, old.content.replace(user_name + "'s ", "My ", 1)}


def prepare_revisions(candidates, rows, offered, owner, user_name, db):
    """Only explicit, unambiguous replacements of known claims spend a write slot."""
    if not owner or not offered or not any(
            row.role == "user" and _CHANGE.fullmatch(row.content) for row in rows):
        return candidates, {}
    replacements, links, exclude = [], {}, set()
    for row in rows:
        if row.role != "user" or not row.session_id.startswith(owner + ":"):
            continue
        match = _CHANGE.fullmatch(row.content)
        if (not match or _UNCERTAIN.search(row.content)
                or timephrase.has_relative_deictic(row.content)):
            continue
        if any(other.id > row.id and other.role == "user" for other in rows):
            continue  # Do not settle an exchange with a later qualification.
        day = match["day"]
        if day:
            stamp = timephrase.parse_iso(row.created_at)
            when = timephrase.parse_iso(day)
            if not stamp or not when or when.date() <= stamp.astimezone().date():
                continue
            suffix = " deadline is " + day
        elif match["old"] != match["new"]:
            suffix = " is at " + match["new"]
        else:
            continue
        prior = [entry for entry in offered.values()
                 if _prior(entry["row"], row, owner, user_name, match, db)]
        if not prior or len({entry["row"].content for entry in prior}) != 1:
            continue
        content = user_name + "'s " + match["item"] + suffix + "."
        note = dict(content=content, kind="fact", temporal_type="future_plan" if day else "durable",
                    basis="reported", salience=.6, destination="memory",
                    evidence=[{"message_id": row.id, "quote": row.content}])
        if day:
            note["event_time_evidence"] = {"message_id": row.id, "quote": day}
        links[content] = [{"id": e["row"].id, "revision": e["revision"]} for e in prior]
        replacements.append(note)
        exclude.update([row.id, *(e["row"].source_message_id for e in prior)])
    if not replacements:
        return candidates, {}
    # Repeated wording of the original in this same batch is historical.
    rest = [item for item in candidates if not any(
        isinstance(e, dict) and type(e.get("message_id")) is int and e["message_id"] in exclude
        for e in item.get("evidence") or [])]
    return replacements + rest, links


def retire_prior(store, winner, links):
    """An old row remains untouched on any changed source or interrupted replacement."""
    if not winner or not receipt_sources_current(winner.metadata.get("claim_fidelity"), store):
        return
    for link in links:
        prior = store.get(link["id"])
        if (not prior or prior.pinned or prior.id == winner.id or prior.tier == "archive"
                or reference_revision(prior) != link["revision"]
                or not receipt_sources_current(prior.metadata.get("claim_fidelity"), store)):
            continue
        store.update(prior.id, expected_claim_revision=claim_revision(prior), tier="archive",
                     metadata_merge=True, metadata={"superseded_by": winner.id,
                                                    "superseded_reason": "explicit_revision"})
