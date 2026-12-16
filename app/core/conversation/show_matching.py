"""Resolve a viewer's anime report without ever retrieving episode content."""
from __future__ import annotations

import re

from app.core.conversation import show_progress
from app.core.memory.fact_check_privacy import public_tool_query
from app.llm.search import tvmaze

_ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
_PRIVATE = re.compile(
    r"\b(?:with|at|from|because|while|after|before|and (?:i|we)|i|me|we|you|our|us|my|your|"
    r"his|her|their|mine|home|friend|family photo|private|named|called|tonight|today|yesterday|"
    r"this|that|something|it|another|personal|password|token|secret key|memo|own|video|recording|"
    r"morning|work|school|house|address|phone|please|email|http\w*|www|localhost)\b", re.I)
_RETRY = "I couldn't place that one. What's the full anime title?"
_NUMBERING = "I'm not sure how that lines up. What's the season and episode?"


def public_title(title, names, assistant):
    # This is an automatic disclosure. Require a tight title span as well as the
    # ordinary foreground privacy gate. Never rewrite a private span into a query.
    if (not names or not assistant or not re.fullmatch(r"[\w '’:&-]{2,72}", title)
            or "_" in title or len(title.split()) > 10 or _PRIVATE.search(title)
            or not any(c.isalpha() for c in title)):
        return False
    query = "anime " + title
    return public_tool_query(query, names, assistant) == query


def _season(text):
    text = text.strip().lower()
    text = re.sub(r"^(?:it's |it is |we're on |the )", "", text)
    if text.endswith(" season"):
        value = text[:-7]
        if value in _ORDINALS:
            return _ORDINALS.index(value) + 1
        match = re.fullmatch(r"([0-9]{1,3})(?:st|nd|rd|th)", value)
        return int(match[1]) if match else None
    match = re.fullmatch(r"(?:season\s+|s)([a-z]+|[0-9]{1,3})", text)
    value = match[1] if match else text
    if value in _ORDINALS:
        return _ORDINALS.index(value) + 1
    try:
        return show_progress.number(value) if len(value) <= 9 else None
    except ValueError:
        return None


def _version(text, choices):
    text = re.sub(r"^(?:it's |it is |we're watching )?(?:the )?", "", text)
    text = re.sub(r" (?:one|version|series|anime)$", "", text)
    if len(choices) == 2:
        if text in ("original", "older"):
            return min(choices)
        if text in ("newer", "remake"):
            return max(choices)
    return int(text) if re.fullmatch(r"[0-9]{4}", text) else None


def answer(store, thread, pending, text, mid):
    """Only accept the immediate response to our actual, persisted question."""
    if (not pending or pending["title"] != thread.title
            or pending["mid"] != thread.source_message_id
            or pending["session"] != store.session_id):
        return None
    rows = store.db.get_messages_before(store.session_id, before_id=mid, limit=2)
    if (len(rows) != 2 or rows[0].id != pending["mid"] or rows[1].role != "assistant"
            or rows[1].content.strip() != pending["reply"]):
        return None
    if pending.get("ask_title"):
        match = re.fullmatch(
            r"(?:it's called|it is called|the (?:anime|title) is|we're watching|"
            r"we are watching)\s+([^.!?\n]+)[.!]?", text.strip().replace("’", "'"), re.I)
        quoted = re.fullmatch(r'["“]([^"”\n]+)["”][.!]?', text.strip())
        if match or quoted:
            title = show_progress.title_only("We're watching " + (match or quoted)[1])
            if title and title.casefold() != thread.title.casefold():
                return dict(title=title)
        return None
    text = text.strip().lower().replace("’", "'").rstrip(".!")
    if "show" in pending:
        report = show_progress.parse("We're on " + text)
        if report and not report.title and report.episode == thread.episode:
            season = report.season
        else:
            season = _season(text)
        if season and season in pending["seasons"]:
            return dict(show=pending["show"], season=season)
    else:
        choices = {c["year"]: c["show"] for c in pending["choices"]}
        parts = re.split(r",\s*|\s+(?=season )", text, maxsplit=1)
        year = _version(parts[0], choices)
        if year in choices:
            season = _season(parts[1]) if len(parts) == 2 else None
            if len(parts) == 2 and (not season or thread.season not in (None, season)):
                return None
            return dict(show=choices[year], season=season)
    return None


def resolve(db, thread, known, supplied, cancelled, names, assistant):
    """Return only a question, a checked numeric binding, or no decision on outage."""
    show = supplied.get("show", known)
    season = supplied.get("season")
    if not show:
        explicit = re.fullmatch(r"(.+?)\s+\(((?:19|20)[0-9]{2})\)", thread.title)
        title = explicit[1] if explicit else thread.title
        if not public_title(title, names, assistant):
            return None
        candidates = tvmaze.anime(db, title, cancelled)
        if candidates is None:
            return None
        if explicit:
            candidates = [c for c in candidates if c["year"] == int(explicit[2])]
        if not candidates:
            return dict(reply=_RETRY, ask_title=True)
        if len(candidates) > 1:
            years = [item["year"] for item in candidates]
            if None in years or len(set(years)) != len(years) or len(years) > 4:
                return dict(reply=_RETRY, ask_title=True)
            versions = " or ".join(map(str, sorted(years)))
            return dict(choices=candidates, reply=f"Which version are we watching, {versions}?")
        show = candidates[0]["show"]
    rows = tvmaze.seasons(db, show, cancelled)
    if rows is None:
        return None
    seasons = {row["season"]: row["count"] for row in rows}
    season = season or thread.season
    if not seasons:
        return dict(reply="I couldn't match that numbering, so I'll stick to what you tell me.")
    if not season:
        if len(seasons) > 1:
            return dict(show=show, seasons=sorted(seasons), reply="Which season are we on?")
        season = next(iter(seasons))
    if season not in seasons or (seasons[season] and thread.episode > seasons[season]):
        return dict(reply=_NUMBERING)
    return dict(pin=dict(title=thread.title, show=show, season=season, automatic=True,
                         count=seasons[season]),
                reply=f"Got it, season {season}, episode {thread.episode}." if supplied else "")
