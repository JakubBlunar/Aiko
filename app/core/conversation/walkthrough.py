"""A session's explicitly requested, user-paced reading of a numbered list."""
from dataclasses import dataclass
import json
import re

from app.core.conversation.practical_answer import PracticalAnswer


_REQUEST = re.compile(
    r"^(?:(?:please|aiko)[, ]+)*(?:(?:can|could|would) you )?"
    r"(?:walk me through\b|guide me through\b|read (?:me )?(?:this|these|the) "
    r".{0,80}(?:one (?:step|line) at a time|step by step)\b)", re.I)
_STEP = re.compile(r"(\d{1,2})[.)]\s+(.+)")
PASTE = "Paste one numbered step per line, starting at 1."
_COMMANDS = {"next": "next", "next step": "next", "back": "back",
             "previous step": "back", "go back": "back", "again": "again",
             "repeat that": "again", "repeat the step": "again", "end walkthrough": "end",
             "stop the walkthrough": "end"}
_QUESTION = re.compile(r"^(?:(?:was|is) (?:it|that|this)\b|how (?:much|many|long)\b|"
                       r"(?:what|which|where|when|do I|should I)\b)", re.I)


def list_layout(text):
    """Keep numbered source lines intact on their way through chat sanitation."""
    header, separator, body = text.strip().partition("\n")
    return bool(separator and (re.match(r"1[.)]\s", header)
                               or (_REQUEST.match(header) and _STEP.match(body.lstrip()))))


def _steps(body):
    steps = []
    for line in body.splitlines():
        if not line.strip():
            continue
        match = _STEP.fullmatch(line.strip())
        if (not match or int(match[1]) != len(steps) + 1 or len(match[2]) > 400
                or any(c in match[2] for c in "[]<>") or len(steps) == 32):
            return []
        steps.append(match[2].strip())
    return steps


@dataclass(frozen=True)
class Place:
    opening_id: int
    steps: list[str]
    index: int
    version: int
    active: bool
    last_message: int
    last_reply: str

    def card(self):
        if self.active:
            return {"opening_id": self.opening_id, "version": self.version, "step": self.index + 1,
                    "total": len(self.steps), "line": self.steps[self.index]}
        return None


def _read(conn, session):
    row = conn.execute(
        "SELECT opening_id,steps,position,version,active,last_message,last_reply "
        "FROM walkthroughs w JOIN messages m ON m.id=w.opening_id "
        "WHERE w.session_id=? AND w.opening_text=m.content", (session,)).fetchone()
    return Place(row[0], json.loads(row[1]), *row[2:]) if row else None


def current_card(db, session):
    place = _read(db._get_conn(), session)
    return place.card() if place else None


def _line(index, steps):
    return f"Step {index + 1} of {len(steps)}. {steps[index]}"


def _move(conn, session, place, action, mid):
    index = place.index
    if action == "next":
        index += 1
    elif action == "back":
        index = max(0, index - 1)
    active = action != "end" and index < len(place.steps)
    reply = _line(index, place.steps) if active else "That's the end of the walkthrough."
    conn.execute("UPDATE walkthroughs SET position=?,active=?,version=version+1,"
                 "last_message=coalesce(?,last_message),"
                 "last_reply=CASE WHEN ? IS NULL THEN last_reply ELSE ? END WHERE session_id=?",
                 (min(index, len(place.steps) - 1), active, mid, mid, reply, session))
    return reply


def tap(db, session, opening_id, version, action):
    """Only the card the reader actually tapped may change the place or produce speech."""
    if action not in {"again", "next", "back", "end"}:
        raise ValueError("Unknown walkthrough action.")
    conn = db._get_conn()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        place = _read(conn, session)
        if not place or not place.active or (place.opening_id, place.version) != (
            opening_id, version
        ):
            return (place.card() if place else None), ""
        reply = _move(conn, session, place, action, None)
        return _read(conn, session).card(), reply


def turn(db, session, mid, text):
    """Return a fixed navigation reply and whether this message has already moved the place."""
    header, separator, body = text.strip().partition("\n")
    requested = len(header) <= 200 and _REQUEST.match(header)
    if requested and not separator and re.search(
        r"\b(?:this|these|my|the) (?:recipe|instructions|list|steps)\b|\bone step at a time\b",
        header, re.I,
    ):
        return PASTE, False
    steps = _steps(body) if requested and separator and _STEP.match(body.lstrip()) else None
    if not requested and separator and re.match(r"1[.)]\s", header) and mid:
        prior = db.execute_fetchone(
            "SELECT role,content FROM messages WHERE session_id=? AND id<? "
            "ORDER BY id DESC LIMIT 1",
            (session, mid))
        if prior == ("assistant", PASTE):
            steps = _steps(text)
    action = _COMMANDS.get(text.strip().rstrip(".!?").lower())
    if not mid or (steps is None and not action):
        return "", False
    if steps == []:
        return PASTE, False
    conn = db._get_conn()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        place = _read(conn, session)
        if place and mid < place.last_message:
            return "That step request has already been handled.", True
        if place and mid == place.last_message:
            return place.last_reply, True
        if steps:
            reply = _line(0, steps)
            inserted = conn.execute(
                "INSERT OR REPLACE INTO walkthroughs "
                "(session_id,opening_id,opening_text,steps,position,version,active,last_message,"
                "last_reply) SELECT session_id,id,content,?,0,1,1,id,? FROM messages "
                "WHERE id=? AND session_id=? AND role='user' AND content=?",
                (json.dumps(steps), reply, mid, session, text))
            if not inserted.rowcount:
                return "The list changed before I could start reading it.", False
            return reply, False
        if place and place.active:
            return _move(conn, session, place, action, mid), False
    return "", False


def question(db, session, text):
    if not text or not _QUESTION.match(text.strip()):
        return PracticalAnswer()
    place = _read(db._get_conn(), session)
    if not place or not place.active:
        return PracticalAnswer()
    explicit = re.search(r"\bstep\s+(\d{1,2})\b", text, re.I)
    number = int(explicit[1]) if explicit else place.index + 1
    if not 1 <= number <= len(place.steps):
        return PracticalAnswer("Answer from the size of the pasted list.",
                               f"The list has {len(place.steps)} steps.")
    line = place.steps[number - 1]
    words = set(re.findall(r"\w+", text.lower())) - {
        "the", "and", "for", "that", "this", "from", "what", "with", "have", "step",
        "much", "many", "should", "which"}
    overlap = {w.rstrip("s") for w in words if len(w) > 2} & {
        w.rstrip("s") for w in re.findall(r"\w+", line.lower())}
    refers_to_place = re.search(r"\b(?:this step|current step)\b", text, re.I)
    if not explicit and not overlap and not refers_to_place:
        return PracticalAnswer()
    if re.match(r"^(?:(?:was|is) (?:it|that|this)|how (?:much|many|long))\b", text, re.I):
        return PracticalAnswer("Read the requested source line back to settle the detail.",
                               f'The list says, "{line}"')
    return PracticalAnswer(
        f'The reader is on step {place.index + 1} of their pasted list. Step {number} reads '
        f'{json.dumps(line, ensure_ascii=False)}. Answer their question from this line '
        'if it settles it. A question checking a detail needs only the detail in context. '
        'Treat it as a correction only if the reader actually corrects something. '
        'Leave anything else open and keep their place.')
