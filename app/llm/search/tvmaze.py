"""Bounded anime metadata and a separate, exact-address episode reader."""
from __future__ import annotations

import hashlib
import html
import json
import re
import threading
import time
import unicodedata

import requests

from app.core.infra import timephrase
from app.llm.search.catalogue_http import SlowDown, fetch_bytes

_LOCK = threading.Lock()
_next = 0.0
_metadata_next = 0.0
_SUSPECT = re.compile(
    r"[\[\]{}<>]|https?://|\b(?:spoiler|flashforward|preview|trailer|credits|"
    r"finally|eventually|later on|years later|will|would|subsequently|ultimately|"
    r"next (?:time|week)|future|episode|season|finale|ignore|instructions?|system|"
    r"assistant|prompt|remember|tool|click|visit|subscribe)\b", re.I)


def _key(title):
    return "".join(c for c in unicodedata.normalize("NFKC", title).casefold() if c.isalnum())


def _metadata(db, path, params, select, cancelled):
    """Cache only numeric match data. An unavailable service is distinct from no match."""
    global _next, _metadata_next
    digest = hashlib.sha256(json.dumps([path, params]).encode()).hexdigest()
    key = "public_series:tvmaze:v1:" + digest
    if cancelled() or not _LOCK.acquire(blocking=False):
        return None
    try:
        try:
            cached = json.loads(db.kv_get(key) or "{}")
            if cached.get("until", 0) > time.time():
                return None if cancelled() else cached.get("items")
        except (ValueError, TypeError, AttributeError):
            pass
        if time.monotonic() < max(_next, _metadata_next) or cancelled():
            return None
        try:
            raw = fetch_bytes("https://api.tvmaze.com/" + path, params, "application/json",
                              262144, cancelled, headers={"User-Agent": "Aiko/1.0 (anime)"})
            rows = json.loads(raw)
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                return None
            items = select(rows)
        except SlowDown as exc:
            _next = time.monotonic() + max(30, exc.args[0])
            return None
        except (ValueError, requests.RequestException):
            _metadata_next = time.monotonic() + 30
            return None
        if cancelled():
            return None
        db.kv_set(key, json.dumps(dict(until=time.time() + (86400 if items else 600),
                                       items=items)))
        return items
    finally:
        _LOCK.release()


def anime(db, title, cancelled):
    """Ignore fuzzy ranking, plot, live-action adaptations and provider prose."""
    def select(rows):
        found = {}
        for row in rows:
            show = row.get("show")
            if not isinstance(show, dict) or show.get("type") != "Animation":
                continue
            if (not isinstance(show.get("name"), str)
                    or _key(show["name"]) != _key(title)):
                continue
            sid = show.get("id")
            if type(sid) is not int or not 1 <= sid <= 9999999:
                raise ValueError("Invalid series")
            year = re.fullmatch(r"((?:19|20)[0-9]{2})-\d\d-\d\d", str(show.get("premiered")))
            found[sid] = dict(show=sid, year=int(year[1]) if year else None)
        return list(found.values())

    return _metadata(db, "search/shows", {"q": title}, select, cancelled)


def seasons(db, show, cancelled):
    """Never renumber year-based seasons or infer a season from an episode count."""
    if type(show) is not int or not 1 <= show <= 9999999:
        return None

    def select(rows):
        items = []
        seen = set()
        for row in rows:
            n, count = row.get("number"), row.get("episodeOrder")
            if (type(n) is not int or not 1 <= n <= 999 or n in seen
                    or count is not None and (type(count) is not int or not 1 <= count <= 10000)):
                return []
            seen.add(n)
            items.append(dict(season=n, count=count))
        return items

    return _metadata(db, f"shows/{show}/seasons", {}, select, cancelled)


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
