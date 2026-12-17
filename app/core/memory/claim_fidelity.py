"""Conservative lexical backstops; source citation alone is not entailment."""
import re

from app.core.infra import timephrase


RULE = """
Source fidelity:
- Include basis: reported or inferred. A paraphrase of explicit testimony is
  reported. An inferred conclusion must be visibly tentative in content.
- A stated plan followed by 'I am back' reports returning, not proof that every
  planned step was completed. Store only the supported part; do not fill gaps.
  A return-only citation cannot supply routine details or establish a new plan.
  Cite the actual plan/report; keep a question about what to do as a question.
- Do not add often/always/usually/repeatedly to a single episode or turn a
  situational request into an enduring preference. Preserve conditions and negation.
- A real citation does not prove its interpretation. Preserve the actor and
  speech act: advice is not the speaker's commitment, an unaccepted offer is
  not a promise, capability is not intention, and intention is not completion.
  Keep if/unless conditions and uncertainty; do not assert a result or causal
  benefit merely because someone predicted or hoped for it.
- event_time requires event_time_evidence:{message_id,quote}: a literal temporal
  phrase in a NEW owner's message. Message timestamps are recording times, never
  invented event times. Leave event_time null when occurrence time is unknown.
  The server resolves quoted timing against that message. A day is not an exact clock.
"""
_COMPLETE = re.compile(r"\b(?:completed?|finished?|submitted|accomplished|fulfilled)\b", re.I)
_RECUR = re.compile(r"\b(?:always|usually|often|repeatedly|routinely|regularly|every day)\b", re.I)
_CONDITION = re.compile(r"\b(?:when|while|during|unless|except|if|provided)\b", re.I)
_NONACTUAL = re.compile(r"\b(?:not|never|didn't|haven't|would|could|might|will|if|plan|need to)\b",
                        re.I)
_BARE_RETURN = re.compile(
    r"^\s*(?:i(?: am|['\u2019]m) back|i(?: have|['\u2019]ve)? returned)"
    r"\s*(?:[.!,:;]|$)", re.I,
)
_CLOCK = re.compile(r"\b(\d{1,2}):([0-5]\d)\s*(am|pm)?\b|\b(\d{1,2})\s*(am|pm)\b", re.I)


# These proposals assign a creative act or a maker role. Quoting an artifact's
# appearance, handling or use alone cannot settle that role.
_CREATION_CREDIT = re.compile(
    r"\b(?:designed|created|invented|authored|composed|illustrated|sculpted|carved|"
    r"crafted|knitted|wove|painted|fabricated|handmade|hand[- ]crafted|handiwork|"
    r"self[- ](?:made|carved|designed|built|drawn|painted)|"
    r"(?:designer|maker|creator|artist|author) (?:of|behind)|"
    r"(?:original|own) design|(?:print|piece|artwork|design|recording) by)\b",
    re.I,
)


_RESEMBLANCE = re.compile(
    r"\b(?:looks?|sounds?|feels?|smells?|tastes?) (?:a (?:little|bit) )?like (?:an?|the)\b|"
    r"\b(?:resembles?|reminds? me of)\b", re.I,
)
_OBJECT_REPORT = re.compile(
    r"\b(?:saw|noticed|found|held|framed|mounted|hung|borrowed|shared|displayed|"
    r"tied|folded|features|depicts|pattern|design|artwork|print|drawing|photograph|"
    r"myself|herself|himself|themselves)\b|\bI (?:made|built|drew|wrote) (?:it|them)\b|"
    r"\b(?:the|this|that) [\w -]{1,45} (?:has|is)\b",
    re.I,
)
_MAKING = re.compile(r"\b(?:made|wrote|built|drew) (?:an?|the|this|that|their|her|his|my|our|"
                     r"it|them)\b", re.I)


def needs_artifact_source(content, testimony, *, cited, kind):
    """Use literal testimony for a resemblance or a maker claim about a described work."""
    comparison = _RESEMBLANCE.search(testimony)
    # Keep an actual statement of taste on the preference path; a neutral
    # description mislabeled as a preference should remain an observation.
    expressed_taste = kind == "preference" and re.search(
        r"\bI (?:really |usually |especially )?(?:like|dislike|love|enjoy|prefer|hate)\b",
        testimony, re.I)
    if (comparison and cited and not expressed_taste) or _CREATION_CREDIT.search(content):
        return True
    # Common verbs also describe decisions, feelings or plans. Look for an
    # object in the testimony before treating one of those verbs as maker credit.
    return bool(_MAKING.search(content) and (
        comparison or _CREATION_CREDIT.search(testimony) or _OBJECT_REPORT.search(testimony)))


