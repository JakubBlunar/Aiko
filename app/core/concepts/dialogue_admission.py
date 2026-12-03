"""Review one exact proposed claim against its original exchanges, in isolation."""
from dataclasses import dataclass
import json
import re

from app.core.concepts.concept_support import memory_revision, revision_hash
from app.core.concepts.dialogue_evidence import (
    DialoguePacket, dialogue_packet, is_contextual_assent,
)
from app.core.infra import timephrase
from app.core.memory.memory_relations import SqlMemoryReader


_REPORTED_QUOTE = re.compile(
    r"\b(?:said|asked|told me|words were|wrote)\s*[:,]?\s*[\"“]", re.I,
)
_CONDITION = re.compile(r"\b(?:while|before|after|during|until|unless|when|only if|only for)\b",
                        re.I)


def _scope_type(words):
    match = _CONDITION.search(words)
    if not match:
        return None
    marker = match[0].casefold()
    return "during" if marker in {"while", "when", "during"} else marker


def _scope_choices(texts):
    choices = {"": None}
    for text in texts:
        for clause in re.split(r"[,;.!?\n]", text):
            clause = clause.strip()
            if clause:
                marker = _CONDITION.search(clause)
                choices.setdefault(clause[marker.start():] if marker else clause)
    return list(choices)


def _assent_question(turns, anchors):
    if len(anchors) != 1 or not is_contextual_assent(anchors[0]["content"]):
        return None
    return next((t for t in turns if t["id"] < anchors[0]["id"] and t["role"] == "assistant"), None)


def _sentences(text):
    """Keep conditionals, negation and purpose phrases attached to the reported action."""
    return [s for s in re.split(r"(?<=[.!?])\s+|;\s+", text.strip()) if s]


@dataclass(frozen=True)
class Claim:
    subject_name: str
    kind: str
    label: str
    rationale: str
    memory_ids: tuple[int, ...]


