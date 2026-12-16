"""Built-in tools shipped with Aiko."""
from __future__ import annotations

import json
import logging
from typing import Any

from app.llm.tools.base import ToolError, ToolSchema
from app.core.infra import timephrase


log = logging.getLogger("app.tools.builtins")


# ── get_time ────────────────────────────────────────────────────────────────


class GetTimeTool:
    """Return the current date / time. Call when the user asks "what time
    is it" / "what day is it" / scheduling questions."""

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="get_time",
            description=(
                "Return the current local date and time. Call this whenever "
                "the user asks about the current time, today's date, or the current "
                "day of the week. For the date, "
                "time, or words of a past conversation, use conversation_history."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "timezone": {
                        "type": "string",
                        "description": (
                            "Optional IANA tz name, e.g. 'Europe/Warsaw'. "
                            "Leave empty to use the system local zone."
                        ),
                    },
                },
                "required": [],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        tz_name = (arguments.get("timezone") or "").strip()
        try:
            if tz_name:
                from zoneinfo import ZoneInfo

                now = timephrase.now().astimezone(ZoneInfo(tz_name))
            else:
                now = timephrase.now()
        except Exception as exc:
            raise ToolError(f"unknown timezone {tz_name!r}: {exc}") from exc
        return json.dumps(
            {
                "iso": now.isoformat(),
                "weekday": now.strftime("%A"),
                "human": now.strftime("%A, %B %d %Y at %H:%M %Z").strip(),
            },
            ensure_ascii=False,
        )


# ── recall ──────────────────────────────────────────────────────────────────


