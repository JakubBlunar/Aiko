"""Conservative evidence admission shared by inline and batch memory writers."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re


def _literal(text: str) -> str:
    return " ".join(str(text).casefold().split()).rstrip(".! ")


_RELAYED_SOURCE = re.compile(
    r"^(?:according to\b|(?:the|a|an) (?:[\w'-]+ ){0,3}"
    r"(?:label|catalog(?:ue)?|excerpt|record|manual|guide|article|notice|report|plaque) "
    r"(?:says?|said|shows?|lists?|dates?|describes?|credits?|identifies?|states?)\b)", re.I,
)


@dataclass(frozen=True)
class MemoryAdmission:
    accepted: bool
    provenance: str
    tier: str
    source_message_id: int | None
    metadata: dict


def _lookup_only_evidence(candidate, evidence, rows, *, lookup_turn):
    """A lookup question or Aiko's research report alone belongs outside personal memory."""
    from app.core.conversation.lookup_request import asks_for_lookup
    from app.core.memory.promise_evidence import ownership_refusal, source_clause

    if not evidence:
        return lookup_turn
    by_id = {row.id: row for row in rows}
    for item in evidence:
        row = by_id[item["message_id"]]
        quote = item["quote"]
        if candidate.get("kind") == "self":
            prior = next((r for r in reversed(rows) if r.id < row.id and r.role == "user"
                          and r.session_id == row.session_id), None)
            on_lookup = lookup_turn and row.id == rows[-1].id
            if not on_lookup and not (prior and asks_for_lookup(prior.content)):
                return False
            # The text of a listing can itself appeal. Keep that object of
            # appreciation in both the testimony and the proposed memory.
            content = str(candidate.get("content") or "")
            # Keep a separate, verbatim general taste ("I prefer quiet rooms").
            # A reaction to this particular object needs its own access evidence.
            if (content.strip(" .!") == quote.strip(" .!") and re.fullmatch(
                    r"I (?:like|love|enjoy|prefer|value) [a-z][a-z '-]+[.!]?", quote)
                    and not re.search(
                        r"\b(?:the|its|it|them|this|that|these|those|his|her|their|because|"
                        r"heard|watched|saw|played|read|listened)\b", quote)):
                return False
            if re.search(r"\b(?:like|love|enjoy|prefer|value|heard|saw|"
                         r"watch|read|listen|played|experience|favourite|favorite)\w*\b",
                         quote + " " + content, re.I):
                scope = re.search(
                    r"\b(?:the|its|this|that) (title|name|premise|description|idea|wording)\b",
                    quote, re.I)
                if (scope and re.search(r"\b" + scope[1] + r"\b", content, re.I)
                        and not re.search(r"\b(heard|sound\w*|listen\w*|watched|saw|played|"
                                          r"read|experienced)\b", content, re.I)):
                    return False
                continue
            if not ownership_refusal(quote, row.content, allow_conditional=True):
                return False
        else:
            if not lookup_turn and not asks_for_lookup(row.content):
                return False
            clause = source_clause(quote, row.content)
            if clause and not clause.endswith("?") and not asks_for_lookup(clause):
                return False
    return True


