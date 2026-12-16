"""Source-cited summary clauses with explicit time and representation scope."""
import json
import re
from datetime import timedelta

from app.core.infra import timephrase
from app.core.conversation.digest_relations import (
    ground_draft_claims, repeats_unanchored_companion, reported_exchange, standalone_observation,
)
from app.core.memory.memory_origin import memory_origin
from app.core.memory.claim_fidelity import refusal


RULE = """
Decide the evidence first. Return {"connection":null, "claims":[{"source_ids":[ID],
 "text":"one short sentence",
 "scope":"history|current_state|intention|reported_pattern|interpretation|world_knowledge",
 "subject":"user|aiko|relationship|world"}]} with zero, one or two claims.
Use the source's subject for an individual report. "relationship" means
something shared by the user and Aiko. For a useful connection, set "connection"
to {"source_id":ID,"adds":"what this record explains or changes about the focus"}.
Otherwise keep it null. A separate fact you could append with "and" is not a
reason or outcome of the focus. Only the cited claims are stored. Start with the
focus ID. A companion may supply a purpose, observed outcome, explicit sequence,
exception or correction for this focus. Write from the selected IDs alone. A completed
action and the reason given for it are history, even if the reason describes
its intended benefit. Distinguish historical episodes, a
fresh explicit ongoing state, unresolved intentions and explicitly reported
patterns. Many notes or promises do not establish recurrence. Do not describe
old symptoms as an ongoing condition or ignore a later report of resolution.
Recording span is not symptom duration. Aiko's reflections remain hers, virtual
events remain virtual, and public advice remains attributed world knowledge.
A personal reading is Aiko's interpretation. Keep the image or feeling
attributed to her without adding an encounter or an enduring preference.
Keep qualifications and exceptions. Use dated historical wording when current
applicability is unknown. No hidden extra digest text: only these clauses are stored.
Keep advice, unaccepted offers, conditional arrangements and definite commitments
distinct. The source must support who is expected to act and the relation asserted,
not merely mention the same future action. Do not turn an interpretation into a
reported event, or a suggested benefit into an observed outcome. When a later
source reports a result, tell it as a result. Only attribute a motive when a
source gives the person's reason.

Treat the link itself as a fact. Keep a stated reason or event order in the
source's words. Co-occurrence leaves the reason open. Recording times and
similar settings leave the sequence open. When a companion adds a useful
detail, you can give each fact its own cited sentence without joining the events.
If a claim asserts why, a causal effect, or what came next, include "relation":
"cause" or "order" on that claim, even when the verb alone conveys the connection.

Example: focus 41 says Lee replaced a bag clasp. Source 52 gives Lee's reason:
"Lee replaced the bag clasp to keep the bag shut on trains." Source 63 describes a coat clasp.
The answer is {"connection":{"source_id":52,"adds":"why Lee replaced the bag clasp"},
"claims":[{"source_ids":[41,52],"text":"Lee replaced the bag clasp to keep the bag shut on trains.",
"relation":"cause","scope":"history","subject":"user"}]}. If source 52 merely
retells the repair, the answer is {"connection":null,"claims":[{"source_ids":[41],
"text":"Lee replaced the bag clasp.","scope":"history","subject":"user"}]}.
"""


def claim_fields_valid(claim):
    if not isinstance(claim, dict):
        return False
    text, ids = claim.get("text"), claim.get("source_ids")
    scope, subject = claim.get("scope"), claim.get("subject")
    return (isinstance(text, str) and 8 <= len(text.strip()) <= 600
            and claim.get("relation") in (None, "cause", "order")
            and not timephrase.has_relative_deictic(text)
            and isinstance(ids, list) and 1 <= len(ids) <= 4
            and all(type(mid) is int for mid in ids)
            and isinstance(scope, str) and scope in {
                "history", "current_state", "intention", "reported_pattern",
                "interpretation", "world_knowledge"}
            and isinstance(subject, str) and subject in {"user", "aiko", "relationship", "world"})


