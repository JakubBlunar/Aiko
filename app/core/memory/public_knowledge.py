"""Read public findings in place, preserving SQLite IDs and evidence strength."""
from __future__ import annotations

import re
from itertools import chain
from urllib.parse import urlsplit

from app.core.infra import timephrase
from app.core.infra.text_query import compile_query
from app.core.memory.reflective_evidence import eligible
from app.core.memory.research_evidence import supporting_urls

KINDS = ("knowledge", "curiosity_finding")
_PERSONAL_RECALL = re.compile(
    r"\b(?:did (?:i|we) (?:say|see|watch|like|choose|decide|buy|visit|do)|"
    r"(?:remember|recall) (?:what|when|where|which) (?:i|we)|"
    r"my (?:favou?rite|plan|choice|opinion)|our (?:conversation|plan|trip))\b", re.I)


def research_only(row):
    """These have their own bounded route. Keep them out of ambient recall and greetings."""
    meta = getattr(row, "metadata", None) or {}
    return (getattr(row, "kind", None) == "open_question" and (
        meta.get("curiosity_purpose") == "research" or "relation_parent" in meta
        or bool(meta.get("curiosity_resolved_at"))
    ) or "public_relation" in meta or meta.get("evidence_type") == "catalogue_statement")


def personal_recall(text):
    return bool(_PERSONAL_RECALL.search(text))


def status(row, *, now=None):
    meta = getattr(row, "metadata", None) or {}
    if not eligible(row):
        return "superseded"
    flags = meta.get("flags")
    if isinstance(flags, dict) and flags.get("conflict"):
        return "disputed"
    if getattr(row, "tier", "") == "archive":
        return "archived"
    from app.core.memory.public_relations import bound, structured

    if structured(meta) and not bound(row, now=now):
        return "unverified"
    through = meta.get("valid_until") or getattr(row, "relevance_until", None)
    today = (now or timephrase.utcnow()).date().isoformat()
    if meta.get("claim_scope") == "dated" and not through and str(meta.get("as_of") or "") < today:
        return "historical"
    if through and str(through)[:10] < today:
        return "expired"
    return "current"


def requested_version(question):
    match = re.search(r"\b(?:version|edition|v)\s*(\d+(?:\.\d+)*)\b", question, re.I)
    return match[1] if match else None


def usable_for(row, question, *, now=None):
    meta = getattr(row, "metadata", None) or {}
    region = str(meta.get("region") or "").casefold()
    place = re.search(r"\b(?:in|within|across) (?:the )?([A-Z][a-z]+(?: [A-Z][a-z]+)*)", question)
    if region and place and place[1].casefold() != region:
        return False
    version = str(meta.get("version") or "")
    requested = requested_version(question)
    if version and requested and requested not in re.findall(r"\d+(?:\.\d+)*", version):
        return False
    state = status(row, now=now)
    if state == "current":
        return True
    as_of = (getattr(row, "metadata", None) or {}).get("as_of")
    return bool(state in {"historical", "expired"} and as_of and as_of in question)


def source_applies(row, question, *, now=None):
    """Apply public finding qualifiers when reading a heterogeneous set of sources."""
    if research_only(row):
        return False
    return getattr(row, "kind", None) not in KINDS or usable_for(row, question, now=now)


def _http_url(value):
    try:
        parsed = urlsplit(value or "")
        if parsed.scheme in {"http", "https"} and parsed.hostname and not parsed.username:
            return value
    except (ValueError, TypeError):
        pass
    return ""


