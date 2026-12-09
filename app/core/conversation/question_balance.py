"""Question/share balance (K47 personality backlog) — pure helpers.

Several workers and inner-life providers *push* questions ("maybe ask
{name}...", forward-curiosity, open-question follow-ups). The only
existing counterweight (the style-tracker ``question_saturation`` cue)
fires reactively after ~75% of recent turns end in "?". K47 is the
proactive complement: a cheap rolling ratio of Aiko's replies that
contain a question; once it crosses a threshold, the question-pushing
providers are suppressed for a couple of turns and a share-first cue is
injected *before* the next LLM call.

This module is intentionally dependency-free (no DB, no embedder, no
LLM) so the gate logic is trivially unit-testable. The per-session ring
+ suppress counter live on :class:`SessionController`; the wiring reads
these functions.
"""
from __future__ import annotations

from collections.abc import Iterable
import re


CURIOSITY_CUE_TYPES = frozenset({
    "curiosity_seed", "curiosity_gradient", "forward_curiosity",
    "knowledge_gap_notice", "concept_hypothesis", "dormant_interest",
})


def is_question_turn(text: str) -> bool:
    """True when an assistant reply contains a question.

    A "question-free" turn is the complement (no ``?`` at all), which is
    the unit the persona's "≥1/3 of turns question-free" goal is
    measured in. We deliberately count *any* ``?`` (not just a trailing
    one) so a reply that buries the ask mid-paragraph still registers as
    interviewing.
    """
    return "?" in (text or "")


def compute_ratio(flags: Iterable[bool]) -> float:
    """Fraction of recent turns that were question turns. 0.0 when empty."""
    items = list(flags)
    if not items:
        return 0.0
    return sum(1 for f in items if f) / len(items)


def should_suppress(
    flags: Iterable[bool],
    *,
    threshold: float,
    min_samples: int,
) -> bool:
    """Whether the question ratio warrants suppressing question-pushers.

    Requires at least ``min_samples`` observed turns (so a single
    question on turn one doesn't trip the gate) AND a ratio strictly
    above ``threshold``.
    """
    items = list(flags)
    if len(items) < max(1, min_samples):
        return False
    return compute_ratio(items) > threshold


SHARE_FIRST_CUE = (
    "Heads-up: your recent replies have leaned heavily on questions. "
    "This turn, share first \u2014 offer an observation, a small "
    "self-story, or your own take, and let it land without ending on a "
    "question. Curiosity can wait a beat; give {name} something of "
    "yours to react to."
)


def render_share_first_cue(user_name: str | None = None) -> str:
    name = (user_name or "them").strip() or "them"
    return SHARE_FIRST_CUE.format(name=name)


_CLOSE = re.compile(
    r"^\s*(?:i(?:['’]ve| have)? already (?:answered(?: (?:that|this|it|your question))?|"
    r"told you)|i(?:['’]d| would) rather not(?: (?:say|talk about it|discuss it))?|"
    r"(?:(?:please|can we|let['’]s)\s+)?(?:drop (?:it|that)(?!\s+off\b)|"
    r"leave (?:it|that) (?:there|alone)|move on|change the subject|talk about something else))"
    r"\b(?:,? please)?", re.I,
)
_PIVOT = re.compile(
    r"(?:^|[.!?;,])\s*(anyway|on (?:another|a different) note|changing (?:the )?subject|"
    r"speaking of something else)\b", re.I,
)


_TAKING_FLOOR = re.compile(
    r"(?:^|[.!?]\s+)(?:can|could|may) I (?:tell|show|read) you\b", re.I,
)

