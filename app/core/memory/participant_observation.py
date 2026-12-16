"""Source-bound participants in a single directly reported action."""
import re
import sqlite3

from app.core.concepts.concept_support import revision_hash


# Deliberately bounded English frames. Only transfer verbs license a recipient.
_TRANSFER = "gave handed sent lent passed mailed returned delivered".split()
_PAST = (
    "fixed repaired mended polished painted cleaned washed packed folded copied updated upgraded"
).split()
_PASSIVE = [v for v in _PAST + _TRANSFER if v != "gave"] + ["given"]
_NAME = r"[A-Z][^\W\d_]*(?:[-’'][A-Z][^\W\d_]*)?"
_PERSON = rf"{_NAME}(?: \((?:aka|also called) {_NAME}\))?"
_OBLIQUE = rf"(?:{_PERSON}|me|you|him|her|them|us|someone|somebody)"
_DETERMINER = r"(?i:my|your|her|his|their|our|the|an?)"
_ITEM = r"(?P<item>[a-z][a-z-]*(?: [a-z][a-z-]*){0,3}?)"
_OBJECT = rf"(?:(?P<owner>{_PERSON})['’]s |(?P<det>{_DETERMINER}) ){_ITEM}"
_ACTIVE = re.compile(
    rf"(?P<actor>{_PERSON}) (?P<action>{'|'.join(_PAST + _TRANSFER)}) {_OBJECT}"
    rf"(?: to (?P<recipient>{_OBLIQUE}))?"
)
_PASSIVE_FRAME = re.compile(
    rf"{_OBJECT} (?:was|were) (?P<action>{'|'.join(_PASSIVE)})"
    rf"(?: to (?P<recipient>{_OBLIQUE}))?(?: by (?P<actor>{_OBLIQUE}))?"
)
_OPEN_REF = frozenset(
    "he she they we it him them us someone somebody nobody everyone everybody who whoever one "
    "his her their our this that these those hers theirs yours mine ours nothing".split()
)
_NON_ITEM = frozenset(
    "and or but if unless when while because after before with without for at from by in on of "
    "to which who that instead except only not never nor as then out up down away back yet "
    "again too already once twice yesterday today tomorrow here there own".split()
)

# Keep the action distinct from a possessive. A person named after "from"
# may be a lender or seller, and a purchase need not establish current title.
_ENCOUNTER = re.compile(
    r"(?P<actor>I) (?P<action>saw|spotted|noticed|tried on|borrowed|rented|bought|purchased) "
    r"(?:an?|the|some) (?P<item>[a-z][a-z-]*(?: [a-z][a-z-]*){0,5}?)"
    rf"(?: from (?P<origin>{_NAME}))?(?: for (?P<beneficiary>myself|{_NAME}))?"
    r"(?: at (?:the |a |an )?(?P<place>[a-z-]+(?: [a-z-]+){0,2}))?"
)
_NOT_ITEM = (_NON_ITEM - {"of"}) | _OPEN_REF | {"my", "your", "me", "myself", "last", "ago"}


def item_action(quote):
    """Only direct, single-action reports. Leave ambiguous modifiers unparsed."""
    if len(quote) > 240:
        return {}
    match = _ENCOUNTER.fullmatch(quote.strip().rstrip(".!").rstrip())
    if not match or _NOT_ITEM.intersection(match["item"].split()):
        return {}
    if match["place"] and _NON_ITEM.intersection(match["place"].split()):
        return {}
    if match["origin"] and match["action"] not in {"borrowed", "rented", "bought", "purchased"}:
        return {}
    if match["beneficiary"] and match["action"] not in {"bought", "purchased"}:
        return {}
    start = len(quote) - len(quote.lstrip())
    return {role: [start + match.start(role), start + match.end(role)]
            for role, value in match.groupdict().items() if value}


ATTACH_ACTION = r"(?:attached|pinned|clipped|fastened|tied|stuck)"
_ATTACH = re.compile(
    rf"(?P<actor>{_PERSON}) (?P<action>{ATTACH_ACTION}) {_OBJECT} "
    rf"(?P<link>to|onto|on|around) "
    rf"(?:(?P<target_owner>{_PERSON})['’]s |(?P<target_det>{_DETERMINER}) )"
    r"(?P<target>[a-z][a-z-]*(?: [a-z][a-z-]*){0,3})"
)


