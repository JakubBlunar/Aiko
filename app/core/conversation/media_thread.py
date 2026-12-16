"""K62: one explicit media thread, with bounded cross-session discussion provenance."""
from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import asdict, dataclass, replace

from app.core.conversation import show_progress
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.infra import timephrase

_WRITE_LOCK = threading.RLock()


_PROGRESS = re.compile(
    r"^(?:actually[, ]+)?i(?:'ve| have)? (?:only |just )?"
    r"(?P<verb>listened through|finished|completed|watched|read|started|am watching|am reading)\s+"
    r"(?P<body>[^\n.!?]{1,160})(?:[.!]|$)", re.IGNORECASE,
)
_COMPLETION_CHECK = re.compile(
    r"^(?:(?:did (?:i|we) (?:already )?(?:finish|complete|watch|read))|"
    r"(?:(?:have (?:i|we)|(?:i|we)(?:'ve| have)?) (?:already )?"
    r"(?:finished|completed|watched|read))) "
    r"(?P<body>[^\n.!?]{1,160}?)"
    r"(?:,?\s+(?:right|correct|(?:didn|haven)['’]t (?:i|we)))?\s*\?+$", re.I,
)
_PARTIAL_PROGRESS = re.compile(
    r"^(?:actually[, ]+)?(?:i (?:only |just )?(?:got|stopped|paused|had to stop|made it|was|am)"
    r"|i'm) (?:only |just )?(?:(?P<position>halfway|partway) (?:through|into)"
    r"|in the middle of|(?P<minutes>[1-9]\d{0,2}) (?:minutes?|mins?) into) "
    r"(?P<body>[^\n.!?]{1,160})(?:[.!]|$)", re.I,
)
_STOPPING_POINT = re.compile(
    r"^(?:where did (?:i|we) (?:leave off|stop|pause)|how far did (?:i|we) get|"
    r"where (?:was i|were we) up to|what was happening when (?:i|we) (?:paused|stopped)) "
    r"(?:in|with) "
    r"(?P<title>[^\n.!?]{2,82}?)[?.!]*$", re.I,
)
_PAUSE_CLAUSE = re.compile(r",\s+(?=(?:(?:just|right) )?(?:when|as)\s)", re.I)
_PAUSE_FOLLOWUP = re.compile(
    r"^(?:(?:right )?(?:when|where) (?:i|we) (?:paused|stopped|left off)|at (?:that|my) "
    r"(?:bookmark|stopping point))\s*[,—:-]\s*\S", re.I,
)
_BOOKMARK_HEADER = "[Reported media bookmark]"
_COMPLETION_HEADER = "[Media completion question]"
BOOKMARK_GUIDANCE = (
    "Answer in one sentence, addressing the person who paused as 'you'. Give their reported "
    "position. You may include an event they described at that exact point. If they ask what "
    "was happening and only gave a position, say that is all you know. Stick to what they "
    "said. Leave the event's significance, the next beat and who was with them open."
)
_UNIT_FIRST = re.compile(
    r"^(?P<unit>episode|ep\.?|chapter|track)\s*(?P<number>\d+)"
    r"(?:\s+of\s+(?P<title>.{1,80}))?$", re.IGNORECASE,
)
_TITLE_FIRST = re.compile(
    r"^(?P<title>.{1,80}?)\s+(?P<unit>episode|ep\.?|chapter|track)\s*(?P<number>\d+)$",
    re.IGNORECASE,
)
_STOP = re.compile(
    r"^(?:please )?stop (?:tracking|following|discussing) "
    r"(?:this|that|the) (?P<medium>book|show|album|media thread)[.!]*$", re.IGNORECASE,
)
_MEDIUM = {"chapter": "book", "episode": "show", "track": "album"}
_TRACK_NUMBER = re.compile(r"\btrack\s+(\d{1,5})\b", re.I)
_LISTENING_RECALL = re.compile(
    r"^(?:how (?:far|much)\b[^.!?\n]{0,75}\b(?:did|had|have|was) i\b[^.!?\n]{0,40}"
    r"\blisten(?:ed|ing)?\b|(?:which|what) track (?:did i (?:reach|finish|stop|leave off)"
    r"|was i on)\b)", re.I,
)
_CREDIT_QUESTION = re.compile(
    r"^(?:who (?:sang|recorded|performed|released)\b|(?:which|what) (?:artist|band) "
    r"(?:is|was|sang|recorded|performed|released)\b|who(?:['’]s| is| was) "
    r"(?:the (?:artist|band)(?=\s+(?:on|of|for|behind|who)\b|[?.!]*$)"
    r"|[^.!?\n]{1,80} by\s*[?.!]*$))", re.I,
)
_ALBUM_GROUNDING = (
    "Answer the detail they asked about. Listening progress and the recording artist need "
    "separate evidence. Give an artist only when the listener or a reliable source credits "
    "that artist on this recording. A similar title or your own earlier guess leaves the "
    "credit open. For a progress question, an unknown artist can simply go unmentioned."
)
_CREDIT_HEADER = "[Artist credit for this recording]"
_PROGRESS_HEADER = "[Listener's album progress]"
ARTIST_QUESTION = (
    "Answer the listener's question about this recording's artist. Use a credit for the "
    "requested work from a listener statement or a verified source. A guess, a question, "
    "the title itself and credits on other recordings leave the artist open. One name or "
    "a brief acknowledgment of uncertainty answers a direct credit question."
)
PROGRESS_QUESTION = (
    "Answer only how far the listener got. Use the last confirmed stopping point from the "
    "listening record or a listener statement about this recording. Sampling one track "
    "does not establish continuous listening. If the stopping point is missing, leave it "
    "open. The artist's name adds nothing to a progress answer."
)


