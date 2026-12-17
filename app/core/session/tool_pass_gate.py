"""P14 — heuristic gate in front of the forced tool-decision pass.

``TurnRunner._maybe_run_tool_pass`` costs a full non-streaming
``chat_with_tools`` round-trip on *every* turn when any tools are
registered, even though the most common outcome on banter turns is the
model picking the ``respond_directly`` escape tool — i.e. we paid an
LLM call to learn there was nothing to do. This module decides, with a
pure embedding-free heuristic, whether the pass needs to run at all.

Design contract (conservative by construction):

* A *false positive* (gate says run, pass picks ``respond_directly``)
  costs exactly the status quo — nothing regresses.
* A *false negative* (gate says skip, the user actually wanted a tool)
  is the real risk, so every ambiguity resolves toward **run**:
  continuity signals (finished-task block, active tasks, the previous
  turn dispatched a tool), an armed force flag or an unrecognised tool
  all keep the pass available. After a confirmed room change alone, use
  text signals to distinguish a fresh request from an optional follow-up.
  A closing act can end continuity but never overrides pending or forced work.
* Signal patterns are *per tool family* and only consulted for families
  that actually have registered tools this turn — disabling
  ``tools.world`` in config deactivates the room/garden patterns.

The gate is intentionally generous with its regexes: matching a chatty
sentence that merely *sounds* tool-shaped only re-runs today's
behaviour. The win comes from the large share of turns with no
tool-shaped token at all.

Escalation ladder (documented in ``backlog/personality/shipped.md``):
if real-world tool recall regresses, the next levers are option D
(route the decision pass to ``routes.worker_default``) and option B
(speculative parallel stream) — NOT loosening this gate further.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable

from app.core.conversation.lookup_request import asks_for_lookup
from app.core.conversation.turn_shape import brief_reply_kind

log = logging.getLogger("app.core.session.tool_pass_gate")


_FAREWELL = re.compile(
    r"(?:bye(?: bye)?|goodbye|good night|see you(?: later| soon| tomorrow)?|"
    r"(?:(?:give me|say)\s+)?a\s+(?:(?:warm|very|short|brief)[, ]+)*goodbye"
    r"(?:,?\s+please)?)[.!]*",
    re.IGNORECASE,
)


def _closes_tool_followup(user_text: str) -> bool:
    """Require a whole closing act, not a thank-you embedded in a new request."""
    text = (user_text or "").replace("\u2019", "'").strip()
    if brief_reply_kind(text) in {"completion", "acknowledgement"}:
        return True
    if _FAREWELL.fullmatch(text):
        return True
    # A completion followed only by a request to say goodbye still closes the
    # old lookup. A substantive follow-up in either clause fails these reads.
    completion, separator, farewell = text.partition(". ")
    return bool(
        separator
        and brief_reply_kind(completion) == "completion"
        and _FAREWELL.fullmatch(farewell)
    )


@dataclass(frozen=True, slots=True)
class GateContext:
    """Per-turn continuity signals the gate must respect.

    ``finished_task_block`` — the assembled system prompt carries a
    finished-task cue (the pass must run so today's ``tool_choice="auto"``
    relaxation path stays intact).
    ``last_turn_dispatched_tool`` — the previous turn dispatched at least
    one real tool; follow-ups like "and the other folder?" carry no
    tool-shaped token of their own. An explicit closing act ends this signal;
    pending tasks and forced passes still win over a goodbye.
    ``tasks_active`` — at least one task is ``running`` /
    ``awaiting_input`` / ``paused``; the user's message may be the answer
    a pending ``answer_file_task`` is waiting for.
    ``force`` — one-shot MCP bypass (``force_tool_pass``).
    ``room_only`` — the previous pass completed only room changes. Keep
    tools available while allowing a purely conversational follow-up.
    """

    finished_task_block: bool = False
    last_turn_dispatched_tool: bool = False
    tasks_active: bool = False
    force: bool = False
    recall_need: bool = False
    keepsake_offer: bool = False
    room_only: bool = False


@dataclass(frozen=True, slots=True)
class GateDecision:
    run: bool
    reason: str
    matched: tuple[str, ...] = ()

    def as_event(self) -> str:
        """Compact ``run:<reason>`` / ``skip:<reason>`` string for the
        ``turn done:`` log line and MCP telemetry."""
        return f"{'run' if self.run else 'skip'}:{self.reason}"


# ── tool-name → family mapping ────────────────────────────────────────
# Every live *brain-lane* tool must appear here. A registered tool whose
# name is NOT in this map makes the gate always run
# (``reason="unknown_tool"``) so a future tool added without a pattern
# family degrades to the status quo instead of silently never being
# callable. Tools that run only in the background workflow / MCP lane
# (the filesystem task tools) are intentionally absent — they are never
# in the brain ``ToolRegistry`` so the gate never sees them. Plugin fast
# tools supply their own name→family at runtime via
# ``TurnRunner.set_plugin_tool_gate``.
_TOOL_FAMILY: dict[str, str] = {
    "calendar": "calendar",
    "reminders": "reminders",
    # builtins
    "get_time": "time",
    "recall": "recall",
    "inspect_memory": "recall",
    "recall_topic": "recall",
    "recall_concept": "recall",
    "recall_self_history": "recall",
    "recall_hypotheses": "recall",
    "recall_beliefs": "recall",
    "read_diary": "recall",
    "write_diary": "journal",
    "conversation_history": "recall",
    # world / room / garden
    "look_around": "world",
    "move_to": "world",
    "go_to_scene": "world",
    "change_posture": "world",
    "inspect_item": "world",
    "consume_item": "world",
    "water_plant": "world",
    "plant_seed": "world",
    "harvest_plant": "world",
    "take_item": "world",
    "put_item": "world",
    "available_home_actions": "world",
    "drawing_loans": "world",
    "perform_home_action": "world",
    "browse_home_catalogue": "world",
    "read_keepsake_notes": "world",
    "leave_keepsake_note": "world",
    # goals
    "add_goal": "goals",
    "update_goal_progress": "goals",
    "archive_goal": "goals",
    "list_goals": "goals",
    # NB: ``calculate`` (family ``math``) moved to the bundled
    # ``calculator`` plugin; it registers its name -> family + patterns at
    # runtime via ``TurnRunner.set_plugin_tool_gate``.
    # workflows / brain tasks
    "start_workflow": "tasks",
    "check_my_work": "tasks",
    "cancel_work": "tasks",
    "control_work": "tasks",
    # H11 weather (own family so "weather"/"forecast" route here, not web)
    "get_weather": "weather",
    "get_forecast": "weather",
    # C7 live desktop pull. Own family so "looking at" / "on screen"
    # does not open the world or web pass.
    "get_activity": "activity",
    # D3 synchronous web search on the brain lane.
    "web_search": "web",
}


def _compile(words: Iterable[str]) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:" + "|".join(words) + r")\b",
        flags=re.IGNORECASE,
    )


# ── per-family signal patterns ────────────────────────────────────────
# Generous on purpose: a match only costs the status quo. Each entry is
# one compiled alternation; ``matched`` on the decision records which
# families fired for observability.
_FAMILY_PATTERNS: dict[str, re.Pattern[str]] = {
    "journal": _compile([r"diar(?:y|ies)", r"journal", r"write (?:it|this|that) down"]),
    "reminders": _compile([
        r"remind(?:er|ers|ed|ing)?", r"don'?t let me forget", r"alert me", r"notify me",
    ]),
    "calendar": _compile([
        r"calendar", r"appointment", r"appointments", r"schedule", r"scheduled",
        r"reschedule", r"meeting", r"event", r"events", r"cancel", r"plans",
        r"coming up", r"what(?:'s| is) next",
    ]),
    "time": _compile([
        r"what time", r"the time", r"time is it", r"current time",
        r"what day", r"which day", r"what date", r"the date",
        r"today'?s date", r"what month", r"what year", r"o'?clock",
        r"timezone", r"time zone", r"clock",
    ]),
    # D3 synchronous web search. Two shapes are worth the decision pass:
    # an explicit request to go look ("google it", "what's the latest
    # on…"), and a claim about the *current* state of something outside
    # her training data — a new season, a release date, an announcement,
    # a result. The second is the case the tool exists for: the user
    # rarely asks her to search, they just talk about a show that came
    # out after her cutoff. Novelty words are kept qualified ("new
    # season", not a bare "new") because this family is the one that
    # opens a ~3s pass on an otherwise chatty turn.
    "web": _compile([
        r"look (?:it|that|this|them) up", r"look up",
        r"search(?:es|ing)?", r"web[_ -]search",
        r"google(?: it| that)?", r"on the internet",
        # A title usually sits between the two ("the new Dandadan season").
        r"new (?:\w+ ){0,2}(?:season|episode|series|anime|show|movie|film|"
        r"album|game)",
        r"season \d+", r"episode \d+", r"s\d+e\d+",
        r"release date", r"new release", r"comes? out", r"came out",
        r"coming out", r"announce(?:d|ment)?",
        r"latest", r"newest", r"most recent",
        r"what'?s new", r"any news", r"up to date", r"currently",
        r"who won", r"how much (?:is|does|do|are)", r"what'?s the price",
        r"is it true", r"is that true",
        r"did (?:they|he|she|it) (?:really|actually)",
        r"still (?:airing|running|out|available)",
        r"do you know (?:if|whether)", r"have you heard",
        r"20[2-9]\d",
    ]),
    "weather": _compile([
        r"weather", r"forecast", r"temperature", r"how (?:hot|cold|warm)",
        r"rain", r"raining", r"snow", r"snowing", r"sunny", r"cloudy",
        r"humid", r"humidity", r"wind", r"windy", r"degrees",
    ]),
    "activity": _compile([
        r"looking at",
        r"on (?:my|the) screen",
        r"see my screen",
        r"what app",
        r"which app",
        r"active app",
        r"current app",
        r"foreground",
        r"on the (?:machine|computer|desktop)",
        r"window title",
        r"what(?:'s| is) on (?:my|the) (?:screen|desktop)",
    ]),
    "recall": _compile([
        r"why (?:do|did) you (?:think|believe|say|feel) (?:that|this|so)\b",
        r"what (?:have you|do you) (?:figured out|learned|understood|think|believe) "
        r"about (?:me|us|yourself)\b",
        r"how (?:has|have) (?:your (?:picture|understanding|view)(?: of (?:me|us))?"
        r"|our relationship|we) changed\b",
        r"your (?:tentative |current )?(?:interpretation|impression)\b",
        r"what(?:'s| is) your (?:current |tentative )?(?:reading|interpretation) "
        r"(?:of|on) (?:this|that|me|us)\b",
        r"what do you think i (?:mean|need|want|feel)\b",
        r"relationship history", r"evolution diary",
        r"diar(?:y|ies)", r"journal", r"research notes?", r"curiosity findings?",
        r"remember", r"recall", r"memor(?:y|ies)", r"forg[eo]t(?:ten)?",
        r"did i (?:tell|mention|say)", r"have i (?:told|mentioned|said)",
        r"what did i (?:say|tell)", r"we talked about",
        r"(?:what|how) did i (?:originally |previously |first )?ask you to",
        r"what did i (?:originally |previously |first )?want you to",
        r"what did i (?:originally|initially) want\b|what was my (?:original|initial) request\b",
        r"what did we (?:talk|discuss|say)", r"conversation (?:archive|history)",
        r"\b(?:our|that|back to the)\b[^!?\n.]{0,80}\b(?:bit|joke|story)\b"
        r"[^\n]{0,90}\b(?:which|what) (?:part|detail)\b",
        r"(?:daily|weekly|monthly) (?:overview|recap)",
        r"(?:recap|summari[sz]e) (?:our|the) (?:chat|conversation)s?",
        r"last (?:time|week|month) (?:i|we)\b",
        r"\bwhat(?:'s| has)? changed\b[^.!?\n]{0,120}\bsince "
        r"(?:we|i last|our|the last|that (?:chat|conversation|exchange|message))\b",
        r"\b(?:any|what) updates?\b[^.!?\n]{0,120}\bsince (?:we|i|our|the last)\b",
        # L19: questions about change over time. Narrow phrases rather
        # than a bare "changed", which would fire on most turns.
        r"have you (?:ever )?changed", r"you'?ve changed",
        r"did you always", r"have you always",
        r"used to (?:think|believe|feel|say|be|like|want)",
        r"what (?:were|was) you like", r"how you (?:were|used to)",
        r"how long have you", r"back (?:then|when we)",
        # L30: questions about her open guesses. Again narrow -- a bare
        # "wonder" fires on ordinary musing, so require the shapes that
        # ask her to enumerate.
        r"(?:what|anything) (?:do you|are you|you'?re) (?:wonder|unsure|not sure|curious)",
        r"wondering about (?:me|us|yourself)",
        r"(?:still|actually) (?:unsure|not sure) about",
        r"(?:any|got any|have any) (?:questions|hunches|guesses|theories)",
        r"what don'?t you know", r"what are you guessing",
    ]),
    # NB: no "files" family — the filesystem task tools live in the
    # background workflow / MCP lane, not the brain ``ToolRegistry``.
    "world": _compile([
        r"room", r"move", r"couch", r"bed", r"desk", r"window",
        r"bookshelf", r"kitchen(?:ette)?", r"windowsill", r"beanbag", r"mirror",
        r"your (?:new |rebuilt |renovated )?(?:app?artment|flat|home)",
        r"notice(?:d)? (?:anything|something) (?:new|different)(?: too)?(?=\s*[?!.]*$)",
        r"reading corner", r"armchair", r"side table", r"bedside lamp", r"nightstand",
        r"pinboard", r"drawing board", r"vanity", r"entrance hall", r"outgoing shelf",
        r"potting (?:bench|station)", r"harvest basket", r"drying hooks", r"herb rail",
        r"(?:your|the|our) sketchbooks?", r"(?:your|the) (?:saved|latest) (?:drawing|sketch)",
        r"(?:our(?: shared)?|keepsake|memory) box", r"shared box (?:for|of) notes",
        r"keepsake notes?",
        r"(?:revise|amend|edit|update|correct)\b[^.!?\n]{0,32}"
        r"\b(?:slip|keepsake|(?:your|last) note)",
        r"wrapped (?:gift|present|parcel)", r"unwrapp?\w*", r"unopened (?:box|parcel)",
        r"decorat(?:e|ions?|ing)", r"christmas tree", r"bookmarks?", r"marked passage",
        r"(?:open|close|pack|unpack|read)\b[^.!?\n]{0,40}\b(?:box|parcel|card|present)",
        r"(?:put|save|leave|open|read)\b[^\n]{0,45}\bthe box",
        r"sit", r"lie down", r"lay down", r"posture", r"stand",
        r"eat", r"drink", r"cookies?", r"tea", r"snacks?",
        r"look around", r"garden", r"plants?", r"water", r"seeds?",
        r"harvest", r"sprout",
        r"(?:borrow|lend|return|offer|whose|who has)\b[^.!?\n]{0,40}"
        r"\b(?:pencils?|drawing supplies)", r"(?:my|your|our|the) pencil set",
        r"pick up", r"put down", r"put it back", r"pocket",
        r"come over", r"my place", r"your (?:room|apartment|place)",
        r"visit", r"go home",
    ]),
    "goals": _compile([
        r"goals?", r"objectives?", r"milestones?", r"progress",
        r"working (?:on|towards?)", r"archive",
    ]),
    # NB: the ``math`` family (``calculate``) moved to the bundled
    # ``calculator`` plugin — it now supplies its family patterns at
    # runtime via ``TurnRunner.set_plugin_tool_gate`` (extra_patterns).
    "tasks": _compile([
        r"what (?:are you|have you been) (?:up to|working on)\b",
        r"(?:can you|could you|would you|will you|please)\s+(?:please\s+)?"
        r"(?:read|write|create|edit|move|save|open|delete|rename)\b[^\n]{0,120}"
        r"\b(?:files?|folders?|documents?|[\w-]+\.(?:txt|md|json|csv|py|pdf|docx))\b",
        r"(?:read|write|create|edit|save|open)\s+[\w-]+\.(?:txt|md|json|csv|py|pdf|docx)\b",
        r"tasks?", r"workflows?", r"cancel", r"status", r"running",
        r"progress (?:updates?|reports?)", r"(?:quieter|more frequent) updates?",
        r"done yet", r"finished?", r"check (?:my|your|the|on)",
        r"work on", r"start(?:ed)? (?:the|a|that)",
        r"where did you (?:find|get|read) (?:that|this|it)", r"(?:show me|what were) your sources",
        r"compare\b[^\n]{0,100}\b(?:I mentioned|I listed|we discussed)",
    ]),
}

# Generic action-request shapes that should run the pass whenever ANY
# tool is registered — imperatives that usually precede a tool-shaped
# request even when the object noun is unusual ("fetch the thing we
# saved", "show me what you've got").
_GENERIC_PATTERN = _compile([
    r"can you (?:check|find|look|get|list|show|read|search|fetch)",
    r"could you (?:check|find|look|get|list|show|read|search|fetch)",
    r"show me", r"list (?:the|all|every|your)", r"find (?:the|me|out)",
    r"fetch", r"bring up", r"pull up", r"check (?:the|if|whether|what)",
])


def families_for_tools(
    tool_names: Iterable[str],
    *,
    extra_families: "dict[str, str] | None" = None,
) -> tuple[set[str], set[str]]:
    """Map registered tool names to (active pattern families, unknown names).

    ``extra_families`` overlays plugin-contributed tool → family mappings on
    top of the built-in ``_TOOL_FAMILY`` (plugin wins on a name clash).
    """
    lookup = {**_TOOL_FAMILY, **extra_families} if extra_families else _TOOL_FAMILY
    families: set[str] = set()
    unknown: set[str] = set()
    for name in tool_names:
        family = lookup.get(name)
        if family is None:
            unknown.add(name)
        else:
            families.add(family)
    return families, unknown


# ── brain-lane progressive disclosure (the "SkillRouter") ─────────────
# The P14 gate already classifies the user's text into tool families.
# When the skill router is enabled we reuse that classification to pick
# the *subset* of tools to expose this turn, instead of always shipping
# the whole registry. The brain families ARE the brain skill-groups.

# Families always exposed when the router narrows, so trivial asks and
# Aiko's spontaneous room actions (sip tea, shift posture on a turn whose
# text named no item) never miss a tool. ``world`` is deliberately in the
# core: it is cheap and the most immersion-relevant lane.
BRAIN_CORE_FAMILIES: frozenset[str] = frozenset({"time", "recall", "world"})


def select_active_tool_names(
    decision: GateDecision,
    registered_tool_names: Iterable[str],
    *,
    core_families: Iterable[str] = BRAIN_CORE_FAMILIES,
    router_enabled: bool = False,
    extra_families: "dict[str, str] | None" = None,
) -> set[str] | None:
    """Pick the brain tool subset to expose this turn, or ``None`` to send
    every registered tool (no narrowing).

    ``None`` is returned whenever the router is disabled, the pass isn't
    running, or the gate fired for any reason other than a specific
    ``signal_<family>`` text match. Every continuity / fallback case
    (``force`` / ``finished_task`` / ``tasks_active`` / ``last_turn_tool``
    / ``unknown_tool`` / ``gate_error`` / ``disabled`` / ``generic_request``)
    therefore widens to the full toolset — preserving the gate's
    conservative contract that a false negative is the only real
    regression.

    When the gate matched specific families, the returned set is every
    registered tool whose family is in ``decision.matched ∪ core_families``
    (core always included).
    """
    if decision.reason == "keepsake_offer":
        return {"leave_keepsake_note", "read_keepsake_notes"}.intersection(registered_tool_names)
    if decision.run and decision.reason == "premise_recall":
        return {name for name in registered_tool_names if _TOOL_FAMILY.get(name) == "recall"}
    if not router_enabled or not decision.run:
        return None
    if not decision.reason.startswith("signal_"):
        return None
    active_families = set(decision.matched) | set(core_families)
    lookup = {**_TOOL_FAMILY, **extra_families} if extra_families else _TOOL_FAMILY
    allow: set[str] = set()
    for name in registered_tool_names:
        family = lookup.get(name)
        if family is not None and family in active_families:
            allow.add(name)
    return allow


def should_run_tool_pass(
    user_text: str,
    registered_tool_names: Iterable[str],
    *,
    context: GateContext,
    extra_families: "dict[str, str] | None" = None,
    extra_patterns: "dict[str, re.Pattern[str]] | None" = None,
) -> GateDecision:
    """Decide whether the forced tool-decision pass needs to run.

    Continuity signals win over the text heuristic; the text heuristic
    only consults pattern families that have registered tools.

    ``extra_families`` / ``extra_patterns`` overlay plugin-contributed
    tool → family mappings and family → regex patterns (see the fast-tool
    plugin capability) on top of the built-ins.
    """
    registered_tool_names = tuple(registered_tool_names)
    patterns = (
        {**_FAMILY_PATTERNS, **extra_patterns}
        if extra_patterns
        else _FAMILY_PATTERNS
    )
    # ── continuity / bypass rules (always run) ────────────────────────
    if context.force:
        decision = GateDecision(run=True, reason="force")
    elif context.finished_task_block:
        decision = GateDecision(run=True, reason="finished_task")
    elif context.tasks_active:
        decision = GateDecision(run=True, reason="tasks_active")
    elif (
        context.last_turn_dispatched_tool
        and not context.recall_need
        and _closes_tool_followup(user_text)
        and not families_for_tools(registered_tool_names, extra_families=extra_families)[1]
    ):
        decision = GateDecision(run=False, reason="closed_followup")
    elif context.last_turn_dispatched_tool and not context.room_only:
        decision = GateDecision(run=True, reason="last_turn_tool")
    else:
        families, unknown = families_for_tools(
            registered_tool_names, extra_families=extra_families
        )
        if unknown:
            # Future tool with no pattern family: degrade to status quo.
            decision = GateDecision(
                run=True,
                reason="unknown_tool",
                matched=tuple(sorted(unknown)),
            )
        else:
            text = (user_text or "").strip()
            if not text:
                decision = GateDecision(run=False, reason="empty_text")
            else:
                matched = tuple(sorted(
                    family for family in families
                    if family in patterns and (
                        patterns[family].search(text) or (family == "web" and asks_for_lookup(text))
                    )
                ))
                if matched:
                    decision = GateDecision(
                        run=True,
                        reason="signal_" + "+".join(matched),
                        matched=matched,
                    )
                elif families and _GENERIC_PATTERN.search(text):
                    decision = GateDecision(
                        run=True, reason="generic_request",
                    )
                elif context.recall_need and "recall" in families:
                    decision = GateDecision(run=True, reason="premise_recall", matched=("recall",))
                elif (context.keepsake_offer and "leave_keepsake_note" in registered_tool_names
                      and not _closes_tool_followup(text)):
                    decision = GateDecision(run=True, reason="keepsake_offer", matched=("world",))
                elif context.last_turn_dispatched_tool:
                    decision = GateDecision(run=True, reason="room_followup")
                else:
                    decision = GateDecision(run=False, reason="no_signal")

    log.info(
        "tool-gate: run=%s reason=%s matched=%s",
        "1" if decision.run else "0",
        decision.reason,
        ",".join(decision.matched) if decision.matched else "-",
    )
    return decision