def admit_source_note(candidate: dict, rows, *, session_key: str, writer: str,
                      proposal_message_id: int | None = None, lookup_turn=False,
                      context_rows=(), user_name="the user", immediate_changes=None
                      ) -> tuple[dict, MemoryAdmission]:
    """Retain qualified testimony when a proposed paraphrase lost its condition.

    The rejected interpretation is discarded. This fallback is a bounded,
    attributed literal source, with the same owner and ordinary admission checks.
    """
    rows = list(rows)
    if not isinstance(user_name, str) or not user_name.strip():
        user_name = "the user"
    context_rows = tuple(context_rows)
    pair = None
    if writer == "inline" and candidate.get("kind") == "self":
        from app.core.memory.self_taste import align_private_choice

        aligned = align_private_choice(candidate, rows, session_key)
        if aligned is None:
            return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                              {"claim_fidelity_refusal": "unscoped_taste"})
        candidate = aligned
    if writer == "extractor":
        from app.core.memory.activity_reports import literal_update
        from app.core.memory.claim_fidelity import cited_due_day
        from app.core.memory.day_account import day_note
        from app.core.memory.personal_response import reported_moment
        from app.core.memory.reported_timing import anchored_note, dated_action
        from app.core.memory.request_wording import (
            cited_change, original_change_wording, request_exchange,
        )
        from app.core.memory.self_taste import align_taste

        aligned = align_taste(candidate, rows, session_key, context_rows)
        if aligned is None:
            return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                              {"claim_fidelity_refusal": "unscoped_taste"})
        candidate = aligned

        quote = original_change_wording(candidate, rows, session_key)
        if quote:
            candidate = {**candidate, "content": f"{user_name} asked: {quote}"}
        pair = cited_change(candidate, immediate_changes or {})
        if pair:
            earlier, later = pair
            qualifier = earlier.content.partition(",")[0]
            candidate = {**candidate, "content": f"{qualifier}, {user_name} revised the request: "
                         + later.content, "evidence": [
                             {"message_id": row.id, "quote": row.content} for row in pair]}
        candidate = request_exchange(candidate, rows, session_key, user_name)
        candidate = day_note(candidate, rows, session_key, user_name)
        candidate = dated_action(candidate, rows, session_key, user_name)
        candidate = anchored_note(candidate, rows, session_key, user_name)
        candidate = reported_moment(candidate, rows, session_key, user_name)
        candidate = cited_due_day(candidate, rows, session_key, user_name)
        candidate = literal_update(candidate, rows, session_key, user_name)
    admission = admit_memory(candidate, rows, session_key=session_key, writer=writer,
                             proposal_message_id=proposal_message_id, context_rows=context_rows,
                             lookup_turn=lookup_turn)
    lost_condition = admission.metadata.get("claim_fidelity_refusal") == "lost_condition"
    if (admission.accepted or lost_condition) and candidate.get("kind") != "self":
        from app.core.memory.request_wording import (
            borrowed_request, requested_action, single_request,
        )

        citations = ((candidate.get("evidence") or []) if lost_condition
                     else admission.metadata["admission"]["evidence"])
        if (admission.accepted and len(citations) > 1
                and candidate.get("basis", "reported") == "reported"
                and candidate.get("kind") in {"fact", "event", "self_tagged"}):
            from app.core.memory.name_scope import separate_reports

            citations = separate_reports(citations, (*context_rows, *rows), session_key, candidate)
        if len(citations) == 1:
            source = next(row for row in rows if row.id == citations[0]["message_id"]
                          and row.session_id == session_key and row.role == "user")
            quote, claim = citations[0]["quote"], str(candidate.get("content") or "")
            if borrowed_request(source.content, quote, claim, user_name):
                return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                                   {"claim_fidelity_refusal": "quoted_speaker"})
            if (admission.accepted and candidate.get("basis", "reported") == "reported"
                    and candidate.get("kind") in {"fact", "event", "self_tagged", "preference"}):
                from app.core.memory.name_scope import preserve_name_report
                from app.core.memory.participant_observation import attachment_action
                from app.core.memory.reported_action import completed_transition, group_report

                parts = attachment_action(source.content)
                if completed_transition(source.content, quote, candidate) or (
                        candidate["kind"] != "preference" and (
                            (parts and source.content[slice(*parts["item"])] in quote)
                            or group_report(source.content, quote)
                            or preserve_name_report(source, quote, (*context_rows, *rows),
                                                    candidate))):
                    # Preserve the report without guessing ownership or resolving
                    # a shared name from a different account.
                    report = {
                        "content": f'{user_name} said, “{source.content}”',
                        "kind": "event" if writer == "extractor" else candidate["kind"],
                        "evidence": [{"message_id": source.id, "quote": source.content}],
                        "temporal_type": "past_event", "salience": candidate.get("salience", .5),
                        "basis": "reported", "event_time": None, "destination": "memory",
                    }
                    return report, admit_memory(
                        report, rows, session_key=session_key, writer=writer,
                        proposal_message_id=proposal_message_id, context_rows=context_rows,
                        lookup_turn=lookup_turn,
                    )
            request = single_request(candidate, source.content, quote, user_name)
            if request or requested_action(source.content, quote, claim):
                # Re-admit the complete source, without carrying proposed effects.
                literal = {
                    "content": f"{user_name} asked: {request or source.content}",
                    "kind": candidate["kind"],
                    "evidence": [{"message_id": source.id, "quote": source.content}],
                    "temporal_type": ("preference" if request
                                      else candidate.get("temporal_type", "durable")),
                    "salience": candidate.get("salience", .5), "basis": "reported",
                    "provenance": "inferred", "event_time": None, "destination": "memory",
                }
                checked = admit_memory(
                    literal, rows, session_key=session_key, writer=writer,
                    proposal_message_id=proposal_message_id, context_rows=context_rows,
                    lookup_turn=lookup_turn,
                )
                checked.metadata["source_note_fallback"] = (
                    "single_request" if request else "request_as_commitment")
                return literal, checked
    if admission.accepted:
        from app.core.memory.naming_credit import (
            mentions_unnamed_choice, naming_label, supporting_words,
        )

        content = str(candidate.get("content") or "")
        label = naming_label(content)
        unnamed = mentions_unnamed_choice(content)
        if label or unnamed:
            subject = admission.metadata["admission"]["subject"]
            owner_rows = [r for r in rows if r.session_id == session_key and r.role == subject]
            citations = admission.metadata["admission"]["evidence"]
            # A legacy tag has no citation. Its immediately preceding owner turn
            # can support a note, but a namesake from an older turn cannot.
            support = supporting_words(label, owner_rows if citations else owner_rows[-1:],
                                       citations, unnamed=unnamed)
            if not support:
                return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                                  {"claim_fidelity_refusal": "unsupported_naming"})
            row, words = support
            if candidate["content"] == words and citations:
                return candidate, admission
            speaker = "I" if subject == "assistant" else (
                user_name if user_name != "the user" else "They")
            # Store the witnessed speech act. Accepting a name or reporting a
            # sibling's choice doesn't entitle the proposer to rewrite its origin.
            kind = ("event" if writer == "extractor" and subject == "user" else candidate["kind"])
            grounded = {"content": f'{speaker} said, “{words}”', "kind": kind,
                        "salience": candidate.get("salience", .5), "temporal_type": "past_event",
                        "destination": "memory", "basis": "reported",
                        "evidence": [{"message_id": row.id, "quote": words}]}
            return grounded, admit_memory(
                grounded, rows, session_key=session_key, writer=writer,
                proposal_message_id=proposal_message_id, context_rows=context_rows,
                lookup_turn=lookup_turn,
            )
    if pair and admission.accepted:
        admission.metadata["request_change"] = {"earlier": earlier.id, "replacement": later.id}
    if (admission.accepted and not pair
            and candidate.get("kind") in {"fact", "event", "preference", "self_tagged"}):
        from app.core.conversation.adjacent_news import bare_status_text
        from app.core.memory.claim_fidelity import adds_reporter_role, needs_artifact_source
        from app.core.memory.promise_evidence import source_clause

        receipts = admission.metadata["admission"]["evidence"]
        owners = {r.id: r.content for r in rows if r.session_id == session_key and r.role == "user"}
        statements = [source_clause(r["quote"], owners[r["message_id"]]) or r["quote"]
                      for r in receipts]
        testimony = " ".join(statements)
        if receipts and adds_reporter_role(candidate["content"], user_name, testimony):
            # A second citation can clarify the event without putting the reporter there.
            # Re-admit only complete short reports, in conversation order. Never inherit
            # the paraphrase's event clock, role annotations or supersession target.
            sources = sorted({item["message_id"] for item in receipts})
            reports = [owners[mid].strip() for mid in sources]
            if (sum(map(len, reports)) > 350 or "?" in testimony
                    or any(item["quote"].strip() != owners[item["message_id"]].strip()
                           for item in receipts)):
                return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                                 {"claim_fidelity_refusal": "reporter_role"})
            words = "” “".join(reports)
            literal = dict(content=f'{user_name} said, “{words}”', kind="event",
                           salience=candidate.get("salience", .5), temporal_type="past_event",
                           basis="reported", evidence=receipts)
            return literal, admit_memory(
                literal, rows, session_key=session_key, writer=writer,
                proposal_message_id=proposal_message_id, context_rows=context_rows,
                lookup_turn=lookup_turn,
            )
        if not receipts and writer == "inline":
            # A legacy tag may be checked against the current report, but cannot
            # borrow its words as a receipt for a claim the model did not cite.
            testimony = next(reversed(owners.values()), "")
        # Separate confirmations can coexist in one extraction window. Neither
        # establishes that the events were one person's project.
        if (statements and all(bare_status_text(s) for s in statements)
                or needs_artifact_source(candidate["content"], testimony, cited=bool(receipts),
                                         kind=candidate["kind"])):
            # Admission can supply a literal receipt for an exact plain inline tag.
            candidate = {**candidate, "evidence": receipts}
            admission = MemoryAdmission(False, "inferred", "scratchpad", None,
                                        {"claim_fidelity_refusal": "artifact_account"})
    if admission.accepted and writer == "extractor" and candidate.get("kind") != "self":
        from app.core.memory.claim_fidelity import (
            unexplained_pattern, unsupported_ownership_mixup,
        )
        from app.core.memory.participant_observation import item_action

        # A compact, fully cited item report can be retained verbatim without
        # accepting a paraphrase that turns a sighting or loan into ownership.
        # Re-admit the actual stored wording so its identity and tier agree.
        evidence = admission.metadata["admission"]["evidence"]
        if len(evidence) == 1 and not pair and candidate.get("basis", "reported") == "reported":
            source = next(row for row in rows if row.id == admission.source_message_id)
            report = source.content.strip()
            from app.core.conversation.adjacent_news import adjacent_status, bare_status_text
            from app.core.infra import timephrase

            if (source.role == "user" and candidate["kind"] in {"event", "fact"}
                    and evidence[0]["quote"] == report and unexplained_pattern(report, content)):
                literal = dict(content=f'{user_name} said, “{report}”', kind="fact",
                               salience=candidate.get("salience", .5), basis="reported",
                               temporal_type="durable", evidence=evidence)
                return literal, admit_memory(literal, rows, session_key=session_key, writer=writer,
                                             context_rows=context_rows, lookup_turn=lookup_turn)
            update = adjacent_status(report)
            cited = _literal(evidence[0]["quote"])
            words = update if bare_status_text(update) and cited in _literal(update) else report
            if (update and len(words) <= 350 and len(cited.split()) >= 2
                    and not timephrase.has_relative_deictic(words)
                    and (cited in _literal(update) or _literal(update) in cited
                         or re.search(r"\b(?:while|simultaneously|at the same time)\b",
                                      candidate["content"], re.I))):
                # The speech act is witnessed. Preserve the context and avoid turning
                # an event announcement into an observation about its organizer or audience.
                candidate = {**candidate, "content": f'{user_name} said, “{words}”',
                             "kind": "event", "temporal_type": "past_event",
                             "supersedes_memory_id": None,
                             "evidence": [{"message_id": source.id, "quote": words}]}
                return candidate, admit_memory(
                    candidate, rows, session_key=session_key, writer=writer,
                    proposal_message_id=proposal_message_id, context_rows=context_rows,
                    lookup_turn=lookup_turn,
                )
            spans = item_action(report)
            if spans and report[slice(*spans["item"])] in evidence[0]["quote"]:
                content = (f'{user_name} said: "{report}"' if "myself" in report
                           else user_name + report[1:])
                candidate = {**candidate, "kind": "event", "temporal_type": "past_event",
                             "content": content,
                             "evidence": [{"message_id": source.id, "quote": report}],
                             "supersedes_memory_id": None}
                return candidate, admit_memory(
                    candidate, rows, session_key=session_key, writer=writer,
                    proposal_message_id=proposal_message_id, context_rows=context_rows,
                    lookup_turn=lookup_turn,
                )

        if unsupported_ownership_mixup(candidate["content"], user_name,
                                      admission.metadata["admission"]["evidence"], rows):
            return candidate, MemoryAdmission(False, "inferred", "scratchpad", None,
                                             {"claim_fidelity_refusal": "unsupported_role_mixup"})
    reason = admission.metadata.get("claim_fidelity_refusal")
    if writer == "extractor" and reason == "invalid_claim_basis":
        from app.core.memory.claim_fidelity import cited_correction

        if cited_correction(candidate, rows, session_key):
            reason = "reported_correction"
    if reason not in {"lost_condition", "relayed_lookup_source", "artifact_account",
                      "lost_reading", "lost_first", "reported_correction", "borrowed_reason"}:
        return candidate, admission
    from app.core.infra import timephrase
    from app.core.memory.promise_evidence import source_clause

    offered = {row.id: row for row in rows if row.session_id == session_key}
    citations, clauses = [], []
    items = candidate.get("evidence") or []
    if reason == "artifact_account":
        items = sorted(items, key=lambda item: (
            item["message_id"], offered[item["message_id"]].content.find(item["quote"])))
    for item in items:
        row = offered[item["message_id"]]
        clause = source_clause(item["quote"], row.content)
        if (reason == "artifact_account" and len(row.content) <= 350
                and re.match(r"^I (?:made|built|drew|wrote|designed|carved|painted) "
                             r"(?:it|them)\b", clause, re.I)):
            # Keep the speaker's own preceding description with "I made it".
            # If it mentions multiple objects, the receipt preserves that ambiguity.
            original = " ".join(row.content.split())
            offset = original.find(clause)
            if offset > 0:
                clause = original[:offset + len(clause)]
        # Restore original whitespace so the durable receipt remains literal.
        pattern = r"\s+".join(re.escape(word) for word in clause.split())
        match = re.search(pattern, row.content) if pattern else None
        if match is None or len(match[0]) > 1000:
            return candidate, admission
        if (row.id, match[0]) not in {(citation["message_id"], citation["quote"])
                                    for citation in citations}:
            clauses.append(match[0])
            citations.append({"message_id": row.id, "quote": match[0]})
    if not clauses:
        return candidate, admission
    named_report = (reason == "lost_condition" and candidate.get("kind") != "self"
                    and user_name != "the user")
    if named_report or reason in {
            "artifact_account", "lost_first", "reported_correction", "borrowed_reason"}:
        speaker = user_name if user_name != "the user" else "They"
        text = f'{speaker} said, “' + "” “".join(clauses) + "”"
    else:
        prefix = "" if reason == "relayed_lookup_source" else (
            "I said: " if candidate.get("kind") == "self" else "The user said: "
        )
        text = prefix + " ".join(clauses)
    if len(text) > 2000 or timephrase.has_relative_deictic(text):
        return candidate, admission
    fallback = {
        "content": text, "kind": candidate.get("kind"),
        "salience": candidate.get("salience", .5),
        "temporal_type": candidate.get("temporal_type", "durable"),
        "provenance": "inferred", "event_time": None,
        "destination": "memory", "evidence": citations, "basis": "reported",
    }
    if reason in {"artifact_account", "lost_first"}:
        if writer == "extractor":
            fallback["kind"] = "event"
        fallback["temporal_type"] = "past_event"
    elif reason == "borrowed_reason":
        fallback.update(kind="fact", temporal_type="durable")
    elif reason == "reported_correction":
        fallback["kind"] = "fact"
    elif candidate.get("observation") is not None:
        fallback["observation"] = candidate["observation"]
    supported = admit_memory(fallback, rows, session_key=session_key, writer=writer,
                             proposal_message_id=proposal_message_id, context_rows=context_rows,
                             lookup_turn=lookup_turn)
    if supported.metadata.get("claim_fidelity_refusal") == "unsupported_observation":
        # Recheck the literal note on its own when only the proposed facets failed.
        del fallback["observation"]
        supported = admit_memory(fallback, rows, session_key=session_key, writer=writer,
                                 proposal_message_id=proposal_message_id, context_rows=context_rows,
                                 lookup_turn=lookup_turn)
    if supported.accepted:
        supported.metadata["source_note_fallback"] = reason
        return fallback, supported
    return candidate, admission