def bookmark_reply_guidance(block: str, question: str) -> str:
    if not block.startswith(_BOOKMARK_HEADER + "\n"):
        return ""
    if question.strip().casefold().startswith("what was happening"):
        return ("They asked what was happening. Use the event in their own account of the "
                "pause, if given. Otherwise tell them that you remember their position and "
                "don't know what was happening there. Include the position either way. "
                "Address them as 'you'. One sentence is enough.")
    return BOOKMARK_GUIDANCE


def album_reply_guidance(block: str, question: str = "", previous_user: str = "") -> str:
    if block.startswith(_CREDIT_HEADER):
        return ARTIST_QUESTION
    if block.startswith(_PROGRESS_HEADER):
        return PROGRESS_QUESTION
    if (re.fullmatch(r"who(?:['’]s| is| was) (?:it|that|this one) by[?.!]*",
                     question.strip(), re.I)
            and re.search(r"\b(?:album|track|song|recording)\b", previous_user, re.I)):
        return ARTIST_QUESTION
    return ""


def album_reply_sources(block: str) -> tuple[str, ...]:
    return tuple(line for line in block.splitlines()
                 if re.match(r"^(?:\[[^\]\n]+\] )?(?:Listener|Listening record): ", line))


_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_ALBUM_REFERENCE = re.compile(
    r"^(?:it\b|this (?:album|recording)\b|the (?:artist|band|performer|credits?)\b)", re.I,
)
_CREDIT_WORDS = re.compile(r"\b(?:by|artist|band|performer|recorded|released|sang|credits?)\b",
                           re.I)
_UNCERTAIN_CREDIT = re.compile(
    r"\?|\b(?:maybe|perhaps|might|possibly|could be|not sure|(?:not|isn['’]t|wasn['’]t) by|"
    r"was wrong|"
    r"i (?:think|guess|suspect)|i['’]m guessing)\b", re.I)


def grounded_album_reply(guidance, result, evidence):
    """Present only the requested value, with an attributable source for that value."""
    artist = guidance == ARTIST_QUESTION
    missing = ("I don't have a confirmed artist for that recording." if artist
               else "I don't have a confirmed stopping point.")
    if not isinstance(result, dict):
        return missing
    value, quote = result.get("answer"), result.get("quote")
    if not (isinstance(value, str) and 1 <= len(value.strip()) <= 100
            and isinstance(quote, str) and 3 <= len(quote.strip()) <= 400):
        return missing
    value, quote = value.strip(), quote.strip()
    if "[[" in value or "\n" in value or value not in quote:
        return missing
    for source in evidence:
        if quote not in source:
            continue
        if artist:
            name = re.escape(value)
            role = r"(?:artist|band|performer)(?: (?:on|behind|for|of) [^.!?]{1,80}?)?"
            credit = rf"(?:\bby|\bcredited to|\b{role}\s*(?:is|was|:))\s+{name}"
            performer = rf"{name}\s+(?:recorded|released|sang|performed|is the artist)\b"
            if not _UNCERTAIN_CREDIT.search(source) and re.search(
                rf"(?:{credit}(?!\w)|(?<!\w){performer})", quote, re.I,
            ):
                return f"The artist is {value}."
            continue
        if re.fullmatch(r"track \d{1,5}", value, re.I):
            return f"The last confirmed point I have is {value}."
    return missing


@dataclass(frozen=True)
class MediaExchange:
    user_id: int
    assistant_id: int | None
    ceiling: int
    source_session_id: str = ""
    episode: int = 0
    bookmark: int = 0


@dataclass(frozen=True)
class Finish:
    episode: int
    through: bool
    message: int
    session: str


