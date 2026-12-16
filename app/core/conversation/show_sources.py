"""Per-viewer episode sources. Nothing here participates in unsupervised recall."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, replace

from app.core.conversation import show_matching
from app.core.conversation.show_progress import episode_numbers
from app.llm.search import tvmaze

_LOCK = threading.RLock()
# Curated anime aliases allow a numeric request without disclosing a search string.
_SERIES = {
    69956: ("Frieren", "Sousou no Frieren", "Frieren: Beyond Journey's End"),
    69046: ("Dungeon Meshi", "Delicious in Dungeon"),
    59698: ("Spy x Family", "Spy×Family"), 4201: ("One-Punch Man", "One Punch Man"),
    40: ("Death Note",), 1121: ("Cowboy Bebop",), 2071: ("Fullmetal Alchemist: Brotherhood",),
    919: ("Attack on Titan", "Shingeki no Kyojin"), 34013: ("Violet Evergarden",),
    73023: ("Dandadan",), 41469: ("Demon Slayer", "Kimetsu no Yaiba"),
    38390: ("That Time I Got Reincarnated as a Slime", "Tensei Shitara Slime Datta Ken"),
    67017: ("The Apothecary Diaries", "Kusuriya no Hitorigoto"),
    13615: ("My Hero Academia", "Boku no Hero Academia"),
    59412: ("My Dress-Up Darling", "Sono Bisque Doll wa Koi wo Suru"),
}
_SUGGEST = {name.casefold(): key for key, names in _SERIES.items() for name in names}
_TIMING = re.compile(
    r"(\d\d):([0-5]\d):([0-5]\d)[,.](\d{3}) --> (\d\d):([0-5]\d):([0-5]\d)[,.](\d{3})")
_REQUEST = re.compile(
    r"\b(?:recap|summary|summarize|synopsis|remind me|what happened|what was .*about|"
    r"what did you (?:make|think)|what do you think|your (?:take|theory|reading)|"
    r"why did|how did|who (?:is|was)|do you think|look up|explain)\b", re.I)
_LOCAL = re.compile(
    r"\b(?:do not|don['’]t|without|avoid|no|skip)\b[^.!?\n]{0,40}\b"
    r"(?:internet|web|online|search\w*|look\w*|check\w*|recap\w*|spoiler\w*|tvmaze|"
    r"send\w*|share\w*|match\w*)\b"
    r"|\b(?:offline|keep (?:this|it) (?:private|local)|from memory|"
    r"what did I (?:say|tell|ask)|our conversation)\b", re.I,
)


def _millis(h, m, s, ms):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def subtitle_excerpt(data, minutes):
    """Only keep recently *ended* plain SRT/WebVTT cues at a confirmed stop."""
    if (not isinstance(data, str) or not minutes or len(data) > 500000
            or re.search(r"X-TIMESTAMP-MAP|(?:^|\n)\s*offset[:=]", data, re.I)):
        return ""
    cutoff = minutes * 60000
    lines = []
    for group in re.split(r"\n\s*\n", data.replace("\r", "").lstrip("\ufeff")):
        parts = group.strip().splitlines()
        if parts and parts[0].isdigit():
            parts.pop(0)
        if not parts or not (match := _TIMING.fullmatch(parts[0])):
            continue
        start = _millis(*match.groups()[:4])
        end = _millis(*match.groups()[4:])
        if not (cutoff - 30000 <= start < end <= cutoff):
            continue
        text = " ".join(" ".join(parts[1:]).split())
        if re.search(r"preview|next (?:episode|time)|coming up|credits", text, re.I):
            return ""
        if (text and len(text) <= 180 and not re.search(
                r"[<>{}\[\]]|https?:|instructions?|system:|assistant:|ignore previous",
                text, re.I)):
            lines.append((end, text))
    return " / ".join(t for _, t in sorted(lines)[-2:])


def network_allowed(session, owner):
    settings = getattr(getattr(session, "_settings", None), "search", None)
    return bool(owner and owner == getattr(session, "_user_id", None)
                and getattr(session, "_remember_history", True)
                and getattr(settings, "brain_tool_enabled", False) is True
                and not session.session_key.endswith(":noremember"))


@dataclass(frozen=True)
class EpisodeEvidence:
    origin: str
    content: str
    dialogue: bool = False

    def __str__(self):
        return self.origin + ": " + json.dumps(self.content, ensure_ascii=False)


class ShowSources:
    def __init__(self, store, network, *, names=None, assistant=None):
        self.store = store
        self.db = store.db
        self.key = store.key + ":episode_sources"
        self.network = network
        self.names = names
        self.assistant = assistant

    def _read(self):
        try:
            state = json.loads(self.db.kv_get(self.key) or "{}")
            return state if isinstance(state, dict) else {}
        except (ValueError, TypeError):
            return {}

    def snapshot(self):
        current = self.store.load()
        state = self._read()
        pins = state.get("pins", {})
        result = dict(current=None, network=self.network(), pins=list(pins.values()),
                      automatic=bool(state.get("automatic")))
        if current and current.unit == "episode" and current.active:
            result["current"] = dict(
                suggested=_SUGGEST.get(current.title.casefold()),
                title=current.title, season=current.season, episode=current.episode,
                position=current.stopping_point(), bookmark=current.bookmark_message_id,
                minutes=current.minutes_into,
                excerpt=bool(current.bookmark_message_id and
                             state.get("bookmark") == current.bookmark_message_id),
            )
        return result

    def change(self, action, bookmark, show=None, season=None, data=""):
        with _LOCK:
            state = self._read()
            pins = state.setdefault("pins", {})
            current = self.snapshot()["current"]
            if action == "clear":
                state = {}
            elif action in ("enable_auto", "disable_auto"):
                state["automatic"] = action == "enable_auto"
                if not state["automatic"]:
                    state["pins"] = {k: p for k, p in pins.items() if not p.get("automatic")}
                    state.pop("decision", None)
                    state.pop("excluded", None)
            elif action == "remove":
                removed = pins.pop(str(show), None)
                if removed and state.get("automatic"):
                    state.setdefault("excluded", []).append(removed["title"].casefold())
                    state.pop("decision", None)
            elif action == "forget_lines":
                state.pop("excerpt", None)
                state.pop("bookmark", None)
            elif not current or not bookmark or bookmark != current["bookmark"]:
                raise ValueError("The episode changed. Refresh and confirm the current episode.")
            elif action == "pin":
                if (type(show) is not int or not 1 <= show <= 9999999 or type(season) is not int
                        or not 1 <= season <= 999 or current["season"] not in (None, season)):
                    raise ValueError("Check the TVmaze series ID and season.")
                if len(pins) >= 24 and str(show) not in pins:
                    raise ValueError("Remove an old series before adding another.")
                for key in list(pins):
                    if pins[key]["title"].casefold() == current["title"].casefold():
                        del pins[key]
                pins[str(show)] = dict(title=current["title"], show=show, season=season)
                state.pop("decision", None)
            elif action == "lines":
                excerpt = subtitle_excerpt(data, current["minutes"])
                if not excerpt:
                    raise ValueError("No matching dialogue ended in the preceding 30 seconds.")
                state.update(bookmark=bookmark, excerpt=excerpt)
            else:
                raise ValueError("Unsupported episode source action.")
            self.db.kv_set(self.key, json.dumps(state))
            return self.snapshot()

    def retire(self, previous, *, stop):
        """Invalidate a replaced pause and revoke a stopped show's permission."""
        with _LOCK:
            state = self._read()
            if not state:
                return
            if previous.bookmark_message_id == state.get("bookmark"):
                state.pop("excerpt", None)
                state.pop("bookmark", None)
            if stop:
                state.pop("decision", None)
                state["pins"] = {key: pin for key, pin in state.get("pins", {}).items()
                                 if pin["title"].casefold() != previous.title.casefold()}
            self.db.kv_set(self.key, json.dumps(state))

    def _stale(self, state, before, mid, text):
        if (not self.network() or state != self._read()
                or self.db.kv_get(self.store.key) != before):
            return True
        row = self.db.get_message_row(mid)
        return (not row or row.role != "user" or row.session_id != self.store.session_id
                or row.content.strip() != text.strip()
                or bool(self.db.get_messages_after(row.session_id, after_id=mid, limit=1)))

    def match(self, thread, text, mid, *, report):
        """Only resolve a new report or an answer to a specific outstanding question."""
        if not mid or not self.network() or _LOCAL.search(text):
            return ""
        state = self._read()
        title = thread.title.casefold()
        if not state.get("automatic") or title in state.get("excluded", []):
            return ""
        before = self.db.kv_get(self.store.key)
        pending = state.get("decision")
        if pending and pending["mid"] == mid and pending["session"] == self.store.session_id:
            return pending["reply"] if pending["original"] == thread.title else ""
        original = thread.title
        supplied = {}
        if not report:
            if not pending or not any(k in pending for k in ("choices", "seasons", "ask_title")):
                return ""
            supplied = show_matching.answer(self.store, thread, pending, text, mid)
            if not supplied:
                return ""
            if "title" in supplied:
                thread = replace(thread, title=supplied["title"])
                title = thread.title.casefold()
                if title in state.get("excluded", []):
                    return ""
        pins = state.get("pins", {})
        pin = next((p for p in pins.values() if p["title"].casefold() == title), None)
        if pin:
            if not pin.get("automatic"):
                return ""
            if (thread.season in (None, pin["season"])
                    and (not pin["count"] or thread.episode <= pin["count"])):
                return ""
        elif len(pins) >= 24:
            return ""
        known = pin["show"] if pin else _SUGGEST.get(title)
        if not known and not supplied and thread.title_source != mid:
            # Only a title just given in the preceding exchange may fill in a split report.
            rows = self.db.get_messages_before(self.store.session_id, before_id=mid, limit=2)
            if rows and rows[-1].role == "assistant":
                rows.pop()
            if (not rows or rows[-1].id != thread.title_source or _LOCAL.search(rows[-1].content)):
                return ""

        def stale():
            return self._stale(state, before, mid, text)

        if stale():
            return ""
        result = show_matching.resolve(self.db, thread, known, supplied, stale,
                                       self.names, self.assistant)
        if not result:
            return ""
        if result.get("ask_title") and supplied:
            result = dict(reply="I'll stick to what you tell me about this one.")
        with _LOCK:
            if stale():
                return ""
            if binding := result.pop("pin", None):
                existing = pins.get(str(binding["show"]))
                if (existing and not existing.get("automatic")
                        and existing["title"].casefold() != title):
                    return ""
                state.setdefault("pins", {})[str(binding["show"])] = binding
            state["decision"] = dict(
                **result, mid=mid, title=thread.title, session=self.store.session_id,
                original=original, answered=bool(supplied),
                season=supplied.get("season") if binding else None,
            )
            self.db.kv_set(self.key, json.dumps(state))
            return result["reply"]

    def confirmed_answer(self, thread, user, assistant):
        decision = self._read().get("decision")
        if (decision and decision["answered"] and decision["mid"] == user.id
                and decision["original"] == thread.title and decision["session"] == user.session_id
                and assistant and assistant.role == "assistant"
                and assistant.session_id == user.session_id
                and assistant.content.strip() == decision["reply"]):
            return decision
        return None

    def evidence(self, thread, text, mid):
        if not thread.active or thread.unit != "episode":
            return ""
        numbers = episode_numbers(text)
        if len(numbers) > 1:
            return ""
        episode = next(iter(numbers), thread.episode)
        state = self._read()
        if (thread.bookmark_message_id and thread.minutes_into and episode == thread.episode
                and state.get("bookmark") == thread.bookmark_message_id):
            return EpisodeEvidence("Supplied subtitles before this pause, speaker and tone unknown",
                                   state["excerpt"], dialogue=True)
        if not mid or not _REQUEST.search(text) or _LOCAL.search(text) or not self.network():
            return ""
        pin = next((p for p in state.get("pins", {}).values()
                    if p["title"].casefold() == thread.title.casefold()), None)
        if (not pin or thread.season not in (None, pin["season"])
                or pin.get("count") and episode > pin["count"]):
            return ""
        if re.search(
            r"\b(?:finale|preview|special|ova|next|future|spoilers?|trailer|"
            r"season\s+\d+|s\d+e\d+|absolute|cour|part \d+)\b", text, re.I
        ):
            return ""
        if not thread.permits(episode):
            return ""
        before = self.db.kv_get(self.store.key)

        def stale():
            if self._stale(state, before, mid, text):
                return True
            latest, _, _ = self.store._projection(self.store.load(), text, mid)
            return latest != thread or not latest.permits(episode)

        item = tvmaze.lookup(self.db, pin["show"], pin["season"], episode, stale)
        if not item or stale():
            return ""
        return EpisodeEvidence(f"TVmaze listing for season {pin['season']} episode {episode}, "
                               f"retrieved {item['retrieved'][:10]}", item["lead"])
