"""Keep a speaker's response to a particular interaction in that episode."""
import re

from app.core.infra import timephrase

_RESPONSE = re.compile(
    r"(?:I felt (?P<feeling>[\w -]{1,50}) when you (?P<action>[\w -]{2,100})[.!]"
    r"(?: That['’]s why that (?P<occasion>[\w -]{2,30}) was special[.!])?|"
    r"The (?P<moment>[\w -]{1,60}) that mattered was when you (?P<act>[\w -]{2,100})[.!] "
    r"I felt (?P<felt>[\w -]{1,50})[.!]?)", re.I)
_QUALIFICATION = re.compile(
    r"\b(?:always|often|every|whenever|usually|again|sometimes|if|unless|"
    r"prefer|want|please|promise|should|wish|imagine|might|would|could|"
    r"because|need|said|told|asked|never|not|typically|repeatedly|myself|yourself)\b", re.I)


def response_to_moment(text, speaker):
    if len(text) > 240 or _QUALIFICATION.search(text) or timephrase.has_relative_deictic(text):
        return ""
    match = _RESPONSE.fullmatch(text)
    if not match:
        return ""
    feeling = match["feeling"] or match["felt"]
    occasion = match["occasion"] or match["moment"]
    if re.search(r"\b(?:I|you|we|me|my|your|our|us)\b", feeling + " " + (occasion or ""), re.I):
        return ""
    roles = {"i": speaker, "me": speaker, "my": speaker + "'s", "you": "Aiko",
             "your": "Aiko's", "our": "their"}
    action = re.sub(r"\b(?:I|me|my|you|your|our)\b", lambda m: roles[m[0].lower()],
                    match["action"] or match["act"], flags=re.I)
    line = f"{speaker} felt {feeling} when Aiko {action}."
    if occasion:
        line += f" That {occasion} mattered to {speaker}."
    return line


def reported_moment(candidate, rows, session_key, user_name):
    evidence = candidate.get("evidence")
    if (candidate.get("kind") not in {"preference", "fact", "event"}
            or candidate.get("destination", "memory") != "memory"
            or candidate.get("basis", "reported") != "reported"
            or not isinstance(evidence, list) or len(evidence) != 1
            or not isinstance(evidence[0], dict) or type(evidence[0].get("message_id")) is not int
            or any(candidate.get(key) is not None for key in (
                "supersedes_memory_id", "contextual_relation", "follow_through", "observation"))):
        return candidate
    item = evidence[0]
    row = next((r for r in rows if r.id == item["message_id"] and r.session_id == session_key
                and r.role == "user"), None)
    if row and (item.get("quote") == row.content or (
            ". " in row.content and item.get("quote") == row.content.partition(". ")[0] + ".")):
        wording = response_to_moment(row.content, user_name)
        if (item.get("quote") == row.content and not timephrase.has_relative_deictic(row.content)
                and re.fullmatch(r"I (?:took|chose|tried|picked|ordered|used|wore) [\w -]{2,100}"
                                 r" (?:just this once|for (?:this|that) one [\w -]{2,40})[.!]?",
                                 row.content)):
            wording = f'{user_name} reported a single occasion, “{row.content}”'
        if wording:
            return dict(content=wording, kind="event", temporal_type="past_event", basis="reported",
                        salience=candidate.get("salience", .5),
                        evidence=[{"message_id": row.id, "quote": row.content}])
    return candidate


def separate_moments(candidates, rows, session_key, user_name):
    """Split only when every citation independently supports a complete personal response."""
    for candidate in candidates:
        items = candidate.get("evidence")
        if (not isinstance(items, list) or not 2 <= len(items) <= 4
                or not all(isinstance(item, dict) for item in items)):
            yield candidate
            continue
        parts = []
        seen = set()
        for item in items:
            single = {**candidate, "evidence": [item]}
            part = reported_moment(single, rows, session_key, user_name)
            if part is single or item["message_id"] in seen:
                break
            seen.add(item["message_id"])
            parts.append(part)
        if len(parts) == len(items):
            yield from parts
        else:
            yield candidate