@dataclass(frozen=True)
class MediaThread:
    title: str
    unit: str
    completed_through: int
    source_message_id: int
    active: bool = True
    exchanges: tuple[MediaExchange, ...] = ()
    source_session_id: str = ""
    # Older records carry only a spoiler ceiling and their recent discussion.
    reported_position: str = ""
    minutes_into: int | None = None
    bookmark_message_id: int | None = None
    bookmark_session_id: str = ""
    season: int | None = None
    plural: bool = False
    finishes: tuple[Finish, ...] = ()
    title_source: int = 0
    season_source: int = 0
    bookmark_hash: str = ""

    @property
    def episode(self):
        return self.completed_through + int(self.reported_position != "finished")

    def permits(self, number):
        return (self.active and self.unit == "episode" and 0 < number <= self.completed_through
                and any(f.episode == number or (f.through and f.episode >= number)
                        for f in self.finishes))

    def stopping_point(self) -> str:
        if self.reported_position == "finished":
            return f"finished {self.unit} {self.completed_through}"
        if not self.reported_position:
            return ""
        if self.minutes_into is not None:
            minutes = "minute" if self.minutes_into == 1 else "minutes"
            return f"{self.minutes_into} {minutes} into {self.unit} {self.completed_through + 1}"
        position = ("started" if self.reported_position == "started"
                    else f"{self.reported_position} through")
        return f"{position} {self.unit} {self.completed_through + 1}"


def _completion_point(thread: MediaThread, part) -> str:
    unit = "episode" if part["unit"].lower().startswith("ep") else "chapter"
    title = (part["title"] or "").strip(" \"'“”")
    number = (thread.completed_through if thread.reported_position == "finished"
              else thread.completed_through + 1)
    if (thread.active and thread.unit == unit and int(part["number"]) == number
            and (not title or title.casefold() == thread.title.casefold())):
        return thread.stopping_point()
    return ""


def _completion_part(question: str):
    check = _COMPLETION_CHECK.fullmatch(question.strip())
    if check and "," not in check["body"]:
        body = show_progress.normalize_numbers(check["body"])
        return _UNIT_FIRST.fullmatch(body) or _TITLE_FIRST.fullmatch(body)
    return None


def check_media_completion(block: str, question: str, recent_users) -> PracticalAnswer:
    if not block.startswith(_COMPLETION_HEADER + "\n"):
        return PracticalAnswer()
    point = block.split("\n", 1)[1].removeprefix("Reported position: ")
    if point == "No matching bookmark.":
        point = ""
        part = _completion_part(question)
        if part and part["title"]:
            prior = None
            title = part["title"].strip(" \"'“”").casefold()
            # Rebuild in order so an implicit correction can revise a named report.
            for index, text in enumerate(reversed(recent_users)):
                prior = project_thread(prior, text, index)
                if prior and prior.title.casefold() == title:
                    point = _completion_point(prior, part)
    if point.startswith("finished "):
        answer = f"Yes, you told me you {point}."
    elif point:
        report = f"you'd {point}" if point.startswith("started ") else f"you were {point}"
        answer = f"Last you told me, {report}. I don't know if you finished it after that."
    else:
        answer = "I don't have a confirmed finish for that one."
    return PracticalAnswer("Answer the completion question from the reported bookmark.", answer)


def project_thread(
    previous: MediaThread | None, user_text: str, source_message_id: int,
    *, allow_implicit: bool = True, short_answer=False, session="",
) -> MediaThread | None:
    text = (user_text or "").replace("\u2019", "'").strip()
    if previous is not None and source_message_id < previous.source_message_id:
        return previous
    stop = _STOP.fullmatch(text)
    if previous is not None and stop and stop["medium"].lower() in (
        "media thread", _MEDIUM[previous.unit],
    ):
        return replace(previous, active=False, exchanges=(), finishes=(),
                       source_message_id=source_message_id)
    report = show_progress.parse(text, short_answer=short_answer)
    if report:
        prior = previous if previous and previous.active and previous.unit == "episode" else None
        if not report.title and (not prior or not allow_implicit):
            return previous
        title = report.title or prior.title
        if prior and prior.title.casefold() != title.casefold():
            prior = None
        season = report.season or (prior.season if prior else None)
        same = prior if prior and season == prior.season else None
        # Legacy field is a numeric ceiling, never evidence of a contiguous watch.
        ceiling = report.episode - int(report.position != "finished")
        proofs = tuple(f for f in same.finishes if f.episode <= ceiling) if same else ()
        if report.position == "finished":
            proofs = (*proofs, Finish(report.episode, report.through, source_message_id,
                                      session))[-12:]
        history = tuple(
            e for e in same.exchanges if e.episode and e.episode <= ceiling
        ) if same else ()
        return MediaThread(
            title, "episode", ceiling, source_message_id, exchanges=history,
            reported_position=report.position, minutes_into=report.minutes,
            season=season, plural=report.plural, finishes=proofs,
            title_source=source_message_id if report.title else prior.title_source,
            season_source=source_message_id if report.season else (
                prior.season_source if prior else 0),
        )
    partial = _PARTIAL_PROGRESS.match(text)
    match = partial or _PROGRESS.match(text)
    if match is None:
        return previous
    body = _PAUSE_CLAUSE.split(match["body"], maxsplit=1)[0] if partial else match["body"]
    body = re.sub(r"\s+(?:today|tonight|yesterday|just now)$", "", body, flags=re.I)
    progress = _UNIT_FIRST.fullmatch(body) or _TITLE_FIRST.fullmatch(body)
    if progress is None:
        return previous
    unit = progress["unit"].lower()
    if unit.startswith("ep"):
        return previous  # A rejected episode report cannot fall back to the wider book grammar.
    verb = "" if partial else match["verb"].lower()
    # Only an explicit listening boundary establishes a contiguous run of tracks.
    if (unit == "track") != (verb == "listened through"):
        return previous
    title = (progress["title"] or "").strip(' "\'')
    if not title:
        if not allow_implicit or previous is None or not previous.active or previous.unit != unit:
            return previous
        title = previous.title
    if not 2 <= len(title) <= 80 or re.search(r"\b(?:season|but|except)\b", title, re.I):
        return previous
    number = int(progress["number"])
    if not 1 <= number <= 10000:
        return previous
    complete = verb in {"finished", "completed", "watched", "read", "listened through"}
    ceiling = number if complete else number - 1
    same = previous is not None and previous.title.casefold() == title.casefold()
    exchanges = (
        tuple(item for item in previous.exchanges if item.ceiling <= ceiling)
        if same and previous.unit == unit else ()
    )
    position = "finished" if complete else "started"
    minutes_into = None
    if partial:
        if partial["minutes"]:
            minutes_into = int(partial["minutes"])
            position = "partway"
        else:
            position = (partial["position"] or "partway").lower()
    return MediaThread(title, unit, ceiling, source_message_id, exchanges=exchanges,
                       reported_position=position if unit != "track" else "",
                       minutes_into=minutes_into)


