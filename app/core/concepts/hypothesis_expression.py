"""Conservative, call-free receipts for a question about a particular hunch.

Whole-reply similarity is not an ask. Match only an answer-seeking span, and
leave unsupported paraphrases unverified rather than spending the sole ask.
The answer adjudicator still owns semantic interpretation with this span in view.
"""
from __future__ import annotations

import re

from app.core.memory.echo_detector import tokens

_REQUEST = re.compile(
    r"\?|\b(?:tell me (?:if|whether)|let me know (?:if|whether)|"
    r"(?:can|could|would) you (?:confirm|explain)|correct me if)\b", re.I,
)
_NON_REQUEST = re.compile(
    r"\b(?:he|she|they) (?:asked|asks|wondered)|\b(?:imagine|suppose|hypothetically)|"
    r"\b(?:you (?:asked|said)|i (?:asked|said))\b", re.I,
)
# Identify quoted speech before splitting at sentence punctuation. A quote can
# contain several questions or span lines. Apostrophes inside words stay intact.
_QUOTED_PASSAGE = re.compile(
    r'^[ \t]*>[^\n]*|(?<!\w)"[^"]*(?:"|\Z)|“[^”]*(?:”|\Z)|'
    r"‘.*?(?:’(?!\w)|\Z)|(?<!\w)'(?=\S).*?'(?!\w)", re.M | re.S,
)
_QUOTE_MARK = "\x00"
_GENERIC = frozenset({
    "aiko", "jacob", "user", "seem", "feel", "wonder", "tell", "know",
    "right", "correct", "confirm", "whether", "always", "never", "sometimes",
})


def _mark_passage(match: re.Match[str]) -> str:
    # Keep a sentence boundary when it falls just inside the closing quote,
    # so a real question immediately afterward can still be returned verbatim.
    passage = match.group().rstrip("\"”’'").rstrip()
    return _QUOTE_MARK + ("." if passage.endswith((".", "!", "?")) else "")


def subject_words(text: str) -> set[str]:
    """Small inflection tolerance, not a semantic entailment claim."""
    result = set()
    for word in tokens(text):
        for suffix in ("ing", "ed", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[:-len(suffix)]
                break
        if word not in _GENERIC:
            result.add(word)
    return result


def outside_quotes(text: str) -> str:
    """Evidence must fit in the speaker's own text, without joining across a quote."""
    return _QUOTED_PASSAGE.sub(_QUOTE_MARK, text)


def direct_questions(reply: str) -> list[str]:
    """Direct question spans for distinguishing possible referents of a short reply."""
    masked = _QUOTED_PASSAGE.sub(_mark_passage, reply)
    return [span.strip() for span in re.findall(r"[^.!?\n]+\?", masked)
            if _QUOTE_MARK not in span and not _NON_REQUEST.search(span)]


def question_span(belief: str, reply: str) -> str:
    """Return a grounded request verbatim; silence/ambiguity returns empty.

    No full-reply embedding is reused for a short question about something else.
    A deictic confirmation question may include its immediately preceding claim.
    Quoted/hypothetical questions cannot establish an ask receipt.
    """
    target = subject_words(belief)
    if not target:
        return ""
    reply = _QUOTED_PASSAGE.sub(_mark_passage, reply or "")
    spans = list(re.finditer(r"[^.!?\n]+[.!?]?", reply))
    for index, match in enumerate(spans):
        text = match.group().strip()
        if not _REQUEST.search(text) or _NON_REQUEST.search(text):
            continue
        if _QUOTE_MARK in text:
            continue
        start = match.start()
        if re.fullmatch(r"(?:is|does) that (?:sound |seem )?(?:right|true|accurate)\?", text, re.I):
            if not index:
                continue
            start = spans[index - 1].start()
            text = reply[start:match.end()].strip()
            if _NON_REQUEST.search(text) or _QUOTE_MARK in text:
                continue
        overlap = target & subject_words(text)
        if len(overlap) >= min(2, len(target)) and len(text) <= 1000:
            return reply[start:match.end()].strip()
    return ""


def _best_question(target: str, questions: list[str]) -> str:
    """Resolve competing mentions by coverage, then specificity. Abstain on ties."""
    subject = subject_words(target)
    candidates = []
    for span in questions:
        if question_span(target, span):
            words = subject_words(span)
            candidates.append(((len(subject & words), -len(words - subject)), span))
    if not candidates:
        return ""
    best = max(score for score, _ in candidates)
    tied = [q for score, q in candidates if score == best]
    return tied[0] if len(tied) == 1 else ""


# Require the complete answer act. A condition on the chosen part, a change
# of mind or a quote must never be reduced to the word "yes".
_ORDINAL = re.compile(
    r"(?P<quote>(?P<act>yes|yeah|yep|no|nope) to (?:the )?"
    r"(?P<which>first|second)(?: one| question)?)"
    r"(?:[.,;!]\s*(?:but |and )?(?:the )?(?P<other>first|second)(?: one)? "
    r"(?:is (?:just |only )?(?:a guess|a theory|a possibility|uncertain|unclear)"
    r"|I'm not sure about))?[.!]?", re.I,
)


def pair_position(reply: str, asked: str) -> int | None:
    """Capture original order, independent of cue selection or later transcript edits."""
    pair = direct_questions(reply)
    if len(pair) == 2 and pair.count(asked) == 1:
        return pair.index(asked)
    return None


def positional_answer(reply: str, questions: list[str], asked: str) -> tuple[str, str] | None:
    """Return a short act for the judge and the exact addressed quote for storage."""
    if len(questions) != 2 or len(set(questions)) != 2:
        return None
    match = _ORDINAL.fullmatch(reply.strip())
    if not match:
        return None
    which = match["which"].lower()
    if which == (match["other"] or "").lower():
        return None
    if questions[int(which == "second")] != asked:
        return None
    return match["act"], match["quote"]


def hypothesis_question(payload: dict, reply: str, *, fallback: str = "") -> str:
    """Verify the claim or its declared concrete exploration question.

    A useful non-leading question need not repeat the guessed explanation. This
    identifies what was asked; it says nothing about whether an answer confirms
    the guess. The answer adjudicator still sees both the claim and the question.
    """
    label = str(payload.get("label") or fallback)
    questions = direct_questions(reply)
    if len(questions) > 1:
        return _best_question(label, questions)
    direct = question_span(label, reply)
    if direct:
        return direct
    quality = payload.get("quality")
    if not isinstance(quality, dict) or quality.get("version") != 1:
        return ""
    check = quality.get("check_question")
    return question_span(check, reply) if isinstance(check, str) else ""
