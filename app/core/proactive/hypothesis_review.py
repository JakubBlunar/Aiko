"""A bounded review of the exact source keys that survived prompt packing."""
VERDICTS = ("ordinary", "settled", "open")


def instructions(keys):
    return (
        '\nQuote observation and reason_given first. Then "reviewed" maps EVERY key (including '
        'themes) to "ordinary", "settled" or "open". Keys in order: ' + ", ".join(keys)
        + '. Judge each record in isolation. Read its LAST sentence before deciding. '
        'If the person explained the change, mark that memory settled. Without a change, '
        'contrast or unusual repetition, mark ordinary. Mere overlap with a topic never '
        'counts. A topic title is ordinary and cannot explain another entry. '
        'Then give status and hunch. Prefer open over settled '
        'over ordinary. Copy both sides of any contrast. Explain the difference using '
        'only what varied between them. Never introduce a new circumstance.'
    )


def _object(fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def schema(keys):
    verdict = {"enum": list(VERDICTS)}
    optional = {"type": ["string", "null"]}
    return _object({"observation": {"type": "string"}, "reason_given": optional,
                    "reviewed": _object(dict.fromkeys(keys, verdict)),
                    "status": verdict, "hunch": optional})


def fault(reviewed, keys, status):
    if not isinstance(reviewed, dict) or set(reviewed) != set(keys):
        return "coverage"
    if any(v not in VERDICTS for v in reviewed.values()):
        return "verdict"
    if status != max(reviewed.values(), key=VERDICTS.index):
        return "summary"
    return None