class RecallTool:
    """Search Aiko's long-term retrieval substrate (memories + chat history
    + uploaded documents) for snippets relevant to a query.
    """

    def __init__(self, rag_retriever: Any, user_id: str | None = None) -> None:
        self._rag = rag_retriever
        self._user_id = user_id

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="recall",
            description=(
                "Search Aiko's long-term notebook for things she should "
                "remember. Use this when the user asks 'do you remember...', "
                "'what did I say about...', or you need to ground a reply "
                "in something specific the user shared earlier. For the details of an earlier "
                "exchange, including which part of a joke each person imagined, use "
                "conversation_history with its distinctive topic to read both speakers. "
                "For the original versus revised "
                "instruction for an activity, recall_concept can trace the change. "
                "Results retain subjects, source "
                "meaning and recorded/event dates. Relevance score is not confidence. Read "
                "omitted memory text with inspect_memory; never infer its missing qualification. "
                "Unavailable or partial search does not establish absence."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The semantic query to search for.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max number of snippets to return (1-12). Defaults to 6.",
                        "minimum": 1,
                        "maximum": 12,
                    },
                },
                "required": ["query"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        query = (arguments.get("query") or "").strip()
        if not query:
            raise ToolError("recall: 'query' is required and must be non-empty")
        try:
            limit = int(arguments.get("limit", 6))
        except (TypeError, ValueError):
            limit = 6
        limit = max(1, min(12, limit))
        if self._rag is None:
            raise ToolError("recall: retrieval store is not available")
        try:
            packet = getattr(self._rag, "recall_packet", None)
            if callable(packet):
                payload = packet(query, limit=limit, user_id=self._user_id)
            else:
                from app.core.memory.recall_records import pack_hits
                hits = self._rag.retrieve(query)
                payload = pack_hits(hits[:limit])
                payload["status"] = "ok" if payload["hits"] else "no_match"
            if payload.get("status") == "unavailable":
                raise ToolError("recall unavailable; this does not establish missing memories")
        except Exception as exc:
            raise ToolError(f"recall failed: {exc}") from exc
        return json.dumps(payload, ensure_ascii=False)


# ── recall_topic ─────────────────────────────────────────────────────────────


class RecallTopicTool:
    """Browse everything Aiko knows about one coherent topic / theme.

    Where :class:`RecallTool` does a global semantic search for the few
    closest snippets, this tool (F10d cluster-scoped recall) matches the
    query to a whole **topic cluster** of the memory graph and returns that
    cluster's members. It answers "what do I actually know about X?" by
    enumerating one theme rather than the single best line — use it when the
    user asks Aiko to gather / summarise / list what she remembers about a
    subject, not for a one-off "did I mention Y?" lookup.
    """

    def __init__(self, rag_retriever: Any, user_id: str | None = None) -> None:
        self._rag = rag_retriever
        self._user_id = user_id

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="recall_topic",
            description=(
                "Browse a bounded page of Aiko's notes in one matching topic cluster "
                "(a whole cluster of related notes), not just the single "
                "closest line. Use this when the user asks her to round up / "
                "summarise / go over what she knows about a subject (e.g. "
                "'what do you remember about my job?', 'tell me everything "
                "you know about my trip'). Results retain subjects, dates and source meaning. "
                "Check coverage, withheld and alternatives; one cluster is not all knowledge. "
                "Follow next_offset with offset and the same query, filters and revision. "
                "Use include_historical only to inspect withdrawn/changed notes as history. "
                "Read omitted text with inspect_memory before relying on its meaning."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "The topic / theme to gather notes about.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max number of notes to return (1-15). Defaults to 8.",
                        "minimum": 1,
                        "maximum": 15,
                    },
                    "offset": {"type": "integer", "minimum": 0, "maximum": 2000},
                    "revision": {"type": "string", "maxLength": 128},
                    "cluster_id": {"type": "integer", "minimum": 1},
                    "include_historical": {"type": "boolean"},
                },
                "required": ["topic"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        topic = (arguments.get("topic") or "").strip()
        if not topic:
            raise ToolError("recall_topic: 'topic' is required and must be non-empty")
        try:
            limit = int(arguments.get("limit", 8))
        except (TypeError, ValueError):
            limit = 8
        limit = max(1, min(15, limit))
        if self._rag is None or not hasattr(self._rag, "recall_topic"):
            raise ToolError("recall_topic: retrieval store is not available")
        try:
            page = getattr(self._rag, "recall_topic_page", None)
            if callable(page):
                payload = page(topic, limit=limit, user_id=self._user_id, **{
                    key: arguments[key] for key in (
                        "offset", "revision", "cluster_id", "include_historical",
                    ) if key in arguments})
            else:
                from app.core.memory.recall_records import pack_hits
                if set(arguments) & {"offset", "revision", "cluster_id", "include_historical"}:
                    raise ToolError("This topic adapter does not support scoped/paged reads")
                label, hits = self._rag.recall_topic(topic, limit=limit)
                payload = pack_hits(hits)
                payload.update(topic_label=label, coverage="untracked_legacy_adapter",
                               total=None, status="ok" if hits else "no_match")
        except Exception as exc:
            raise ToolError(f"recall_topic failed: {exc}") from exc
        return json.dumps(payload, ensure_ascii=False)


# ── recall_concept ───────────────────────────────────────────────────────────


class RecallConceptTool:
    """Look up one higher-order thing Aiko has come to understand -- about
    the user *or* about herself -- bundled with the evidence behind it.

    Where :class:`RecallTopicTool` gathers the raw notes in a topic
    cluster, this L5 tool pulls up a *concept* -- an abstraction Aiko has
    synthesised across many clusters/memories (e.g. "enjoys understanding
    systems", or her own "I tend to deflect with teasing when I feel
    exposed") -- together with its confidence, the memories that support
    it, and the topic areas it draws on, all in one call. It searches
    across subjects, so it answers both "what have you figured out about
    me?" and self-directed "what are you like? / what do you value? / have
    you changed?" questions; the returned bundle says whose concept it is.
    Not for a raw fact lookup. Set ``all_evidence`` when the full
    supporting set is wanted rather than a few representative notes.
    """

    def __init__(self, rag_retriever: Any, user_id: str | None = None) -> None:
        self._rag = rag_retriever
        self._user_id = user_id

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="recall_concept",
            description=(
                "For 'how did I ask you to ...' or 'what did I originally ask you to do', "
                "prefer this over raw recall. Look up the activity by name. "
                "Recall what the user originally wanted or later changed for an activity, "
                "with the two source messages when linked. Also explain WHY Aiko "
                "thinks/feels/believes something -- pull up "
                "one higher-order concept she has formed (a trait, value, or "
                "pattern) together with its interpretation ('rationale'), the "
                "memories that support it, the topic areas it spans, AND the "
                "source IDs, revisions, source authority, uncertainty and related "
                "concepts (tensions, "
                "concepts it generalises), all in one call. Reach for this "
                "whenever: the user asks *why* she thinks/feels/believes "
                "something about them or herself; asks her to explain or "
                "justify an impression or characterization; asks 'what am I "
                "like / what do you value / have we changed?'; or she is "
                "about to assert a characterization and wants the grounding "
                "first. It is the tool for 'explain your thinking', not just "
                "fact lookup -- prefer it over recall / recall_topic when the "
                "question is about a settled understanding or self-image "
                "rather than a one-off fact. Works for concepts about the "
                "USER and about HERSELF; the result says whose it is. Set "
                "'all_evidence' true for a wider bounded sample (at most 16 sources), "
                "not unlimited coverage. Use subject to disambiguate whose understanding, "
                "or concept_id returned by a read for exact inspection (including historical "
                "status). For how the user asked you to handle a recurring activity, look up "
                "that activity. A linked earlier request is historical; if its source is "
                "unavailable, leave its wording open. "
                "Applicability states superseded, outside_validity, and source_changed "
                "identify historical or unavailable guidance. An unknown_context scope remains "
                "conditional. Open omitted evidence with inspect_memory; uncertainty still applies."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "What to look up a concept about -- about the "
                            "user (e.g. 'how I approach problems', 'my "
                            "values') or about Aiko herself (e.g. 'what I'm "
                            "like', 'what I value', 'how I've changed')."
                        ),
                    },
                    "concept_id": {"type": "integer", "minimum": 1},
                    "subject": {"type": "string", "enum": ["user", "aiko", "relationship",
                                                               "world"]},
                    "limit": {
                        "type": "integer",
                        "description": (
                            "Max supporting notes to return (1-15). "
                            "Defaults to 8. Ignored when all_evidence is set."
                        ),
                        "minimum": 1,
                        "maximum": 15,
                    },
                    "all_evidence": {
                        "type": "boolean",
                        "description": (
                            "Widen the bounded sample to at most 16 sources. Defaults to false."
                        ),
                    },
                },
                "anyOf": [{"required": ["query"]}, {"required": ["concept_id"]}],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        query = (arguments.get("query") or "").strip()
        if not query and "concept_id" not in arguments:
            raise ToolError(
                "recall_concept: 'query' is required and must be non-empty"
            )
        try:
            limit = int(arguments.get("limit", 8))
        except (TypeError, ValueError):
            limit = 8
        limit = max(1, min(15, limit))
        all_evidence = bool(arguments.get("all_evidence", False))
        if self._rag is None or not hasattr(self._rag, "recall_concept"):
            raise ToolError("recall_concept: retrieval store is not available")
        try:
            packet = getattr(self._rag, "recall_concept_packet", None)
            options = {key: arguments[key] for key in ("subject", "concept_id") if key in arguments}
            if callable(packet):
                bundle = packet(query, limit=limit, all_evidence=all_evidence,
                                user_id=self._user_id, **options)
            else:
                bundle = self._rag.recall_concept(
                    query, limit=limit, all_evidence=all_evidence, **options)
        except Exception as exc:
            raise ToolError(f"recall_concept failed: {exc}") from exc
        if not bundle or bundle.get("status") == "no_match":
            bundle = {**(bundle or {"concept": None}), "note": (
                "No matching concept. For what the user said or asked for, use recall "
                "with the activity as your query to search their original messages."
            )}
        return json.dumps(bundle, ensure_ascii=False)