# A question about the asking itself deserves an answer even during share-first.
# Keep it separate from yields_curiosity: it neither answers nor closes the cue.
_QUESTION_ORIGIN = re.compile(
    r"^\s*(?:(?:and|but|so|hey|wait)[, ]+)?(?:"
    r"why (?:do you ask|did you ask|are you (?:asking|curious)|were you (?:asking|curious)|"
    r"did you (?:wonder|want to know|bring (?:it|that) up))|"
    r"what (?:made you (?:ask|wonder|curious|think of)|prompted (?:you to ask|that question)|"
    r"got you (?:thinking|wondering)|sparked your curiosity)|"
    r"when did you (?:first )?(?:ask|wonder|get curious|start wondering)|"
    r"how long have you been (?:wondering|curious)|where did that question come from"
    r")\b", re.I,
)


def asks_about_question(text: str) -> bool:
    return bool(_QUESTION_ORIGIN.match(text or "")) and text.count("?") <= 1


ORIGIN_GUIDANCE = (
    "They asked about your own curiosity. Answer in one short statement. Use an earlier "
    "reason or time only if it's supported. If you have no record of when, say so. "
    "For why, the aspect that interests you now is enough. Never invent a past trigger, "
    "a scene you witnessed or a prior conversation. Leave your question open and stop."
)
INVITE_GUIDANCE = (
    "They invited your question. Check that the open question actually fits their invitation. "
    "Ask one short question about the first unknown, leaving both answers possible. "
    "A plan leaves attendance open. If they have already answered or are talking about "
    "something else, follow what they said instead. Omit preambles and personal backstory."
)
OPTIONAL_GUIDANCE = (
    "Their update touches an open question. Decide whether asking adds anything. "
    "You can just react to their news. If you ask, keep it neutral and short. "
    "Keep the unknown detail out of your assumptions, even as a comparison. "
    "If they gave the answer, accept it and leave the question out."
)
_INVITE = re.compile(
    r"\b(?:what (?:were you curious about|did you want to (?:ask|know)|"
    r"were you wondering)|(?:anything|something) you (?:want|wanted) to ask)\b", re.I,
)


def forward_guidance(text: str, forward: str) -> str:
    """Only take a reading for an invitation or a statement on this very subject."""
    if not text or not forward or not forward.startswith("Open question:"):
        return ""
    if _INVITE.search(text):
        return INVITE_GUIDANCE
    if "?" in text or yields_curiosity(text):
        return ""
    from app.core.proactive.topic_match import lexical_overlap

    # Ignore the source dates and handling instructions when matching the draft.
    draft = forward.partition("\n")[0].removeprefix("Open question:")
    return OPTIONAL_GUIDANCE if lexical_overlap(draft, text) else ""


_PAST_CLAIM = re.compile(
    r"\b(?:was|were|had|heard|saw|noticed|remembered|watched|yesterday|before|earlier|"
    r"always|again|anymore|last (?:night|week)|used to|seeing|hearing|since)\b", re.I,
)


def _cited_statement(lines, basis):
    """A match inside a question or a transcript age prefix isn't testimony."""
    if not isinstance(basis, str) or len(basis.strip()) < 5:
        return ""
    for line in reversed(lines):
        for sentence in re.split(r"(?<=[.!?])\s+", line.strip()):
            if (basis in sentence and not sentence.endswith("?") and len(sentence) <= 350
                    and not re.search(r"[<>\[\]\n]", sentence)):
                return sentence
    return ""


def _spoken_line(value):
    if (isinstance(value, str) and 1 <= len(value.strip()) <= 350
            and not re.search(r"\[\[|\]\]|[<>]", value)):
        return value.strip()
    return ""