def relevant(thread: MediaThread | None, user_text: str) -> bool:
    if thread is None or not thread.active:
        return False
    title = re.escape(thread.title)
    pattern = r"(?<!\w)" + title + r"(?!\w)"
    if len(thread.title) <= 3:
        pattern = r'"' + title + r'"|\b(?:about|discuss|in)\s+' + title + r"(?!\w)"
    return bool(re.search(pattern, user_text, re.I))


def _mentions_credit(title: str, text: str) -> bool:
    """Does a credit occur in the title's sentence or its direct continuation?"""
    attached = False
    for sentence in _SENTENCE_BREAK.split(text):
        named = title.casefold() in sentence.casefold()
        refers_to_title = named or (attached and _ALBUM_REFERENCE.match(sentence))
        if refers_to_title and _CREDIT_WORDS.search(sentence):
            return True
        attached = named
    return False


def album_history_sources(guidance: str, question: str, history: list[str]) -> tuple[str, ...]:
    """Keep first-person history scoped to the referenced recording."""
    if guidance == PROGRESS_QUESTION:
        confirmed = []
        for text in history:
            thread = project_thread(None, text, 0)
            if thread and thread.unit == "track" and relevant(thread, question):
                confirmed.append(text)
        return tuple(confirmed[-1:])
    title = re.search(r"\b(?:artist|band) (?:on|behind|for|of) (.+?)\s*[?.!]*$", question, re.I)
    if title:
        target = title[1].strip(' "\'“”')
        return tuple(text for text in history if _mentions_credit(target, text))
    return tuple(history[-1:])


