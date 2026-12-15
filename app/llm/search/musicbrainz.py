"""MusicBrainz metadata only. Search a fixed tag, never a personal title or free text."""
from dataclasses import asdict, dataclass
import json
import re
from threading import Lock
import time

from app.core.infra import timephrase
from app.llm.search.catalogue_http import fetch_bytes

# Keys are public search tags. Values are local-only associations.
TOPICS = {
    "jazz": "swing improvisation saxophone bebop",
    "ambient": "soundscapes soundscape drone",
    "classical": "orchestra orchestral violin piano chamber symphony sonata concerto",
    "folk": "acoustic fiddle ballads",
    "electronic": "synth synthesizer techno",
    "rock": "guitar punk",
    "soundtrack": "scores soundtracks ost",
    "blues": "harmonica",
    "pop": "synthpop",
}
_ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_lock = Lock()
_next_request = 0.0


def valid_contact(value):
    """Only an explicitly supplied public contact, never infer one from local identity."""
    return isinstance(value, str) and len(value) <= 180 and bool(re.fullmatch(
        r"(?:https://|[A-Za-z0-9._%+-]+@)(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}"
        + (r"(?:/[A-Za-z0-9_./~-]*)?" if value.startswith("https://") else ""), value))


def _label(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 180 or not value.isprintable()
            or value.strip() != value or any(t in value for t in ("[", "]", "{", "}", "<", ">",
                                                                  "://", "www."))):
        raise ValueError("Invalid catalogue text")
    return value


@dataclass(frozen=True)
class Entry:
    kind: str
    mbid: str
    title: str
    credit: str
    fetched: str

    def __post_init__(self):
        if self.kind not in ("work", "recording") or not _ID.fullmatch(self.mbid):
            raise ValueError("Invalid MusicBrainz identity")
        _label(self.title)
        if self.credit != "":
            _label(self.credit)
        if not timephrase.parse_iso(self.fetched):
            raise ValueError("Invalid fetch date")

    @property
    def url(self):
        return f"https://musicbrainz.org/{self.kind}/{self.mbid}"

    def record(self):
        return dict(asdict(self), url=self.url, provider="musicbrainz")

    def description(self):
        medium = "composition" if self.kind == "work" else "recording"
        role = "composer" if self.kind == "work" else "artist"
        suffix = f" with {self.credit} credited as {role}" if self.credit else ""
        return f'{medium} "{self.title}"{suffix}'


def _credit(row, kind):
    if kind == "recording":
        return "".join(_label(a.get("name") or a["artist"]["name"]) + a.get("joinphrase", "")
                       for a in row.get("artist-credit", []))
    return ", ".join(_label(r["artist"]["name"]) for r in row.get("relations", [])
                     if r.get("type") == "composer" and r.get("direction") == "backward"
                     and not r.get("attributes") and not r.get("ended"))


def parse(payload, kind, now):
    rows = payload.get(kind + "s") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Missing MusicBrainz results")
    found = {}
    for row in rows[:12]:
        try:
            item = Entry(kind, row["id"], row["title"], _credit(row, kind), now.isoformat())
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        found[item.mbid] = item if found.get(item.mbid, item) == item else None
    return [entry for entry in found.values() if entry]


def tag_query(topic):
    return f'tag:"{topic}"'


def search(kind, topic, contact, cancelled):
    global _next_request
    if (kind not in ("work", "recording") or topic not in TOPICS
            or not valid_contact(contact) or cancelled()):
        raise ValueError("Invalid music search")
    # Provider pacing spans owners and is independent of the narrative debug clock.
    with _lock:
        if time.monotonic() < _next_request:
            raise ValueError("MusicBrainz request too soon")
        _next_request = time.monotonic() + 1.1
    body = fetch_bytes(
        f"https://musicbrainz.org/ws/2/{kind}/",
        {"query": tag_query(topic), "fmt": "json", "limit": 12},
        "application/json", 512_000, cancelled,
        headers={"User-Agent": f"AikoCompanion/1.0 ( {contact} )"},
    )
    return parse(json.loads(body), kind, timephrase.utcnow())