def attachment_action(quote):
    """Two objects, two independent possessives. Neither implies a transfer."""
    if len(quote) > 240:
        return {}
    match = _ATTACH.fullmatch(quote.strip().rstrip(".!").rstrip())
    if not match or match["actor"].casefold() in {"nobody", "nothing", "who", "whoever"}:
        return {}
    for item in (match["item"], match["target"]):
        if (item.endswith("ly") or (_NOT_ITEM | {'of', 'tonight'}).intersection(item.split())
                or {"onto", "around", "the", "a", "an"}.intersection(item.split())):
            return {}
    start = len(quote) - len(quote.lstrip())
    spans = {}
    for role, value in match.groupdict().items():
        if not value or value.casefold() in _OPEN_REF:
            continue
        if role.endswith("det") and value.casefold() not in {"my", "your"}:
            continue
        spans[role.replace("det", "owner")] = [start + match.start(role), start + match.end(role)]
    return spans


def attachment_words(quote, speaker, spans):
    """Tool data has the original speaker but no display name. Shift pronouns once."""
    words = quote
    if speaker == "user":
        converted = {"my": "your", "your": "my", "I": "You", "You": "I"}
        for key in ("target_owner", "owner", "actor"):
            if key in spans:
                start, end = spans[key]
                value = quote[start:end]
                words = words[:start] + converted.get(value, value) + words[end:]
    return words.rstrip(".! ") + "."


def _reply_roles(quote, speaker, spans):
    lines = ["Reading for Aiko's reply, with the pronouns already switched:",
             attachment_words(quote, speaker, spans)]
    missing = []
    for owner, item in (("owner", "item"), ("target_owner", "target")):
        noun = quote[slice(*spans[item])]
        if owner not in spans:
            missing.append(f"I don't know whose {noun} it was.")
            continue
        name = quote[slice(*spans[owner])]
        if name.casefold() in {"my", "your"}:
            mine = (name.casefold() == "my") == (speaker == "assistant")
            name = "mine" if mine else "yours"
        else:
            name += "'s"
        lines.append(f"The {noun} was {name}.")
    if "owner" in spans and "actor" in spans:
        actor = quote[slice(*spans["actor"])]
        owner = quote[slice(*spans["owner"])]
        if (actor, owner) in {("I", "your"), ("You", "my")}:
            noun = quote[slice(*spans["item"])]
            lines.append(f"The actor and the stated owner of the {noun} are different people.")
    if missing:
        lines.extend(missing)
        lines.append("Stay with that account. Leave out details added by my earlier reply.")
    return " ".join(lines)


def attachment_perspective(quote, speaker, user_name=None):
    """Read two possessives in one frame without making the listener reverse pronouns."""
    if speaker not in {"user", "assistant"} or not isinstance(quote, str):
        return None
    spans = attachment_action(quote)
    if not spans:
        return None
    if user_name is None:
        return _reply_roles(quote, speaker, spans)
    narrator, listener = (user_name, "Aiko") if speaker == "user" else ("Aiko", user_name)

    def who(role):
        if role not in spans:
            return None
        name = quote[slice(*spans[role])]
        if name.casefold() in {"my", "i"}:
            return narrator
        if name.casefold() in {"your", "you"}:
            return listener
        return name

    actor = who("actor") or "an unidentified person"
    item, target, verb, link = (quote[slice(*spans[k])] for k in (
        "item", "target", "action", "link"))
    lines = [f"{narrator}'s account (Aiko is me, {user_name} is you):",
             f"{actor} {verb} the {item} {link} the {target}."]
    for owner, noun in (("owner", item), ("target_owner", target)):
        name = who(owner)
        if name:
            lines.append(f"{name} owned the {noun}.")
        else:
            lines.append(f"Nobody said who owned the {noun}. Leave that unknown.")
    return " ".join(lines)


def _fields(quote):
    if action := item_action(quote) or attachment_action(quote):
        return action
    sentence = quote.strip().rstrip(".!").rstrip()
    match = _ACTIVE.fullmatch(sentence) or _PASSIVE_FRAME.fullmatch(sentence)
    if (match is None or match["item"].casefold() in _OPEN_REF
            or _NON_ITEM.intersection(match["item"].split()) or match["item"].endswith("ly")):
        return {}
    if (match["actor"] or "").casefold() in {"nobody", "nothing", "who", "whoever"}:
        return {}
    if match["recipient"] and match["action"] not in (*_TRANSFER, "given"):
        return {}
    start = len(quote) - len(quote.lstrip())
    fields = {}
    for role in ("actor", "action", "item", "owner", "recipient"):
        group = role
        if role == "owner" and not match["owner"]:
            if (match["det"] or "").casefold() not in {"my", "your"}:
                continue
            group = "det"
        value = match[group]
        if not value or value.casefold() in _OPEN_REF:
            continue
        lo, hi = match.span(group)
        fields[role] = [start + lo, start + hi]
    return fields


