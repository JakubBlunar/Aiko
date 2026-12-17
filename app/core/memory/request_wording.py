"""Recognize a bounded, single activity request whose full wording can be retained."""
import re

from app.core.infra import timephrase


CHANGE = re.compile(r"\b(?:instead|no longer|changed my mind|changed preference)\b", re.I)
ADDITION = re.compile(r"\b(?:also|as well|too)\b", re.I)
_REQUEST = re.compile(
    r"(?:for|during|while|when) ([a-z][a-z -]{1,55}),\s*"
    r"(?:please |I (?:prefer|want|would like) (?:you to|it when you) )([^.!?;]+)[.!]?", re.I,
)
_COMPLEX = re.compile(
    r"\b(?:except|unless|until|if|instead of|before|after|once|this|next|last|only on)\b|\d", re.I,
)


_REPORT = re.compile(
    r'\b(?P<who>[\w-]+)\s+(?:said|wrote|texted|messaged|replied|asked|declared|declares|'
    r'told me|emailed|posted|says|writes|asks)\s*[:,]?\s*["“](?P<body>[^"”\n]+)["”]', re.I,
)
_NEED = re.compile(
    r"\b(?:I (?:need|want|prefer|like|love|always|usually)|please|could you|would you)\b", re.I,
)
_DIRECT = re.compile(
    r"(?:please remember(?: this)?[,:]?\s+|remember(?: this)?[,:]?\s+)?"
    r"(?:(?:when|while|during|for) [^,.:;?!]{2,80},\s*)?"
    r"(?:please |I (?:need|want|prefer) (?:you to|it when you) )[^.!?;]+[.!]?", re.I,
)


_SCOPED = re.compile(
    r"(?:please remember(?: this)?[,:]?\s+|remember(?: this)?[,:]?\s+)?"
    r"(?P<body>(?:(?:when|while|whenever) (?:we|I) [a-z -]{2,70}|"
    r"(?:for|during) (?:our|my) [a-z -]{2,65}s),\s*"
    r"(?:please |I need )(?P<action>[\w ’'-]+)[.!]?)", re.I,
)
_TRAILING_SCOPE = re.compile(
    r"(?P<body>please (?P<action>[\w ’'-]{2,70}?) (?:when|while|whenever) "
    r"(?:we|I) [a-z ’'-]{2,70}[.!]?)", re.I,
)
_NON_SINGLE = re.compile(
    r"\b(?:and|or|but|then|also|too|this|that|next|last|once|just|only|instead|"
    r"never|not|no|perhaps|maybe|could|would|might|one|another|now|later)\b|\d", re.I,
)


def single_request(candidate, message, quote, user_name):
    """Render a single scoped request identically without merging other facts by turn."""
    if (candidate.get("kind") not in {"fact", "preference", "self_tagged"}
            or candidate.get("temporal_type", "durable") not in {"durable", "preference"}
            or candidate.get("basis", "reported") != "reported" or len(message) > 240
            or any(candidate.get(k) is not None for k in (
                "supersedes_memory_id", "contextual_relation", "follow_through",
                "observation", "event_time", "event_time_evidence"))
            or not re.match(r"(?:(?:when|while|during|for) [\w ’'-]{2,75}, )?"
                            rf"(?:{re.escape(user_name)}|the user) "
                            r"(?:asks?|asked|requests?|requested|needs?|requires?|"
                            r"wants?|prefers?)\b",
                            candidate["content"], re.I)):
        return None
    match = _SCOPED.fullmatch(message) or _TRAILING_SCOPE.fullmatch(message)
    if (not match or _NON_SINGLE.search(match["body"]) or CHANGE.search(message)
            or timephrase.has_relative_deictic(match["body"])
            or not (set(match["action"].casefold().split())
                    & {w for w in re.findall(r"\w+", quote.casefold()) if len(w) >= 4})):
        return None
    return match["body"]


def borrowed_request(message, quote, claim, user_name):
    """A first-person request inside attributed speech belongs to the quoted speaker."""
    if not re.match(
        rf"(?:{re.escape(user_name)}|the user|I)\s+(?:asks?|asked|requested|requests?|needs?|"
        r"requires?|prefers?|wants?|likes?|loves?|always|usually)\b", claim, re.I,
    ):
        return False
    for report in _REPORT.finditer(message):
        who = report["who"].casefold()
        if who in {"i", "we", user_name.casefold()} or not _NEED.search(report["body"]):
            continue
        if (quote.casefold() in report[0].casefold()
                or report["body"].casefold() in quote.casefold()):
            # Leave independent adoption or an identical unquoted request for ordinary review.
            rest = message[:report.start()] + message[report.end():]
            if not _NEED.search(rest):
                return True
    return False


