"""A bounded review of the exact source keys that survived prompt packing."""
import re


VERDICTS = ("ordinary", "settled", "open")


def review_hint(receipt):
    """Direct attention to the relation between statements, without assigning a verdict."""
    text = receipt["text"]
    if receipt["type"] != "memory" or not re.search(r"[.!?]\s+\S", text):
        return ""
    if re.search(r"\b(?:said|explained|because|reason|told)\b", text, re.I):
        return " [Check the reported explanation before proposing any reason.]"
    return " [Compare the observations. Without a stated reason a contrast is open.]"


def repeats_observation(reason, observation):
    """Repeating the entire observation gives no separate explanation to verify."""
    return re.findall(r"\w+", reason.casefold()) == re.findall(r"\w+", observation.casefold())


def instructions(keys):
    return (
        '\nStart with the assessment. "assessment" maps EVERY key (including '
        'themes) to "ordinary", "settled" or "open". Keys in order: ' + ", ".join(keys)
        + '. Judge each record in isolation. Read its LAST sentence before deciding. '
        'If the person explained the change, mark that memory settled. Without a change, '
        'contrast or unusual repetition, mark ordinary. Mere overlap with a topic never '
        'counts. A topic title is ordinary and cannot explain another entry. '
        'Quote observation and reason_given from the strongest open record, or the '
        'strongest settled one if none is open. Then give status and working_hunch. '
        'Prefer open over settled '
        'over ordinary. Copy both sides of any contrast. Explain the difference using '
        'only what varied between them. Never introduce a new circumstance. '
        'First review the records. For open, give a concrete possible explanation in '
        'working_hunch for the open record even when the first record is routine. '
        'For settled or ordinary use null.'
    )


def _object(fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def schema(keys):
    # Keep the optional thought last even for decoders sorting properties by name.
    # Otherwise a null can be emitted before the worker has reviewed the clues.
    verdict = {"enum": list(VERDICTS)}
    optional = {"type": ["string", "null"]}
    return _object({"assessment": _object(dict.fromkeys(keys, verdict)),
                    "observation": {"type": "string"}, "reason_given": optional,
                    "status": verdict, "working_hunch": optional})


def normalize(reading):
    """Unconstrained providers can still return the previous pair of fields."""
    if "assessment" not in reading and "working_hunch" not in reading:
        return reading
    if ("reviewed" in reading or "hunch" in reading or "assessment" not in reading
            or "working_hunch" not in reading):
        return None
    return dict(reading, reviewed=reading["assessment"], hunch=reading["working_hunch"])


def fault(reviewed, keys, status):
    if not isinstance(reviewed, dict) or set(reviewed) != set(keys):
        return "coverage"
    if any(v not in VERDICTS for v in reviewed.values()):
        return "verdict"
    if status != max(reviewed.values(), key=VERDICTS.index):
        return "summary"
    return None
