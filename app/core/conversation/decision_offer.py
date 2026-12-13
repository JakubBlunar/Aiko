"""Bind a proposed yes/no check to the original branches, without inventing a result."""
from dataclasses import dataclass
import json
import re

from app.core.conversation.conversation_situation import (
    MAX_EVIDENCE_IDS, _extract_json_object, starts_detour,
)
from app.core.conversation.diagnostic_capture import changed_test_condition
from app.core.infra import timephrase

_PAIR = re.compile(
    r"(?:^|(?<=[.!?])\s+)(?:(?:possible (?:test|check)|one check|test|check):\s*)?"
    r"((?:is|are|can|did|does|do|will)\b[^.!?;\n]{3,143})[.?]\s+"
    r"If (yes|no),\s*([^.!?;\n]{3,110})\.\s+If (yes|no),\s*([^.!?;\n]{3,110})\.", re.I)
_PRIOR = re.compile(r"\b(?:already (?:told|gave|sent) you|earlier chat|last conversation)\b", re.I)
_WAIT = re.compile(r"\b(?:waiting|pending|no result yet|don't know yet)\b", re.I)


@dataclass(frozen=True)
class DecisionOffer:
    goal: int
    question: str
    proposal: int
    check: str
    steps: dict[str, str]
    report: tuple[int, str] | None

    def system_prompt(self, base):
        # Substitute only the working-set section. Other situation fields
        # and the schema for any shadow observation are independent.
        prefix, start, rest = base.partition('    "working_set": null or {')
        _, end, social = rest.partition("Use pragmatic_frame when")
        if not start or not end:
            return base
        return (prefix + '    "working_set": null,\n    "check_status": "'
                + self.statuses + '"\n}\n\n' + end + social)

    @property
    def statuses(self):
        if not self.report:
            return "open|skip"
        if _WAIT.search(self.report[1]):
            return "pending|skip"
        if _PRIOR.search(self.report[1]):
            return "prior|skip"
        return "yes|no|skip"

    @property
    def instruction(self):
        if not self.report:
            task = "Use open. The proposal supplies no result."
        elif self.statuses == "prior|skip":
            task = ("Use prior when the speaker says the result is in an earlier exchange. "
                    "The result itself is missing here. That is exactly what prior means.")
        elif self.statuses == "pending|skip":
            task = "Use pending if still waiting. There is no result yet."
        else:
            task = (f"Answer this yes/no question from USER message {self.report[0]} only. "
                    "Yes means the observation asked about occurred. If the symptom stopped "
                    "or was absent, that answers a question about its persistence with no. "
                    "A result alone leaves the troubleshooting goal open. Keep explicit_end "
                    "false unless the user actually ends the task. Use skip if uncertain.")
        return (
            f"Message {self.goal} is the USER goal. Compare what changes for each answer. "
            f"The proposed check from message {self.proposal} is: {self.check} {task} "
            "Use skip for a different problem, changed conditions or unclear relevance. "
            "Use replace. This is advice to the user, not a shared activity. Set shared "
            "false. Leave place_ref, aiko_activity and shared_activity empty. Use null for "
            "pragmatic_frame, successor and working_set. Summarize the problem only."
        )

    def bind(self, raw):
        data = _extract_json_object(raw)
        if not data or data.get("operation") not in ("replace", "keep") or data.get("explicit_end"):
            return raw
        status = data.get("check_status")
        if status not in self.statuses.split("|")[:-1]:
            return raw
        original = data.get("working_set")
        if isinstance(original, dict) and any(original.get(k) for k in (
                "suspended", "constraints", "causal_check")):
            return raw
        ids = data.get("evidence_message_ids")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids):
            return raw
        evidence = {*ids, self.goal, self.proposal}
        decision = {"if_yes": self.steps["yes"], "if_no": self.steps["no"]}
        notes = {
            "question": {"text": self.question, "evidence_message_ids": [self.goal]},
            "next_check": {"text": self.check, "evidence_message_ids": [self.proposal]},
            "decision_check": decision,
        }
        if self.report:
            mid, content = self.report
            evidence.add(mid)
            if status in ("prior", "pending"):
                notes.update(recall_needed=status == "prior", unresolved={
                    "text": self.check if status == "prior" else content,
                    "evidence_message_ids": [mid]})
            else:
                notes["check_result"] = {"text": content, "evidence_message_ids": [mid]}
                decision["answer"] = _direction(self.check, content) or status
        if len(evidence) > MAX_EVIDENCE_IDS:
            return raw
        data.update(summary=self.question, operation="replace",
                    evidence_message_ids=sorted(evidence), working_set=notes, successor=None)
        return json.dumps(data)


def _direction(question, report):
    """Literal yes/no and cessation of the same action under the same conditions."""
    short = report.casefold().strip().rstrip(".!")
    if short in ("yes", "no"):
        return short
    action = re.fullmatch(r"Does it (?:still )?([a-z]+)( [\w -]+)?\?", question, re.I)
    if action and action[1].lower() not in {"not", "stop", "never"}:
        verb = action[1].lower()
        stems = {verb, verb.removesuffix("e")}
        # An action may double its final consonant before -ing (hum, humming).
        if re.search(r"[aeiou][bcdfghjklmnpqrstvz]$", verb):
            stems.add(verb + verb[-1])
        setup = (action[2] or "").lower()
        if any(short == f"it stopped {stem}ing{setup}" for stem in stems):
            return "no"
    return None


def waiting_for_check(notes):
    return bool(notes.unresolved and _WAIT.search(notes.unresolved.text))


def decision_offer(rows, previous):
    """Only a short, uninterrupted diagnostic exchange with one explicit pair."""
    if previous and previous.working_set and (
        previous.working_set.causal_check or previous.working_set.constraints
        or previous.working_set.suspended
    ):
        return None
    recent = rows[-4:]
    for i, proposal in enumerate(recent):
        if not i or proposal.role != "assistant" or len(proposal.content) > 800:
            continue
        goal = recent[i - 1]
        if goal.role != "user" or not re.fullmatch(
                r"(?:why|what (?:causes|makes|should I check)|how (?:can|do) I)\b[^.!?]{4,145}\?",
                goal.content.strip(), re.I):
            continue
        pairs = list(_PAIR.finditer(proposal.content))
        if not 1 <= len(pairs) <= 3:
            continue
        if len(pairs) > 1:
            # One actually discriminating check wins over any number of
            # no-op checks. Do not assign a later answer between candidates.
            if i != len(recent) - 1:
                continue
            pairs = [p for p in pairs if p[3].strip().casefold() != p[5].strip().casefold()]
            if len(pairs) != 1:
                continue
        match = pairs[0]
        steps = {match[2].lower(): match[3], match[4].lower(): match[5]}
        if len(steps) != 2 or timephrase.has_relative_deictic(goal.content + " " + match[0]):
            continue
        check = match[1] + "?"
        tail = recent[i + 1:]
        if tail and tail[0].role == "assistant" and tail[0].content.strip() == check:
            tail = tail[1:]
        report = None
        if tail:
            row = tail[0]
            text = row.content.strip()
            if (len(tail) != 1 or row.role != "user" or not 1 <= len(text) <= 160
                    or "?" in text or starts_detour(text)
                    or changed_test_condition(check, text)
                    or re.search(r"\b(?:if|maybe|instead|correction|actually)\b", text, re.I)):
                continue
            report = row.id, text
        return DecisionOffer(goal.id, goal.content.strip(), proposal.id, check, steps, report)
    return None