def admit_memory(
    candidate: dict, rows, *, session_key: str, writer: str, proposal_message_id: int | None = None,
    context_rows=(), lookup_turn=False,
) -> MemoryAdmission:
    content = str(candidate.get("content") or "").strip()
    rows = tuple(rows)
    if writer == "extractor":
        from app.core.infra import timephrase

        if timephrase.has_relative_deictic(content):
            return MemoryAdmission(False, "inferred", "scratchpad", None,
                                   {"claim_fidelity_refusal": "relative_time"})
    subject = "assistant" if candidate.get("kind") == "self" else "user"
    destination = str(candidate.get("destination") or "memory")
    evidence = candidate.get("evidence")
    source_rows = {
        row.id: row for row in rows
        if getattr(row, "session_id", None) == session_key and row.role == subject
    }
    validated = []
    rejected = False
    if evidence is not None:
        if not isinstance(evidence, list) or len(evidence) > 4:
            rejected = True
        else:
            for item in evidence:
                if not isinstance(item, dict) or type(item.get("message_id")) is not int:
                    rejected = True
                    break
                row = source_rows.get(item["message_id"])
                quote = item.get("quote")
                if row is None or not isinstance(quote, str) or not quote.strip():
                    rejected = True
                    break
                if _literal(quote) not in _literal(row.content):
                    rejected = True
                    break
                validated.append({"message_id": row.id, "quote": quote[:1000]})
    elif writer == "inline":
        for row in source_rows.values():
            if _literal(content) == _literal(row.content):
                validated.append({"message_id": row.id, "quote": row.content[:1000]})
                break

    literal_support = any(
        _literal(content) == _literal(item["quote"])
        == _literal(source_rows[item["message_id"]].content)
        for item in validated
    )
    uncertain = bool(
        re.search(r"\b(maybe|might|perhaps|guess|suppose|if|would|could)\b|[?\"]", content, re.I)
    )
    stated = subject == "user" and literal_support and not uncertain and not rejected
    reason = (
        "invalid_evidence" if rejected else "working_context" if destination == "working"
        else "literal_testimony" if stated else "self_note" if subject == "assistant"
        else "provisional_inference"
    )
    accepted = not rejected and destination == "memory"
    fidelity = None
    # Batch output must carry its own testimony, including tentative inferences.
    # Otherwise omitting evidence bypasses fidelity AND event-time resolution.
    # Inline self notes have a separate, deliberately provisional contract.
    if writer == "extractor" and accepted and not validated:
        return MemoryAdmission(False, "inferred", "scratchpad", None,
                               {"claim_fidelity_refusal": "missing_evidence"})
    if (accepted and (lookup_turn or writer == "extractor") and _lookup_only_evidence(
        candidate, validated, [*context_rows, *rows], lookup_turn=lookup_turn,
    )):
        return MemoryAdmission(False, "inferred", "scratchpad", None,
                               {"claim_fidelity_refusal": "lookup_only"})
    from app.core.memory.reference_scope import (
        creative_source, imported_reading, reading_source, scoped_note,
    )

    if accepted and subject == "user" and imported_reading(content, validated, rows, session_key):
        return MemoryAdmission(False, "inferred", "scratchpad", None,
                               {"claim_fidelity_refusal": "imported_reading"})

    creative = creative_source(validated, source_rows, rows, subject, session_key,
                               inline=writer == "inline") if accepted else False
    if creative and not scoped_note(content):
        return MemoryAdmission(False, "inferred", "scratchpad", None,
                               {"claim_fidelity_refusal": "invented_as_fact"})
    reading = (reading_source(validated, source_rows, content, inline=writer == "inline")
               if accepted and subject == "assistant" else "")
    if reading == "lost_reading":
        return MemoryAdmission(False, "inferred", "scratchpad", None,
                               {"claim_fidelity_refusal": reading})
    if validated and accepted:
        from app.core.conversation.temporary_comparison import figurative_evidence
        from app.core.memory.claim_fidelity import action_refusal, refusal, event_support
        from app.core.memory.promise_evidence import source_clause

        def comparison_source(item):
            source = source_rows[item["message_id"]]
            # Include the preceding extractor window only as context.
            # It cannot provide a new citation or reinterpret an earlier one.
            prior = {r.id: r.content for r in (*context_rows, *rows)
                     if r.session_id == session_key and r.role == "user" and r.id < source.id}
            recent = [prior[mid] for mid in sorted(prior, reverse=True)[:3]]
            return figurative_evidence(source.content, item["quote"], recent)

        if any(comparison_source(item) for item in validated):
            return MemoryAdmission(False, "inferred", "scratchpad", None,
                                   {"claim_fidelity_refusal": "temporary_comparison"})

        basis = candidate.get("basis", "reported")
        clauses = [source_clause(item["quote"], source_rows[item["message_id"]].content)
                   for item in validated]
        # Reporting a catalogue entry establishes what the person relayed. A
        # paraphrase can quietly add that they read the original or believe it.
        if (writer == "extractor" and subject == "user" and len(clauses) == 1
                and _RELAYED_SOURCE.match(clauses[0])
                and not re.search(r"\b(?:I|we|my|our|me|us)\b", clauses[0], re.I)
                and _literal(content) != _literal(clauses[0])):
            from app.core.conversation.lookup_request import asks_for_lookup

            if any(row.role == "user" and asks_for_lookup(row.content) for row in rows):
                return MemoryAdmission(False, "inferred", "scratchpad", None,
                                       {"claim_fidelity_refusal": "relayed_lookup_source"})
        from app.core.memory.request_actor import assigns_speaker_action

        refused = refusal(content, clauses, basis)
        if (not refused and subject == "user" and basis == "reported" and len(validated) == 1
                and candidate.get("kind") in {"fact", "preference", "self_tagged", "event"}):
            from app.core.memory.claim_fidelity import only_restates_action
            from app.core.memory.day_account import unsupported_next_event

            source = source_rows[validated[0]["message_id"]]
            if unsupported_next_event(content, source.content):
                refused = "unsupported_next_event"
            prior = max((r for r in (*context_rows, *rows)
                         if r.session_id == session_key and r.id < source.id),
                        key=lambda r: r.id, default=None)
            if (prior and prior.role == "assistant" and prior.content.strip().endswith("?")
                    and only_restates_action(content, prior.content, source.content)):
                refused = "borrowed_reason"
        if (not refused and subject == "user" and basis == "reported"
                and candidate.get("kind") in {"fact", "event", "preference", "self_tagged"}):
            refused = action_refusal(content, clauses)
        if subject == "user" and not refused and assigns_speaker_action(
            content, [source_rows[mid].content for mid in {v["message_id"] for v in validated}],
        ):
            refused = "speaker_action_as_request"
        if refused:
            return MemoryAdmission(False, "inferred", "scratchpad", None,
                                   {"claim_fidelity_refusal": refused})
        fidelity = {"version": 1, "basis": basis, **event_support(candidate, source_rows)}
        from app.core.memory.shared_shorthand import source_receipt

        citations = list(validated)
        if fidelity["precision"] != "unknown":
            citations.append({"message_id": fidelity["message_id"], "quote": fidelity["quote"]})
        fidelity["sources"] = [
            {**source_receipt(source_rows[item["message_id"]], item["quote"]),
             "source_at": str(getattr(source_rows[item["message_id"]], "created_at", "") or "")}
            for item in citations
        ]
    source_ids = sorted({item["message_id"] for item in validated})
    identity = f"{writer}:{session_key}:{proposal_message_id}:{source_ids}:{content}"
    metadata = {
        "admission": {
            "version": 1, "writer": writer, "subject": subject,
            "source_message_ids": source_ids, "evidence": validated,
            "input_message_ids": sorted(source_rows),
            "proposal_message_id": proposal_message_id,
            "temporal_scope": candidate.get("temporal_type", "durable"),
            "destination": destination, "reason": reason,
            "supersedes_memory_id": (
                candidate.get("supersedes_memory_id")
                if type(candidate.get("supersedes_memory_id")) is int else None
            ),
        },
        "admission_key": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
    }
    if (writer == "extractor" and subject == "assistant" and validated
            and candidate.get("temporal_type") == "preference" and not creative and not reading
            and all(item["quote"] == content for item in validated)):
        metadata["taste_source_at"] = str(getattr(source_rows[source_ids[-1]], "created_at", ""))
    if reading:
        metadata["personal_reading"] = reading
        metadata["memory_origin"] = {
            "version": 1, "domain": "conversation", "writer": writer, "subject": "aiko",
            "mode": "hypothetical" if reading == "imagined" else "interpretation",
        }
    if creative:
        metadata["memory_origin"] = {
            "version": 1, "domain": "conversation", "writer": writer,
            "subject": "aiko" if subject == "assistant" else "user", "mode": "hypothetical",
        }
        stated = False
    if accepted and candidate.get("observation") is not None:
        from app.core.memory.observation_receipts import admit_observation

        try:
            observation = admit_observation(
                candidate["observation"], rows, session_key=session_key, subject=subject,
                context_rows=context_rows, evidence=validated, content=content,
            )
        except ValueError:
            return MemoryAdmission(False, "inferred", "scratchpad", None,
                                   {"claim_fidelity_refusal": "unsupported_observation"})
        if observation is not None:
            metadata["observation"] = observation
    if fidelity is not None:
        metadata["claim_fidelity"] = fidelity
        if accepted and fidelity["basis"] == "reported" and len(validated) == 1:
            from app.core.memory.participant_observation import observe_participants

            source = fidelity["sources"][0]
            observed = observe_participants(source, source_rows[source["message_id"]].content)
            if observed:
                metadata["participant_observation"] = observed
    return MemoryAdmission(
        accepted=accepted, provenance="stated" if stated else "inferred",
        tier=(
            "long_term" if writer == "inline" and (stated or subject == "assistant")
            else "scratchpad"
        ),
        source_message_id=source_ids[-1] if source_ids else None, metadata=metadata,
    )
