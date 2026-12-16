"""Bounded, source-cited applicability, including explicitly named activities."""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from app.core.infra import timephrase
from app.core.concepts.concept_support import memory_revision, revision_hash


SCOPE_PREFIX = "concept.applicability:"
NONCURRENT_SCOPE_STATES = frozenset({"superseded", "outside_validity", "source_changed"})
_CONTEXTS = {
    "learning": re.compile(r"\b(learning|learn|studying|study|tutorial)\b", re.I),
    "troubleshooting": re.compile(
        r"\b(troubleshoot(?:ing)?|debug(?:ging)?|diagnos(?:e|ing))\b",
        re.I,
    ),
    "casual": re.compile(
        r"\b(casual|small[ -]talk|chit[ -]?chat|just chatt?ing|just talk(?:ing)?"
        r"|catching up|hanging out|everyday (?:conversation|discussion)s?"
        r"|(?:relaxed|light.?hearted) (?:chat|conversation|discussion)s?)\b",
        re.I,
    ),
}
_NONASSERTION = re.compile(
    r"\b(role.?play(?:ing)?|hypothetical(?:ly)?|suppos(?:e|ing)|imagin(?:e|ing)"
    r"|pretend(?:ing)?|quoted|quotation|fictional)\b|[\"\u2018\u201c\u201d]"
    r"|(?:^|\s)'[^\n]{4,320}'(?:\s|[.,!?]|$)",
    re.I,
)
_CONDITION = re.compile(r"\b(when|while|during|unless|except|for)\b", re.I)
_TEMPORARY = re.compile(
    r"\b(?:this (?:time|once|occasion)|for (?:now|the time being|this (?:reply|answer|"
    r"session|conversation|one))|just once|temporarily)\b", re.I,
)


def _context_name(name: Any) -> bool:
    return (isinstance(name, str) and bool(re.fullmatch(r"[a-z][a-z0-9 -]{1,59}", name))
            and name not in {"all", "always", "everything", "anything", "any context", "unknown"})


def context_names(text: str, *, names=()) -> set[str]:
    if _NONASSERTION.search(text or ""):
        return set()
    found = {name for name, pattern in _CONTEXTS.items() if pattern.search(text or "")}
    for name in names:
        if _context_name(name) and re.search(r"\b" + re.escape(name) + r"\b", text or "", re.I):
            found.add(name)
    return found


def asserted_style_source(memory: Any) -> bool:
    content = str(getattr(memory, "content", "") or "")
    if not _NONASSERTION.search(content):
        return True
    # Only the collector's own attribution can be transparent. The receipt must
    # reproduce the entire original turn, including any framing by the speaker.
    receipt = reported_preference_receipt(memory)
    if not receipt or len(receipt["sources"]) != 1:
        return False
    admission = memory.metadata["admission"]
    name = admission.get("subject_name")
    source = receipt["sources"][0]
    quote = source["quote"]
    session = source.get("session_id")
    return bool(
        admission.get("writer") == "extractor" and isinstance(name, str) and name.strip()
        and content == f"{name} said, “{quote}”"
        and session and session == getattr(memory, "source_session", None)
        and source["message_id"] == getattr(memory, "source_message_id", None)
        and source.get("revision") == revision_hash(["user", quote, session])
        and not _NONASSERTION.search(quote)
        and re.fullmatch(
            r"(?:(?:when|while|during|for) [\w ’'-]{2,75},\s*)?"
            r"(?:please |I (?:now )?(?:prefer|like|love|want|need|would like) |I'd like )"
            r"[^.!?;\n]+[.!]?", quote, re.I,
        )
    )


def reported_preference_receipt(memory: Any) -> dict[str, Any] | None:
    """Find an owned, reported preference receipt from ordinary memory capture."""
    if getattr(memory, "kind", "") != "preference":
        return None
    metadata = getattr(memory, "metadata", None) or {}
    admission = metadata.get("admission")
    fidelity = metadata.get("claim_fidelity")
    if (not isinstance(admission, dict) or admission.get("subject") != "user"
            or not isinstance(fidelity, dict) or fidelity.get("version") != 1
            or fidelity.get("basis") != "reported"):
        return None
    sources = fidelity.get("sources")
    if not isinstance(sources, list) or not 1 <= len(sources) <= 5:
        return None
    if any(not isinstance(source, dict) or source.get("role") != "user"
           or type(source.get("message_id")) is not int or source["message_id"] <= 0
           or not isinstance(source.get("quote"), str) or not source["quote"].strip()
           for source in sources):
        return None
    return fidelity


