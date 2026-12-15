"""Opt-in public relation lookup. No arbitrary URLs, free-text search or recursive fetch."""
from dataclasses import dataclass
import re
import threading
import time

import requests

from app.core.infra import timephrase

# Only relations for which the question, direction and wording agree.
_PROPERTIES = {
    "P86": ("composer", r"who composed|who wrote the music for", "{target} composed {subject}."),
    "P57": ("director", r"who directed", "{target} directed {subject}."),
    "P175": ("performer", r"who performed", "{target} performed {subject}."),
    "P50": ("author", r"who wrote|who authored", "{target} wrote {subject}."),
    "P170": ("creator", r"who created", "{target} created {subject}."),
    "P403": ("mouth", r"where does", "{subject} flows into {target}."),
    "P800": ("notable work", r"name a notable work by|what is a notable work by",
             "Wikidata lists {target} as a notable work of {subject}."),
}
_ID = re.compile(r"Q[1-9]\d{0,11}")
_LABEL = re.compile(r"[\w][\w .,'’&:()–-]{1,93}")
_API = "https://www.wikidata.org/w/api.php"


def intent(query):
    """Match one concrete public question. Preserve the whole title and qualifiers."""
    text = query.strip().rstrip("?.").strip()
    for pid, (role, pattern, _) in _PROPERTIES.items():
        tail = " flow into" if pid == "P403" else ""
        m = re.fullmatch(r"(?:" + pattern + r"|who is the " + role + r" of) (.+?)" + tail,
                         text, re.I)
        if not m and not tail and not re.match(
                r"(?:do|did|does|is|was|are|has|have|which|what|who|can|how) ", text, re.I):
            m = re.fullmatch(r"(.+?) " + role, text, re.I)
        if m:
            label = m[1].strip('"“”')
            if (_LABEL.fullmatch(label) and label[0].isupper() and not re.search(
                    r"\b(?:I|you|we|us|my|ours?|your|his|her|their|that|this|it|fictional|"
                    r"imagined|unpublished|private|address|email|draft|phone|me)\b", label, re.I)):
                return pid, label
    return None


@dataclass(frozen=True)
class Statement:
    subject_id: str
    subject: str
    property_id: str
    target_id: str
    target: str
    revision: int
    target_revision: int
    statement_id: str
    retrieved_at: str
    aliases: tuple[str, ...] = ()

    @property
    def title(self):
        return f"Wikidata · {self.subject} · {_PROPERTIES[self.property_id][0]}"

    @property
    def url(self):
        return (f"https://www.wikidata.org/w/index.php?title={self.subject_id}"
                f"&oldid={self.revision}#{self.property_id}")

    @property
    def snippet(self):
        return _PROPERTIES[self.property_id][2].format(subject=self.subject, target=self.target)

    def supports(self, query):
        request = intent(query)
        return bool(request and request[0] == self.property_id and request[1].casefold()
                    in {name.casefold() for name in (self.subject, *self.aliases)})

    def __post_init__(self):
        if not (self.property_id in _PROPERTIES and _ID.fullmatch(self.subject_id)
                and _ID.fullmatch(self.target_id) and self.target_id != self.subject_id
                and type(self.revision) is int and self.revision > 0
                and type(self.target_revision) is int and self.target_revision > 0
                and re.fullmatch(self.subject_id + r"\$[a-z0-9-]{1,80}", self.statement_id, re.I)
                and isinstance(self.aliases, (tuple, list)) and len(self.aliases) <= 3
                and all(_LABEL.fullmatch(name) for name in
                        (self.subject, self.target, *self.aliases))):
            raise ValueError("Invalid public relation")


def _entity(data):
    entities = data["entities"]
    if len(entities) != 1:
        raise ValueError("Ambiguous entity")
    entity, = entities.values()
    if not _ID.fullmatch(entity["id"]) or "missing" in entity or "redirect" in entity:
        raise ValueError("Not a public item")
    return entity


