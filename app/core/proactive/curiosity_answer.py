"""Evidence for settling an explicit curiosity question from a volunteered answer."""
import re

from app.core.memory.echo_detector import detect, tokens
from app.core.conversation.question_balance import yields_curiosity


_UNRESOLVED = re.compile(
    r"\b(?:don['’]?t know|do not know|no idea|not sure|unsure|unknown|"
    r"(?:can['’]?t|cannot|couldn['’]?t) (?:tell|remember|say)|"
    r"wonder(?:ing)?|maybe|might|probably|haven['’]?t checked|not (?:made|lined|padded)|"
    r"not (?:yet )?(?:known|sure)|no clue|if|suppose|imagine|i hope|would be)\b", re.I,
)
_POSSIBLE_CAUSE = re.compile(
    r"\b(?:perhaps|possibly|presumably|my guess|i (?:suspect|wonder)|"
    r"(?:could|may) (?:be|have|explain)|(?:suggests?|reminds me) that)\b", re.I,
)
_CAUSE = re.compile(r"\b(?:because|since|so that)\s+\w", re.I)
# A reported choice can directly express its purpose. A possibility or future
# choice doesn't establish why the speaker made the earlier one.
_CHOICE = re.compile(r"^(?:I|we) (?:chose|picked|used|switched to|went with|"
                     r"settled on|changed to|selected)\b", re.I)
_PURPOSE = re.compile(r"\b(?:so (?:I|we) could|in order to)\s+\w", re.I)
_MATERIAL = re.compile(r"\b(material|made (?:of|from)|fabric|lining)\b", re.I)
_MATERIAL_WORD = (
    r"cotton|linen|silk|satin|velvet|wool|steel|aluminum|aluminium|plastic|wood|"
    r"leather|fleece|foam|paper|brass|canvas|rubber|glass|nylon|polyester"
)
_DESCRIBED = re.compile(
    r"\b(?:made (?:of|from)|(?:lined|padded|woven|covered|filled|built) with)"
    r"\s+(?:an? |the )?(?!something\b|some material\b)[\w-]+|"
    rf"\b(?:{_MATERIAL_WORD}) (?:lining|interior)\b|"
    rf"\blining (?:is|was) (?:{_MATERIAL_WORD})\b", re.I,
)
_GENERIC = {"what", "which", "when", "where", "does", "made", "from", "material",
            "about", "would", "your", "their", "could", "lining", "fabric", "thing"}
_TIME_QUESTION = re.compile(r"\b(?:when|what (?:time|day|date))\b", re.I)
_TIME = re.compile(
    r"\b(?:\d{1,2}(?::\d{2}|\s*(?:am|pm))|(?:at|on) \d{1,2}|noon|midnight|"
    r"at (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)|"
    r"tomorrow|yesterday|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
    r"(?:january|february|march|april|may|june|july|august|september|october|november|"
    r"december) \d{1,2})\b", re.I,
)
_COLOR = re.compile(r"\b(?:black|white|red|orange|yellow|green|blue|violet|purple|"
                    r"brown|grey|gray|pink|teal|navy|maroon|turquoise|magenta|beige)\b", re.I)
_COUNT = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|none)\b", re.I)
_REQUESTS = (
    ("reason", re.compile(r"\bwhy\b", re.I)),
    ("color", re.compile(r"\b(?:colou?r|hue)\b", re.I)),
    ("count", re.compile(r"\b(?:how many|number of)\b", re.I)),
    ("time", _TIME_QUESTION),
    ("place", re.compile(r"\bwhere\b", re.I)),
    ("material", _MATERIAL),
)


def _property(text):
    return next((kind for kind, pattern in _REQUESTS if pattern.search(text)), None)


_PART = r"(when|where|why|what time|how many|what colou?r|what material)"
_COMPOUND = re.compile(rf"\b{_PART}\s+(?:and|&)\s+{_PART}\b", re.I)
_LOCATION = re.compile(
    r"\b(?:at|in|near|inside|outside|beside|behind)\s+(?:(?:the|a|an)\s+)?"
    r"(?!(?:the|a|an|morning|afternoon|evening|night|midday|dawn|dusk|and|or)\b)[a-z]", re.I,
)
_SCHEDULE_DOUBT = re.compile(
    r"\b(?:not|never|\w+n['’]t|perhaps|possibly|could|guess|i think|i suspect|"
    r"i believe|unsure|unconfirmed|either|or|no longer|instead of)\b", re.I,
)
_INTERVAL = re.compile(
    r"\bin (?:a few|a couple of|\w+|\d+) (?:minutes?|hours?|days?|weeks?|months?|years?)\b"
    r"|\b(?:in|at) (?:the )?(?:last|next|this|early|late|about|around|least|most|"
    r"advance|time|january|february|march|april|may|june|july|august|september|"
    r"october|november|december)\b", re.I,
)
_NON_VENUE = re.compile(
    r"\b(?:at|in) (?:the )?(?:moment|meantime|same time|first place|last minute|"
    r"end|beginning|middle|start|past|future|process|works|way|clear|dark|air)\b", re.I,
)


