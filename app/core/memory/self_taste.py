"""Recover a proposed taste only from an unambiguous, current assistant declaration."""
import re

from app.core.infra import timephrase
from app.core.memory.promise_evidence import source_clause
from app.core.memory.reference_scope import CREATION, personal_reading

# A cue for the existing extraction call, never a request to create a note.
_TASTE = re.compile(
    r"\b(?:I (?:[\w'’]+ ){0,3}(?:like|love|enjoy|prefer|adore|dislike|hate|go for)\b|"
    r"my favou?rite\b|I['’]m (?:fond of|drawn to|partial to)\b)", re.I)
_DECLARATION = re.compile(
    r"^(?:I (?:(?:usually|generally|especially|really|always|tend to|don['’]t|do not|no longer) )?"
    r"(?:like|love|enjoy|prefer|adore|dislike|hate)|I (?:usually|generally|always) go for|"
    r"I['’]m (?:fond of|drawn to|partial to)|my favou?rite [\w -]{1,60} (?:is|are)) ", re.I)
_LOCAL = re.compile(
    r"\b(?:this|that one|these|those|here|now|for once|for the moment|"
    r"at the moment|in the mood|just for|for (?:the|our) next|maybe|perhaps|probably|"
    r"might|would|could|imagine|apparently|suppose|guess|seems?|feels?)\b|"
    r"\b(?:like|prefer|love|enjoy) (?:it|them|that)(?:[.!]|$)|"
    r"[?\"“”\[\]<>]", re.I)
_PERFORMANCE = re.compile(
    r"\b(?:pretend|role[ -]?play|act as|in character|(?:say|repeat|read) (?:after me|"
    r"exactly|this|the line)|quote|translate|recite|write (?:me )?(?:a|an|the))\b", re.I)
_OCCASION = re.compile(
    r"^(?:the (?!way\b|sound of\b|smell of\b|taste of\b)|your |that |the idea of |"
    r"you\b|one of |how (?:you|it|this|that)\b)", re.I)
_RETRACTED = re.compile(
    r"\b(?:just kidding|only joking|not sure|not really|just quoting|scratch that|"
    r"take that back|I mean(?:t)?|actually,? I don['’]t)\b", re.I)


_GENERAL_QUALITY = re.compile(
    r"the (?!idea\b)\w+ of (?!(?:the|some|my|our|your|their|his|her|its|these|those|"
    r"this|that|a|an|two|three)\b)(?:[a-z-]+ ){0,2}[a-z-]{2,}s"
    r"(?: (?:at|in|on) (?!the\b|our\b|my\b|your\b)(?:[a-z-]+ ){0,2}[a-z-]{2,}s)?[.!]?")


def _occasion(subject):
    # A definite article may belong to a quality of a class of things.
    # An individual object still supplies only an impression.
    return _OCCASION.match(subject) and not _GENERAL_QUALITY.fullmatch(subject)


def taste_terms(line):
    """Split an admitted literal self declaration without treating a loss as a dislike."""
    match = _DECLARATION.match(line)
    if not match or _LOCAL.search(line) or _RETRACTED.search(line):
        return None
    words = match.group().casefold().replace("’", "'")
    subject = line[match.end():].rstrip(".! ").casefold()
    if not subject or _occasion(subject) or timephrase.has_relative_deictic(line):
        return None
    negative = bool(re.search(r"\b(?:hate|dislike)\b", words))
    if "no longer" in words or "don't " in words or "do not " in words:
        return ("stop_dislike" if negative else "stop_like", subject.removesuffix(" anymore"))
    return ("dislike" if negative else "like", subject)


def taste_reminder(rows):
    ids = [str(row.id) for row in rows
           if row.role == "assistant" and _TASTE.search(row.content)]
    if not ids:
        return ""
    user_ids = [str(row.id) for row in rows
                if row.role == "user" and _TASTE.search(row.content)]
    if user_ids:
        return (
            "Consider each speaker's own words independently. Check user message_id "
            + ", ".join(user_ids) + " for preferences and Aiko message_id "
            + ", ".join(ids) + " for her own tastes (kind=self, temporal_type=preference). "
            "Keep both where supported. Copy full conditions. Skip quotations, roleplay "
            "and passing reactions."
        )
    return (
        "Check Aiko's own words in message_id " + ", ".join(ids) + ". If she expresses "
        "a general taste, keep her full first-person sentence as kind=self, "
        "temporal_type=preference, including dislikes and conditions. Leave passing "
        "reactions, roleplay and quotations out. A question about taste proves none. "
        "Keep the other speaker's own stated preference separately."
    )