def _target(entity, pid):
    claims = entity["claims"]
    for row in claims.get("P31", ()):
        if row["mainsnak"].get("datavalue", {}).get("value", {}).get("id") == "Q4167410":
            return None
    active = [c for c in claims.get(pid, ()) if c.get("rank") in ("normal", "preferred")]
    if not active or (len(active) > 1 and pid != "P800"):
        return None
    for row in active:
        snak = row["mainsnak"]
        if (row.get("qualifiers") or snak["property"] != pid or snak["snaktype"] != "value"
                or snak["datatype"] != "wikibase-item"):
            continue
        target_id = snak["datavalue"]["value"]["id"]
        if _ID.fullmatch(target_id):
            return target_id, row["id"]
    return None


class Wikidata:
    """One shared budget for both lanes. A miss leaves the configured search intact."""

    def __init__(self):
        self._lock = threading.Lock()
        self._next = 0.0
        self._cache = {}

    def _fetch(self, remaining, **fields):
        if remaining <= 0:
            raise TimeoutError
        params = dict(action="wbgetentities", format="json", languages="en", maxlag=5, **fields)
        with requests.get(_API, params=params, timeout=min(remaining, 4), stream=True,
                          headers={"User-Agent": "AikoCompanion/1.0 (reference lookup)"},
                          allow_redirects=False) as response:
            if response.status_code in (429, 503):
                delay = response.headers.get("Retry-After", "")
                seconds = int(delay) if delay.isdecimal() and len(delay) <= 8 else 300
                self._next = time.monotonic() + max(seconds, 5)
            if response.status_code != 200:
                return None
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > 2_000_000:
                    return None
            import json

            data = json.loads(body)
            if "error" in data:
                self._next = time.monotonic() + 300
                return None
            return _entity(data)

    def _resolve(self, pid, name, deadline):
        item = self._fetch(deadline - time.monotonic(), sites="enwiki", titles=name,
                           props="info|labels|aliases|claims|sitelinks", sitefilter="enwiki")
        if not item or item["sitelinks"]["enwiki"]["title"].casefold() != name.casefold():
            return None
        label = item["labels"]["en"]["value"]
        if label.casefold() != name.casefold():
            return None
        target = _target(item, pid)
        if not target:
            return None
        target_id, statement_id = target
        other = self._fetch(deadline - time.monotonic(), ids=target_id, props="info|labels")
        if not other or other["id"] != target_id:
            return None
        aliases = [a["value"] for a in item.get("aliases", {}).get("en", [])
                   if _LABEL.fullmatch(a["value"]) and len(a["value"]) >= 5][:3]
        return Statement(item["id"], label, pid, target_id, other["labels"]["en"]["value"],
                         item["lastrevid"], other["lastrevid"], statement_id,
                         timephrase.utcnow().isoformat(), tuple(aliases))

    def lookup(self, query, timeout):
        key = intent(query)
        if key is None or not self._lock.acquire(blocking=False):
            return None
        try:
            now = time.monotonic()
            if key in self._cache and self._cache[key][0] > now:
                return self._cache[key][1]
            if now < self._next:
                return None
            self._next = now + 5
            result = self._resolve(*key, deadline=now + timeout)
            if len(self._cache) >= 128:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = (now + (3600 if result else 600), result)
            return result
        except (requests.RequestException, ValueError, IndexError, KeyError, TypeError,
                AttributeError, TimeoutError):
            self._next = max(self._next, time.monotonic() + 60)
            return None
        finally:
            self._lock.release()


def public_hits(provider, query, limit, *, brain=False):
    if getattr(type(provider), "search_public", None):
        return provider.search_public(query, limit, brain=brain)
    return provider.search(query, limit)


def statement_field(hit):
    from dataclasses import asdict

    return {"public_relation": asdict(hit)} if isinstance(hit, Statement) else {}