def requested_action(message, quote, claim):
    """A single request supports what was asked, not an undertaking by the listener."""
    if (len(message) > 240 or len(quote.split()) < 2 or not _DIRECT.fullmatch(message)
            or any(token in message for token in ("[[", "]]", "<", ">"))
            or not re.match(r"(?:\w+|the assistant) (?:will|agreed to|promised to|should|"
                            r"would|intends to|committed to)\b", claim, re.I)):
        return False
    return not timephrase.has_relative_deictic(message)


def request_activity(quote):
    if len(quote) > 160 or _COMPLEX.search(quote) or timephrase.has_relative_deictic(quote):
        return None
    match = _REQUEST.fullmatch(quote)
    if not match or re.search(r"\b(?:when|while|during|whenever|only|provided|from|"
                              r"on (?:week\w*|\w+days?))\b", match[2], re.I):
        return None
    return match[1].lower().strip()


def signal_exchange(request, suggestion, response):
    """Recognize a bounded request and its immediate reply, without inferring assent."""
    if (not re.fullmatch(r"Please [\w ’'-]{3,80} (?:before|when|whenever|during) "
                         r"[\w ’'-]{2,90}[.!](?: I [\w ’'-]{2,70}[.!])?", request, re.I)
            or not re.fullmatch(r"(?:How about I |I could |Would you like me to |What if I )"
                                r"[\w ’'-]{3,100}[.?!]", suggestion, re.I)
            or timephrase.has_relative_deictic(request)):
        return ""
    if (re.fullmatch(r"Yes, [\w ’'-]{4,80}[.!](?: [\w ’'-]{3,48}[.!])?", response, re.I)
            and not re.search(r"\b(?:not|but|unless|if|except|never|instead|maybe)\b",
                              response, re.I)
            and re.search(r"\b(?:perfect|works|do that|let's|let’s|sounds good)\b",
                          response, re.I)):
        def subjects(words):
            return {word.removesuffix("es").removesuffix("s")
                    for word in re.findall("[a-z]{3,}", words.lower())} - {
                        "how", "about", "first", "would", "you", "could", "like", "what",
                        "that", "and", "then", "before", "after", "the", "with", "for"}

        if subjects(suggestion) & subjects(response):
            return "accepted"
    if re.fullmatch(r"(?:Could you|How about) [\w ’'-]{2,80} instead[\w ’'-]*\?", response, re.I):
        return "alternative"
    return "open"


def _ack_quote(item, ack):
    """Only for locating a reply. Neither the quote nor this row becomes testimony."""
    quote = item.get("quote")
    if not ack or item["message_id"] != ack.id or not isinstance(quote, str) or not quote.strip():
        return False
    return quote == ack.content or (
        len(quote) >= 8 and quote.replace('"', "'") in ack.content.replace('"', "'"))


def prepare_exchanges(candidates, rows, session_key, user_name):
    """Keep the request and response together when the collector separated the two.

    Only the viewer's own words become testimony. Aiko's reply can locate
    the exchange but is never evidence of what the viewer agreed to.
    """
    result = list(candidates)
    for i in range(len(rows) - 2):
        block = rows[i:i + 4]
        if (any(r.session_id != session_key for r in block)
                or [r.role for r in block[:3]] != ["user", "assistant", "user"]):
            continue
        first, offer, reply = block[:3]
        state = signal_exchange(first.content, offer.content, reply.content)
        if (state not in {"accepted", "alternative"}
                or timephrase.has_relative_deictic(reply.content)):
            continue
        # Reconstruct only from two actual, consecutive user reports. A single
        # unrelated note, working context or a partial assistant quote cannot trigger it.
        eligible = []
        answer = None
        ack = block[3] if len(block) == 4 and block[3].role == "assistant" else None
        for n, note in enumerate(result):
            sources = note.get("evidence")
            if (note.get("basis") != "reported" or note.get("kind") not in
                    {"event", "fact", "preference"} or note.get("destination", "memory") != "memory"
                    or any(note.get(k) is not None for k in ("observation", "follow_through",
                           "supersedes_memory_id", "contextual_relation"))
                    or not isinstance(sources, list) or not sources):
                continue
            if not all(isinstance(s, dict) and type(s.get("message_id")) is int
                       and (any(s["message_id"] == r.id and s.get("quote") == r.content
                                for r in block[:3]) or _ack_quote(s, ack)) for s in sources):
                continue
            if any(s["message_id"] in (first.id, reply.id) for s in sources):
                eligible.append(n)
            elif (state == "alternative" and ack
                  and re.match(r"^(?:Sure|Yes|Okay|Of course|I['’]ll)\b", ack.content)
                  and sources == [{"message_id": ack.id, "quote": ack.content}]):
                answer = n
        if not eligible and answer is not None:
            # Recover the two requests, never the claim that Aiko agreed.
            eligible.append(answer)
        if not eligible:
            continue
        note = result[eligible[0]]
        act = "proposed an alternative" if state == "alternative" else "accepted the suggestion"
        result[eligible[0]] = dict(
            content=f'{user_name} asked, “{first.content}” {user_name} {act}, “{reply.content}”',
            kind="preference", basis="reported", temporal_type="preference",
            salience=note.get("salience", .5),
            evidence=[{"message_id": r.id, "quote": r.content} for r in (first, reply)])
        for n in reversed(eligible[1:]):
            result.pop(n)
    return result


