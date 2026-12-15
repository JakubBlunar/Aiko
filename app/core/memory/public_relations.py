"""A small, disposable view over attributed public findings. Never store inferred edges."""
import re
from collections import defaultdict
from datetime import timedelta

from app.core.infra import timephrase
from app.llm.search.wikidata import Statement, intent


def structured(meta):
    return "public_relation" in meta or meta.get("evidence_type") == "catalogue_statement"


def admit(query, snippets, *, reply="", original="", now=None):
    """Bind one credit to both its question and receipt, without a model paraphrase."""
    if len(snippets) != 1:
        return None
    hit = snippets[0]
    try:
        fact = Statement(**hit["public_relation"])
        stamp = timephrase.parse_iso(fact.retrieved_at)
        if not stamp or stamp > (now or timephrase.utcnow()) + timedelta(minutes=1):
            return None
        through = (stamp + timedelta(days=30)).date()
    except (ValueError, KeyError, TypeError, OverflowError):
        return None
    if (fact.url != hit.get("url") or fact.snippet != hit.get("snippet")
            or not fact.supports(query) or (original and not fact.supports(original))):
        return None
    if reply:
        # A credited answer can be saved. Mentioning two names, quoting a rejected
        # assertion or asking about it is insufficient.
        answer = re.sub(r"[*_]", "", reply.strip())
        if not re.fullmatch(
                r"(?:According to Wikidata, |Wikidata (?:says|lists) )?"
                + re.escape(fact.snippet.rstrip(".")) + r"[.!]?", answer, re.I):
            return None
    return {"public_relation": hit["public_relation"], "claim_scope": "stable",
            "supporting_quote": fact.snippet, "valid_until": through.isoformat(),
            "evidence_type": "catalogue_statement", "retrieved_at": fact.retrieved_at}


def bound(row, *, now=None):
    meta = row.metadata
    if (getattr(row, "kind", "") not in ("knowledge", "curiosity_finding")
            or meta.get("supporting_source_indices") != [0]
            or meta.get("evidence_support") != "attributed"):
        return None
    evidence = meta.get("research_evidence")
    query = meta.get("source_query")
    if (not isinstance(query, str) or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict)
            or meta.get("source_url") != evidence[0].get("url")):
        return None
    hit = dict(evidence[0], public_relation=meta.get("public_relation"))
    fields = admit(query, [hit], now=now)
    if (fields and row.content == fields["supporting_quote"]
            and all(meta.get(k) == v for k, v in fields.items())):
        return Statement(**fields["public_relation"])
    return None


def mentions(text, name):
    return bool(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I))


def named(rows, text):
    """No joins by label. Drop ambiguous names and competing answers for a role."""
    from app.core.memory.public_knowledge import status

    identities = defaultdict(set)
    groups = defaultdict(dict)
    for row in rows:
        meta = getattr(row, "metadata", None) or {}
        if not structured(meta) or status(row) != "current":
            continue
        fact = Statement(**meta["public_relation"])
        for name in (fact.subject, *fact.aliases):
            identities[name.casefold()].add(fact.subject_id)
        answers = groups[fact.subject_id, fact.property_id]
        other = answers.get(fact.target_id)
        if other is None or fact.revision > other[1].revision:
            answers[fact.target_id] = (row, fact)
    for answers in groups.values():
        if len(answers) != 1:
            continue
        row, fact = next(iter(answers.values()))
        if any(len(identities[name.casefold()]) == 1 and mentions(text, name)
               for name in (fact.subject, *fact.aliases)):
            yield row, fact


def select(rows, text, limit, *, exact=False):
    """Exact credit or an explicitly invited comparison within the normal fact budget."""
    if not rows or not text:
        return []
    if not exact:
        text = re.sub(r"^(?:(?:did you find|have you found) anything (?:about|on)|"
                      r"(?:please |can you )?look up) ", "", text, flags=re.I)
    if intent(text):
        matches = [row for row, fact in named(rows, text) if fact.supports(text)]
        return matches if len(matches) == 1 else []
    if exact:
        return []
    items = list(named(rows, text))
    if limit >= 2 and re.search(
            r"\b(common|both|connect\w*|link\w*|similar\w*|compare|share\w*|same|related)\b",
            text, re.I):
        seen = {}
        for row, fact in items:
            key = fact.property_id, fact.target_id
            if key in seen and seen[key][1].subject_id != fact.subject_id:
                return [seen[key][0], row]
            seen[key] = row, fact
        if len(items) == 2:
            (_, first), (_, second) = items
            if (first.subject_id != second.subject_id and first.property_id == second.property_id
                    and first.target.casefold() == second.target.casefold()):
                return [row for row, _ in items]
    if len(items) == 1 and re.search(
            r"\b(heard|listen\w*|sound\w*|seen|watched|like|enjoy\w*|read|know about|favou?rite)\b",
            text, re.I):
        return [items[0][0]]
    return []


class CatalogueGrounding(str):
    """Keep the identity comparison with the rendered block until turn planning."""

    def __new__(cls, block, distinct_ids=False):
        instance = super().__new__(cls, block)
        instance.distinct_ids = distinct_ids
        return instance


def grounding(scored, bullets):
    header = (
        "Public knowledge relevant to the question. Use what fits, preserving scope, source "
        "and date. Check thin or changing details before relying on them."
    )
    facts = [(row.metadata or {})["public_relation"] for _, row in scored
             if (getattr(row, "metadata", None) or {}).get("public_relation")]
    if not facts:
        return "\n".join([header, *bullets])
    guide = (
        " Your access here is text only. You have the catalogue listing, no audio, images or "
        "contents. Unless you separately remember experiencing the work, answer honestly that "
        "you haven't heard, seen or read it and can't judge that experience. You can have a "
        "reaction to the name or idea. Keep imagined impressions hypothetical."
    )
    distinct = False
    if len(facts) >= 2:
        a, b = facts[:2]
        if a["property_id"] == b["property_id"] and a["target_id"] == b["target_id"]:
            guide += " The shared credit is verified. Resemblance or influence is speculative."
        else:
            distinct = True
            guide += (" Matching names refer to DIFFERENT catalogue IDs. You can't confirm "
                      "that these are the same person or entity. Leave that connection open.")
    return CatalogueGrounding("\n".join([header + guide, *bullets]), distinct)