def describe(row):
    meta = getattr(row, "metadata", None) or {}
    urls = supporting_urls(meta)
    sources = []
    for url in (urls if urls is not None else [meta.get("source_url")]):
        if _http_url(url) and url not in sources:
            sources.append(url)
    evidence = "excerpt-backed" if urls and sources else "URL only" if sources else "untraced"
    if meta.get("evidence_type") == "catalogue_statement":
        evidence = "catalogue only"
    passage = meta.get("supporting_quote") or ""
    if not passage and evidence == "excerpt-backed":
        from app.core.memory.research_evidence import source_indices

        evidence_rows = meta["research_evidence"]
        passage = next((evidence_rows[i].get("snippet", "")
                        for i in source_indices(meta.get("supporting_source_indices"))
                        if i < len(evidence_rows) and isinstance(evidence_rows[i], dict)), "")
    return {"id": getattr(row, "id", None), "claim": getattr(row, "content", ""),
            "status": status(row),
            "question": meta.get("source_query") or meta.get("topic") or "",
            "sources": sources, "evidence": evidence,
            "retrieved": meta.get("retrieved_at") or meta.get("learned_at") or "",
            "scope": meta.get("claim_scope") or "", "as_of": meta.get("as_of") or "",
            "region": meta.get("region") or "", "version": meta.get("version") or "",
            "passage": passage}


def source_label(row):
    item = describe(row)
    source = ", ".join(urlsplit(url).hostname or "" for url in item["sources"])
    details = [item["evidence"], source, item["scope"], item["region"], item["version"]]
    if item["as_of"]:
        details.append("as of " + item["as_of"])
    elif item["retrieved"]:
        details.append("retrieved " + item["retrieved"][:10])
    return ", ".join(filter(None, details))


def prompt_line(row):
    return f"{row.content} [{source_label(row)}]"


def rows(store):
    return chain.from_iterable(store.iter_by_kind(kind) for kind in KINDS)


def recalled_public_bullets(hits, visibility, spans, block):
    """Recover equivalent grounding bullets only from each public record's own rendered span."""
    from app.core.rag.recall_semantics import recall_scope

    bullets = {}
    for index, state in visibility.items():
        hit = hits[index]
        if state != "full" or getattr(hit.record, "kind", "") not in KINDS:
            continue
        content = hit.record.content
        label = getattr(hit, "memory_context", "")
        start, end = spans[index]
        if content and label and block[start:end].startswith(f"- {recall_scope(hit)}{content}"):
            bullets[str(hit.record.id)] = f"- {content} [{label}]"
    return bullets


def without_rendered_claims(block, grounding, recalled=None):
    """Suppress only the same record rendered with the same claim and qualifications."""
    # Older assemblers pass just the rendered context as the second argument.
    # Without record identities, keep the qualified source in the prompt.
    if not recalled:
        return block
    duplicates = {line for mid, line in grounding.items() if recalled.get(mid) == line}
    if not duplicates:
        return block
    head, *lines = block.splitlines()
    if not lines or not all(line.startswith("- ") for line in lines):
        return block
    kept = [line for line in lines if line not in duplicates]
    return "\n".join([head, *kept]) if kept else ""


def covered_answer(store, query, *, question=None):
    """Reuse exact public questions. Recover an interrupted finding link by revision."""
    from app.core.memory.research_evidence import question_revision

    wanted = " ".join(query.casefold().split()).rstrip("?.")
    revision = question_revision(question) if question is not None else None
    from app.core.memory.public_relations import select, structured

    matches = []
    catalogue = []
    for row in rows(store):
        meta = row.metadata or {}
        if status(row) != "current" or not supporting_urls(meta):
            continue
        if (revision and meta.get("source_open_question_id") == question.id
                and meta.get("source_question_revision") == revision):
            return row
        if (not meta.get("supporting_quote") or meta.get("claim_scope") != "stable"
                or (question is not None and question.metadata.get("research_project"))):
            continue
        if structured(meta):
            catalogue.append(row)
            continue
        known = " ".join(str(meta.get("source_query") or "").casefold().split()).rstrip("?.")
        if known == wanted:
            matches.append(row)
    original = question.content if question is not None else query
    matches.extend(row for row in select(catalogue, query, 1, exact=True)
                   if select([row], original, 1, exact=True))
    return matches[0] if len(matches) == 1 else None


def browse(store, query, offset, limit):
    matcher = compile_query(query)
    items = []
    for row in rows(store) if store is not None else ():
        item = describe(row)
        if not matcher or matcher.matches(item["claim"], item["question"], *item["sources"]):
            items.append(item)
    items.sort(key=lambda item: item["id"], reverse=True)
    return {"items": items[offset:offset + limit], "total": len(items)}