def parse_claims(raw, rows, now):
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        value = json.loads(raw[start:end])
        claims = value.get("claims")
        if (not rows or not isinstance(claims, list) or not 1 <= len(claims) <= 2
                or not all(claim_fields_valid(c) for c in claims)):
            return None
        offered = {int(row.id): row for row in rows}
        focus = rows[0]
        selected = {int(focus.id)}
        link = value.get("connection")
        if link is not None:
            if (not isinstance(link, dict) or type(link.get("source_id")) is not int
                    or not isinstance(link.get("adds"), str) or not link["adds"].strip()):
                return None
            companion = link["source_id"]
            if companion in selected or companion not in offered:
                return None
            selected.add(companion)
        # A verbatim focus sentence is supported by the focus alone. Check its
        # scope against that source after removing the redundant citation.
        cited = {mid for claim in claims for mid in claim["source_ids"]}
        if (link and len(claims) == 1 and int(focus.id) in cited and cited <= selected
                and claims[0]["text"].strip() == focus.content.strip()):
            claims = [dict(claims[0], source_ids=[int(focus.id)])]
        elif cited != selected:
            return None
        elif (link and all(c["scope"] == "history" for c in claims)
              and repeats_unanchored_companion(link["adds"], focus, offered[link["source_id"]])):
            standalone = standalone_observation(focus)
            if not standalone:
                return None
            claims = [standalone]
        claims = ground_draft_claims(claims, offered, focus)
        if not claims or not all(claim_fields_valid(c) for c in claims):
            return None
        result, validity = [], []
        for claim in claims:
            text, ids = claim["text"].strip(), claim["source_ids"]
            scope, subject = claim["scope"], claim["subject"]
            if any(mid not in offered for mid in ids):
                return None
            sources = [offered[mid] for mid in ids]
            if refusal(text, [row.content for row in sources], "reported"):
                return None
            if scope != "current_state" and re.search(
                r"\b(?:ongoing state|is experiencing|continues to|still suffers|"
                r"persistent cycle)\b",
                text, re.I,
            ):
                return None
            if scope != "reported_pattern" and re.search(
                r"\b(?:often|always|usually|regularly|repeatedly)\b", text, re.I,
            ):
                return None
            origins = [memory_origin(row) for row in sources]
            if any((getattr(row, "metadata", None) or {}).get("personal_reading")
                   for row in sources):
                if (scope != "interpretation" or subject != "aiko" or len(sources) != 1
                        or origins[0].mode != "interpretation" or claim.get("relation")):
                    return None
                # Preserve the voice and the comparison even if the draft calls
                # a made-up detail an event while labelling it an interpretation.
                original = sources[0].content.removeprefix("I said: ")
                if len(original) > 560 or timephrase.has_relative_deictic(original):
                    return None
                text = f'Aiko said, “{original}”'
            allowed = {subject, "relationship"} if subject in {"user", "aiko"} else {subject}
            if subject == "relationship":
                allowed = {"user", "aiko", "relationship"}
            if any(origin.subject not in allowed for origin in origins):
                return None
            intentions = any(origin.mode == "intention"
                             or getattr(row, "temporal_type", None) == "future_plan"
                             for origin, row in zip(origins, sources, strict=True))
            if intentions and scope != "intention":
                return None
            if scope == "intention" and not intentions:
                # The speech act happened. A verbatim report of it needn't
                # become a live plan, even if the model picked the latter scope.
                if (len(sources) != 1 or text != sources[0].content.strip()
                        or origins[0].mode not in {"observation", "declaration"}
                        or not reported_exchange(text)):
                    return None
                scope = "history"
            if scope in {"history", "reported_pattern", "current_state"} and any(
                origin.mode not in {"observation", "declaration", "virtual_event"}
                for origin in origins
            ):
                return None
            if scope == "world_knowledge" and any(o.mode != "world_fact" for o in origins):
                return None
            if scope == "reported_pattern" and not any(re.search(
                r"\b(?:often|usually|regularly|repeatedly|always|every day)\b", row.content, re.I,
            ) for row in sources):
                return None
            if scope == "current_state":
                if not all(current_state_fresh(row, now) for row in sources):
                    return None
                if _later_resolution(sources, rows):
                    return None
                validity.extend((timephrase.parse_iso(row.created_at) + timedelta(hours=24))
                                .isoformat() for row in sources)
            result.append({"text": text, "source_ids": sorted(set(ids)),
                           "scope": scope, "subject": subject})
            if claim.get("relation"):
                result[-1]["relation"] = claim["relation"]
        return {"version": 1, "claims": result, "valid_until": min(validity) if validity else None,
                "text": " ".join(item["text"] for item in result)}
    except (ValueError, TypeError, AttributeError, KeyError):
        return None


def current_state_fresh(row, now):
    # Source recording is only an upper freshness bound, never an invented event time.
    recorded = timephrase.parse_iso(row.created_at)
    until = timephrase.parse_iso(getattr(row, "relevance_until", None))
    return bool(getattr(row, "temporal_type", None) == "ongoing"
                and recorded and timedelta(0) <= now - recorded <= timedelta(hours=24)
                and (until is None or until >= now))


def _later_resolution(sources, rows):
    from app.core.memory.learned_strategies import words

    for source in sources:
        keys = words(source.content)
        # Exclude the actor name at the start of a conventional memory sentence.
        keys -= words(source.content.split()[0])
        recorded = timephrase.parse_iso(source.created_at)
        for row in rows:
            later = timephrase.parse_iso(row.created_at)
            origin = memory_origin(row)
            if (origin.subject != memory_origin(source).subject
                    or origin.mode not in {"observation", "declaration"}
                    or getattr(row, "temporal_type", None) == "future_plan"
                    or re.search(r"\b(?:not|hasn't|haven't|didn't|would|could|might|will|if)\b",
                                 row.content, re.I)):
                continue
            if (recorded and later and later > recorded and keys & words(row.content)
                    and re.search(r"\b(?:went away|resolved|recovered|no longer|ended)\b",
                                  row.content, re.I)):
                return True
    return False
