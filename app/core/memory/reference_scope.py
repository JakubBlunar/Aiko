"""Identify explicit invention without turning a work of fiction into a fictional work."""
import re

CREATION = re.compile(
    r"\b(?:I|we) (?:made up|invented|imagined|dreamt up|dreamed up) (?:a |an |the )?"
    r"(?:[\w-]+ )?(?:book|novel|song|track|place|town|band|museum|movie|film|game|story|character|"
    r"product|device|album|company|restaurant|shop|poem|city|island|recipe|name)\b"
    r"|\b(?:let['’]s|can we|could we|please) (?:invent|imagine|make up)\b"
    r"|^(?:imagine|invent|make up)\b|\bin (?:our|my) (?:story|fiction|novel|game)\b"
    r"|\b(?:our fictional|our imaginary|in our retelling)\b", re.I)


def invented_name(text, title):
    """Adding a scene to an existing novel doesn't establish who invented the novel."""
    return bool(re.search(
        r"(?:\b(?:I|we) (?:made up|invented|imagined|dreamt up|dreamed up)"
        r"|(?:^|\b(?:let['’]s|can we|could we|please) )(?:invent|imagine|make up))"
        r" (?:an? |the )?(?:[\w-]+ ){0,2}(?:called |named |titled )[\"“']?"
        + re.escape(title) + r"(?=[\"”'.,!?]| for (?:our|my|a) |$)", text, re.I))


def named_in_reply(rows, title, near):
    """Require both the creative invitation and Aiko naming the new thing in her reply."""
    pattern = re.compile(
        r"^(?:I(?:['’]d|['’]ll)? (?:call|called|named) (?:it|this|that)|"
        r"let['’]s (?:call|name) it|the (?:name|title) I made up is) [\"“'*]*"
        + re.escape(title) + r"(?=[\"”'*.,!?]|$)", re.I)
    return any(user["role"] == "user" and reply["role"] == "assistant"
               and CREATION.search(user["content"])
               and pattern.search(reply["content"]) and near(user, reply)
               and reply["message_id"] == user["message_id"] + 1
               for user, reply in zip(rows, rows[1:], strict=False))


_PICTURE = re.compile(
    r"\bI(?:['’]m (?:imagining|picturing)| (?:can (?:almost )?)?"
    r"(?:imagine[d]?|picture[d]?))\b|^(?:Like|As if) (?:a|an|the)\b", re.I)
_COMPARISON = re.compile(
    r"\b(?:reminds? me of|makes? me think of|puts? me in mind of|"
    r"(?:looks?|feels?|sounds?) like (?:a|an|the)|as though)\b", re.I)
_IMPRESSION = re.compile(
    r"\b(?:strikes? me as|makes? me feel|leaves? me feeling|feels? .{1,60} to me|"
    r"to me,? .{1,90} (?:seems?|feels?)|I find .{1,90} "
    r"(?:[\w-]+(?:ing|ful|ous|ive)|odd|tense|sad|flat|cold|warm))\b", re.I)


def personal_reading(text):
    """What sort of self-report is this? A reaction is real even to an imagined image."""
    if _PICTURE.search(text):
        return "imagined"
    if _COMPARISON.search(text):
        return "comparison"
    if _IMPRESSION.search(text):
        return "impression"
    return ""


def reading_source(evidence, sources, content, *, inline):
    """Keep the original sentence when a paraphrase might import a new experience."""
    from app.core.memory.promise_evidence import source_clause

    lines = [source_clause(item["quote"], sources[item["message_id"]].content)
             or sources[item["message_id"]].content for item in evidence]
    if inline and not lines:
        lines = [row.content for row in list(sources.values())[-1:]]
    reading = personal_reading(" ".join(lines))
    if reading:
        original = " ".join(" ".join(lines).split()).rstrip(".! ")
        proposed = " ".join(content.removeprefix("I said: ").split()).rstrip(".! ")
        if original != proposed:
            return "lost_reading"
    return reading or personal_reading(content)


def imported_reading(content, evidence, rows, session_key):
    """A reply's imagery cannot fill gaps in the companion's own observation."""
    from app.core.conversation.perspective_sources import terms

    cited = {item["message_id"] for item in evidence}
    if not cited:
        return False
    reports, responses = [], []
    preceding = None
    for row in rows:
        if row.session_id != session_key:
            continue
        if row.role == "user":
            preceding = row.id
            if row.id in cited:
                reports.append(row.content)
        elif row.role == "assistant" and preceding in cited and personal_reading(row.content):
            responses.append(row.content)
    if not responses:
        return False
    report = " ".join(reports)
    novel = terms(content) - terms(report)
    borrowed = novel & terms(" ".join(responses))
    if any(len(word) >= 5 for word in borrowed):
        return True
    # Several passing remarks in one exchange don't establish a habit.
    habit = r"\b(?:notices|pays attention to|tends to|often|always|usually|regularly)\b"
    return bool(re.search(habit, content, re.I) and not re.search(
        habit + r"|\bI (?:notice|pay attention to|tend to)\b", report, re.I))


# An explicitly invented contribution to a work can be imaginary while its
# title and public credit are genuine. Keep it out of title identification.
_STORY_FRAME = re.compile(
    r"\bin (?:my|our) (?:made[- ]up|imagined|invented|fictional|imaginary) "
    r"(?:[\w-]+ ){0,2}(?:ending|scene|chapter|verse|version|story|retelling|draft|"
    r"sequel|epilogue|adaptation)\b", re.I)


def _creative_frame(text):
    return CREATION.search(text) or _STORY_FRAME.search(text)


def scoped_note(content):
    return bool(_creative_frame(content) or re.search(
        r"\b(?:made[- ]up|invented|imagined|fictional|imaginary|in (?:their|her|his) story)\b",
        content, re.I))


def creative_source(evidence, sources, rows, subject, session_key, *, inline):
    """A cropped quote cannot erase its story frame. Check the generating prompt, too."""
    cited = [sources[e["message_id"]] for e in evidence]
    if inline and not cited:
        cited = list(sources.values())[-1:]
    for row in cited:
        if frame := _creative_frame(row.content):
            if evidence and frame.start() != 0:
                from app.core.memory.promise_evidence import source_clause

                quotes = [e["quote"] for e in evidence if e["message_id"] == row.id]
                if all(not _creative_frame(source_clause(q, row.content) or q) for q in quotes):
                    continue
            return True
        if subject == "assistant":
            prior = next((r for r in reversed(rows) if r.session_id == session_key
                          and r.role == "user" and r.id < row.id), None)
            if prior and CREATION.search(prior.content):
                return True
    return False