def adds_reporter_role(content, user_name, testimony):
    """Spot an active role added to a named third party's announcement."""
    speaker = rf"(?:{re.escape(user_name)}|the user)"
    relationship = re.match(
        rf"{speaker}(?:['’]s| has a| is a) (?:close |best )?"
        r"(?P<role>friend|colleague|coworker|neighbor|neighbour|partner|sibling)\b",
        content, re.I)
    if relationship and not re.search(rf"\b{relationship['role']}\b", testimony, re.I):
        return True
    # Compare the same action, even if the speaker separately says they'll be there.
    plan = re.match(rf"{speaker} (?:will|plans to|intends to) ([\w-]+)\b", content, re.I)
    if plan and plan[1].casefold() not in {"be", "have", "do"}:
        action = rf"(?:['’]ll| will| plan[s]? to| intend[s]? to) {re.escape(plan[1])}\b"
        if (re.search(rf"\b(?:she|he|they){action}", testimony, re.I)
                and not re.search(rf"\b(?:I|we|{speaker}){action}", testimony, re.I)
                and not re.search(r"\b(?:I|we) (?:will|am|are) too\b", testimony, re.I)):
            return True
    if not re.match(
        rf"{speaker}(?:['’]s| (?:is|was|will|has|plans to|intends to|is planning to))? "
        r"(?:attend(?:s|ed|ing)?|going to|went to|goes to|join(?:s|ed|ing)?|"
        r"host(?:s|ed|ing)?|organiz(?:e[sd]?|ing)|participat(?:e[sd]?|ing) in)\b",
        content, re.I,
    ):
        return False
    return bool(re.search(r"\b(?!(?:It|That|There|Here|What|Who)['’]s )[A-Z][\w-]*['’]s \w+",
                          testimony)
                and not re.search(rf"\b(?:{speaker}|I|my|me|we|us|our|yes|yep|yeah)\b",
                                  testimony, re.I))


def unsupported_ownership_mixup(content, user_name, evidence, rows):
    """A claim that the speaker mixed up owners needs their own account of that mistake."""
    if not re.match(
        rf"(?:{re.escape(user_name)}|the user)\s+(?:(?:previously|initially|had|was)\s+)*"
        r"(?:confused|mixed up|misunderstood|mistook|was mistaken)\b", content, re.I,
    ) or not re.search(r"\b(?:whose|ownership|owners?|belong(?:ed|s)? to)\b", content, re.I):
        return False
    from app.core.memory.promise_evidence import source_clause

    originals = {row.id: row.content for row in rows}
    for item in evidence:
        clause = source_clause(item["quote"], originals[item["message_id"]])
        quote = re.sub(r'“[^”]*”|"[^"]*"', "", clause)
        # A speaker can repeat the alleged mistake as an incredulous question.
        quote = re.sub(r"[^.!?]*\?", " ", quote)
        if re.search(
            r"(?:^|[.!?,;:]\s*)I\s+(?:actually |initially |had |was )*"
            r"(?:confused|mixed\b[^.!?]{0,50}\bup|mistook|misunderstood|was wrong|"
            r"(?:thought|assumed|believed|didn['’]t know)\b[^.!?]{0,100}"
            r"\b(?:mine|yours|his|hers|theirs|whose|belonged|owned)\b)", quote.strip(), re.I,
        ):
            return False
    return True


def unsupported_clock(content, quotes):
    """Check stated clocks, never timestamps or derived freshness deadlines.

    This deliberately does not infer event timing from when a record was saved.
    It covers numeric clocks, not general temporal entailment.
    """
    def clocks(text):
        result = set()
        for match in _CLOCK.finditer(text):
            hour, minute, suffix, whole_hour, whole_suffix = match.groups()
            h, m, period = int(hour or whole_hour), int(minute or 0), suffix or whole_suffix
            if period and 1 <= h <= 12:
                h = h % 12 + (12 if period.casefold() == "pm" else 0)
            elif period or h > 23:
                continue
            result.add((h, m))
        return result

    return bool(clocks(content) - clocks(" ".join(quotes)))