def _has_location(sentence):
    # A clock time or calendar anchor is not a venue.
    masked = _INTERVAL.sub("#", _TIME.sub("#", sentence))
    return bool(_LOCATION.search(_NON_VENUE.sub("#", masked)))


def competing_question(asked, reply, *, hunch=False):
    """Whether another direct question asks for the same kind of short answer."""
    from app.core.concepts.hypothesis_expression import direct_questions

    questions = direct_questions(reply)
    if hunch:
        # A yes, denial or qualification could evaluate either proposal.
        return len(questions) > 1
    kind = _property(asked)
    return sum(_property(span) == kind or kind in question_parts(span)
               for span in questions) > 1


def specific_ask(question, reply, *, subject=""):
    from app.core.concepts.hypothesis_expression import question_span

    span = question_span(question, reply)
    target = tokens(subject.split(" of ")[-1]) - _GENERIC
    # A related question about another object cannot authorize an elliptical reply.
    if target and not (target & tokens(question)) <= tokens(span):
        return ""
    requested = _property(question)
    if requested and _property(span) != requested:
        return ""
    return span


def question_parts(question):
    """Split coordinated question words only. Keep the same subject and modifiers."""
    pair = _COMPOUND.search(question)
    if not pair:
        return {}
    parts = {}
    for word in pair.groups():
        if not pair.start():
            word = word[:1].upper() + word[1:]
        parts[_property(word)] = question[:pair.start()] + word + question[pair.end():]
    return parts if len(parts) == 2 else {}


def answered_parts(subject, parts, text, verdict):
    if not verdict.echoed or not text:
        return set()
    return {kind for kind, question in parts.items()
            if _answered(subject, question, text, verdict)}


def volunteered_answer(subject, question, text, verdict):
    """Evaluate one speaker at a time so an object's name cannot certify another's answer."""
    if not verdict.echoed or not text:
        return False
    parts = question_parts(question)
    if parts:
        return answered_parts(subject, parts, text, verdict) == parts.keys()
    return _answered(subject, question, text, verdict)


def _answered(subject, question, text, verdict):
    # Scope uncertainty to its sentence. "Maybe, it's lined with silk" is
    # uncertain throughout; a later "I wonder who made it" is independent.
    sentences = []
    requested = _property(question)
    schedule = requested in {"time", "place"}
    if schedule and "?" not in text:
        # A qualified sibling clause needn't erase an independent statement.
        text = re.sub(r"\s+(?:and|but)\s+(?=(?:the )?(?:venue|place|room|location|"
                      r"date|time|start time)\b)", ". ", text, flags=re.I)
    for part in re.findall(r"[^.!?]+[.!?]?", text):
        if (_UNRESOLVED.search(part) or part.endswith("?")
                or (schedule and _SCHEDULE_DOUBT.search(part))
                or (requested == "reason" and _POSSIBLE_CAUSE.search(part))):
            # A bare qualification retracts the preceding assertion.
            if re.fullmatch(r"\s*(?:(?:actually|well)[, ]+)?(?:i['’]m |i am )?"
                            r"(?:not (?:really )?sure|unsure|maybe)(?: though)?[.!]?\s*",
                            part, re.I):
                sentences.clear()
            sentences.append("")  # Prevent anaphora across an unresolved statement.
        else:
            clauses = re.split(r"[,;]|\b(?:and|but) (?=(?:my|our|the|their|\w+['’]s)\b)",
                               part, flags=re.I)
            sentences.extend(clause.strip() for clause in clauses if clause.strip())
    entity = tokens(subject.split(" of ")[-1]) - _GENERIC
    owners = re.findall(r"\b([\w-]+)['’]s\b", subject, re.I) if schedule else []
    for index, sentence in enumerate(sentences):
        if not sentence:
            continue
        words = tokens(sentence)
        prior = sentences[index - 1] if index and re.match(
            r"^(?:it|they|its|the inside)\b", sentence, re.I,
        ) else ""
        mentioned = words | tokens(prior)
        if owners and any(not re.search(rf"\b{re.escape(owner)}['’]s\b",
                                        prior + " " + sentence, re.I) for owner in owners):
            continue
        if requested == "material":
            if not _DESCRIBED.search(sentence):
                continue
            if entity and entity <= mentioned:
                return True
            # With an anaphoric answer and no literal subject match, the semantic
            # signal can recover a paraphrased referent in the preceding statement.
            if prior and verdict.kind == "semantic" and not prior.endswith("?"):
                return True
        elif entity and entity <= mentioned:
            if requested == "color":
                for color in _COLOR.finditer(sentence):
                    before = sentence[:color.start()].strip()
                    after = sentence[color.end():].strip()
                    if (entity <= tokens(before) and re.search(
                        r"\b(?:is|was|are|were|looks?|in)\s*(?:a\s+)?(?:dark|light|bright)?$",
                        before, re.I,
                    )) or (after and after.split()[0].strip(".,!").lower() in entity):
                        return True
                continue
            if requested == "count":
                for count in _COUNT.finditer(sentence):
                    tail = sentence[count.end():].strip().split()
                    if tail and tail[0].lower().rstrip(".,!") in entity:
                        return True
                continue
            if requested == "reason":
                cause = _CAUSE.search(sentence)
                if not cause and _CHOICE.match(sentence):
                    cause = _PURPOSE.search(sentence)
                    if cause:
                        chosen = re.split(r"\b(?:for|over|with|beside|near|behind|"
                                          r"containing|holding|using|under|alongside|"
                                          r"instead of|rather than|next to)\b",
                                          sentence[:cause.start()], maxsplit=1, flags=re.I)[0]
                        if not entity <= tokens(chosen):
                            continue
                if not cause and re.match(r"^(?:the )?reason\b", sentence, re.I):
                    cause = re.search(r"\b(?:is|was) (?:that|due to)\s+\w", sentence, re.I)
                # Answer the actual puzzle about the original subject. One object can
                # have different features with quite different explanations.
                _, _, detail = question.casefold().partition(subject.split(" of ")[-1].casefold())
                filler = _GENERIC | {"look", "looks", "seems"}
                focus = (tokens(detail) - filler) or (tokens(question) - entity - filler)
                if cause:
                    explained = tokens(sentence[:cause.start()]) | tokens(prior)
                    if entity <= explained and (not focus or focus & explained):
                        return True
                continue
            if requested == "time":
                if _TIME.search(sentence):
                    return True
                continue
            if requested == "place":
                if _has_location(sentence):
                    return True
                continue
            # For an unclassified question a copula and the subject alone
            # cannot distinguish an answer from an unrelated property.
            focus = tokens(question) - entity - _GENERIC
            if ((focus & words or "the answer is" in sentence.casefold())
                    and words - tokens(question) - tokens(subject)
                    and re.search(r"\b(?:is|was|are|were|have|has|prefer|chose|use|used)\b",
                                  sentence, re.I)):
                return True
    return False