def request_exchange(candidate, rows, session_key, user_name):
    """Recover the speaker's side of a cited exchange without claiming mutual consent."""
    items = candidate.get("evidence")
    if (candidate.get("kind") != "preference" or candidate.get("basis") != "reported"
            or candidate.get("destination", "memory") != "memory"
            or not isinstance(items, list) or not 2 <= len(items) <= 4
            or any(candidate.get(key) is not None for key in (
                "observation", "follow_through", "supersedes_memory_id", "contextual_relation"))):
        return candidate
    offered = [r for r in rows if r.session_id == session_key]
    by_id = {r.id: r for r in offered}
    cited = set()
    for item in items:
        if not isinstance(item, dict) or type(item.get("message_id")) is not int:
            return candidate
        row = by_id.get(item["message_id"])
        if not row or not row.content.strip() or row.content != item.get("quote"):
            return candidate
        if len(row.content) > 240:
            return candidate
        cited.add(row.id)
    first = by_id[min(cited)]
    block = offered[offered.index(first):][:4]
    if (len(block) < 3 or [r.role for r in block[:3]] != ["user", "assistant", "user"]
            or not any(r.role == "assistant" and r.id in cited for r in block)
            or not cited <= {r.id for r in block}
            or not re.match(r"^Please .{2,100}\b(?:before|when|whenever|during)\b", first.content,
                            re.I)
            or not re.match(r"^(?:How about |I could |Would you like |What if )",
                            block[1].content, re.I)):
        return candidate
    keep = [first]
    response = block[2]
    if response.id in cited:
        if not re.fullmatch(r"(?:Yes, [\w ’'-]{4,80}[.!](?: [\w ’'-]{3,48}[.!])?|"
                            r"(?:Could you|How about) [\w ’'-]{2,80} instead[\w ’'-]*\?)",
                            response.content, re.I):
            return candidate
        keep.append(response)
    if any(timephrase.has_relative_deictic(r.content)
           or re.search(r'[<>\[\]"“”\n]', r.content) for r in keep):
        return candidate
    content = f'{user_name} asked, “{first.content}”'
    if len(keep) > 1:
        content += f' {user_name} replied, “{response.content}”'
    return dict(content=content, kind="preference", basis="reported",
                temporal_type="preference", salience=candidate.get("salience", .5),
                evidence=[{"message_id": r.id, "quote": r.content} for r in keep])


def original_change_wording(candidate, rows, session_key):
    """Keep earlier details out of a paraphrase when the whole changed request is available."""
    cited = candidate.get("evidence")
    if (candidate.get("kind") != "preference" or candidate.get("basis") != "reported"
            or not isinstance(cited, list) or len(cited) != 1 or not isinstance(cited[0], dict)):
        return None
    quote = cited[0].get("quote")
    if not isinstance(quote, str) or not CHANGE.search(quote) or not request_activity(quote):
        return None
    if any(row.id == cited[0].get("message_id") and row.role == "user"
           and row.session_id == session_key and row.content == quote for row in rows):
        return quote
    return None


_REVISED = re.compile(
    r"(?:(?:actually|on second thought)[, ]+(?:please )?|please |"
    r"(?:actually[, ]+)?(?:could|would) you (?:please )?|I(?:'d| would) (?:like|prefer) you to )"
    r"([a-z][^.!?;]{2,100}?) instead[.!?]?", re.I,
)
_ACK = re.compile(r"(?:ok(?:ay)?|sure|understood|got it|thanks for (?:telling|letting) me"
                  r"(?: know)?|sounds good|all right|of course|I['’]ll do that)[.!]?", re.I)


