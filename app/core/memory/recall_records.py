"""Qualified, bounded tool reads. A search match is not proof of a claim."""
from dataclasses import asdict
import json
from types import SimpleNamespace

from app.core.conversation.topic_digest_sources import current_digest_text
from app.core.infra import timephrase
from app.core.memory.memory_origin import MemoryOrigin, memory_origin
from app.core.memory.memory_relations import reference_revision
from app.core.memory.participant_observation import attachment_perspective
from app.core.memory.recalled_report import STALE_REPORT, recalled_report
from app.core.memory.reflective_evidence import eligible
from app.core.memory.reported_timing import plan_context


def owned(session_key, user_id):
    return not (user_id and session_key and ":" in str(session_key)
                and str(session_key).split(":", 1)[0] != user_id)


def source_ids(row):
    meta = getattr(row, "metadata", None) or {}
    ids = [getattr(row, "source_message_id", None)]
    ids += [c.get("message_id") for c in (meta.get("admission") or {}).get("evidence", [])
            if isinstance(c, dict)]
    for key in ("observation", "claim_fidelity", "moment_evidence", "image_evidence",
                "hypothesis_answer", "catchphrase_evidence", "memory_repair"):
        ids += [c.get("message_id") for c in (meta.get(key) or {}).get("sources", [])
                if isinstance(c, dict)]
    ids += [c.get("message_id") for c in (meta.get("reflective_derivation") or {}).get(
        "message_sources", []) if isinstance(c, dict)]
    return list(dict.fromkeys(mid for mid in ids if type(mid) is int))[:16]


def source_state(row, store=None, db=None, user_id=None):
    if not eligible(row):
        return "withdrawn"
    until = timephrase.parse_iso(getattr(row, "relevance_until", None))
    if until is not None and timephrase.to_aware(until) < timephrase.utcnow():
        return "outside_validity"
    meta = getattr(row, "metadata", None) or {}
    if store is not None:
        from app.core.memory.observation_receipts import longitudinal_sources_current

        if not longitudinal_sources_current(row, store):
            return "changed"
        derivation = meta.get("reflective_derivation") or {}
        if derivation.get("message_sources"):
            from app.core.memory.worker_sources import current
            if not current(derivation, store):
                return "changed"
    citations = (meta.get("admission") or {}).get("evidence", [])
    if db is not None:
        for mid in source_ids(row):
            original = db.get_message_row(mid)
            if original is None or not owned(original.session_id, user_id):
                return "changed_or_unavailable"
            for citation in citations:
                if citation.get("message_id") == mid and " ".join(
                    str(citation.get("quote") or "").casefold().split()
                ) not in " ".join(original.content.casefold().split()):
                    return "changed"
    return "receipts_present" if any(meta.get(key) for key in (
        "admission", "observation", "claim_fidelity", "moment_evidence", "image_evidence",
        "hypothesis_answer", "reflective_derivation", "pursuit_evidence", "memory_repair",
    )) else "untracked"


def _event_fields(stamp, precision):
    parsed = timephrase.parse_iso(stamp)
    return {
        "event_time": stamp if parsed and precision not in {"day", "unknown"} else None,
        "event_date": parsed.date().isoformat() if parsed and precision == "day" else None,
        "event_time_precision": precision or ("unverified" if parsed else "unknown"),
    }


def memory_record(row, *, store=None, db=None, user_id=None):
    from app.core.memory.detail_repair import unresolved_text
    from app.core.memory.observation_receipts import facet_scope

    record = {
        "source": "memory", "memory_id": int(row.id), "kind": row.kind,
        "text": unresolved_text(row) or row.content, "revision": reference_revision(row),
        **asdict(memory_origin(row)),
        "provenance": getattr(row, "provenance", "inferred"),
        "created_at": getattr(row, "created_at", None),
        "recorded_at": getattr(row, "created_at", None),
        **_event_fields(getattr(row, "event_time", None), timephrase.memory_event_precision(row)),
        "temporal_type": getattr(row, "temporal_type", "unknown"),
        "relevance_until": getattr(row, "relevance_until", None),
        "confidence": getattr(row, "confidence", None),
        "source_session": getattr(row, "source_session", None),
        "source_message_ids": source_ids(row),
        "source_state": source_state(row, store, db, user_id),
    }
    if db is not None and record["source_state"] == "receipts_present":
        record["source_message_times"] = [
            {"message_id": mid, "role": source.role, "message_sent_at": source.created_at}
            for mid in record["source_message_ids"][:4]
            if (source := db.get_message_row(mid)) is not None and owned(source.session_id, user_id)
        ]
    if store is not None and record["source_state"] == "receipts_present":
        report = recalled_report(row, store)
        if report is STALE_REPORT:
            record["source_state"] = "changed_or_unavailable"
        elif report is not None:
            record["original_report"] = {
                "speaker_role": report.speaker, "quote": report.quote,
                "message_sent_at": report.said_at,
                "supported_event_when": report.event_when or None,
            }
            if report.roles:
                record["original_report"]["participants_in_speakers_words"] = {
                    **report.roles, "owner": report.roles.get("owner"),
                    "actor": report.roles.get("actor"),
                    **({"target_owner": report.roles.get("target_owner")}
                       if "target" in report.roles else {}),
                }
                perspective = attachment_perspective(report.quote, report.speaker)
                if perspective:
                    record["perspective"] = perspective
    facets = facet_scope(row)
    if len(json.dumps(facets, default=str)) <= 4000:
        record["source_facets"] = facets
    else:
        record["source_facets_omitted"] = True
    return record