_ATTRIBUTED = re.compile(
    r"^(?:[\w'-]+|the user) (?:usually |generally |really )?"
    r"(?:likes|loves|prefers|enjoys|dislikes|hates|adores|values|cares about|is fond of|"
    r"(?:does not|doesn['’]t) (?:like|love|enjoy|prefer))\b", re.I)


_SHARED_TRIAL = re.compile(
    r"^(?:first[, ]+)?we (?:tried|tested|compared|experimented with|"
    r".{1,100},? then we)\b", re.I)
_STANCE = re.compile(
    r"\b(?:I|me|my|prefer\w*|lik(?:e|ed)|love\w*|enjoy\w*|chose|agreed|"
    r"dislike\w*|hate\w*|favou?rite|better|best|usually|always|decided)\b", re.I)
_CHOICE = re.compile(
    r"^I(?:['’]ll| will) (?:stick with|keep using)\b", re.I)


def align_private_choice(candidate, rows, session_key):
    """Keep the first-person choice itself, including exceptions outside a short span."""
    content = candidate.get("content") or ""
    evidence = candidate.get("evidence")
    if not isinstance(content, str):
        return candidate
    if evidence is None and _DECLARATION.match(content):
        # Older plain tags have no speaker citation. A verbatim line from
        # the other side alone cannot establish Aiko's preference.
        words = re.compile(r"(?<!\w)" + re.escape(content.rstrip(".! ")) + r"(?!\w)", re.I)
        owners = {r.role for r in rows if r.session_id == session_key
                  and words.search(r.content)}
        return None if "user" in owners and "assistant" not in owners else candidate
    if candidate.get("temporal_type") != "preference":
        return candidate
    if not isinstance(evidence, list) or len(evidence) != 1 or not isinstance(evidence[0], dict):
        return candidate
    item = evidence[0]
    row = next((r for r in rows if r.session_id == session_key and r.role == "assistant"
                and r.id == item.get("message_id")), None)
    quote = item.get("quote")
    if (not row or type(item.get("message_id")) is not int or not isinstance(quote, str)
            or not quote.strip() or row.content.count(quote) != 1):
        return None
    line = source_clause(quote, row.content)
    if not _CHOICE.match(line):
        if not (_DECLARATION.match(content) or _ATTRIBUTED.match(content)
                or re.search(r"\b(?:prefers|likes|loves|dislikes|enjoys)\b", content, re.I)):
            return candidate
        return align_taste(candidate, rows, session_key, ())
    previous = next((r.content for r in reversed(rows)
                     if r.session_id == session_key and r.role == "user" and r.id < row.id), "")
    if (len(line) > 350 or line not in row.content or _PERFORMANCE.search(previous)
            or CREATION.search(previous) or _RETRACTED.search(row.content)
            or timephrase.has_relative_deictic(line) or re.search(r'[?"“”<>\[\]]', line)
            or re.search(r"[.!?]\s", line)):
        return None
    # A decision is useful on its own. It needn't be a general preference.
    return dict(candidate, content=line, temporal_type="durable",
                evidence=[{"message_id": row.id, "quote": line}])


def _only_prompted(content, evidence, turns):
    """Their question or bare description may invite an opinion without expressing one."""
    if not _ATTRIBUTED.match(content):
        return False
    responded = False
    trials_only = True
    for item in evidence:
        if not isinstance(item, dict) or type(item.get("message_id")) is not int:
            return False
        row = turns.get(item["message_id"])
        quote = item.get("quote")
        if (row is None or row.role != "user" or not isinstance(quote, str)
                or not quote.strip() or quote not in row.content):
            return False
        line = source_clause(quote, row.content)
        # A dictated first-person line belongs to neither speaker as testimony.
        if re.match(r"^(?:(?:can|could|would) you )?(?:please )?(?:repeat|say|translate|"
                    r"recite|read aloud)\b", line, re.I):
            return True
        if _SHARED_TRIAL.match(line) and not _STANCE.search(line):
            continue
        trials_only = False
        if not re.match(r"^(?:(?:do|did|would) you|what do you|how do you)\b", line, re.I):
            if re.search(r"\b(?:I|me|my|we|us|our|like|love|enjoy|prefer|adore|dislike|"
                         r"hate|favou?rite)\b", line, re.I):
                return False
        following = next((r for r in turns.values() if r.id > row.id), None)
        if following and following.role == "assistant":
            responded |= bool(personal_reading(following.content)
                              or _TASTE.search(following.content))
    return trials_only or responded