def reported_preference_current(memory: Any, memories: Any, db: Any, user_id: str) -> bool:
    from app.core.memory.observation_receipts import receipt_sources_current
    from app.core.memory.recall_records import owned
    from app.core.memory.reflective_evidence import eligible

    fidelity = reported_preference_receipt(memory)
    if (fidelity is None or not eligible(memory) or not asserted_style_source(memory)
            or not any(_CONDITION.search(source["quote"]) for source in fidelity["sources"])
            or not receipt_sources_current(fidelity, memories)):
        return False
    session_id = getattr(memory, "source_session", None)
    return all((row := db.get_message_row(source["message_id"])) is not None
               and row.role == "user" and row.session_id == session_id
               and owned(row.session_id, user_id) and asserted_style_source(row)
               and not _TEMPORARY.search(row.content)
               for source in fidelity["sources"])


def style_quote_source(memory: Any, quote: str) -> str:
    """Find the speaker's literal wording even when the stored note is a paraphrase."""
    if not isinstance(quote, str) or not quote:
        return ""
    content = str(getattr(memory, "content", "") or "")
    fidelity = reported_preference_receipt(memory)
    if fidelity is None:
        return content if quote in content else ""
    span = r"(?<!\w)" + re.escape(quote) + r"(?!\w)"
    for source in fidelity["sources"]:
        if re.search(span, source["quote"]):
            return source["quote"]
    # Older scopes cited the note's literal capitalization and whitespace.
    if quote in content:
        span = r"(?<!\w)" + re.escape(" ".join(quote.casefold().split())) + r"(?!\w)"
        if any(re.search(span, " ".join(s["quote"].casefold().split()))
               for s in fidelity["sources"]):
            return content
    return ""


def parse_applicability(value: Any, memories: dict[int, Any]) -> dict[str, Any] | None:
    """Accept exact qualifier spans in offered memories, never invented dates/IDs."""
    if not isinstance(value, dict):
        return None

    def citation(item: Any) -> tuple[Any, str]:
        if not isinstance(item, dict) or type(item.get("memory_id")) is not int:
            raise ValueError("invalid citation")
        memory = memories.get(item["memory_id"])
        quote = item.get("quote")
        if (
            memory is None
            or not isinstance(quote, str)
            or not 4 <= len(quote) <= 160
            or not style_quote_source(memory, quote)
            or not asserted_style_source(memory)
        ):
            raise ValueError("unsupported qualifier")
        return memory, quote

    try:
        result: dict[str, Any] = {"version": 1}
        for field in ("contexts", "exceptions"):
            items = value.get(field, [])
            if not isinstance(items, list) or len(items) > 3:
                return None
            qualifiers = []
            for item in items:
                memory, quote = citation(item)
                name = item.get("name")
                if (not _context_name(name) or name not in context_names(quote, names=[name])
                        or not _CONDITION.search(quote)):
                    return None
                if name not in _CONTEXTS and not re.search(
                    r"\b(?:when|while|during|for|unless|except)\s+(?:during\s+)?"
                    + re.escape(name) + r"\s*(?:[,;:.!?]|$)", quote, re.I,
                ):
                    return None
                content = style_quote_source(memory, quote)
                prefix = content[: content.find(quote)].rstrip()
                negative = bool(
                    re.search(r"\b(unless|except|not|never)\b", quote, re.I)
                    or re.search(r"\b(unless|except|not|never)\s*$", prefix, re.I)
                )
                if negative != (field == "exceptions"):
                    return None
                qualifiers.append(
                    {
                        "name": name,
                        "memory_id": item["memory_id"],
                        "quote": quote,
                        "observed_at": str(getattr(memory, "event_time", None) or ""),
                        "source_recorded_at": str(getattr(memory, "created_at", "") or ""),
                        "source_revision": memory_revision(memory),
                    }
                )
            result[field] = qualifiers
        if not result["contexts"]:
            return None
        validity = value.get("validity")
        if validity is not None:
            memory, quote = citation(validity)
            dates = {}
            for field in ("from", "until"):
                stamp = validity.get(field)
                if stamp is not None:
                    parsed = date.fromisoformat(stamp).isoformat()
                    prefix = r"\b(?:from|since)\s+" if field == "from" else r"\b(?:until|before)\s+"
                    if not re.search(prefix + re.escape(parsed), quote, re.I):
                        return None
                    dates[field] = parsed
            if not dates or dates.get("from", "") >= dates.get("until", "9999-12-31"):
                return None
            result["validity"] = {
                **dates,
                "memory_id": validity["memory_id"],
                "quote": quote,
                "observed_at": str(getattr(memory, "event_time", None) or ""),
                "source_recorded_at": str(getattr(memory, "created_at", "") or ""),
            }
        return result
    except (TypeError, ValueError, AttributeError):
        return None


