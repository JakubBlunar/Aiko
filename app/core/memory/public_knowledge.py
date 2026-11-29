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


def personal_recall(text):
    return bool(_PERSONAL_RECALL.search(text))


def status(row):
    meta = getattr(row, "metadata", None) or {}
    if not eligible(row):
        return "superseded"
    if (meta.get("flags") or {}).get("conflict"):
        return "disputed"
    if getattr(row, "tier", "") == "archive":
        return "archived"
    through = meta.get("valid_until") or getattr(row, "relevance_until", None)
    if through and str(through)[:10] < timephrase.utcnow().date().isoformat():
        return "expired"
    return "current"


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
    return {"id": getattr(row, "id", None), "claim": getattr(row, "content", ""),
            "status": status(row),
            "question": meta.get("source_query") or meta.get("topic") or "",
            "sources": sources, "evidence": evidence,
            "retrieved": meta.get("retrieved_at") or meta.get("learned_at") or "",
            "scope": meta.get("claim_scope") or "", "as_of": meta.get("as_of") or "",
            "passage": meta.get("supporting_quote") or ""}


def prompt_line(row):
    item = describe(row)
    source = ", ".join(urlsplit(url).hostname or "" for url in item["sources"])
    details = [item["evidence"], source, item["scope"]]
    if item["as_of"]:
        details.append("as of " + item["as_of"])
    elif item["retrieved"]:
        details.append("retrieved " + item["retrieved"][:10])
    return f"{item['claim']} [{', '.join(filter(None, details))}]"


def rows(store):
    return chain.from_iterable(store.iter_by_kind(kind) for kind in KINDS)


def browse(store, query, offset, limit):
    matcher = compile_query(query)
    items = []
    for row in rows(store) if store is not None else ():
        item = describe(row)
        if not matcher or matcher.matches(item["claim"], item["question"], *item["sources"]):
            items.append(item)
    items.sort(key=lambda item: item["id"], reverse=True)
    return {"items": items[offset:offset + limit], "total": len(items)}