def pack_hits(hits, *, store=None, db=None, user_id=None, max_chars=16000, query="",
              include_historical=False):
    from app.core.memory.public_knowledge import source_applies

    out, omitted, withheld, unavailable, omitted_sources = [], 0, 0, [], []
    used = 0
    for hit in hits:
        row = getattr(hit, "record", None) or SimpleNamespace(
            id=None, content=hit.text, kind=getattr(hit, "kind", "unknown"))
        if hit.source == "memory":
            if store is not None:
                try:
                    row = store.get(int(row.id))
                except Exception:
                    unavailable.append("memory")
                    continue
                if row is None:
                    withheld += 1
                    continue
            if not owned(getattr(row, "source_session", None), user_id):
                withheld += 1
                continue
            if store is not None:
                try:
                    if not include_historical and not source_applies(row, query):
                        withheld += 1
                        continue
                    if row.kind == "topic_digest":
                        digest_text = current_digest_text(
                            row, store, timephrase.utcnow(), query=query,
                            source_allowed=lambda source: owned(
                                getattr(source, "source_session", None), user_id,
                            ),
                        )
                        if digest_text is None:
                            withheld += 1
                            continue
                    item = memory_record(row, store=store, db=db, user_id=user_id)
                    if row.kind == "topic_digest":
                        item.update(text=digest_text, source_state="receipts_present")
                except Exception:
                    unavailable.append("memory_sources")
                    continue
            else:
                origin = getattr(hit, "memory_origin", None) or MemoryOrigin(
                    "unknown", "unknown", "unhydrated_recall")
                item = {"source": "memory", "memory_id": row.id, "text": row.content,
                        **asdict(origin), "created_at": getattr(row, "created_at", None),
                        **_event_fields(getattr(hit, "event_time", None),
                                        getattr(hit, "event_time_precision", None)),
                        "temporal_type": getattr(hit, "temporal_type", None),
                        "provenance": getattr(hit, "memory_provenance", None),
                        "source_state": "untracked"}
        else:
            session = getattr(row, "session_id", None)
            if not owned(session, user_id):
                withheld += 1
                continue
            if hit.source == "message" and db is not None:
                try:
                    row = db.get_message_row(row.message_id)
                except Exception:
                    unavailable.append("messages")
                    continue
                if row is None or not owned(row.session_id, user_id):
                    withheld += 1
                    continue
            item = {"source": hit.source, "source_id": str(getattr(row, "id", "")),
                    "text": row.content, "created_at": getattr(row, "created_at", None)}
            if hit.source == "message":
                item["message_sent_at"] = item["created_at"]
                if db is not None and getattr(row, "role", None) == "user":
                    perspective = attachment_perspective(row.content, row.role)
                    if perspective:
                        item["perspective"] = perspective
                    if plan := plan_context(row.content, item["created_at"]):
                        item["plan"] = plan
            for name in ("role", "session_id", "message_id", "document_id", "filename",
                         "chunk_index"):
                if hasattr(row, name):
                    item[name] = getattr(row, name)
        item["score"] = round(float(hit.score), 3)
        item["score_meaning"] = "relevance ranking, not confidence or proof"
        item["expansion"] = bool(getattr(hit, "expansion", False))
        text = item["text"] or ""
        if len(text) > 6000 or len(json.dumps(item, default=str)) + used > max_chars:
            item.pop("perspective", None)
            item.pop("plan", None)
            item.update(text=None, text_omitted=True, text_characters=len(text),
                        inspection_required=True)
            omitted += 1
        item["text_complete"] = not item.get("text_omitted", False)
        size = len(json.dumps(item, default=str))
        if used + size > max_chars:
            item.pop("source_facets", None)
            item["source_facets_omitted"] = True
            size = len(json.dumps(item, default=str))
            if used + size > max_chars:
                omitted += 1
                omitted_sources.append({key: item[key] for key in (
                    "source", "memory_id", "message_id", "document_id", "source_id",
                ) if key in item})
                continue
        out.append(item)
        used += size
    # Keep one reading per distinct report, within the hit budgets charged above.
    readings = list(dict.fromkeys(hit.pop("perspective") for hit in out if hit.get("perspective")))
    return {"hits": out, "coverage": "bounded_search_results", "omitted": omitted,
            "withheld": withheld, "omitted_sources": omitted_sources,
            "unavailable_sources": sorted(set(unavailable)),
            "note": "A message time is when someone said it. A recording time is when the "
                    "note was saved. A day-only event date gives no clock time. "
                    "Use the original report for ownership and timing when available. "
                    "A missing participant in that report is unidentified. "
                    "Source receipts are not entailment proof "
                    "or proof that all surrounding source text is unchanged. Withdrawn, changed "
                    "or outside-validity records are historical, not current supporting evidence. "
                    "Open omitted memory text with inspect_memory before relying on its meaning.",
            **({"roles_for_reply": readings} if readings else {})}
