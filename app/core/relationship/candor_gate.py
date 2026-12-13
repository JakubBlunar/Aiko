"""K77: rare permission for candor about a grounded, low-stakes taste."""
from __future__ import annotations

import hashlib
import json
import math
import re
import logging
from datetime import datetime, timedelta


COOLDOWN = timedelta(days=14)


def eligible(
    *,
    trust: float,
    tenure_days: float,
    source_kind: str,
    definite: bool,
    now: datetime,
    last_offered: str | None,
) -> bool:
    """Fail closed on uncertainty; taste is not a calibrated factual judgment."""
    if source_kind != "taste" or not definite:
        return False
    if not math.isfinite(trust) or not math.isfinite(tenure_days):
        return False
    if trust < 0.65 or tenure_days < 30:
        return False
    if last_offered:
        try:
            if now - datetime.fromisoformat(last_offered) < COOLDOWN:
                return False
        except (ValueError, TypeError):
            return False
    return True


PERMISSION = (
    "Candor permission for their taste comment. You can simply enjoy their enthusiasm. "
    "If you'd like to share a personal opinion, first ask one short question about "
    "whether they'd like your take. Stop before revealing or hinting at the opinion. "
    "No judgment of them."
)

_AGREE = re.compile(
    r"(?:yes|sure|please|go ahead|of course|absolutely|okay|yeah)"
    r"(?:[,! ]+ *(?:please|go ahead|tell me|what do you think|"
    r"give me your (?:honest |candid )?(?:take|opinion)))?[?!.]*", re.I)
_ASKED = re.compile(
    r"\b(?:want|like|hear|share|give|tell|interested in)\b[^?!.]{0,60}"
    r"\b(?:my (?:own |honest |candid )?(?:take|opinion|thoughts|view)|what I think)\b"
    r"[^?!.]*\?\s*$", re.I)


def follow_up(host, text):
    """Only reopen the source after an actual invitation and adjacent clear yes."""
    if not getattr(host._settings.agent, "candor_gate_enabled", False):
        return ""
    declining = re.fullmatch(r"(?:no|nope|not now)(?:,? thanks|,? thank you)?[.!]*",
                             text.strip(), re.I)
    if not declining and not _AGREE.fullmatch(text.strip()):
        return ""
    try:
        from app.core.concepts.concept_view import concept_view_from
        from app.core.infra import timephrase

        db = host._chat_db
        state = json.loads(db.kv_get(f"aiko.candor.{host._user_id}.invitation") or "{}")
        if not state or state["session"] != host.session_key:
            return ""
        elapsed = timephrase.utcnow() - datetime.fromisoformat(state["at"])
        if not timedelta() <= elapsed <= timedelta(minutes=30):
            return ""
        rows = db.get_messages(host.session_key, limit=3)
        if (len(rows) != 3 or rows[0].id != state["anchor"] or rows[0].role != "user"
                or rows[1].role != "assistant"
                or not _ASKED.search(rows[1].content.replace(" vs. ", " vs "))
                or rows[1].content.count("?") != 1
                or rows[2].role != "user" or rows[2].content.strip() != text.strip()):
            return ""
        if declining:
            return ("They passed on hearing your take. A few words accepting that are enough. "
                    "Let the subject go without further comment.")
        view = concept_view_from(host)
        if not view or not view.enabled:
            return ""
        for row in view.for_consumer("stance"):
            if (row.concept_id == state["id"] and row.kind == "taste" and row.subject == "aiko"
                    and .75 <= row.confidence <= 1 and _digest(row.label) == state["digest"]):
                return ("They invited your opinion. Your grounded taste is " + row.label[:180]
                        + " Speak for yourself briefly. Leave the reason open unless known. "
                        "No judgment about them or second permission question.")
    except (AttributeError, TypeError, KeyError, ValueError):
        return ""
    return ""


def _digest(label):
    return hashlib.sha256(label.encode()).hexdigest()


def offer_for_stance(host: object, result: object) -> str:
    """Refine K29's existing T6 offer, without creating another topical cue."""
    if not getattr(host._settings.agent, "candor_gate_enabled", False):
        return ""
    try:
        from app.core.concepts.concept_view import concept_view_from
        from app.core.infra import timephrase

        if result.stance_origin != "concept" or result.stance_memory_id >= 0:
            return ""
        if host._arc_store.get_or_default(host._user_id).arc != "casual_check_in":
            return ""
        view = concept_view_from(host)
        if view is None or not view.enabled:
            return ""
        source = next(
            (row for row in view.for_consumer("stance")
             if row.concept_id == -result.stance_memory_id),
            None,
        )
        if (
            source is None or source.subject != "aiko"
            or not 0.75 <= float(source.confidence) <= 1.0
            or " ".join(source.label.split()) != result.stance_text
        ):
            return ""
        axes = host._relationship_axes_store.get(host._user_id)
        now = timephrase.utcnow()
        key = f"aiko.candor.{host._user_id}.last_offered"
        if not eligible(
            trust=axes.trust, tenure_days=host._relationship_tenure_days(),
            source_kind=source.kind,
            definite=result.trigger == "contradiction_definite",
            now=now, last_offered=host._chat_db.kv_get(key),
        ):
            return ""
        host._chat_db.kv_set(key, now.isoformat())
        logging.getLogger("app.candor_gate").info(
            "candor offered: concept_id=%d", source.concept_id,
        )
        session = getattr(host, "session_key", "")
        if session and not session.endswith(":noremember"):
            rows = host._chat_db.get_messages(session, limit=1)
            if rows and rows[0].role == "user":
                host._chat_db.kv_set(f"aiko.candor.{host._user_id}.invitation", json.dumps({
                    "session": session, "anchor": rows[0].id, "id": source.concept_id,
                    "at": now.isoformat(), "digest": _digest(source.label),
                }))
        return PERMISSION
    except Exception:
        logging.getLogger("app.candor_gate").debug("candor unavailable", exc_info=True)
        return ""