_SUBSTITUTION = re.compile(
    r"\bI (?:used|took|tried|picked|chose|went with) [\w'’ -]{1,60} instead of "
    r"[\w'’ -]{1,60}[.!]?(?:\s+It went [\w -]+[.!]?)?$", re.I)
_TASTE_REPORT = re.compile(
    r"\b(?:prefer\w*|lik(?:e|ed)|lov\w*|enjoy\w*|hate\w*|favou?rite|rather|better)\b", re.I)
_INCIDENT = re.compile(
    r"I (?:[a-z]+ed|took|put|set|brought|gave|sat|stood|went|got) (?:[a-z]+ )?"
    r"(?:an?|the|my|your|some) [\w -]{1,70}[.!]?", re.I)
_STANCE = re.compile(
    r"\b(?:prefer\w*|lik(?:e|ed)|love\w*|enjoy\w*|want\w*|need\w*|decid\w*|dislik\w*|"
    r"hate\w*|pick\w* instead|chose|favou?rite|habit|usually|always|regularly|"
    r"every|often|because|so that|rather|better|felt|keep|preferable|purpose|"
    r"to (?!the\b|my\b|your\b|an?\b)\w+)\b", re.I)
_ADDED_STANCE = re.compile(
    r"\b(?:prefer\w*|likes?|loves?|enjoys?|usually|habit\w*|routine\w*|"
    r"in order to|to (?:prepare|achieve|improve|signal|make sure|ensure|prevent|"
    r"avoid|align|clear|protect|enable))\b", re.I)


_CAUSE = re.compile(
    r"\b(?:because|due to|caused by|as a result of|owing to|on account of|thanks to)\b", re.I)


def stated_pattern(report):
    return (re.fullmatch(r"(?:I|My) [\w ’'-]{3,180}[.!]?", report, re.I)
            and _RECUR.search(report)
            and not timephrase.has_relative_deictic(report))


def unexplained_pattern(report, content):
    """A recurring association is worth retaining even when the proposed cause isn't."""
    return stated_pattern(report) and _CAUSE.search(content) and not _CAUSE.search(report)