_VALUE = re.compile(r"^I (?:value|care about) (?!it\b|them\b|you\b|that\b)\w", re.I)


def _own_value(candidate, row, quote, prior):
    """Preserve the spoken principle, without inferring one from a choice."""
    source = row.content.strip()
    if not (_VALUE.match(source) and _VALUE.match(quote)):
        return None
    # Keep an explicit tradeoff alongside its condition. A second unrelated
    # sentence or later qualification needs its own assessment.
    sentences = re.split(r"(?<=[.!?])\s+", source)
    if (len(sentences) > 2 or (len(sentences) == 2 and not re.match(
            r"I(?:['’]d| will) (?:give up|sacrifice|forgo|accept) ", sentences[1], re.I))):
        return None
    if (len(source) > 350 or _LOCAL.search(source) or _RETRACTED.search(source)
            or _PERFORMANCE.search(prior) or CREATION.search(prior)
            or timephrase.has_relative_deictic(source) or personal_reading(source)
            or row.content.count(quote) != 1):
        return None
    return dict(candidate, kind="self", temporal_type="durable", content=source,
                evidence=[{"message_id": row.id, "quote": source}],
                basis="reported", provenance="inferred")


def align_taste(candidate, rows, session_key, context_rows):
    """Discard the model's paraphrase, including any new reason or broadening.

    Only correct the kind of a proposed taste. Do not mine uncited remarks,
    resolve pronouns, transfer a correction or borrow another speaker's words.
    """
    kind = candidate.get("kind")
    content = str(candidate.get("content") or "")
    if (kind not in {"preference", "self", "fact"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("temporal_type", "durable") not in {"durable", "preference"}
            or any(candidate.get(key) is not None for key in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "event_time", "event_time_evidence"))):
        return candidate
    evidence = candidate.get("evidence")
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 4:
        return candidate
    turns = {row.id: row for row in rows if row.session_id == session_key}
    if kind != "self" and _only_prompted(content, evidence, turns):
        return None
    if len(evidence) == 1 and isinstance(evidence[0], dict):
        item = evidence[0]
        mid, quote = item.get("message_id"), item.get("quote")
        row = turns.get(mid) if type(mid) is int else None
        if (row and row.role == "assistant" and isinstance(quote, str)
                and _VALUE.match(quote) and quote in row.content):
            prior = next((r.content for r in reversed((*context_rows, *rows))
                          if r.session_id == session_key and r.id < mid and r.role == "user"), "")
            return _own_value(candidate, row, quote, prior)
    if not (_DECLARATION.match(content) or _ATTRIBUTED.match(content)
            or (kind in {"preference", "self"} and content.startswith(("Aiko ", "Aiko's ")))
            or (kind == "self" and candidate.get("temporal_type") == "preference")):
        return candidate
    citations = []
    for item in evidence:
        if not isinstance(item, dict) or type(item.get("message_id")) is not int:
            return candidate
        row = turns.get(item["message_id"])
        quote = item.get("quote")
        if (not row or row.role != "assistant" or not isinstance(quote, str)
                or not quote.strip() or quote not in row.content):
            return candidate
        line = source_clause(quote, row.content)
        prior = next((r.content for r in reversed((*context_rows, *rows))
                      if r.session_id == session_key and r.id < row.id and r.role == "user"), "")
        if personal_reading(line):
            # Preserve scoped notes, but never give an imagined liking a preference label.
            if kind == "self" and candidate.get("temporal_type") == "preference":
                return None
            return candidate
        declaration = _DECLARATION.match(line)
        if (not declaration and not _TASTE.search(line)
                and not _DECLARATION.match(content) and not _ATTRIBUTED.match(content)
                and candidate.get("temporal_type") != "preference"):
            return candidate
        if (not declaration or len(line) > 350 or line not in row.content
                or row.content.count(quote) != 1 or _occasion(line[declaration.end():])
                or re.search(r"[.!?]\s", line) or _LOCAL.search(line)
                or timephrase.has_relative_deictic(line) or _RETRACTED.search(row.content)
                or _PERFORMANCE.search(prior) or CREATION.search(prior) or not _TASTE.search(quote)
                or (citations and line != citations[0]["quote"])):
            # An unsupported self declaration must not become a general taste
            # simply because the model happened to choose the correct kind.
            return None if kind == "self" else candidate
        citations.append({"message_id": row.id, "quote": line})
    return dict(candidate, content=line, kind="self", temporal_type="preference",
                evidence=citations, basis="reported", provenance="inferred")