class RecallSelfHistoryTool:
    """L19: walk Aiko's own history as an arc rather than a lookup.

    :class:`RecallConceptTool` answers "what do you think about X" for one
    belief. This answers the different question "have you changed?" -- it
    returns eras of classified change (born / flipped / faded / revived /
    settled) across everything she has believed, including what she no
    longer holds, because a dropped belief is the part of the story that
    answers "what were you like before".

    The grounding is structural, not instructed: the payload carries the
    concept and learning-event ids behind every line, and a sparse trail
    comes back as ``thin_record`` so she says she has no record instead of
    inventing a past. That flag is the whole reason this is a tool rather
    than a prompt block.
    """

    def __init__(self, history_provider: Any, record_provider: Any = None) -> None:
        self._provider = history_provider
        self._record_provider = record_provider

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="recall_self_history",
            description=(
                "Look up how Aiko's understanding has ACTUALLY changed over "
                "time, as a timeline of eras rather than a single belief. "
                "Reach for this when the question is about change or the "
                "past rather than the present: 'have you changed?', 'what "
                "were you like before?', 'did you always think that?', 'do "
                "you remember when you used to...?', 'how long have you "
                "felt this way?', or when she wants to say something like "
                "'I used to think X' and needs to check whether she "
                "actually did. Prefer recall_concept instead when the "
                "question is about what she thinks NOW and why. Returns "
                "eras, each listing beliefs that were newly formed, "
                "replaced by a better reading, faded away, came back, or "
                "have simply been held all along -- with the reason "
                "recorded at the time. Synchronous and fast. IMPORTANT: if "
                "'thin_record' is true, say the record of changing beliefs is sparse. "
                "An unfiltered Aiko timeline can also include choice_history with a bounded "
                "finding about recent activity choices and the supporting trace IDs. Describe only "
                "the observed finding. A pursuit carries its active concept and supporting "
                "memory IDs. Use expressed_reason only for a reason she actually voiced. "
                "A missing finding leaves those choices unknown. Relationship is a distinct "
                "subject. mode=diary lists historical change-log entry IDs; diary_entry opens "
                "a paragraph and its period/event links; learning_event opens an exact change. "
                "These are changes in understanding, separate from subjective read_diary entries "
                "and not proof the user changed. query is a literal substring filter; concept_id "
                "focuses an existing concept. Follow next_offset with content_offset and revision "
                "for long JSON fragments. No LLM calls or writes."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "subject": {
                        "type": "string",
                        "description": (
                            "Whose history to walk: 'aiko' for her own "
                            "(the usual case -- 'have you changed?'), or "
                            "'user' for how her read on them has evolved "
                            "('how has your picture of me changed?'). "
                            "Defaults to 'aiko'."
                        ),
                        "enum": ["aiko", "user", "relationship", "world"],
                    },
                    "mode": {"type": "string", "enum": [
                        "timeline", "diary", "diary_entry", "learning_event",
                    ]},
                    "query": {"type": "string", "maxLength": 200},
                    "concept_id": {"type": "integer", "minimum": 1},
                    "entry_id": {"type": "integer", "minimum": 1},
                    "event_id": {"type": "integer", "minimum": 1},
                    "before_id": {"type": "integer", "minimum": 1},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                    "content_offset": {"type": "integer", "minimum": 0},
                    "revision": {"type": "string", "maxLength": 128},
                    "eras": {
                        "type": "integer",
                        "description": (
                            "How many time periods to return, most recent "
                            "kept (1-12). Defaults to 6."
                        ),
                        "minimum": 1,
                        "maximum": 12,
                    },
                },
                "required": [],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        mode = arguments.get("mode", "timeline")
        if mode == "timeline" and "limit" in arguments and "eras" not in arguments:
            arguments = dict(arguments)
            arguments["eras"] = arguments.pop("limit")
        allowed = {
            "timeline": {"subject", "eras", "query", "concept_id"},
            "diary": {"subject", "query", "concept_id", "limit", "before_id"},
            "diary_entry": {"entry_id", "content_offset", "revision"},
            "learning_event": {"event_id", "content_offset", "revision"},
        }
        if mode not in allowed or set(arguments) - (allowed[mode] | {"mode"}):
            raise ToolError("recall_self_history: unsupported mode/argument combination")
        if mode in {"diary_entry", "learning_event"} and (
            "entry_id" if mode == "diary_entry" else "event_id"
        ) not in arguments:
            raise ToolError("recall_self_history: exact entry/event ID is required")
        if self._record_provider is not None:
            try:
                return json.dumps(self._record_provider(**arguments), ensure_ascii=False)
            except Exception as exc:
                raise ToolError(f"recall_self_history unavailable: {exc}") from exc
        if mode != "timeline":
            raise ToolError("recall_self_history: recorded change inspection is unavailable")
        if "query" in arguments or "concept_id" in arguments:
            raise ToolError("recall_self_history: focused history inspection is unavailable")
        subject = str(arguments.get("subject") or "aiko").strip().lower()
        if subject not in ("aiko", "user", "relationship", "world"):
            subject = "aiko"
        try:
            eras = int(arguments.get("eras", 6))
        except (TypeError, ValueError):
            eras = 6
        eras = max(1, min(12, eras))
        if self._provider is None:
            raise ToolError(
                "recall_self_history: the concept history is not available"
            )
        try:
            payload = self._provider(subject=subject, max_eras=eras)
        except Exception as exc:
            raise ToolError(f"recall_self_history failed: {exc}") from exc
        if not payload:
            return json.dumps(
                {"thin_record": True, "note": "no recorded history"},
                ensure_ascii=False,
            )
        return json.dumps(payload, ensure_ascii=False)


