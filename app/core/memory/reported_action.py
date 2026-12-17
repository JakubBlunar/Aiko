"""Preserve the grammatical subject of short, attributed achievements."""
import re

# A possessive identifies the reporter's connection to a group. It doesn't
# establish who performed the work. Only handle simple, affirmative reports.
_ACTION = re.compile(
    r"(?P<actor>I|(?:My|Our) (?:[a-zA-Z-]+ ){0,4}(?:group|project|club|team|organization|"
    r"organisation|band|class|studio|company|association|choir|committee|society|crew|"
    r"department|school|collective)) (?:has |have )?"
    r"(?P<verb>won|secured|received|earned|obtained|acquired|raised|built|made|created|"
    r"launched|published|completed|opened|finished|moved|relocated|found|designed|"
    r"organized|organised|released|produced|recorded|sold|bought|reached|signed) "
    r"(?P<what>[A-Za-z0-9 -]{3,145})[.!]?"
)


def achievement(words):
    match = _ACTION.fullmatch(words)
    if not match or re.search(
        r"\b(?:if|maybe|unless|but|or|might|could|would|not|never|I|you|we|yesterday|"
        r"tomorrow|today|tonight|currently)\b", match["what"], re.I
    ):
        return None
    return match


def group_report(words, quote):
    match = achievement(words)
    return bool(match and match["actor"] != "I" and match["verb"] in quote.split()
                and len(quote.split()) >= 3)


_TRANSITION = re.compile(
    r"(?:I|We|(?:My|Our|The) (?:[\w’'-]+ ){0,5}[\w’'-]+) "
    r"(?:has |have )?(?:moved|switched|changed|shifted|relocated|transferred) "
    r"from [\w’' -]{1,60} to [\w’' -]{1,60}[.!]?", re.I)


def transition_report(words):
    """An explicit change of state is an event, even when tagged as a preference."""
    from app.core.infra import timephrase

    return (bool(_TRANSITION.fullmatch(words))
            and not re.search(r"\b(?:if|maybe|unless|but|or|might|could|would|not|never|"
                              r"will|should|was|were|be|been|being|wish|hope|think|heard|"
                              r"said|prefer|preferred|liked|like|and|because|once|every|"
                              r"always|usually|sometimes|apparently|probably)\b|n['’]t\b",
                              words, re.I)
            and not timephrase.has_relative_deictic(words))


def completed_transition(words, quote, candidate):
    return (words == quote and transition_report(words)
            and candidate.get("temporal_type") in {"preference", "durable", "ongoing", "past_event"}
            and not any(candidate.get(key) is not None for key in (
                "event_time", "event_time_evidence", "follow_through", "observation",
                "contextual_relation", "supersedes_memory_id", "item_context")))


def who_acted(question, words):
    """Answer only the action the viewer asked for, keeping its subject intact."""
    event = achievement(words)
    if not event or not re.match(rf"^who {event['verb']} ", question, re.I):
        return ""
    actor = event["actor"]
    if actor == "I":
        return "You did."
    if actor.startswith("Our "):
        return f'You said, “{words}”'
    return actor.replace("My ", "Your ", 1) + " did."