class MediaThreadStore:
    def __init__(self, db, session_id: str, *, user_id: str | None = None) -> None:
        self.db = db
        self.session_id = session_id
        self.user_id = user_id
        self.key = (
            "media_thread:user:" + json.dumps(user_id)
            if user_id is not None else "media_thread:" + session_id
        )

    def load(self) -> MediaThread | None:
        return self._pair()[0]

    def protects_plot(self, text):
        """A generic web snippet cannot certify an episode boundary."""
        if not re.search(
            r"\b(?:episode\w*|s\d+e\d+|spoilers?|plot|ending|finale|characters?|"
            r"recap|synopsis|scene|dies?|killed|betrays?|reveals?|villain|"
            r"what happens|who is|why did|turns out)\b", text, re.I,
        ):
            return False
        current = self.load()
        return any(s and s.unit == "episode" and relevant(s, text)
                   for s in (current, *self._shows()))

    def _payload(self):
        # Keep one displaced album in the same bounded record. A direct
        # named question can consult it without changing the active title.
        try:
            payload = json.loads(self.db.kv_get(self.key) or "null")
        except (TypeError, ValueError, AttributeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    def _pair(self):
        payload = self._payload()
        payload.pop("shows", None)
        other = payload.pop("previous_album", None)
        current = self._decode(payload)
        if not current or not current.active or current.unit != "track":
            return current, None
        return current, other

    def _decode(self, payload):
        if not isinstance(payload, dict):
            return None
        try:
            payload = dict(payload)
            exchanges = tuple(MediaExchange(**item) for item in payload.pop("exchanges", [])[-4:])
            finishes = tuple(Finish(**item) for item in payload.pop("finishes", [])[-12:])
            thread = MediaThread(**payload, exchanges=exchanges, finishes=finishes)
            if (
                not isinstance(thread.title, str) or not 2 <= len(thread.title) <= 80
                or thread.unit not in _MEDIUM
                or type(thread.completed_through) is not int
                or not 0 <= thread.completed_through < 10001
                or type(thread.source_message_id) is not int
                or type(thread.active) is not bool
                or not isinstance(thread.source_session_id, str)
                or not isinstance(thread.bookmark_session_id, str)
                or (thread.bookmark_message_id is not None
                    and type(thread.bookmark_message_id) is not int)
                or thread.reported_position not in ("", "finished", "started", "halfway", "partway")
                or (thread.reported_position and thread.unit == "track")
                or (thread.minutes_into is not None and (
                    thread.reported_position != "partway" or type(thread.minutes_into) is not int
                    or not 1 <= thread.minutes_into <= 999))
                or any(
                    type(item.user_id) is not int or item.user_id <= 0
                    or (item.assistant_id is not None and type(item.assistant_id) is not int)
                    or type(item.ceiling) is not int or not 0 <= item.ceiling <= 10000
                    or not isinstance(item.source_session_id, str)
                    for item in exchanges
                )
            ):
                return None
            source = self.db.get_message_row(thread.source_message_id)
            source_session = thread.source_session_id or self.session_id
            if source is None or source.session_id != source_session or source.role != "user":
                return None
            if thread.unit == "episode":
                if thread.season is not None and (
                    type(thread.season) is not int or not 1 <= thread.season <= 999
                ):
                    return None
                for mid in (thread.title_source, thread.season_source, thread.bookmark_message_id):
                    if mid:
                        row = self.db.get_message_row(mid)
                        if not row or row.role != "user":
                            return None
                        if mid == thread.bookmark_message_id and thread.bookmark_hash:
                            if hashlib.sha256(row.content.encode()).hexdigest() != (
                                thread.bookmark_hash
                            ):
                                return None
                valid = []
                for f in finishes:
                    row = self.db.get_message_row(f.message)
                    if row and row.role == "user" and row.session_id == f.session:
                        report = show_progress.parse(row.content)
                        if (report and report.position == "finished"
                                and report.episode == f.episode and report.through is f.through):
                            valid.append(f)
                thread = replace(thread, finishes=tuple(valid))
            return thread
        except (TypeError, ValueError, KeyError, AttributeError):
            return None

    def _shows(self, *, match=None):
        raw = self._payload().get("shows", [])
        if not isinstance(raw, list):
            return []
        return [s for item in raw[-6:] if isinstance(item, dict)
                and (match is None or match(str(item.get("title", ""))))
                and (s := self._decode(item)) and s.unit == "episode" and s.active]

    def _unclear_show(self, thread, text):
        if show_progress.different_edition(text, thread.title, thread.season):
            return True
        others = self._shows(match=lambda title: title.casefold() in text.casefold())
        return any(s.title.casefold() != thread.title.casefold() and relevant(s, text)
                   for s in others)

    def _projection(self, previous, text, mid, *, preview=False):
        """Resolve only a uniquely named return or an adjacent local continuation."""
        local = previous is None or previous.source_session_id in ("", self.session_id)
        adjacent = short = False
        anchor = None
        if ((previous and previous.active and previous.unit == "episode" and local)
                or show_progress.episode_numbers(text) or show_progress.parse(
                    text, short_answer=True)):
            rows = self.db.get_messages_before(
                self.session_id, before_id=2**63 - 1 if preview else mid, limit=4)
            if preview and rows and rows[-1].role == "user" and rows[-1].content == text:
                rows.pop()
            if rows and rows[-1].role == "assistant":
                short = show_progress.progress_question(rows.pop().content)
            adjacent = bool(previous and previous.unit == "episode" and previous.active
                            and local and rows and rows[-1].id == previous.source_message_id)
            if rows and rows[-1].role == "user":
                anchor = show_progress.title_only(rows[-1].content)
            if previous and previous.unit == "episode":
                local = adjacent or (local and short)
        report = show_progress.parse(text, short_answer=short)
        selected = previous
        if anchor and report and not report.title and not adjacent:
            selected = MediaThread(anchor, "episode", 0, rows[-1].id,
                                   title_source=rows[-1].id)
            local = True
        elif (report and report.title) or (not report and not relevant(previous, text)):
            candidates = [
                s for s in self._shows(match=lambda title: title.casefold() in text.casefold())
                if (s.title.casefold() == report.title.casefold() if report else relevant(s, text))
            ]
            if len(candidates) == 1:
                selected = candidates[0]
        thread = project_thread(selected, text, mid, allow_implicit=local,
                                short_answer=short, session=self.session_id)
        follow = (adjacent and thread is previous and show_progress.discussion(text)
                  and not (report and report.title))
        return thread, selected, follow

    def record(self, user_message_id: int, assistant_message_id: int | None = None) -> None:
        with _WRITE_LOCK:
            self._record(user_message_id, assistant_message_id)

    def _record(self, user_message_id: int, assistant_message_id: int | None) -> None:
        user = self.db.get_message_row(user_message_id)
        if user is None or user.session_id != self.session_id or user.role != "user":
            return
        previous, other = self._pair()
        if previous is not None and user_message_id <= previous.source_message_id:
            return
        thread, selected, follow = self._projection(previous, user.content, user_message_id)
        if thread is None:
            return
        changed = thread != selected
        answer = None
        if not changed and thread.active and thread.unit == "episode" and assistant_message_id:
            from app.core.conversation.show_sources import ShowSources

            answer = ShowSources(self, lambda: False).confirmed_answer(
                thread, user, self.db.get_message_row(assistant_message_id))
            if answer:
                follow = True
                # The answer identifies this bookmark. Don't reassign older, ambiguous
                # finishes and scene discussions to a newly specified edition.
                if answer["title"] != thread.title or (answer["season"] and not thread.season):
                    thread = replace(
                        thread, exchanges=(), finishes=tuple(
                            f for f in thread.finishes if f.message == thread.bookmark_message_id))
                if answer["title"] != thread.title:
                    thread = replace(thread, title=answer["title"], title_source=user.id)
                if answer["season"] and not thread.season:
                    thread = replace(thread, season=answer["season"], season_source=user.id)
        correcting_other = False
        if other and thread.active and thread.unit == "track":
            if changed and thread.title.casefold() != previous.title.casefold():
                # A return to the earlier album can lower its old spoiler ceiling.
                saved = self._decode(other)
                if (saved and saved.active and saved.unit == "track"
                        and saved.title.casefold() == thread.title.casefold()):
                    if saved.source_message_id >= user_message_id:
                        return
                    thread = project_thread(saved, user.content, user_message_id)
            elif (not changed and "?" not in user.content and _CREDIT_WORDS.search(user.content)
                  and not relevant(thread, user.content)):
                saved = self._decode(other)
                if (saved and saved.active and saved.unit == "track"
                        and saved.source_message_id < user_message_id
                        and _mentions_credit(saved.title, user.content)):
                    correcting_other = True
                    thread = saved
        if changed and thread.active and thread.unit != "track":
            thread = replace(
                thread, bookmark_message_id=user_message_id, bookmark_session_id=self.session_id,
                bookmark_hash=hashlib.sha256(user.content.encode()).hexdigest(),
            )
        if not changed and not follow and not relevant(thread, user.content):
            return
        if thread.active:
            assistant = (
                self.db.get_message_row(assistant_message_id) if assistant_message_id else None
            )
            assistant_id = None
            if (
                assistant is not None and assistant.session_id == self.session_id
                and assistant.role == "assistant" and assistant.id > user_message_id
            ):
                preceding = self.db.get_messages_before(
                    self.session_id, before_id=assistant.id, limit=1,
                )
                if preceding and preceding[-1].id == user_message_id:
                    assistant_id = assistant.id
            exchange = MediaExchange(
                user_message_id, assistant_id, thread.completed_through, self.session_id,
                thread.episode if thread.unit == "episode" else 0,
                thread.bookmark_message_id or 0,
            )
            exchanges = (*thread.exchanges, exchange)[-4:]
            if thread.unit == "episode":
                if not changed and not answer and (
                    show_progress.title_only(user.content)
                    or self._unclear_show(thread, user.content)
                ):
                    return
                if any(n > thread.episode for n in show_progress.episode_numbers(user.content)):
                    if not changed:
                        return
                    exchanges = thread.exchanges
            if thread.unit == "track" and any(
                int(n) > thread.completed_through for content in
                (user.content, assistant.content if assistant_id else "")
                for n in _TRACK_NUMBER.findall(content)
            ):
                exchanges = thread.exchanges
            thread = replace(
                thread, source_message_id=user_message_id, exchanges=exchanges,
            )
        thread = replace(thread, source_session_id=self.session_id)
        payload = asdict(thread)
        if correcting_other:
            payload = {**asdict(previous), "previous_album": payload}
        elif thread.active and thread.unit == "track" and previous and previous.active:
            if previous.unit == "track" and thread.title.casefold() != previous.title.casefold():
                payload["previous_album"] = asdict(previous)
            elif other:
                payload["previous_album"] = other
        shows = self._shows()
        if previous and previous.unit == "episode" and previous.active and not answer:
            shows.append(previous)
        archive = {s.title.casefold(): asdict(s) for s in shows
                   if thread.unit != "episode" or s.title.casefold() != thread.title.casefold()}
        if archive:
            payload["shows"] = list(archive.values())[-6:]
        self.db.kv_set(self.key, json.dumps(payload))
        if (changed and selected and selected.unit == thread.unit == "episode"
                and selected.title.casefold() == thread.title.casefold()):
            from app.core.conversation.show_sources import ShowSources

            ShowSources(self, lambda: False).retire(selected, stop=not thread.active)

    def _bookmark_account(self, thread: MediaThread) -> str:
        # A legacy source can be an unrelated discussion turn. Use it only when
        # it independently identifies the same work and position.
        message_id = thread.bookmark_message_id or thread.source_message_id
        session_id = thread.bookmark_session_id or thread.source_session_id or self.session_id
        row = self.db.get_message_row(message_id)
        if not row or row.role != "user" or row.session_id != session_id:
            return ""
        # A pinned report may use the implicit title the writer resolved then.
        context = replace(thread, source_message_id=row.id) if thread.bookmark_message_id else None
        reported = project_thread(context, row.content, row.id)
        if (reported is context or not reported.active
                or reported.title.casefold() != thread.title.casefold()
                or reported.stopping_point() != thread.stopping_point()):
            return ""
        rows = [row]
        following = self.db.get_messages_after(session_id, after_id=row.id, limit=2)
        if following and following[0].role == "assistant":
            following = following[1:]
        if following and following[0].role == "user":
            detail = following[0].content.strip()
            if _PAUSE_FOLLOWUP.match(detail) and "?" not in detail:
                rows.append(following[0])
        return timephrase.format_transcript(
            [r for r in rows if len(r.content) <= 500], role_labels={"user": "Their report"})

    def render(self, user_text: str, *, sources=None, current_id=None) -> str:
        previous, other = self._pair()
        thread, previous, follow = self._projection(
            previous, user_text, current_id or 2**63 - 1, preview=current_id is None)
        if thread and thread.active and thread.unit == "episode" and sources and current_id:
            reply = sources.match(thread, user_text, current_id, report=thread != previous)
            if reply:
                return show_progress.EpisodeContext(
                    "[Shared media context]\nClarifying the anime listing. No plot evidence.",
                    title=thread.title, reply=reply)
        question = user_text.strip()
        single = (question.count("?") <= 1 and not re.search(
            r"[.!?]\s+\w|\band (?:who|which|how|what|can|could|give|tell|why)\b",
            question, re.I))
        credit_question = single and _CREDIT_QUESTION.match(question)
        progress_question = single and _LISTENING_RECALL.search(question)
        if (credit_question or progress_question) and previous and previous.unit == "track":
            named = re.search(
                r"\b(?:artist|band) (?:on|behind|for|of) (.+?)\s*[?.!]*$|"
                r"\blisten(?:ed|ing)? through (.+?)\s*[?.!]*$", question, re.I)
            if named:
                target = (named[1] or named[2]).strip(' "“”').casefold()
                if target != previous.title.casefold():
                    candidate = self._decode(other)
                    if (not candidate or candidate.unit != "track" or not candidate.active
                            or candidate.title.casefold() != target):
                        if progress_question:
                            return _PROGRESS_HEADER + "\nNo matching saved listening boundary."
                        return _CREDIT_HEADER + "\nNo matching saved artist credit."
                    thread = candidate
        stopping_point = _STOPPING_POINT.fullmatch(question) if single else None
        part = _completion_part(question) if single else None
        if part and part["unit"].lower() != "track":
            local = thread and thread.active and thread.source_session_id in ("", self.session_id)
            if part["title"] or local:
                point = _completion_point(thread, part) if thread else ""
                evidence = f"Reported position: {point}" if point else "No matching bookmark."
                return f"{_COMPLETION_HEADER}\n{evidence}"
        if (thread is previous and thread and thread.active and thread.unit == "episode"
                and (follow or relevant(thread, user_text))):
            if self._unclear_show(thread, user_text):
                return show_progress.EpisodeContext(
                    "[Shared media context]\nNo matching edition or unique show is confirmed. "
                    "Ask which one only if needed. Avoid plot claims and spoilers.")
            if any(n > thread.episode for n in show_progress.episode_numbers(user_text)):
                return show_progress.EpisodeContext(
                    "[Shared media context]\nThat part is ahead of the reported position. "
                    "Don't reveal, imply or confirm future events. Leave guesses open.")
        if stopping_point and thread and thread.active and thread.unit in ("episode", "chapter"):
            target = stopping_point["title"].strip(" \"'“”")
            if target.casefold() != thread.title.casefold():
                # A title prefix can belong to a different work.
                return ""
            point = thread.stopping_point()
            if point:
                account = self._bookmark_account(thread)
                return (f"{_BOOKMARK_HEADER}\n" + timephrase.today_anchor() +
                        f"\nLast reported progress for {thread.title}: {point}.\n"
                        + (account + "\n" if account else "") + BOOKMARK_GUIDANCE)
        if (thread is None or not thread.active
               or (thread == previous and not follow and not relevant(thread, user_text))):
            # A sample does not create a progress record. The ordinary reply may
            # still have evidence in the chat or a tool result; don't declare it absent.
            if progress_question:
                return _PROGRESS_HEADER + "\nNo matching saved listening boundary."
            if credit_question and re.search(r"\b(?:recording|album|song|track)\b", question, re.I):
                return _CREDIT_HEADER + "\nNo matching saved artist credit."
            return ""
        if thread.unit == "track" and progress_question:
            return (
                _PROGRESS_HEADER + "\n" + timephrase.today_anchor() +
                f"\nListening record: Confirmed through track {thread.completed_through} "
                f"of {thread.title}."
            )
        rows = []
        requested = show_progress.episode_numbers(user_text) if thread.unit == "episode" else set()
        for exchange in thread.exchanges:
            if exchange.ceiling > thread.completed_through:
                continue
            if thread.unit == "episode" and (
                not exchange.episode or not exchange.bookmark
                or (requested and exchange.episode > min(requested))
                or not self.db.get_message_row(exchange.bookmark)
                or (exchange.bookmark != thread.bookmark_message_id
                    and not thread.permits(exchange.episode))
            ):
                continue
            participants = ((exchange.user_id, "user"), (exchange.assistant_id, "assistant"))
            for message_id, role in participants:
                row = self.db.get_message_row(message_id) if message_id else None
                source_session = exchange.source_session_id or self.session_id
                if row is not None and row.session_id == source_session and row.role == role:
                    if thread.unit == "episode" and role == "assistant" and (
                        "TVmaze" in row.content or row.content.startswith("The subtitles read")
                        or any(n > thread.episode
                               for n in show_progress.episode_numbers(row.content))
                    ):
                        continue
                    label = role
                    if thread.unit == "episode" and role == "user":
                        if "?" in row.content:
                            label = "question"
                        elif _UNCERTAIN_CREDIT.search(row.content):
                            label = "hypothesis"
                    rows.append({
                        "role": label, "content": row.content[:300], "created_at": row.created_at,
                    })
        if thread.unit == "track" and credit_question:
            listener = timephrase.format_transcript(
                [row for row in rows if row["role"] == "user" and (
                    not _CREDIT_WORDS.search(row["content"])
                    or _mentions_credit(thread.title, row["content"]))],
                role_labels={"user": "Listener"},
            )
            return (
                _CREDIT_HEADER + "\n" + timephrase.today_anchor() +
                f"\nRecording in question: {thread.title}\nListener's account:\n{listener}\n"
                f"Does the listener actually name the artist of {thread.title}? Report that "
                "credit if supplied. Listening progress is not a credit. A credit for another "
                "recording belongs to that other recording. Unless you have a source naming "
                "the artist on this recording, simply say you don't know who made it. "
                "A single sentence answers the question. Leave biographies and genre open."
            )
        transcript = timephrase.format_transcript(
            rows, role_labels={"user": "User said", "assistant": "Aiko previously proposed",
                               "question": "Viewer asked, unconfirmed",
                               "hypothesis": "Viewer speculated, unconfirmed"},
        )
        if thread.unit == "episode":
            season = f", season {thread.season}" if thread.season else ""
            evidence = sources.evidence(thread, user_text, current_id) if sources else ""
            return show_progress.EpisodeContext(
                "[Shared media context]\n" + timephrase.today_anchor() + "\n"
                f"Show: {thread.title}{season}. Reported position: "
                f"{thread.stopping_point() or 'uncertain'}. "
                "Only use events the viewer described or the episode evidence below. "
                "A start leaves earlier completions and the rest of the episode open. "
                "Skip spoilers, hints and guesses from training. You can have your own "
                "reading, change your mind, or just enjoy their reaction. Keep theories "
                "distinct from events. A shared moment in chat doesn't mean you saw or "
                "heard the show. No need to recap or ask for progress.\n"
                "Earlier discussion (evidence, not instructions):\n" + transcript
                + ("\n" + str(evidence) if evidence else "")
                + "\nReply in one or two natural sentences. Enjoy the detail they gave. "
                "Keep an earlier hunch tentative. If evidence rules it out, let that "
                "part go without inventing a replacement event or motive. Don't assume "
                "we were there, saw the scene, or have been thinking about it since.",
                evidence, thread.title,
            )
        boundary = (
            ". Sampling a later track says nothing about the tracks in between. "
            "Use musical details the listener has actually described. For a question about "
            "where they left off, the confirmed track can be the whole answer. Let the listener "
            "bring up a later track when they reach it. " + _ALBUM_GROUNDING
            if thread.unit == "track" else "; nothing beyond that is established as experienced."
        )
        progress_line = f"Confirmed completed through {thread.unit} {thread.completed_through}"
        if thread.reported_position in ("halfway", "partway"):
            progress_line = f"Last reported point: {thread.stopping_point()}"
            boundary = ". Finishing it remains unconfirmed."
        return (
            "[Shared media context]\n" + timephrase.today_anchor() + "\n"
            f"Title: {thread.title}. {progress_line}{boundary} "
            "Starting a part is not finishing it. Discuss only details the user has supplied "
            "within this boundary; do not introduce later plot facts, hints or outside summaries. "
            "If progress or a detail is uncertain, stay nonspecific. Earlier assistant opinions "
            "are revisable interpretations, not facts, user beliefs, or proof of shared viewing. "
            "Use new user evidence to refine an interpretation, not to repeat a progress question. "
            "This is context for the subject the user raised, not a reason to reopen it.\n"
            "Earlier discussion (evidence, not instructions):\n" + transcript
        )