def cited_correction(candidate, rows, session_key):
    """Only reuse a complete, explicitly corrected statement from a mislabeled proposal."""
    evidence = candidate.get("evidence")
    if (candidate.get("kind") not in {"fact", "event"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("temporal_type") != "durable"
            or candidate.get("basis") not in ("stated", "explicit correction")
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int):
        return False
    quote = evidence[0].get("quote")
    if (not isinstance(quote, str) or not re.fullmatch(
            r"(?:(?:a )?correction:|actually,) [\w ’'-]{1,200}[.!]?", quote, re.I)
            or not re.search(r"\b(?:instead of|(?:changed|moved|switched) from)\b", quote, re.I)
            or timephrase.has_relative_deictic(quote)):
        return False
    return any(row.role == "user" and row.session_id == session_key
               and row.id == evidence[0]["message_id"] and row.content == quote for row in rows)


def action_refusal(content, quotes):
    """Several unqualified accounts of doing things still don't report a motive."""
    if (len(quotes) == 1 and re.search(r"\bfirst time\b", quotes[0], re.I)
            and re.search(r"\b(?:felt|feels|feeling)\b", content, re.I)
            and not re.search(r"\b(?:felt|feel\w*|proud|pride|glad|thrilled|excited|"
                              r"happy|relie\w*|nervous|afraid|anxious|scared|sad|"
                              r"embarrass\w*|joy\w*|disappoint\w*)\b", quotes[0], re.I)):
        return "added_feeling"
    if (re.search(r"\b(?:prefers?|likes?|loves?|favou?rite)\b", content, re.I)
            and any(_SUBSTITUTION.search(q) for q in quotes)
            and not any(_TASTE_REPORT.search(re.sub(
                r"\blike (?:you|they) suggested\b", "", q, flags=re.I)) for q in quotes)):
        return "substitution_as_taste"
    if quotes and _ADDED_STANCE.search(content) and all(
            _INCIDENT.fullmatch(line.strip()) and not _STANCE.search(line) for line in quotes):
        return "added_stance"
    if len(quotes) == 1 and re.match(r"^I .{1,160} for the first time\b", quotes[0], re.I):
        if not re.search(r"\bfirst\b", content, re.I) or (
                re.search(r"\bfirst time since\b", quotes[0], re.I)
                and not re.search(r"\bsince\b", content, re.I)):
            return "lost_first"
    return None


def refusal(content, quotes, basis):
    if not isinstance(basis, str) or basis not in {"reported", "inferred"}:
        return "invalid_claim_basis"
    if (basis == "reported" and re.search(
            r"\b(?:plans?|intends?|decided|going) to\b|\bwill\b",
            content, re.I) and not re.search(r"\b(?:maybe|might|possibly|could|if)\b",
                                              content, re.I)
            and quotes and all(re.search(
                r"\bI(?:['’]d| would| might| could) (?:probably |maybe )?"
                r"(?:try|test|use|experiment|explore|consider|start|go|choose|pick|make)\b",
                q, re.I)
                and not re.search(r"\bI(?:['’]ll| will| plan to| intend to| decided to)\b", q, re.I)
                for q in quotes)):
        return "possibility_as_plan"
    if unsupported_clock(content, quotes):
        return "unsupported_clock"
    if re.search(r"\b(?:promis\w*|committ\w*|vowed|pledged)\b", content, re.I):
        from app.core.memory.promise_evidence import ownership_refusal

        supported = any(
            not ownership_refusal(quote, quote, allow_conditional=True)
            or (re.search(r"\b(?:promis\w*|committ\w*|vowed|pledged)\b", quote, re.I)
                and not _NONACTUAL.search(quote))
            for quote in quotes
        )
        if quotes and not supported:
            return "unsupported_commitment"
    if basis == "inferred" and not re.search(
        r"\b(?:may|might|seems?|appears?|possibly|possible|perhaps)\b", content, re.I,
    ):
        return "unhedged_inference"
    if _RECUR.search(content) and not any(_RECUR.search(quote) for quote in quotes):
        return "unsupported_frequency"
    if (_CONDITION.search(" ".join(quotes)) and not _CONDITION.search(content)
            and basis == "reported"):
        return "lost_condition"
    def bare_return(quote):
        match = _BARE_RETURN.search(quote)
        if not match:
            return False
        remaining = quote[match.end():].strip(" .!,:;0123456789")
        return not remaining or remaining.endswith("?")

    if (basis == "reported" and re.search(
            r"\b(?:returned|back)\s+(?:from|after)\b|\b(?:plans?|intends?)\b", content, re.I)
            and quotes and all(bare_return(q) for q in quotes)):
        return "unreported_return_detail"
    if _COMPLETE.search(content):
        from app.core.memory.reported_timing import quoted_condition

        if quoted_condition(content, quotes):
            return None
        if (basis == "reported" and len(quotes) == 1
                and re.fullmatch(r"I (?:never (?:finished|completed|submitted|sent)"
                                 r"|plan to complete) [\w -]+[.!]?",
                                 quotes[0])
                and re.fullmatch(r"[\w '-]+ said, “" + re.escape(quotes[0]) + "”", content)):
            return None  # The entire claim is a verbatim denial or intention.
        actual = [q for q in quotes if not _NONACTUAL.search(q)]
        stated = any(_COMPLETE.search(q) or re.search(r"\b(?:done|all set)\b", q, re.I)
                     for q in actual)
        # Regular past-tense action can support 'completed': brushed -> brushing.
        past = {word[:-2].lower() for q in actual for word in re.findall(r"\b\w{5,}ed\b", q)}
        action = any(re.search(r"\b" + re.escape(root) + r"(?:ing|ed)?\b", content, re.I)
                     for root in past if len(root) > 3)
        if not stated and not action:
            return "unreported_completion"
    return None


_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
          r"aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DUE_DAY = re.compile(
    r"(?P<item>[\w'-]+(?: [\w'-]+){0,5}?) "
    r"(?:deadline is|has a deadline of|is due(?: on)?) "
    r"(?P<day>\d{4}-\d\d-\d\d|" + _MONTH + r" \d{1,2},? \d{4}|\d{1,2} "
    + _MONTH + r" \d{4})[.!]?",
    re.I,
)


