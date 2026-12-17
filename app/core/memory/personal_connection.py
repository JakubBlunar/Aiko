"""A prior statement can matter to new information without explaining it."""
import logging
import re

from app.core.infra import timephrase
from app.core.memory.observation_receipts import receipt_sources_current
from app.core.memory.promise_evidence import source_revision
from app.core.memory.recall_records import source_state
from app.llm.embedder import cosine_similarity

log = logging.getLogger("app.personal_connection")

# A relationship inferred solely from wording needs stronger evidence than
# retrieval for a direct question. Never soften the configured retrieval floor.
_SEMANTIC_MIN = .66
_MIN_LEAD = .04
_KINDS = {"self", "preference", "fact", "promise", "self_tagged"}

_UPDATE = re.compile(
    r"\b(?:I(?:'ve| have| just)? (?:made|got|found|bought|brought|built|added|finished|"
    r"changed|fixed|sent|installed|enabled|upgraded|rebuilt|redid|gave|ordered|moved|"
    r"picked up|put together|set up)|it['’]s now possible to|you['’]ve now got|"
    r"you (?:can (?:now|finally)|(?:now|finally) (?:can|have))|"
    r"(?:is|are) (?:now |finally )?(?:available|ready|working|open)|"
    r"your (?:new|gift|present)|here(?:'s| is) (?:your|a)|"
    r"(?:changed|different|new) (?:in|about|at)|(?:was|has been) (?:added|changed|redone))\b",
    re.I,
)
_PASS = re.compile(
    r"\b(?:anyway|moving on|never mind|hypothetically|imagine|if|instead|not|never|"
    r"what if|for (?:my|him|her|them|a friend)|don['’]t|didn['’]t|can['’]t|"
    r"no longer|unless|maybe|suppose|pretend|might|could|thinking of)\b", re.I,
)
_DIRECT = re.compile(
    r"^I(?: (?:really |always |just )?(?:want(?:ed)?|wish(?:ed)?|hope[ds]?|prefer(?:red)?|"
    r"loved?|liked?|plan(?:ned)? to|intend(?:ed)? to|promised?|will|would love|"
    r"would like|mean[t]? to)|['’](?:d (?:like|love)|ll|ve always wanted))\b", re.I,
)
_EXCLUDE = re.compile(
    r'\b(?:no longer|not|never|maybe|except|unless|but|actually|if|pretend|imagine|'
    r"don['’]t|won['’]t)\b|[?\n\"“”]|\[\[|[.!]\s+\S", re.I,
)
_COMMON = set("""
aiko your yours about above after always another apartment around available been before built
bought brought changed different finally finished first found from gave gift have here home hope
into just kitchen like love made more moved much open over plan prefer present promise ready
really room sent some something still that them then there these they thing this those want
wanted what when where which will wish with working would
""".split())


def _words(text):
    return {w.removesuffix("s") for w in re.findall("[a-z]{4,}", text.casefold())
            if w not in _COMMON and w.removesuffix("s") not in _COMMON}


def _anchors(host, text):
    if not _UPDATE.search(text) or _PASS.search(text):
        return []
    choices = [_words(text)]
    world = getattr(host, "_world_store", None)
    if world and re.search(r"\b(?:apartment|appartment|home|room|kitchen|place|flat)\b", text,
                           re.I):
        from app.core.world.home_awareness import changes, discoveries, overview
        from app.core.world.scene import ORIGIN_BUILTIN

        scene = world.current_scene()
        if not scene or scene.origin == ORIGIN_BUILTIN:
            items = world._visible_items()
            seen = discoveries(items, text)
            if not seen and overview(items, text):
                seen = sorted((e for e in changes(items) if e.noticed),
                              key=lambda e: e.noticed, reverse=True)[:2]
            # Do not combine one word from each of two unrelated discoveries.
            choices.extend(_words(e.detail) for e in seen)
    return [words for words in choices if len(words) >= 2]


def statement(memory, store, db, owner):
    """Check again when formatting. Never quote a surviving fragment of a correction."""
    if (not memory or not owner or not db or not memory.source_message_id
            or memory.tier == "archive" or not (memory.source_session or "").startswith(owner + ":")
            or memory.kind not in _KINDS):
        return None
    meta = memory.metadata or {}
    if (meta.get("memory_origin") or {}).get("mode") in {"hypothetical", "interpretation"}:
        return None
    row = db.get_message_row(memory.source_message_id)
    if (not row or row.session_id != memory.source_session or row.role not in {"user", "assistant"}
            or len(row.content) > 220 or not _DIRECT.search(row.content)
            or _EXCLUDE.search(row.content)):
        return None
    state = source_state(memory, store, db, owner)
    if memory.kind == "promise":
        source = meta.get("commitment_source") or {}
        if (state not in {"untracked", "receipts_present"} or meta.get("promise_status") != "open"
                or meta.get("promise_who") != row.role or source.get("message_id") != row.id
                or meta.get("source_scope") != "validated_message_quote"
                or meta.get("source_quote") != row.content
                or source.get("revision") != source_revision(dict(
                    role=row.role, content=row.content, created_at=row.created_at))):
            return None
    else:
        admission = meta.get("admission") or {}
        receipt = meta.get("claim_fidelity")
        if (state != "receipts_present" or admission.get("subject") != row.role
                or admission.get("source_message_ids") != [row.id] or not receipt
                or not receipt_sources_current(receipt, store)
                or not any(c.get("message_id") == row.id and c.get("quote") == row.content
                           for c in receipt["sources"])):
            return None
    return row