def curiosity_reply(result, *, guidance, user_text, earlier):
    """Keep reading fields private. A previous question cannot attest to a trigger."""
    if guidance == OPTIONAL_GUIDANCE:
        reaction = _spoken_line(result.get("reaction"))
        if not reaction or "?" in reaction:
            return ""
        question = _spoken_line(result.get("question"))
        if not re.fullmatch(r"[^.!?\n]+\?", question):
            return reaction
        if re.search(r"\b(?:still|again|anymore|as before|used to)\b", question, re.I):
            return reaction
        if reaction[-1] not in ".!…":
            reaction += "."
        return reaction + " " + question[0].upper() + question[1:]
    reply = _spoken_line(result.get("reply"))
    if not reply:
        return ""
    if guidance == INVITE_GUIDANCE:
        if "unknown" not in result or not result.get("known"):
            return ""
        if result["unknown"] is None:
            return reply if "?" not in reply else ""
        if not isinstance(result["unknown"], str) or not result["unknown"].strip():
            return ""
        if not re.fullmatch(r"[^.!?\n]+\?", reply):
            return ""
        # A plain yes/no question needs no presupposition about a prior state.
        if re.match(r"^(?:do|does|is|are|can)\b", reply, re.I):
            reply = re.sub(r"\s+anymore\?$", "?", reply, flags=re.I)
        return reply[0].upper() + reply[1:]
    if "basis" not in result or reply == "one brief statement":
        return ""
    basis = result["basis"]
    cited = _cited_statement(list(earlier), basis)
    if re.search(r"\b(?:when did you|how long have you)\b", user_text, re.I):
        # A fluent paraphrase can lose the very time the person asked for.
        if (re.match(r"I (?:first )?(?:wondered|asked|got curious|started wondering)\b",
                     cited, re.I)
                and re.search(r"\b(?:on|at|in|when|while|during|since|ago|last|yesterday|"
                              r"today|this|before|after|around)\b", cited, re.I)):
            return cited
        return "I don't remember exactly when."
    reason = re.fullmatch(r"I (?:want(?:ed)? to know|asked|wondered) .+? because (.+)",
                          cited, re.I)
    if reason:
        return "Because " + reason[1]
    if "?" in reply or (basis is not None and not cited) or _PAST_CLAIM.search(reply):
        return "I don't remember what first sparked it."
    return reply


def yields_curiosity(text: str) -> bool:
    text = text or ""
    return bool(_CLOSE.match(text) or _PIVOT.search(text) or _TAKING_FLOOR.search(text))


def closes_curiosity(text: str) -> bool:
    """A bare correction or refusal, with no new request to answer."""
    match = _CLOSE.match(text or "")
    return bool(match and not text[match.end():].strip(" .!?\t\r\n"))


def render_curiosity_pacing_cue(
    user_text: str = "", *, answered: bool = False, opens_on_question: bool = False,
) -> str:
    if closes_curiosity(user_text):
        return (
            "The user has closed your last question. Reply with just a brief acknowledgment "
            "in your own voice, such as 'Got it.' End the message immediately after that."
        )
    pivot = _PIVOT.search(user_text)
    if pivot:
        settled = "Your own question is settled. " if answered else ""
        return (
            f"Notice the handoff after '{pivot.group(1).lower()}'. {settled}"
            "The interesting thing here may be what just happened to somebody. "
            "Respond to that moment on its own if that's where their excitement is. "
            "Let them tell you the parts you don't know yet."
        )
    if asks_about_question(user_text):
        return ORIGIN_GUIDANCE
    if opens_on_question and "?" not in user_text:
        return (
            "Listen to the turn as a whole. The thing they spend a second sentence on, "
            "especially why it matters to them, is often what they came to share. You "
            "can go straight there. Let your own judgment decide whether the first "
            "detail belongs in that moment."
        )
    if answered and "?" not in user_text:
        return (
            "The user just answered your question. Your whole reply is one brief "
            "statement acknowledging their answer. Finish on that statement."
        )
    return (
        "Curiosity pacing: you asked a question in your last reply. Stay with the answer "
        "or the subject they choose. If they answer in passing and then tell you news, "
        "which part would you care about if you were there with them? You can go straight "
        "to it. Let the earlier detail matter as much as it matters to their story. "
        "If they invite you to hear more, take them up on it."
    )


__all__ = [
    "CURIOSITY_CUE_TYPES",
    "is_question_turn",
    "compute_ratio",
    "should_suppress",
    "render_share_first_cue",
    "render_curiosity_pacing_cue",
    "asks_about_question",
    "SHARE_FIRST_CUE",
]