def observe_participants(source, message):
    """Offsets address the existing verbatim claim receipt, including its perspective."""
    quote = source["quote"]
    if (len(quote) > 240 or quote not in message
            or message.strip().rstrip(".!").rstrip() != quote.strip().rstrip(".!").rstrip()):
        return None
    fields = _fields(quote)
    if not fields:
        return None
    return {"version": 1, "message_id": source["message_id"], "revision": source["revision"],
            "spans": fields}


def participant_words(quote):
    """Explicit roles in a literal action clause; absent identities stay unresolved."""
    return {role: quote[lo:hi] for role, (lo, hi) in _fields(quote).items()}


def _source(meta):
    fidelity = meta.get("claim_fidelity")
    if (isinstance(fidelity, dict) and fidelity.get("version") == 1
            and fidelity.get("basis") == "reported"):
        sources = fidelity.get("sources")
        if isinstance(sources, list) and sources and isinstance(sources[0], dict):
            return sources[0]
    return {}


def _verified_fields(meta):
    observed = meta.get("participant_observation")
    source = _source(meta)
    quote = source.get("quote")
    if (not isinstance(observed, dict) or observed.get("version") != 1
            or not isinstance(quote, str) or len(quote) > 240
            or source.get("role") not in ("user", "assistant")
            or not isinstance(source.get("session_id"), str)
            or type(source.get("message_id")) is not int
            or not isinstance(source.get("revision"), str)
            or observed.get("message_id") != source.get("message_id")
            or observed.get("revision") != source.get("revision")):
        return {}
    spans = _fields(quote)
    if observed.get("spans") != spans:
        return {}
    return {role: quote[lo:hi] for role, (lo, hi) in spans.items()}


def has_participants(memory):
    return "participant_observation" in (getattr(memory, "metadata", None) or {})


def participant_source_current(memory, store):
    meta = getattr(memory, "metadata", None) or {}
    if "participant_observation" not in meta:
        return True
    source = _source(meta)
    try:
        row = store._get_conn().execute(
            "SELECT role, content, session_id, created_at FROM messages WHERE id=?",
            (source["message_id"],),
        ).fetchone()
        return bool(row and row[0] == source["role"] and row[2] == source["session_id"]
                    and (not source.get("source_at") or source["source_at"] == str(row[3]))
                    and revision_hash(list(row[:3])) == source["revision"]
                    and _verified_fields(meta)
                    and observe_participants(source, row[1]) == meta["participant_observation"])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, sqlite3.Error):
        return False


def review_participants(memory, store):
    """Render only fields still supported by the speaker's original words."""
    from app.core.memory.observation_receipts import receipt_sources_current

    if (has_participants(memory) and participant_source_current(memory, store)
            and receipt_sources_current(memory.metadata.get("claim_fidelity"), store)):
        return _verified_fields(memory.metadata or {})
    return {}


def _references(value, source):
    # A parenthetical declaration applies only to this mention in this receipt.
    refs = set()
    for part in re.split(r" \((?:aka|also called) ", value.rstrip(")")):
        if part in {"i", "me", "my", "you", "your"}:
            role = source["role"]
            if part in {"you", "your"}:
                role = "assistant" if role == "user" else "user"
            refs.add(("conversation", source["session_id"], role))
        else:
            refs.add(("name", part))
    return refs


def participants_allow_merge(first, second, *, keep_first=False):
    captured = has_participants(first), has_participants(second)
    if not any(captured):
        return True
    a, b = getattr(first, "metadata", None) or {}, getattr(second, "metadata", None) or {}
    left, right = _source(a), _source(b)
    if not all(captured):
        # Only an exact legacy copy of the same report is comparable. Keep
        # the attributed row when collapsing these, so its guard survives.
        return bool((captured[0] or not keep_first) and left and left == right
                    and first.content == second.content)
    x, y = _verified_fields(a), _verified_fields(b)
    if not x or not y:
        return False
    if left == right:
        return True
    # An unbound pronoun in two independent reports can refer to different people.
    if any(_OPEN_REF.intersection(re.findall(r"\w+", s["quote"].casefold()))
           for s in (left, right)):
        return False
    if x.keys() != y.keys() or any(
            x.get(k) != y.get(k) for k in ("item", "place", "link", "target")):
        return False
    verbs = {x["action"], y["action"]}
    if len(verbs) > 1 and verbs != {"gave", "given"}:
        return False
    for role in ("actor", "owner", "target_owner", "recipient", "origin", "beneficiary"):
        if role in x:
            names = _references(x[role].casefold(), left)
            others = _references(y[role].casefold(), right)
            # The surviving receipt must retain any explicit alias declaration.
            if not (others <= names or (not keep_first and names <= others)):
                return False
    return True