def scope_key(scope: Any) -> tuple:
    if not isinstance(scope, dict) or scope.get("version") != 1:
        return ()
    try:
        fields = [scope.get("contexts"), scope.get("exceptions", [])]
        if not fields[0] or any(not isinstance(items, list) or len(items) > 3 for items in fields):
            return ()
        if any(
            not isinstance(item, dict) or not _context_name(item.get("name"))
            for items in fields
            for item in items
        ):
            return ()
        validity = scope.get("validity", {})
        if not isinstance(validity, dict):
            return ()
        for field in ("from", "until"):
            if field in validity:
                date.fromisoformat(validity[field])
        return (
            tuple(sorted({item["name"] for item in fields[0]})),
            tuple(sorted({item["name"] for item in fields[1]})),
            validity.get("from"),
            validity.get("until"),
        )
    except (TypeError, ValueError, KeyError):
        return ()


class ApplicabilityLedger:
    def __init__(self, db: Any) -> None:
        self._db = db

    def get(self, concept_id: int) -> dict[str, Any] | None:
        try:
            raw = self._db.kv_get(SCOPE_PREFIX + str(int(concept_id)))
            scope = json.loads(raw) if raw else None
            if not scope_key(scope):
                return None
            return scope
        except (TypeError, ValueError, KeyError, AttributeError):
            return None

    def record(self, concept_id: int, scope: dict[str, Any]) -> None:
        if self.get(concept_id) is None:
            self._db.kv_set(SCOPE_PREFIX + str(int(concept_id)), json.dumps(scope))

    def predecessors(self, concept_id: int) -> list[int]:
        """Find a direct replacement link, retaining a second hit to detect ambiguity."""
        rows = self._db.execute_fetchall(
            "SELECT key FROM kv_meta WHERE key GLOB ? AND "
            "CASE WHEN json_valid(value) THEN json_extract(value, '$.superseded_by') END = ? "
            "LIMIT 2", (SCOPE_PREFIX + "*", concept_id),
        )
        return [int(key[len(SCOPE_PREFIX):]) for (key,) in rows
                if key[len(SCOPE_PREFIX):].isdecimal()]

    def supersede(self, old_id: int, new_id: int, citation: dict[str, Any]) -> None:
        scope = self.get(old_id)
        if scope is not None and not scope.get("superseded_by"):
            successor = self.get(new_id) or {}
            scope.update(
                superseded_by=int(new_id),
                supersession=citation,
                superseded_from=successor.get("validity", {}).get("from"),
                superseded_at=timephrase.utcnow().isoformat(),
            )
            self._db.kv_set(SCOPE_PREFIX + str(int(old_id)), json.dumps(scope))


_SLEEP_PARTING = re.compile(
    r"(?:bedtime|good ?night|say(?:ing)? good ?night|(?:before |go to |going to )?sleep)", re.I)
_RETIRING = re.compile(
    r"(?:^|[.!;,]\s*)(?:(?:well|okay|ok)[, ]+)?(?:good ?night|"
    r"(?:i'm |i am )?(?:off|heading|going) to (?:bed|sleep)|"
    r"i(?:'m| am) (?:falling asleep|nodding off|turning in)|"
    r"(?:my eyes are closing|i can barely keep my eyes open)(?=[.!;,].{0,55}\btomorrow\b))"
    r"(?=[.!;,]|$)", re.I)


def _night_occasion(text: str) -> bool:
    # Only for a known farewell context. Resting, a passing mention or
    # temporary absence does not itself signal a goodbye.
    return bool(_RETIRING.search(text) and not re.search(
        r"\b(?:back (?:soon|in)|be right back|not yet|if|unless|was|said|wrote|"
        r"pretend|joke|example|tomorrow night|last night)\b", text, re.I))


def current_contexts(user_text: str, snapshot: Any = None, *, scope: Any = None) -> set[str]:
    names = [item["name"] for field in ("contexts", "exceptions")
             for item in (scope or {}).get(field, [])] if scope_key(scope) else []
    if re.search(
        r"\b(?:not|stop|done|finished|no longer)\b.*"
        r"\b(?:learning|debugging|troubleshooting)\b",
        user_text or "",
        re.I,
    ):
        return set()
    direct = context_names(user_text, names=names)
    if (scope and scope.get("interaction_sources")
            and not _NONASSERTION.search(user_text or "")):
        from app.core.concepts.interaction_origin import activity_mentioned

        if re.search(r"\b(?:not|stop|done|finished|never|no longer|instead of)\b",
                     user_text or "", re.I):
            return set()
        direct.update(name for name in names if activity_mentioned(name, user_text or ""))
    if scope and scope.get("occasion") and not _NONASSERTION.search(user_text or ""):
        # A learned activity can be phrased in a different order ("the rehearsal
        # is about to start" vs "start of rehearsal"). Require all its content words.
        words = occasion_words(user_text)
        if not re.search(r"\b(?:not|never|no longer|instead of)\b", user_text or "", re.I):
            for name in names:
                anchors = occasion_words(name)
                if _SLEEP_PARTING.fullmatch(name):
                    direct.discard(name)
                    if _night_occasion((user_text or "").replace("’", "'")):
                        direct.add(name)
                elif anchors and anchors <= words:
                    direct.add(name)
    if any(re.search(r"\b(?:not|stop|done|finished|no longer)\b[^.!?]{0,35}\b"
                     + re.escape(name) + r"\b", user_text or "", re.I) for name in names):
        return set()
    if "casual" in direct and re.search(
        r"\b(?:not|stop|done|finished|no longer)\b", user_text or "", re.I,
    ):
        return set()
    if direct or _NONASSERTION.search(user_text or ""):
        return direct
    state = getattr(snapshot, "inferred", None)
    if (
        state is None
        or getattr(state, "status", "") != "active"
        or getattr(snapshot, "inferred_stale", True)
        or not getattr(snapshot, "world_compatible", False)
    ):
        return set()
    return context_names(str(getattr(state, "shared_activity", "") or ""), names=names)