def cited_due_day(candidate, rows, session_key, user_name):
    """Recover a missing timing receipt only for a matching, explicit due day."""
    from app.core.memory.promise_evidence import source_clause, supported_deadline

    evidence = candidate.get("evidence")
    if (not user_name or candidate.get("kind") not in ("fact", "event")
            or candidate.get("basis", "reported") != "reported"
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict)):
        return candidate
    content = str(candidate.get("content") or "").strip().replace("’", "'")
    prefix = user_name.replace("’", "'") + "'s "
    if not content.casefold().startswith(prefix.casefold()):
        return candidate
    claim = _DUE_DAY.fullmatch(content[len(prefix):])
    if not claim or re.search(r"\b(?:if|unless|maybe|possibly|tentative|proposed|"
                              r"provisional|hypothetical)\b", claim["item"], re.I):
        return candidate
    item = evidence[0]
    quote = item.get("quote")
    row = next((r for r in rows if r.session_id == session_key and r.role == "user"
                and r.id == item.get("message_id")), None)
    if not row or not isinstance(quote, str) or not quote:
        return candidate
    clause = source_clause(quote, row.content)
    source = _DUE_DAY.fullmatch(clause[3:]) if clause.lower().startswith("my ") else None
    if (not source or source["item"].casefold() != claim["item"].casefold()
            or source["day"].lower() != claim["day"].lower() or source["day"] not in quote):
        return candidate
    timing = {"message_id": row.id, "quote": source["day"]}
    if candidate.get("event_time_evidence") not in (None, timing):
        return candidate
    anchor = timephrase.parse_iso(getattr(row, "created_at", None))
    when, precision = supported_deadline(source["day"], row.content, anchor)
    if (not when or precision != "day" or when.date() <= anchor.astimezone().date()):
        return candidate
    return {**candidate, "temporal_type": "future_plan", "event_time_evidence": timing}


def event_support(candidate, sources):
    """Unknown event time stays unknown; precision comes from a literal phrase."""
    from app.core.memory.promise_evidence import supported_deadline

    result = {"event_time": None, "precision": "unknown"}
    value = candidate.get("event_time_evidence")
    if not isinstance(value, dict) or type(value.get("message_id")) is not int:
        return result
    row = sources.get(value["message_id"])
    if row is None:
        return result
    quote = value.get("quote")
    anchor = timephrase.parse_iso(row.created_at)
    past = candidate.get("temporal_type") == "past_event"
    when, precision = supported_deadline(quote, row.content, anchor, past_weekday=past)
    if when is None:
        return result
    if precision == "day" and candidate.get("temporal_type") != "future_plan":
        when = when.replace(hour=0, minute=0)
    if past and when > anchor:
        return result
    result.update(event_time=when.isoformat(), precision=precision,
                  message_id=row.id, quote=quote, source_recorded_at=str(row.created_at))
    return result


def only_restates_action(belief: str, question: str, reply: str) -> bool:
    """An affirmative echo stopping before a stated reason cannot settle it.

    Only abstain on a literal match. Let the judge handle paraphrases, denials
    and qualifications, including replies that add a different purpose.
    """
    if not question:
        return False
    words = re.findall(r"[\w']+", reply.casefold())
    if words and words[0] in {"yes", "yeah", "yep", "yup"}:
        words = words[1:]
    if words[:1] == ["i"]:
        words = words[1:]
    if words[:1] == ["do"]:
        words = words[1:]
    if len(words) < 2:
        return False
    asked = re.findall(r"[\w']+", question.casefold())
    if asked[:2] == ["do", "you"]:
        asked = asked[2:]
    if asked[:len(words)] != words:
        return False
    rest = asked[len(words):]
    if not rest or rest[0] not in {"because", "to", "so", "for", "since"}:
        return False
    # Confirming the action alone does not rank it above alternatives,
    # even if a subsequent assistant reply supplied those alternatives.
    if (re.search(r"\b(?:prefers?|favou?rs?|would rather)\b", belief, re.I)
            and not re.search(r"\b(?:prefer|favou?r|rather)\b", reply, re.I)):
        return True
    from app.core.concepts.hypothesis_expression import subject_words

    # A question can itself go beyond the belief under test.
    detail = subject_words(" ".join(rest[1:])) - subject_words(" ".join(words))
    return bool(detail & subject_words(belief))