class RecallHypothesesTool:
    """L30 Phase B: let Aiko look at what she is actually unsure about.

    The surfacing lane can hold up one or two open questions per turn,
    which is right for a conversation and useless for the question the
    user eventually asks outright — "what are you still not sure about
    with me?", "what do you *wonder* about?". Two bullets in a prompt
    cannot answer that, and without a way to look she would either
    confabulate a plausible-sounding list or deny having any.

    Deliberately returns both origins with the distinction *stated*
    (``origin: "invented"`` versus ``"grounded"``), because they are not
    interchangeable: one is a belief she derived and has not confirmed,
    the other she made up. Collapsing them would let her present an
    invention as something she noticed, which is the one failure the
    separate table exists to prevent.
    """

    def __init__(self, hypotheses_provider: Any) -> None:
        self._provider = hypotheses_provider

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="recall_hypotheses",
            description=(
                "Look up what Aiko is genuinely UNSURE about -- her open "
                "guesses, both the hunches she picked up from things she "
                "noticed and the ones she simply invented and has never "
                "checked. Reach for this when asked what she wonders "
                "about, what she is unsure of, what she still doesn't "
                "know, whether she has questions, or when she wants to "
                "say 'there is something I've been wondering' and needs "
                "to check what she actually has. Prefer recall_concept "
                "for what she BELIEVES and recall_self_history for how a "
                "belief CHANGED; this is only for what is still open. "
                "Returns statements with a credence (how likely she "
                "thinks each is), how many times each has been "
                "confirmed, and crucially an 'origin': 'invented' means "
                "she made it up with nothing behind it and must say so "
                "if she raises it, 'grounded' means it came from things "
                "she noticed. Synchronous and fast. IMPORTANT: an empty "
                "list means she has no open guesses right now and must "
                "say that plainly rather than inventing some."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "subject": {
                        "type": "string",
                        "description": (
                            "Narrow to guesses about one thing: 'user', "
                            "'aiko' (herself), 'relationship' (the two of "
                            "them), or 'world' (how something works). "
                            "Omit for all of them."
                        ),
                        "enum": ["user", "aiko", "relationship", "world"],
                    },
                    "kind": {
                        "type": "string",
                        "description": (
                            "Narrow to one belief kind (identity, value, "
                            "affective, taste, ritual, boundary, ...). "
                            "Omit for all kinds."
                        ),
                    },
                    "origin": {
                        "type": "string",
                        "description": (
                            "'invented' for pure speculation only, "
                            "'grounded' for guesses that came from "
                            "something she noticed. Omit for both."
                        ),
                        "enum": ["invented", "grounded"],
                    },
                    "limit": {
                        "type": "integer",
                        "description": (
                            "How many to return, most recent first "
                            "(1-25). Defaults to 10."
                        ),
                        "minimum": 1,
                        "maximum": 25,
                    },
                },
                "required": [],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        if self._provider is None:
            raise ToolError(
                "recall_hypotheses: the hypothesis layer is not available"
            )
        subject = _opt_str(arguments.get("subject"))
        if subject not in (None, "user", "aiko", "relationship", "world"):
            subject = None
        origin = _opt_str(arguments.get("origin"))
        if origin not in (None, "invented", "grounded"):
            origin = None
        try:
            limit = int(arguments.get("limit", 10))
        except (TypeError, ValueError):
            limit = 10
        try:
            payload = self._provider(
                subject=subject,
                kind=_opt_str(arguments.get("kind")),
                origin=origin,
                limit=max(1, min(25, limit)),
            )
        except Exception as exc:
            raise ToolError(f"recall_hypotheses failed: {exc}") from exc
        return json.dumps(payload or {"hypotheses": []}, ensure_ascii=False)


