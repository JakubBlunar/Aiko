"""Shared authority for optional external catalogues during ordinary idle activity."""
from datetime import timedelta
import json
import re

from app.core.infra import timephrase
from app.core.world.idle_shop import preference_refs


_NEGATIVE = re.compile(
    r"\b(?:dislikes?|hates?|avoids?|never|not|no longer|don['’]t|doesn['’]t|stopped)\b", re.I,
)


def positive_direction(label):
    """Conservative local eligibility. A negated interest cannot start a search."""
    return not _NEGATIVE.search(label)


def directions(labels, topics, broad, rng, *, adjacent=False):
    """Rank reviewed handles only. Don't reintroduce a negative via broad exploration."""
    positive, excluded = set(), set()
    for label in labels:
        target = positive if positive_direction(label) else excluded
        target.update(re.findall(r"\w+", label.casefold()))
    scored = {}
    for topic, cues in topics.items():
        terms = set((topic + " " + cues).split()) - {"day", "life", "self"}
        if not terms.intersection(excluded):
            scored[topic] = len(positive.intersection(terms))
    hits = [t for t, score in scored.items() if score]
    if positive.intersection(broad.split()) and (adjacent or not hits):
        hits = list(scored)
    if rng:
        rng.shuffle(hits)
    return sorted(hits, key=lambda t: -scored[t])


def interests(context):
    refs = preference_refs(context)
    return {s["id"]: (s.get("revision"), refs[s["ref"]]) for s in context.sources
            if s.get("ref") in refs and s.get("revision")}


class DiscoveryDesk:
    key: str

    def __init__(self, session):
        self.session = session
        self.db = session._chat_db
        self.owner = session._user_id

    def enabled(self):
        session = self.session
        return (getattr(session._settings.agent, "idle_curiosity_enabled", True)
                and session._user_id == self.owner
                and getattr(session, "_idle_curiosity_rate_limiter", None) is not None
                and not session._fact_check_cancel.is_set())

    def _available(self, state, now):
        after = timephrase.parse_iso(state.get("after"))
        if after and now < after:
            return False
        budget = self.session._idle_curiosity_rate_limiter.snapshot(now)
        return all(budget[k + "_used"] < budget[k + "_cap"] for k in ("day", "hour"))

    @staticmethod
    def _recent(state, topic, now):
        last = timephrase.parse_iso(state.get("topics", {}).get(topic))
        return last is not None and now - last < timedelta(days=1)

    def _current(self, context):
        from app.core.concepts.concept_view import concept_view_from

        view = concept_view_from(self.session)
        sources = interests(context)
        if not view or not sources:
            return False
        for concept in view.for_consumer("idle_activity")[:3]:
            if (concept.concept_id not in sources or concept.subject != "aiko"
                    or concept.status != "active"):
                continue
            packet = view.evidence_packet(concept, limit=2)
            if (packet.get("validity", {}).get("viable") is False
                    or packet.get("source_issues") or not packet.get("evidence")
                    or sources[concept.concept_id] != (packet.get("revision"),
                                                       str(concept.label)[:420])):
                return False
            del sources[concept.concept_id]
        return not sources

    def _private(self, topic, *, query=None):
        from app.core.memory.fact_check_privacy import scrub_claim_for_search
        from app.core.world.reading_privacy import ReadingPrivacy

        if scrub_claim_for_search(
            query or topic, require_intact=True, user_names=self.session._fact_check_user_names(),
            assistant_name=self.session._fact_check_assistant_name(),
        ) != (query or topic):
            return False
        try:
            ReadingPrivacy(None, self.session)._check(topic)
        except ValueError:
            return False
        return True

    def _save(self, state):
        self.db.kv_set(self.key, json.dumps(state))
