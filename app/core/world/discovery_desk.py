"""Shared authority for optional external catalogues during ordinary idle activity."""
from datetime import timedelta
import hashlib
import json
import re

from app.core.infra import timephrase
from app.core.world.idle_shop import preference_refs


_NEGATIVE = re.compile(
    r"\b(?:dislikes?|hates?|avoids?|never|not|no longer|don['’]t|doesn['’]t|stopped|"
    r"neither|nor|isn['’]t|aren['’]t|dull|boring|tedious|uninteresting)\b", re.I,
)
_LIKING = re.compile(r"\b(?:likes?|loves?|enjoys?|prefers?|fond of|drawn to|into)\b", re.I)
_CONTRAST = re.compile(
    r"\s+(?:but|whereas|however)\s+|(?:[,;]\s*|\s+and\s+)"
    r"(?=(?:(?:I|she|you|Aiko) )?(?:(?:really|also) )?"
    r"(?:likes?|loves?|enjoys?|dislikes?|hates?|avoids?|not|don['’]t|doesn['’]t)\b)", re.I)


_PAUSED = re.compile(
    r"\b(?:used to|once (?:liked|loved|enjoyed)|formerly|tired of|bored (?:of|with)|"
    r"had enough of|taking (?:a )?(?:break|pause)|need(?:s|ing)? a break|"
    r"on (?:a )?(?:break|hiatus)|lost interest in|taking time away from)\b", re.I)
_RESUMED = re.compile(
    r"\b(?:back into|returned to|interested in .+ again|(?:like|love|enjoy)s? .+ again)\b", re.I)


_MAKING = re.compile(
    r"\b(?:drawing|painting|sketching|creating|making|writing|composing|"
    r"performing|playing|taking pictures of|photographing)\b"
    r"(?=\s+\w)", re.I)
_EXPLORING = re.compile(
    r"\b(?:looking|browsing|viewing|reading|studying|exploring|learning|researching|"
    r"collecting|discovering|searching)\b", re.I)


def _making_only(part):
    """Making or performing on its own says nothing about catalogue interest."""
    return _MAKING.search(part) and not _EXPLORING.search(part)


def _directions_in(label):
    """Separate opposing tastes without treating a bare contrast as permission."""
    parts = _CONTRAST.split(label)
    mixed = len(parts) > 1 and (_NEGATIVE.search(label) or _PAUSED.search(label))
    if mixed and _PAUSED.search(parts[-1]) and re.search(r"\b(?:it|them|that)\b", parts[-1], re.I):
        # A pause can refer back to the interest without repeating its name.
        yield label, False
        return
    for i, part in enumerate(parts):
        if _making_only(part):
            continue
        if _PAUSED.search(part) and not _NEGATIVE.search(part):
            if (i + 1 < len(parts) and _RESUMED.search(parts[i + 1])
                    and not _NEGATIVE.search(parts[i + 1])):
                # An explicit return licenses only what is named in that clause.
                renewed = set(re.findall(r"\w+", parts[i + 1].casefold()))
                part = " ".join(w for w in part.casefold().split() if w not in renewed)
            yield part, False
            continue
        positive = (not _NEGATIVE.search(part)
                    and (not mixed or _LIKING.search(part) or _RESUMED.search(part)))
        yield part, bool(positive)


def positive_direction(label):
    """Only unqualified current interest can support whole-label matching."""
    return not (_NEGATIVE.search(label) or _PAUSED.search(label))


_PREFERENCE = re.compile(r"\bprefers?\s+(.+?)\s+(?:to|over|rather than)\s+(.+)", re.I)
_BOTH = re.compile(r"\b(?:like|enjoy|love)s? both\b", re.I)


def _terms(text):
    return set(re.findall(r"\w+", text.casefold()))


def directions(labels, topics, broad, rng, *, adjacent=False):
    """Rank reviewed handles only. Don't reintroduce a negative via broad exploration."""
    positive, excluded, preferred = set(), set(), set()
    broad_terms = set(broad.split())
    for label in labels:
        parts = list(_directions_in(label))
        both = any(ok and _BOTH.search(part) for part, ok in parts)
        for part, supported in parts:
            comparison = _PREFERENCE.search(part) if supported else None
            if comparison:
                # A comparison ranks two directions. It doesn't independently
                # endorse the runner-up or invite broad exploration.
                first = _terms(comparison[1]) - broad_terms
                preferred.update(first)
                positive.update(first)
                if both:
                    positive.update(_terms(comparison[2]) - broad_terms)
            else:
                (positive if supported else excluded).update(_terms(part))
    scored = {}
    for topic, cues in topics.items():
        terms = set((topic + " " + cues).split()) - {"day", "life", "self"}
        if not terms.intersection(excluded):
            scored[topic] = (bool(preferred & terms), len(positive & terms))
    hits = [t for t, (_, score) in scored.items() if score]
    if positive.intersection(broad.split()) and (adjacent or not hits):
        hits = list(scored)
    if rng:
        rng.shuffle(hits)
    return sorted(hits, key=scored.get, reverse=True)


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

    @staticmethod
    def _returns(state, now, prefix, saved):
        """One opaque identity per exact listing. Never put a personal label in a key."""
        returned = state.get("revisited", {})
        choices = {}
        for item in saved.values():
            if now - timephrase.parse_iso(item.fetched) < timedelta(days=1):
                continue
            data = json.dumps(item.record(), sort_keys=True).encode()
            key = prefix + "_revisit_" + hashlib.sha256(data).hexdigest()[:12]
            last = timephrase.parse_iso(returned.get(key))
            if last is None or now - last >= timedelta(days=1):
                choices[key] = item
        return choices

    def _return_offer(self, state, now, prefix, saved, context, rng):
        choices = self._returns(state, now, prefix, saved)
        if not choices:
            return {}
        # The title can echo a current interest. The model still decides whether to return.
        words = {word for _, label in interests(context).values() if positive_direction(label)
                 for word in re.findall(r"\w{4,}", label.casefold())}
        keys = list(choices)
        rng.shuffle(keys)
        key = max(keys, key=lambda k: len(words.intersection(
            re.findall(r"\w{4,}", choices[k].title.casefold()))))
        return {key: choices[key].description()}

    def _return_to(self, state, now, prefix, saved, choice):
        item = self._returns(state, now, prefix, saved).get(choice)
        if not item:
            return None
        # The shelf's original expiry and the online request budget stay untouched.
        recent = {k: stamp for k, stamp in state.get("revisited", {}).items()
                  if (at := timephrase.parse_iso(stamp)) and now - at < timedelta(days=1)}
        state["revisited"] = {**recent, choice: now.isoformat()}
        self._save(state)
        return f"revisited the saved listing for {item.description()} (metadata only)"

    def _save(self, state):
        self.db.kv_set(self.key, json.dumps(state))