def _acknowledges(original, reply):
    if _ACK.fullmatch(reply.strip()):
        return True
    requested = _REQUEST.fullmatch(original)
    echo = re.fullmatch(r"(?:(?:sure|okay|of course)[, ]+)?I(?:['’]ll| will) (.+?)[.!]?",
                        reply.strip(), re.I)
    if not requested or not echo:
        return False
    action = re.sub(r"\bmy\b", "your", requested[2].casefold())
    return action == echo[1].casefold()


def immediate_changes(rows):
    """Offer adjacent user requests with an explicit replacement, within this new batch."""
    pairs = {}
    prior = None
    for row in rows:
        if row.role != "user":
            if (not prior or row.role != "assistant" or row.session_id != prior.session_id
                    or not _acknowledges(prior.content, row.content)):
                prior = None
            continue
        if (prior and row.session_id == prior.session_id and row.id > prior.id
                and change_in_activity(prior.content, row.content)):
            pairs[row.id] = (prior, row)
        prior = row
    return pairs


def change_in_activity(original, later):
    activity = request_activity(original)
    if not activity or CHANGE.search(original) or not CHANGE.search(later):
        return None
    if (len(later) > 160 or ADDITION.search(later)
            or re.search(r"\b(?:maybe|might|not|never)\b|[\"“”]", later, re.I)):
        return None
    if request_activity(later) == activity:
        return activity
    # Ellipsis can inherit the immediately preceding activity. A fresh scope,
    # condition, question or report cannot be silently folded into that request.
    match = _REVISED.fullmatch(later)
    if match and not re.search(r"\b(?:please|you|I)\b", later[:match.start(1)], re.I):
        if not re.match(r"[a-z]+ (?:it|that|them|the|my|a|an)\b", match[1], re.I):
            return None
    if (match and not _COMPLEX.search(later) and not timephrase.has_relative_deictic(later)
            and not re.search(r"\b(?:for|during|while|when|I|he|she|they|we|you|said|says|"
                              r"could|would|maybe|only|provided|pretend|imagine|apparently)\b|,",
                              match[1], re.I)):
        return activity
    return None


def cited_change(candidate, pairs):
    if (candidate.get("kind") != "preference" or candidate.get("basis") != "reported"
            or candidate.get("destination", "memory") != "memory"):
        return None
    evidence = candidate.get("evidence")
    if not isinstance(evidence, list) or len(evidence) != 2:
        return None
    if any(not isinstance(s, dict) or type(s.get("message_id")) is not int
           or not isinstance(s.get("quote"), str) for s in evidence):
        return None
    cited = {s["message_id"]: s["quote"] for s in evidence}
    pair = pairs.get(max(cited))
    if pair and all(cited.get(row.id) == row.content for row in pair):
        return pair
    return None


def _located_pair(candidate, by_id):
    evidence = candidate.get("evidence")
    if (candidate.get("kind") != "preference"
            or candidate.get("basis") not in ("reported", "explicit request", "explicit revision")
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("temporal_type", "durable") not in ("preference", "durable")
            or any(candidate.get(key) is not None for key in (
                "supersedes_memory_id", "observation", "follow_through",
                "contextual_relation", "event_time", "event_time_evidence",
                "strategy", "shorthand"))
            or not isinstance(evidence, list) or len(evidence) not in (1, 2)):
        return None
    cited = {ref["message_id"]: ref.get("quote") for ref in evidence
             if isinstance(ref, dict) and type(ref.get("message_id")) is int
             and isinstance(ref.get("quote"), str)}
    if len(cited) != len(evidence):
        return None
    pair = by_id.get(max(cited))
    if pair and cited.items() <= {row.id: row.content for row in pair}.items():
        return pair
    return None


def prepare_changes(candidates, pairs):
    """A full citation of either request can locate an unambiguous adjacent revision.

    Rebuild from both user messages. Admission replaces the draft's paraphrase,
    checks both sources, and keeps only the revision as current.
    """
    by_id = {row.id: pair for pair in pairs.values() for row in pair}
    prepared = []
    seen = set()
    for candidate in candidates:
        if pair := _located_pair(candidate, by_id):
            if pair[1].id in seen:
                continue
            seen.add(pair[1].id)
            candidate = {**candidate, "basis": "reported", "evidence": [
                {"message_id": row.id, "quote": row.content} for row in pair]}
        prepared.append(candidate)
    return sorted(prepared, key=lambda c: not cited_change(c, pairs))
