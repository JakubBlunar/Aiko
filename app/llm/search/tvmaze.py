"""Exact public episode addresses only. No chat, titles or search fallback."""
from __future__ import annotations

import hashlib
import html
import json
import re
import threading
import time

import requests

from app.core.infra import timephrase
from app.llm.search.catalogue_http import SlowDown, fetch_bytes

_LOCK = threading.Lock()
_next = 0.0
_SUSPECT = re.compile(
    r"[\[\]{}<>]|https?://|\b(?:spoiler|flashforward|preview|trailer|credits|"
    r"finally|eventually|later on|years later|will|would|subsequently|ultimately|"
    r"next (?:time|week)|future|episode|season|finale|ignore|instructions?|system|"
    r"assistant|prompt|remember|tool|click|visit|subscribe)\b", re.I)


def extract(raw, show, season, episode):
    row = json.loads(raw)
    if not isinstance(row, dict):
        return None
    if (row.get("season") != season or row.get("number") != episode
            or row.get("type") != "regular" or type(row.get("id")) is not int
            or not isinstance(row.get("summary"), str)):
        return None
    links = row.get("_links")
    series = links.get("show") if isinstance(links, dict) else None
    if not isinstance(series, dict) or series.get("href") != f"https://api.tvmaze.com/shows/{show}":
        return None
    line = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", row["summary"])).split())
    # Select one attributed opening sentence. Never forward the episode title,
    # full payload, embedded links, images, cliffhanger questions or previews.
    lead = re.split(r"(?<=[.!?])\s+", line, maxsplit=1)[0]
    if (not 16 <= len(lead) <= 300 or not lead.endswith(".") or "..." in lead
            or _SUSPECT.search(lead) or len(lead.split()) > 44):
        return None
    return dict(provider="TVmaze", show=show, season=season, episode=episode,
                url=f"https://www.tvmaze.com/episodes/{row['id']}",
                retrieved=timephrase.utcnow().isoformat(),
                version=hashlib.sha256(raw).hexdigest(), lead=lead)


def lookup(db, show, season, episode, cancelled):
    """Keep plot data out of general search, personal memory and vector retrieval."""
    global _next
    if any(type(n) is not int or not 1 <= n <= limit
           for n, limit in ((show, 9999999), (season, 999), (episode, 10000))):
        return None
    key = f"public_episode:tvmaze:v1:{show}:{season}:{episode}"
    if cancelled() or not _LOCK.acquire(blocking=False):
        return None
    try:
        try:
            cached = json.loads(db.kv_get(key) or "{}")
            if cached.get("until", 0) > time.time():
                return None if cancelled() else cached.get("item")
        except (ValueError, TypeError, AttributeError):
            pass
        if time.monotonic() < _next or cancelled():
            return None
        _next = time.monotonic() + 1
        item = None
        try:
            raw = fetch_bytes(f"https://api.tvmaze.com/shows/{show}/episodebynumber",
                              {"season": season, "number": episode}, "application/json",
                              65536, cancelled, headers={"User-Agent": "Aiko/1.0 (episode reader)"})
            item = extract(raw, show, season, episode)
        except SlowDown as exc:
            _next = time.monotonic() + max(30, exc.args[0])
        except (ValueError, requests.RequestException):
            pass
        if cancelled():
            return None
        db.kv_set(key, json.dumps(dict(until=time.time() + (86400 if item else 300), item=item)))
        return item
    finally:
        _LOCK.release()