def short_answer(question, text):
    """Allow short elliptical replies only after a verified ask of the same question."""
    if _COMPOUND.search(question):
        return False
    # A compact answer can precede an explicit change of subject in the same turn.
    parts = re.split(r"[.!]\s+|[,;]\s*", text.strip(), maxsplit=1)
    if len(parts) == 2 and (yields_curiosity(parts[1]) or re.match(
        r"(?:do you )?want to (?:hear|know|see)\b", parts[1], re.I,
    )):
        text = parts[0]
    if _UNRESOLVED.search(text) or "?" in text:
        return False
    requested = _property(question)
    if requested == "reason":
        return not _POSSIBLE_CAUSE.search(text) and bool(re.fullmatch(
            r"\s*because\s+[\w'’ -]+[.!]?\s*", text, re.I))
    if not re.fullmatch(r"[\w :'’-]{2,32}[.!]?", text.strip()):
        return False
    value = text.strip().rstrip(".!")
    if requested == "time":
        without_at = re.sub("^at ", "", value, flags=re.I)
        return bool(_TIME.fullmatch(value) or _TIME.fullmatch(without_at))
    if requested == "place":
        return bool(_has_location(value) and not _SCHEDULE_DOUBT.search(value)
                    and not _TIME.search(value) and re.fullmatch(
                        r"(?:at|in|inside|outside|near|beside|behind) the "
                        r"[a-z][\w-]*(?: [a-z][\w-]*){0,3}", value, re.I))
    if requested == "color":
        return bool(_COLOR.fullmatch(value))
    if requested == "count":
        return bool(_COUNT.fullmatch(value))
    if requested == "material":
        return bool(re.fullmatch(
            r"(?:(?:it['’]s|it is|mostly|pure|solid|soft) )?"
            rf"(?:{_MATERIAL_WORD})[.!]?",
            text.strip(), re.I,
        ))
    return False


def opens_on_question(question, text):
    """The opening addresses the last question and there is more to hear.

    This only selects a listening cue. Overlap cannot settle a question.
    """
    parts = re.split(r"[.!]\s+|\n+", text.strip(), maxsplit=1)
    if not question or len(parts) < 2 or not parts[1].strip():
        return False
    opening = parts[0]
    overlap = (tokens(question) & tokens(opening)) - _GENERIC
    return short_answer(question, opening) or bool(overlap)


def hold_seed_for_turn(row, text):
    """Read-only admission shared with the ledger's expired-but-unasked copies."""
    if not text:
        return False
    if yields_curiosity(text):
        return True
    from app.core.proactive.cue_quality import draft_contrast_text

    if draft_contrast_text(row.payload):
        return False
    question = str(row.payload.get("prompt_text") or row.text)
    if "?" not in question:
        return False
    verdict = detect(reply_tokens=tokens(text), item_text=row.subject, min_overlap=1)
    if parts := question_parts(question):
        # Give even a partial answer the floor. Settlement still waits
        # until this turn is saved and all requested details are present.
        return bool(answered_parts(row.subject, parts, text, verdict))
    return volunteered_answer(row.subject, question, text, verdict)
