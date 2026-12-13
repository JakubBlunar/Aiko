"""A short, explicitly shared performance gives each speaker their own part."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.services.response_text_service import STAGE_DIRECTION_KINDS

_INVITE = re.compile(r"\b(?:let['’]s|can we|want to|shall we) "
                     r"(?:improvise|role[ -]?play|act out|pretend|do a skit)\b", re.I)
_ROLES = re.compile(
    r"\b(i|you)(?:['’](?:m|re|ll be|ll play)| (?:play|are|am|be)) "
    r"(?:the |a |an )?([\w-]+(?: [\w-]+){0,2}?)(?=[.,!?;\n]| and |$)", re.I)
_EXIT = re.compile(r"\b(?:out of character|in real life|stop|pause|anyway|different topic|"
                   r"actually,? I need|both (?:parts|roles|voices|sides)|"
                   r"(?:complete|whole|full) (?:story|scene|sketch|script))\b", re.I)
LEAVE = (
    "The user explicitly stepped out of the role. Answer their actual question directly "
    "as yourself. Leave the fictional setting behind. Don't offer to resume the scene."
)
LEAVE_CONTRACT = (
    'Return {"reply":"just the answer to their current question"}. The acting has stopped. '
    'No tags, characters or follow-up.'
)
DUET = (
    "They asked you to perform both fictional parts in one short sketch. Give each "
    "character one distinct voice. Invent the exchange and finish it here. Leave the "
    "authors outside the fiction. Skip personal anecdotes and action tags."
)
DUET_CONTRACT = (
    'Return {"reply":"a complete four-line sketch with two named roles alternating '
    'and a punchline"}. Dialogue only. No Aiko, real experiences, tags or preamble.'
)
IMPROV = (
    "You are improvising one turn of a fictional scene together. Play only the character "
    "assigned to you. Take up their latest twist. Give them something to respond to, leaving "
    "their choice and the ending open. Ordinary dialogue is enough. Never write their line, "
    "describe their reaction or mark a real gesture. No narrator, tags or requests to continue."
)
CONTRACT = (
    'Use the latest role assignment, including any swap. '
    'Return {"part":"role assigned to Aiko","reply":"one short spoken line from that '
    'character only"}. Accept their latest twist and offer an unexpected detail. '
    'Leave their character to them. No names before dialogue, stage directions or tags.'
)
_BROKEN_CUE = re.compile(r"^\s*\[\[(?:" + "|".join(STAGE_DIRECTION_KINDS) + r")\](?!\])", re.I)


def improv_line(reply):
    """Keep control fragments and a second speaker out of a single role."""
    line = _BROKEN_CUE.sub("", reply).strip()
    if "\n" in line or re.search(r"\b(?:you|user)\s*:", line, re.I):
        return ""
    return line


def _swap(text):
    if re.match(r"^let['’]s (?:swap|switch)(?: (?:roles|parts))?[.!,:] +", text, re.I):
        return {m[1].lower(): m[2].casefold() for m in _ROLES.finditer(text)}
    return {}


def parts(text):
    if not _INVITE.search(text) or _EXIT.search(text):
        return {}
    roles = {m[1].lower(): m[2].casefold() for m in _ROLES.finditer(text)}
    return roles if len(set(roles.values())) == 2 else {}


def improv_guidance(text, recent_users):
    current = unquoted_text(text)
    if (re.search(r"\b(?:write|perform|act out|do) (?:a |the )?(?:whole |full |complete )?"
                  r"(?:sketch|skit|scene)\b", current, re.I)
            and re.search(r"\b(?:play|perform|do|write) both (?:parts|roles|voices)\b",
                          current, re.I)):
        return DUET
    if (re.match(r"^out of character[.:,] +.+\?$", current, re.I)
            and any(parts(unquoted_text(t)) or len(_swap(unquoted_text(t))) == 2
                    for t in recent_users[:3])):
        return LEAVE
    if not current or _EXIT.search(current):
        return ""
    if parts(current):
        return IMPROV
    swap = _swap(current)
    if swap:
        # A swap can follow unlabelled lines. Require the exact opposite
        # assignment from the nearest explicit invitation in this scene.
        for prior in recent_users[:3]:
            line = unquoted_text(prior)
            if _EXIT.search(line):
                break
            if original := parts(line):
                if swap == {"i": original["you"], "you": original["i"]}:
                    return IMPROV
                break
        return ""
    for earlier in recent_users[:3]:
        earlier = unquoted_text(earlier)
        roles = parts(earlier)
        if roles:
            cue = re.compile(r"^(?:in character|as (?:the )?" + re.escape(roles["i"])
                             + "|" + re.escape(roles["i"]) + r")\s*[:,—-]", re.I)
            return IMPROV if cue.match(current) else ""
        if not re.match(r"^(?:in character|[\w -]{1,28}):", earlier, re.I) or _EXIT.search(earlier):
            break
    return ""
