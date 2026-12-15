"""Read-only public-domain painting metadata. Never follow a result-supplied URL."""
from dataclasses import asdict, dataclass
import json
import re
import time

import requests

from app.core.infra import timephrase

API = "https://api.artic.edu/api/v1/artworks/search"
FIELDS = ("id,title,artist_display,date_display,artwork_type_title,image_id,"
          "is_public_domain,updated_at")
# The only terms permitted to leave the machine. Descriptors are local ranking hints.
TOPICS = {
    "rainy day": "rain rainfall storms weather umbrellas",
    "night sky": "moon stars night astronomy dusk",
    "seascape": "waves sea ocean beach water coast boats",
    "still life": "fruit kitchen pottery food flowers objects",
    "city streets": "urban architecture cities buildings streets",
    "winter landscape": "snow ice winter mountains",
    "flower garden": "plants gardens nature gardening blossoms",
    "musicians": "music jazz musicians piano instruments",
    "self portrait": "faces portraits people",
    "abstract painting": "abstract shapes colors colour patterns",
    "interior": "home interiors windows rooms light",
    "woodland": "forest trees woods landscape hiking",
}
_IMAGE = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


@dataclass(frozen=True)
class Painting:
    id: int
    title: str
    attribution: str
    date: str
    image: str
    revision: str
    fetched: str

    @property
    def url(self):
        return f"https://www.artic.edu/artworks/{self.id}"

    def record(self):
        return dict(asdict(self), url=self.url, provider="artic")

    def __post_init__(self):
        if (type(self.id) is not int or not 0 < self.id < 10**10
                or not isinstance(self.image, str) or not _IMAGE.fullmatch(self.image)
                or not self.title or not self.attribution):
            raise ValueError("Invalid painting")
        for value in (self.title, self.attribution, self.date):
            if (not isinstance(value, str) or len(value) > 160 or not value.isprintable()
                    or any(mark in value for mark in ("[[", "]]", "<", ">", "://", "{", "}"))):
                raise ValueError("Invalid museum label")
        for stamp in (self.revision, self.fetched):
            if not isinstance(stamp, str) or not timephrase.parse_iso(stamp):
                raise ValueError("Invalid museum date")


def parse(payload, now):
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Invalid museum response")
    found = {}
    for row in rows[:12]:
        if (not isinstance(row, dict) or row.get("is_public_domain") is not True
                or row.get("artwork_type_title") != "Painting"):
            continue
        try:
            artist = " ".join(row["artist_display"].split())
            work = Painting(row["id"], row["title"].strip(), artist, row.get("date_display") or "",
                            row["image_id"], row["updated_at"], now.isoformat())
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if work.id in found and found[work.id] != work:
            found[work.id] = None
        else:
            found[work.id] = work
    return [work for work in found.values() if work]


class SlowDown(Exception):
    pass


def fetch(url, params, mime, limit, cancelled):
    started = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, params=params, timeout=(3, 5), stream=True, allow_redirects=False,
                         headers={"AIC-User-Agent": "AikoCompanion/1.0"}) as response:
            if response.status_code in (429, 503):
                delay = response.headers.get("Retry-After", "")
                raise SlowDown(int(delay) if delay.isdecimal() and len(delay) <= 8 else 3600)
            if (response.status_code != 200
                    or response.headers.get("Content-Type", "").split(";")[0] != mime):
                raise ValueError("Museum request unavailable")
            body = bytearray()
            for chunk in response.iter_content(32768):
                if cancelled() or time.monotonic() - started > 10 or len(body) + len(chunk) > limit:
                    raise ValueError("Museum response interrupted or too large")
                body.extend(chunk)
            return bytes(body)


def search(topic, cancelled):
    if topic not in TOPICS or cancelled():
        raise ValueError("Unknown topic or cancelled")
    params = {"q": topic, "limit": 12, "fields": FIELDS, "query[term][is_public_domain]": "true"}
    return parse(json.loads(fetch(API, params, "application/json", 512_000, cancelled)),
                 timephrase.utcnow())


def image_url(work):
    if not isinstance(work, Painting) or not _IMAGE.fullmatch(work.image):
        raise ValueError("Invalid museum image")
    return f"https://www.artic.edu/iiif/2/{work.image}/full/843,/0/default.jpg"


def download(work, cancelled, max_bytes):
    if cancelled():
        raise ValueError("Cancelled")
    return fetch(image_url(work), {}, "image/jpeg", min(4_000_000, max_bytes), cancelled)
