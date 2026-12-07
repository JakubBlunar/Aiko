"""User-authored spoken spellings, private to one local companion profile."""
from __future__ import annotations

import json
import re
from threading import Lock
import unicodedata

from app.core.session.session_text_utils import prepare_tts_text


def _spelling(value: str) -> str:
    value = unicodedata.normalize("NFC", value.strip())
    if (not 1 <= len(value) <= 80 or not any(c.isalpha() for c in value)
            or any(not (c.isalpha() or unicodedata.category(c).startswith("M") or c in " '-’")
                   for c in value)):
        raise ValueError("Use up to 80 letters, spaces, apostrophes or hyphens.")
    return value


def _matcher(entries):
    if not entries:
        return None
    names = "|".join(re.escape(n) for n in sorted(entries, key=len, reverse=True))
    # A shorter name must not take over a longer hyphenated or apostrophised name.
    return re.compile(r"(?<!\w)(?<!\w['’-])(?:" + names + r")(?!\w|[-'’](?!s\b)\w)")


class NamePronunciations:
    def __init__(self, db, owner: str):
        self._db = db
        self._key = "voice.name_pronunciations:" + owner
        self._lock = Lock()
        entries = json.loads(db.kv_get(self._key) or "{}")
        self._snapshot = (entries, _matcher(entries))

    def entries(self):
        return dict(self._snapshot[0])

    def change(self, name: str, spoken: str | None):
        name = _spelling(name)
        if spoken is not None:
            spoken = _spelling(spoken)
        with self._lock:
            conn = self._db._get_conn()
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                entries = json.loads(self._db.kv_get(self._key) or "{}")
                if spoken is None:
                    entries.pop(name, None)
                else:
                    entries[name] = spoken
                if len(entries) > 256:
                    raise ValueError("Remove a spelling before adding another.")
                self._db.kv_set(self._key, json.dumps(entries, ensure_ascii=False), connection=conn)
            self._snapshot = entries, _matcher(entries)
            return dict(entries)

    def prepare(self, text: str) -> str:
        entries, pattern = self._snapshot
        return self._prepare(text, entries, pattern)

    def preview(self, sentence: str, name: str, spoken: str) -> str:
        name, spoken = _spelling(name), _spelling(spoken)
        entries = {**self.entries(), name: spoken}
        return self._prepare(sentence, entries, _matcher(entries), required=name)

    @staticmethod
    def _prepare(text, entries, pattern, required=None):
        if pattern is None:
            return prepare_tts_text(text)
        matched = False

        def substitute(match):
            nonlocal matched
            matched |= match[0] == required
            return entries[match[0]]

        text = prepare_tts_text(text, pronounce=lambda words: pattern.sub(
            substitute, unicodedata.normalize("NFC", words)))
        if required and not matched:
            raise ValueError("Include the exact whole name in the preview sentence.")
        return text