def occasion_words(text):
    from app.core.memory.echo_detector import STOPWORDS

    return {word.removesuffix("ing") if len(word) > 5 and word.endswith("ing")
            else word.removesuffix("s") for word in re.findall(r"[a-z]{3,}", (text or "").lower())
            if word not in STOPWORDS and word not in {
                "before", "after", "during", "while", "together", "each", "every", "going",
            }}


def scope_sources_valid(scope: Any, memories: Any) -> bool:
    """A deleted or edited qualifier cannot keep authorizing a scoped rule."""
    if not scope_key(scope) or memories is None:
        return False
    if "interaction_sources" in scope:
        from app.core.concepts.interaction_origin import sources_current

        if not sources_current(scope, memories):
            return False
    citations = [item for field in ("contexts", "exceptions") for item in scope.get(field, [])]
    if scope.get("validity"):
        citations.append(scope["validity"])
    for citation in citations:
        row = memories.get(citation.get("memory_id"))
        if (row is None or not asserted_style_source(row)
                or not style_quote_source(row, citation.get("quote", ""))
                or (citation.get("source_revision")
                    and citation["source_revision"] != memory_revision(row))):
            return False
        fidelity = reported_preference_receipt(row)
        if fidelity or scope.get("occasion"):
            from app.core.memory.observation_receipts import receipt_sources_current

            evidence = fidelity or (row.metadata or {}).get("moment_evidence")
            if not evidence or not receipt_sources_current(evidence, memories):
                return False
    return True


def applicability_state(scope: Any, contexts: set[str], *, sources_valid: bool = True) -> str:
    if not scope_key(scope):
        return "unknown"
    today = timephrase.now().date().isoformat()
    if scope.get("superseded_by") and (scope.get("superseded_from") or "") <= today:
        return "superseded"
    validity = scope.get("validity", {})
    if validity.get("from", "") > today or validity.get("until", "9999-12-31") <= today:
        return "outside_validity"
    if not sources_valid:
        return "source_changed"
    applies = {item["name"] for item in scope.get("contexts", [])}
    excludes = {item["name"] for item in scope.get("exceptions", [])}
    if scope.get("occasion") and contexts & applies and not contexts & excludes:
        return "matched"
    if len(contexts) != 1:
        return "unknown_context"
    if contexts & excludes:
        return "exception"
    return "matched" if contexts <= applies else "other_context"


def scope_hint(scope: Any) -> str:
    if not scope_key(scope):
        return "applicability unverified; do not apply as a rule"
    names, exceptions, start, end = scope_key(scope)
    hint = "only in " + "/".join(names)
    if exceptions:
        hint += "; except " + "/".join(exceptions)
    if start:
        hint += "; from " + start
    if end:
        hint += "; before " + end
    if scope.get("occasion_example"):
        hint += ". " + scope["occasion_example"]
    if scope.get("interaction_sources"):
        hint += ". Optional format only. Keep examples hypothetical and places generic."
    return hint


def occasion_example(scope, memories):
    """Keep the original direction of an invitation when a short label loses it."""
    for citation in scope["contexts"]:
        row = memories.get(citation["memory_id"])
        if row is None:
            continue
        meta = row.metadata or {}
        for source in (meta.get("moment_evidence") or {}).get("sources", []):
            quote = source.get("quote", "")
            if (source.get("message_id") == meta.get("interaction_feedback_id")
                    and source.get("role") == "user" and 4 <= len(quote) <= 200):
                stamp = timephrase.parse_iso(source.get("source_at"))
                if stamp:
                    return f'On {stamp.astimezone().date()} they told you: “{quote}”'
    return ""
