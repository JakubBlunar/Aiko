"""Fail closed on sources that cannot establish the proposed personal claim."""
from app.core.memory.memory_origin import claim_source_refusal
from app.core.memory.observation_receipts import longitudinal_sources_current


class ConceptSourcePolicyMixin:
    def _cluster_source_refusal(self, cluster, *, subject, kind, observations=None):
        rows = self._memory_store.get_many(cluster.member_ids)
        if not rows or set(rows) != {int(mid) for mid in cluster.member_ids}:
            return "missing_cluster_sources"
        if observations is not None:
            observations.extend(m.content for m in rows.values())
        if any(not longitudinal_sources_current(memory, self._memory_store)
               for memory in rows.values()):
            return "changed_observation_sources"
        from app.core.memory.memory_relations import review_state

        if any(review_state(memory, self._memory_store)["review_required"]
               for memory in rows.values()):
            return "source_context_review"
        return next((reason for memory in rows.values()
                     if (reason := claim_source_refusal(memory, subject=subject, kind=kind))), None)

    def _identity_order_refusal(self, proposal, target):
        if target.kind == "identity" and target.subject == "user":
            from app.core.concepts.identity_order import has_order

            if has_order(target.label) or has_order(target.rationale):
                return self._claim_source_refusal(proposal, target)
        return None

    def _claim_source_refusal(self, proposal, target=None):
        if proposal.kind == "pursuit":
            from app.core.concepts.pursuit_choices import independent_run, note_activity
            from app.core.world.pursuit_activities import LABEL_ACTIVITIES

            target = (self._concept_store.get(proposal.reinforces_id)
                      if proposal.reinforces_id else None)
            activity = LABEL_ACTIVITIES.get(proposal.label)
            if target and LABEL_ACTIVITIES.get(target.label) != activity:
                return "mismatched_pursuit_activity"
            if activity:
                runs = set()
                for kind, ident in proposal.evidence:
                    note = self._memory_store.get(int(ident)) if kind == "memory" else None
                    run = independent_run(note) if note and note.kind == "pursuit_note" else None
                    if not run or run in runs or note_activity(note) != activity:
                        return "missing_independent_activity_choice"
                    runs.add(run)
                if not target and len(runs) < 3:
                    return "missing_independent_activity_choice"
        if proposal.applicability:
            from app.core.concepts.concept_applicability import scope_sources_valid

            if not scope_sources_valid(proposal.applicability, self._memory_store):
                return "changed_applicability_sources"
            citations = [item for field in ("contexts", "exceptions")
                         for item in proposal.applicability.get(field, [])]
            if proposal.applicability.get("validity"):
                citations.append(proposal.applicability["validity"])
            for citation in citations:
                memory = self._memory_store.get(citation["memory_id"])
                reason = claim_source_refusal(memory, subject=proposal.subject,
                                              kind=proposal.kind)
                if reason:
                    return reason
                if not longitudinal_sources_current(memory, self._memory_store):
                    return "changed_applicability_sources"
        observations = ([] if proposal.kind == "identity" and proposal.subject == "user"
                        else None)
        for node_type, raw_id in proposal.evidence:
            if node_type in {"memory", "moment"}:
                memory = self._memory_store.get(int(raw_id))
                if memory is not None and not longitudinal_sources_current(
                    memory, self._memory_store,
                ):
                    return "changed_observation_sources"
                if memory is not None:
                    from app.core.memory.memory_relations import review_state

                    if review_state(memory, self._memory_store)["review_required"]:
                        return "source_context_review"
                reason = (claim_source_refusal(memory, subject=proposal.subject, kind=proposal.kind)
                          if memory is not None else "missing_memory")
                if reason:
                    return reason
                if observations is not None:
                    observations.append(memory.content)
                if (proposal.kind == "boundary" and proposal.subject == "user"
                        and len(proposal.evidence) == 1 and node_type == "memory"):
                    from app.core.concepts.dialogue_evidence import sole_boundary_source_issue

                    issue = sole_boundary_source_issue(self._memory_store, memory)
                    if issue:
                        return issue
            elif node_type == "cluster":
                cluster = next((c for c in self._topic_graph.topic_clusters()
                                if int(c.representative_id) == int(raw_id)), None)
                if cluster is None:
                    return "missing_cluster"
                reason = self._cluster_source_refusal(
                    cluster, subject=proposal.subject, kind=proposal.kind,
                    observations=observations)
                if reason:
                    return reason
        if observations is not None:
            from app.core.concepts.identity_order import identity_issue

            claims = [proposal.label, proposal.rationale]
            if target:
                claims.extend((target.label, target.rationale))
            return identity_issue(claims, observations)
        return None