def _semantic(host, memories, text, embedding, floor):
    """Only compare the actual news. Prior turns can dominate the joint RAG vector."""
    if not memories or len(text) > 400 or len(_words(text)) < 2:
        return []
    if embedding is None:
        embedder = getattr(host, "_embedder", None)
        if embedder is None:
            return []
        try:
            # Same input and shared cache/in-flight request as MessageIndexer.
            embedding = embedder.embed(text)
        except Exception:
            log.debug("current message embedding unavailable", exc_info=True)
            return []
    scored = [(cosine_similarity(embedding, m.embedding), m) for m in memories]
    ranked = sorted(((s, m) for s, m in scored if floor - _MIN_LEAD <= s <= 1.001),
                    key=lambda pair: pair[0], reverse=True)
    return ranked if ranked and ranked[0][0] >= floor else []


def connect(host, rag, text, session_key, hits, *, embedding=None):
    """Consider existing neighbors and a bounded recent window on relevant turns only."""
    owner = getattr(host, "_user_id", None)
    store = getattr(host, "_memory_store", None)
    if (not owner or not store or not (session_key or "").startswith(owner + ":")
            or session_key.endswith(":noremember")):
        return hits
    choices = _anchors(host, text)
    if not choices:
        return hits
    pool = {m.id: m for m in store.list_recent(limit=128, pinned_first=False)}
    for hit in hits:
        if hit.source == "memory" and (memory := store.get(int(hit.record.id))):
            pool[memory.id] = memory

    def strength(value):
        words = _words(value)
        return max(len(words & anchors) for anchors in choices)

    eligible = [m for m in pool.values() if m.source_session != session_key
                and (m.source_session or "").startswith(owner + ":")
                and not m.source_session.endswith(":noremember")
                and m.kind in _KINDS and m.tier != "archive" and m.source_message_id
                and m.metadata and (m.metadata.get("claim_fidelity")
                                    or m.metadata.get("commitment_source"))]
    direct = sorted(((s, m) for m in eligible if (s := strength(m.content)) >= 2),
                    key=lambda pair: pair[0], reverse=True)
    settings = getattr(host, "_memory_settings", None)
    floor = max(_SEMANTIC_MIN, getattr(settings, "score_threshold", 0))
    candidates = direct or _semantic(host, eligible, text, embedding, floor)
    verified = {}
    for score, memory in candidates[:6]:
        row = statement(memory, store, host._chat_db, owner)
        if not row:
            continue
        if direct:
            score = min(score, strength(row.content))
            if score < 2:
                continue
        verified.setdefault(row.id, (score, memory, row))
    if not verified:
        return hits
    ordered = sorted(verified.values(), key=lambda entry: entry[0], reverse=True)
    score, memory, row = ordered[0]
    if not direct and score < floor:
        return hits
    # Leave ordinary retrieval intact on a tie. Neither insertion order nor a
    # tiny vector lead should decide which personal connection matters.
    if len(ordered) > 1 and score - ordered[1][0] < _MIN_LEAD:
        return hits
    hit = rag._memory_to_hit(memory, score=min(score, .82))
    hit.connection_owner = owner
    return [hit, *(other for other in hits if not (
        other.source == "memory" and other.record.id == hit.record.id
        or other.source == "message" and other.record.message_id == row.id
    ))]


def render(hit, store, db, name, now):
    memory = store.get(int(hit.record.id))
    if not memory or memory.content != hit.record.content:
        return ""
    row = statement(memory, store, db, hit.connection_owner)
    if row:
        who = "Aiko (you)" if row.role == "assistant" else name
        age = timephrase.humanize_past(row.created_at, now)
        if memory.kind == "promise":
            limit = ("Earlier commitment only. It remains open. Similar news doesn't "
                     "identify who did it, who it's for or whether this is the same one.")
        else:
            limit = ("Only this speaker expressed that. A similarity can matter to you "
                     "even when it's a coincidence. The other person's intent is separate.")
        return f'- Possible personal connection. {who} said {age}, “{row.content}” {limit}'
    return ""