def _opt_str(value: Any) -> str | None:
    text = str(value or "").strip().lower()
    return text or None


# ── web_search ──────────────────────────────────────────────────────────────


_WEB_SEARCH_SNIPPET_CAP = 600


class WebSearchTool:
    """Web search wrapper used by the background workers.

    Delegates the actual lookup to a pluggable
    :class:`app.llm.search.providers.SearchProvider` (DuckDuckGo by
    default, LangSearch when configured), then re-shapes the hits into
    the ``{"results": [{title, url, snippet}]}`` JSON the F1 / G3 / F9
    workers parse. The snippet cap is generous (600 chars) so a
    LangSearch long-text summary survives to the worker, which applies
    its own tighter cap.
    """

    def __init__(self, provider: "Any | None" = None, *, user_names_provider=None,
                 assistant_name_provider=None) -> None:
        self._user_names_provider = user_names_provider
        self._assistant_name_provider = assistant_name_provider
        # Provider is injected by SessionController; default to the
        # keyless DuckDuckGo backend so a bare ``WebSearchTool()`` (and
        # any test) keeps working. Construction never raises — a missing
        # ``duckduckgo-search`` dependency surfaces at search time.
        if provider is None:
            from app.llm.search.providers import DuckDuckGoProvider

            provider = DuckDuckGoProvider()
        self._provider = provider

    def set_provider(self, provider: "Any") -> None:
        """Swap the backend live (used by ``reconfigure_search``)."""
        self._provider = provider

    def schema(self) -> ToolSchema:
        return ToolSchema(
            name="web_search",
            description=(
                "Search the public web (DuckDuckGo). Use this for current "
                "events, news, prices, recently released software, sports "
                "scores, and other facts that change after your training "
                "cutoff. Don't use it for things you can answer from "
                "general knowledge or from Aiko's notebook."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The search query.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Max number of results to return (1-8). Defaults to 5.",
                        "minimum": 1,
                        "maximum": 8,
                    },
                },
                "required": ["query"],
            },
        )

    def run(self, arguments: dict[str, Any]) -> str:
        query = (arguments.get("query") or "").strip()
        if not query:
            raise ToolError("web_search: 'query' is required")
        from app.core.memory.fact_check_privacy import public_tool_query

        query = public_tool_query(query, self._user_names_provider, self._assistant_name_provider)
        if not query:
            raise ToolError("web_search: privacy filter requires a standalone public question")
        try:
            limit = int(arguments.get("max_results", 5))
        except (TypeError, ValueError):
            limit = 5
        limit = max(1, min(8, limit))
        try:
            from app.llm.search.wikidata import public_hits, statement_field

            hits = public_hits(self._provider, query, limit)
        except Exception as exc:
            raise ToolError(f"web_search failed: {exc}") from exc
        if not hits:
            return json.dumps({"results": [], "note": "no results"})
        results = []
        for r in hits:
            results.append({
                "title": str(getattr(r, "title", "") or "")[:160],
                "url": str(getattr(r, "url", "") or ""),
                "snippet": str(getattr(r, "snippet", "") or "")[
                    :_WEB_SEARCH_SNIPPET_CAP
                ],
                **statement_field(r),
            })
        return json.dumps({"results": results}, ensure_ascii=False)