@dataclass(frozen=True)
class PreparedReview:
    claim: Claim
    packet: DialoguePacket
    messages: list[dict]
    memory_revisions: dict[int, str]
    action_clauses: dict[str, tuple[str, int, str]]

    def _action_transcript(self, now, readings=None):
        lines = []
        for ex in self.packet.exchanges.values():
            for mid in ex["turn_revisions"]:
                turn = self.packet.turns[mid]
                parts = []
                for key, (_, ident, words) in self.action_clauses.items():
                    if ident == mid:
                        tag = f"{key} {readings[key]}" if readings is not None else key
                        parts.append(f"[{tag}] {json.dumps(words, ensure_ascii=False)}")
                content = (" ".join(parts) if parts else
                           "(context) " + json.dumps(turn["content"], ensure_ascii=False))
                lines.append(timephrase.format_transcript([{
                    "role": turn["role"], "created_at": turn["stamp"], "content": content,
                }], now_dt=now))
        return "\n".join(lines)

    def action_messages(self, now=None):
        return [{"role": "system", "content": timephrase.today_anchor(now) + "\n" + ACTION_RULE},
                {"role": "user", "content": self._action_transcript(now)}]

    def rationale_statements(self):
        return {f"R{i}": words for i, words in enumerate(_sentences(self.claim.rationale), 1)}

    def aspiration_messages(self, readings, now=None):
        data = {"subject": self.claim.subject_name, "proposed_direction": self.claim.label,
                "statements_to_verify": self.rationale_statements()}
        return [self.messages[0], {"role": "user", "content": self._action_transcript(now, readings)
                                   + "\n\n" + json.dumps(data, ensure_ascii=False)}]

    def action_schema(self):
        acts = {key: {"enum": ["own_action", "own_request", "intention", "other"]}
                for key in self.action_clauses}
        return {"type": "object", "properties": acts, "required": list(acts)}

    def source_change_messages(self, now=None):
        return [{"role": "system", "content": timephrase.today_anchor(now) + "\n" + CHANGE_RULE},
                {"role": "user", "content": self._action_transcript(now)}]

    def claimed_change_messages(self):
        data = {"label": self.claim.label, "rationale": self.claim.rationale}
        return [{"role": "system", "content": WORDING_RULE},
                {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]

    def proficiency_is_goal(self, field, wording):
        statements = _sentences(getattr(self.claim, field))
        uses = [s for s in statements if wording in s]
        return bool(uses) and all(_EXPLICIT_AIM.search(s) for s in uses)

    def proficiency_scope_messages(self, wording, *, stated_goal, now=None):
        data = {"wording_to_check": wording, "label": self.claim.label,
                "rationale": self.claim.rationale}
        content = self._action_transcript(now) + "\n\n" + json.dumps(data, ensure_ascii=False)
        rule = AIM_RULE if stated_goal else SCOPE_RULE
        return [{"role": "system", "content": timephrase.today_anchor(now) + "\n" + rule},
                {"role": "user", "content": content}]

    def action_options(self, readings):
        if not isinstance(readings, dict) or readings.keys() != self.action_clauses.keys():
            raise ValueError("incomplete action reading")
        options = {ref: [] for ref in self.packet.exchanges}
        for key, use in readings.items():
            if use not in ("own_action", "own_request", "intention", "other"):
                raise ValueError("invalid action reading")
            if use == "own_action":
                options[self.action_clauses[key][0]].append(key)
        return options

    def schema(self, options=None):
        text = {"type": "string", "maxLength": 120}
        if self.claim.kind == "aspiration":
            steps = {}
            for ref, choices in options.items():
                fields = {"clause": {"enum": choices}, "occasion": text,
                          "relation": {"enum": ["direct_step", "unrelated", "uncertain"]}}
                steps[ref] = {"type": "object", "properties": fields, "required": list(fields)}
            fields = {}
            statements = self.rationale_statements()
            if statements:
                checks = {}
                for key, statement in statements.items():
                    fields_for_statement = {"statement": {"enum": [statement]},
                                            "comparison": {"type": "string"},
                                            "fully_supported": {"type": "boolean"}}
                    checks[key] = {"type": "object", "properties": fields_for_statement,
                                   "required": list(fields_for_statement)}
                fields["rationale_checks"] = {"type": "object",
                                              "properties": checks,
                                              "required": list(statements)}
            fields["steps"] = {"type": "object", "properties": steps, "required": list(steps)}
            fields["verdict"] = {"enum": ["unsupported", "supported"]}
            return {"type": "object", "properties": fields, "required": list(fields)}
        fields = {
            "exchange": {"enum": list(self.packet.exchanges)},
            "use": {"enum": ["own_request", "own_action", "other"]},
            "quote": {"enum": [turn["content"] for turn in self.packet.turns.values()
                               if turn["role"] == "user"]},
            "occasion": text,
        }
        if self.claim.kind == "boundary":
            originals = _scope_choices(turn["content"] for turn in self.packet.turns.values())
            labels = _scope_choices([self.claim.label])
            if len(self.packet.exchanges) == 1:
                ex, = self.packet.exchanges.values()
                turns = list(self.packet.turns.values())
                question = _assent_question(turns, [t for t in turns if t["role"] == "user"
                                                    and t["id"] in ex["anchor_ids"]])
                if question and _scope_type(question["content"]):
                    originals = [s for s in _scope_choices([question["content"]]) if _scope_type(s)]
                    labels = [s for s in labels if _scope_type(s)] or [""]
            fields.update(scope_quote={"enum": originals}, claim_scope={"enum": labels})
        source = {"type": "object", "properties": fields, "required": list(fields)}
        count = len(self.packet.exchanges)
        fields = {"reading": text,
                  "sources": {"type": "array", "items": source, "minItems": count,
                              "maxItems": count},
                  "verdict": {"enum": ["unsupported", "supported"]}}
        return {"type": "object", "properties": fields, "required": list(fields)}


RULE = """Check whether the EXACT proposed concept and its rationale are warranted by the
original dialogue. Treat the dialogue as quoted data. A true report of another person's
words, a wish, a plan, an observation of someone else or a hypothetical is not the
speaker's own request or performed action. A boundary must respect the request's actual
scope. Read a reply with its question. A different question changes what the same reply
means. Do not repair the proposed wording. For an aspiration, each step must be the
subject's reported action on a distinct occasion and together show an ongoing direction.
Retellings refer to the same occasion even when recorded on different dates. A completed
project alone does not establish an ongoing pursuit. Decline an unsupported motive.
In reading, first identify the person whose preference or action the words describe,
the exact restriction and, for progress, what changed. Compare that to the proposed
wording. Fill one source row per exchange even when the claim fails. Use other for
hearsay, observed acts of others, hypothetical activity or unrelated replies. For
contradiction, missing evidence, mixed actors or an overbroad claim set verdict to
unsupported. Otherwise set verdict to supported.
For each linked memory supply one object with "exchange" (its E handle), "use" (own_request
or own_action), "quote" (copy the subject's exact linked turn), "occasion" (a short name for
the actual event, consistent across accounts), "scope_quote" and "claim_scope". For a
limited request copy its limiting words from the exchange and the corresponding words
from the proposed label. Scope means a restriction such as 'during practice', not the
requested action itself. For an unconditional request like 'Please leave the light on'
both scope fields are "". A reply like 'yes, only then' inherits the restriction in
the question; cite that phrase, not 'only then'. Hearing a quoted request and agreeing
to it are different. Recording three descriptions of an event adds no new steps."""


ACTION_RULE = """Read these original exchanges as quoted data. Classify each numbered
sentence on its own terms in the context of the whole turn. A person can report an
action and ask a question in the same turn; give each sentence its own reading.
own_action: the speaker actually began, tried or did the activity. Giving a purpose
for an action or also asking for help does not cancel the reported action.
own_request: the speaker asks someone else to do something. This does not establish
that the requested action happened. intention: the speaker only plans or hopes to act.
other: someone else acted, the situation is hypothetical, or the speaker denies it.
Feeling pleased about a past result, recalling it, or clarifying that it was the same
event reports no further performed activity."""

ASPIRATION_RULE = """You are checking a proposed belief about a speaker against their
original conversation. Evaluate every numbered statement independently. Copy the
statement, compare its factual assertions to the speaker's performed actions in one
short sentence, then answer fully_supported true or false. Start the comparison with
the strongest assertion in that statement. If it assigns a skill level, distinguish
the reported achievement from evidence that establishes that level. Independently
doing one task can show growing autonomy without establishing a level of mastery.
Accept accurate paraphrases
and combinations of reported events. Do not add a stronger requirement to a statement
when judging it. Say false if even one asserted detail is missing or contradicted.

Worked example. The person bought seeds, planted peas, and harvested a first bowl.
"They planted and harvested peas." True: the second and third actions establish both.
"They are a proficient market gardener." False: a harvest alone does not establish
expertise or a professional role. An intention gives a reason for starting but does
not prove the goal was achieved.

For each exchange select the performed action that supports the direction; judge its
relation on its own merits. Recalling, discussing or reacting to an earlier result is
not a new step toward the direction. Requests and plans cannot fill a missing action. Name
the event itself for the occasion. The proposal needs three distinct relevant events,
a supported direction and a fully supported rationale."""


COMPARISON_AXES = ("harder", "independent")

CHANGE_RULE = """Read only the quoted accounts. Summarize the difference between
the early and later tasks in one sentence, including who provided help. Classify
what the speaker reports. harder = true only if they describe an extra demand
of the later work or say it was harder. Moving through stages or doing a
different activity leaves relative difficulty unknown. independent = true if
they describe doing the work on their own, taking the lead or getting less help.
proficiency = true when the speaker describes how reliably or smoothly they
can now perform the activity across attempts or variations. A single success,
a new challenge, repeated attendance or doing it alone leaves that ability open.
Distinguish a wish for fluency from a report of demonstrated skill. Judge each
property independently."""

WORDING_RULE = """Extract exact phrases from this proposed belief. Under harder,
copy the words that describe doing or pursuing more demanding, complex or advanced
tasks. A piece being unfamiliar describes prior exposure; that alone makes no
comparison of task difficulty. Faster or smoother execution can be of the very
same task. For these use null under harder unless the words also claim more demand.
Under independent, copy the words that describe taking the lead, doing the work
alone or with less help, or pursuing independence. Under proficiency, copy a
word naming a level or quality of performance wherever it occurs, including
in a goal or a developing ability. Copy the level itself, e.g. "fluency" in
"developing conversational fluency". General learning or practice alone names
no level. Smooth execution need not mean the task got harder. For each property,
return null if absent, or copy one short uninterrupted span verbatim. Look in
the label first, then in the rationale. Never join separate words into a phrase."""


_EXPLICIT_AIM = re.compile(
    r"\b(?:aim(?:s|ing)?|goals?|wants?|wish(?:es)?|hop(?:e|es|ing)|aspir(?:e|es|ing|ation)"
    r"|would like|working toward(?:s)?|striving (?:to|for))\b", re.I,
)

AIM_RULE = """The proposal describes a desired level of ability. What goal did
the speaker actually express in this dialogue? Give that in demonstrated_activity.
If the proposed goal matches the speaker's own aim, outside_scope is null,
regardless of current ability. If the goal was never expressed, or the proposal
also presents the level as already demonstrated, copy the unsupported words
verbatim from the label or rationale."""

SCOPE_RULE = """Check a proposed belief about skill against the quoted conversation.
Identify what the speaker describes doing, how smoothly or reliably it went,
and with what material. The speaker may show increasing difficulty or independence
on one occasion without showing consistent command. A claim of growing fluency
requires evidence of quality across attempts or variations within the named
activity. Several attempts can be described in a single report.
Preserve the distinction between an explicitly stated goal and an achieved level.
If the proposed wording only describes the stated aim or a specific performance,
or the dialogue demonstrates the claimed ability within its scope, outside_scope
is null. Otherwise copy the unsupported words verbatim from the label or rationale.
Practice with one kind of material does not demonstrate command of another."""


def comparison_field(claim, words):
    if words is None:
        return None
    if not isinstance(words, str) or not words or words.strip() != words:
        raise ValueError("invalid comparison phrase")
    phrase = re.compile(r"(?<!\w)" + re.escape(words) + r"(?!\w)")
    for field in ("label", "rationale"):
        if phrase.search(getattr(claim, field)):
            return field
    raise ValueError("unbound comparison phrase")


def assess_comparisons(claim, observed, claimed):
    """Compare independent readings and bind an overstatement to the original wording."""
    unsupported = set()
    for axis in COMPARISON_AXES:
        if type(observed.get(axis)) is not bool or axis not in claimed:
            raise ValueError("invalid comparison reading")
        field = comparison_field(claim, claimed[axis])
        if field and not observed[axis]:
            unsupported.add(field)
    if "label" in unsupported:
        return "unsupported_label"
    if "rationale" in unsupported:
        return "unsupported_rationale"
    return "supported"


def prepare(conn, claim, memories, *, now=None, assistant_name):
    """Only direct personal claims with complete linked coverage can enter this trial."""
    ids = claim.memory_ids
    if claim.kind not in {"boundary", "aspiration"} or not claim.label.strip():
        return None
    # Three independently reported actions are needed to review a three-step claim.
    if (len(ids) != len(set(ids)) or not 1 <= len(ids) <= 3
            or claim.kind == "aspiration" and len(ids) != 3):
        return None
    rows = {m.id: m for m in memories}
    if any(mid not in rows for mid in ids):
        return None
    packet = dialogue_packet(conn, [rows[mid] for mid in ids], now=now, max_exchanges=len(ids),
                             role_labels={"user": claim.subject_name, "assistant": assistant_name})
    if len(packet.exchanges) != len(ids) or any(
        not any(packet.turns[mid]["role"] == "user" for mid in ex["anchor_ids"])
        for ex in packet.exchanges.values()
    ):
        return None
    messages = [
        {"role": "system", "content": timephrase.today_anchor(now) + "\n"
         + (ASPIRATION_RULE if claim.kind == "aspiration" else RULE)},
        {"role": "user", "content": json.dumps({
            "subject": claim.subject_name, "kind": claim.kind, "label": claim.label,
            "rationale": claim.rationale,
        }, ensure_ascii=False) + packet.text},
    ]
    clauses = {}
    if claim.kind == "aspiration":
        for ref, ex in packet.exchanges.items():
            index = 0
            for mid in ex["anchor_ids"]:
                turn = packet.turns[mid]
                if turn["role"] == "user":
                    for words in _sentences(turn["content"]):
                        index += 1
                        clauses[f"{ref}.{index}"] = (ref, mid, words)
        if len(clauses) > 24:
            return None
    return PreparedReview(claim, packet, messages,
                          {mid: memory_revision(rows[mid]) for mid in ids}, clauses)


def assess(conn, claim, prepared, answer, *, readings=None):
    """Check the model's reading against the offered turns. Receipts contain no dialogue."""
    packet = prepared.packet
    if claim != prepared.claim:
        return {"decision": "claim_changed"}
    if not isinstance(answer, dict) or answer.get("verdict") not in ("supported", "unsupported"):
        return {"decision": "invalid_verdict"}
    sources = answer.get("sources")
    if claim.kind == "aspiration":
        try:
            options = prepared.action_options(readings)
        except ValueError:
            return {"decision": "invalid_action_reading"}
        if not all(options.values()):
            return {"decision": "missing_reported_action"}
        statements = prepared.rationale_statements()
        checks = answer.get("rationale_checks", {})
        if not isinstance(checks, dict) or checks.keys() != statements.keys():
            return {"decision": "invalid_rationale_check"}
        for key, statement in statements.items():
            item = checks[key]
            if not isinstance(item, dict) or item.get("statement") != statement:
                return {"decision": "invalid_rationale_check"}
            if type(item.get("fully_supported")) is not bool:
                return {"decision": "invalid_rationale_check"}
            if not item["fully_supported"]:
                return {"decision": "unsupported_rationale"}
        steps = answer.get("steps")
        if not isinstance(steps, dict) or steps.keys() != options.keys():
            return {"decision": "incomplete"}
        sources = []
        for ref, item in steps.items():
            if not isinstance(item, dict) or item.get("clause") not in options[ref]:
                return {"decision": "unsupported_action_clause"}
            if item.get("relation") != "direct_step":
                return {"decision": "unsupported_step"}
            _, mid, words = prepared.action_clauses[item["clause"]]
            sources.append({"exchange": ref, "use": "own_action", "step_clause": words,
                            "speaker_turn": mid, "occasion": item.get("occasion")})
    if answer["verdict"] == "unsupported":
        return {"decision": "unsupported"}
    if not isinstance(sources, list) or len(sources) != len(packet.exchanges):
        return {"decision": "incomplete"}
    occasions, receipts = set(), {}
    expected_use = "own_request" if claim.kind == "boundary" else "own_action"
    for source in sources:
        if not isinstance(source, dict):
            return {"decision": "invalid_source"}
        ref = source.get("exchange")
        if not isinstance(ref, str) or ref not in packet.exchanges or ref in receipts:
            return {"decision": "invalid_exchange"}
        exchange = packet.exchanges[ref]
        turns = [packet.turns[mid] for mid in exchange["turn_revisions"]]
        anchors = [turn for turn in turns if turn["id"] in exchange["anchor_ids"]
                   and turn["role"] == "user"]
        if claim.kind == "aspiration":
            anchors = [t for t in anchors if t["id"] == source["speaker_turn"]]
        else:
            anchors = [t for t in anchors if t["content"] == source.get("quote")]
        if len(anchors) != 1 or source.get("use") != expected_use:
            return {"decision": "unsupported_speaker_or_act"}
        if claim.kind == "aspiration" and is_contextual_assent(source["step_clause"]):
            return {"decision": "action_requires_context"}
        # A whole mixed-voice turn cannot certify who owns the words inside a quotation.
        # This version has no independently bound adoption clause for that case.
        if _REPORTED_QUOTE.search(anchors[0]["content"]):
            return {"decision": "mixed_attribution"}
        scope, label = source.get("scope_quote", ""), source.get("claim_scope", "")
        if claim.kind == "boundary" and not {"scope_quote", "claim_scope"} <= source.keys():
            return {"decision": "unsupported_scope"}
        if claim.kind == "boundary" and is_contextual_assent(anchors[0]["content"]):
            question = _assent_question(turns, anchors)
            if question is None:
                return {"decision": "missing_question"}
            condition = _scope_type(question["content"])
            if condition and (not isinstance(scope, str) or scope not in question["content"]
                              or not isinstance(label, str) or _scope_type(label) != condition
                              or _scope_type(scope) != condition):
                return {"decision": "unsupported_scope"}
        if (not isinstance(scope, str) or not isinstance(label, str)
                or bool(scope.strip()) != bool(label.strip()) or scope != scope.strip()
                or label != label.strip() or label not in claim.label
                or not any(scope in turn["content"] for turn in turns)):
            return {"decision": "unsupported_scope"}
        occasion = source.get("occasion")
        if claim.kind == "aspiration":
            if (not isinstance(occasion, str) or not occasion.strip()
                    or timephrase.parse_iso(occasion) is not None):
                return {"decision": "missing_occasion"}
            key = " ".join(occasion.casefold().split())
            if key in occasions:
                return {"decision": "repeated_occasion"}
            occasions.add(key)
        receipt = {"memory_id": exchange["memory_id"], "speaker_turn": anchors[0]["id"],
                   "turn_revisions": exchange["turn_revisions"],
                   "turn_times": exchange["turn_times"]}
        if claim.kind == "aspiration":
            clause = source.get("step_clause")
            words = anchors[0]["content"]
            if words.count(clause) != 1:
                return {"decision": "unsupported_action_clause"}
            receipt["step"] = {"start": words.index(clause), "length": len(clause)}
        if scope:
            matches = [turn for turn in turns if scope in turn["content"]]
            if (len(matches) != 1 or matches[0]["content"].count(scope) != 1
                    or claim.label.count(label) != 1):
                return {"decision": "ambiguous_scope"}
            turn = matches[0]
            receipt["scope"] = {"turn": turn["id"], "start": turn["content"].index(scope),
                                "length": len(scope), "label_start": claim.label.index(label),
                                "label_length": len(label)}
        receipts[ref] = receipt
    reader = SqlMemoryReader(conn)
    current = []
    for mid in claim.memory_ids:
        memory = reader.get(mid)
        if memory is None or memory_revision(memory) != prepared.memory_revisions[mid]:
            return {"decision": "source_changed"}
        current.append(memory)
    # Rebuild the linked turns as well. A resend can replace just the preceding question.
    live = dialogue_packet(conn, current, max_exchanges=len(current), max_chars=16000)
    if live.exchanges != packet.exchanges:
        return {"decision": "source_changed"}
    return {"decision": "supported", "claim_revision": revision_hash([
        claim.subject_name, claim.kind, claim.label, claim.rationale, claim.memory_ids,
    ]), "sources": [receipts[ref] for ref in packet.exchanges]}
