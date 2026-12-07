"""A noticing invitation belongs to the speaker's walk and expires with the exchange."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer


_WALK = re.compile(r"\b(?:my|a|the|our|this) walk\b|\bwhile (?:I'm walking|I walk)\b", re.I)
_REQUEST = re.compile(
    r"(?:^|[.!?,;:]\s*)(?:(?:please|hey)[, ]+)?(?:(?:can|could|would) you\s+)?"
    r"(?:give me|suggest|pick|choose)\s+(?:(?:one|a|something)\b)[^.!?]{0,80}"
    r"\b(?:notice|listen for|look for|watch for|pay attention to)\b"
    r"|(?:^|[.!?,;:]\s*)what (?:should|could|can) I (?:notice|listen for|look for|watch for)\b",
    re.I,
)
_RETURN = re.compile(r"(?:I'm back|I(?: just)? got back|back)(?: from (?:my|the|that) walk)?"
                     r"[.!]*", re.I)
_DECLINE = re.compile(r"(?:actually[, ]+)?I (?:stayed (?:in|home)|didn't (?:go|make it out)"
                      r"|skipped (?:my|the) walk)[.!]*", re.I)
_OBSERVED = re.compile(
    r"\bI (?:heard|saw|noticed|spotted|caught sight of)\b(?!\s+that\b)"
    r"|^(?:my field note|what caught my|on (?:my|the) walk)\b"
    r"|^(?:there (?:was|were) |(?:a|an|the) )(?:\w+[ -]){0,8}\w+(?:ing|ed)\b", re.I)
WALK_INVITE = (
    "Give them one little experiment for their walk. Choose a quality, change or contrast "
    "they might notice using the sense they asked about. Their surroundings, clothing, route "
    "and the outcome are unknown. Let the experiment stop at the invitation."
)
INVITE_CONTRACT = (
    'Return {"invitation":"one short question beginning Can you find, about a sensory quality '
    'or change that could occur anywhere"}. Match the requested sense. Leave the source for '
    'them to discover.'
)
SOUND_INVITE_CONTRACT = (
    'Return {"invitation":"one question beginning Can you find a sound that, ending with '
    'a quality or change to listen for?"}. Let the speaker discover what makes the sound.'
)
_LISTEN = re.compile(r"\b(?:sound|listen for|hear)\b", re.I)


def invite_contract(request):
    return SOUND_INVITE_CONTRACT if _LISTEN.search(request) else INVITE_CONTRACT


FIELD_NOTE = (
    "Follow their latest news. If they brought back a field note, mention the thing they "
    "noticed and the particular sound, sight or movement they described in your first "
    "sentence. React to that combination like someone hearing the story. A question is "
    "optional. Leave its cause, the setting and further events open. If this is a "
    "different story, respond to that story alone."
)
FIELD_NOTE_CONTRACT = (
    'Return {"quote":"exact object and action from their latest message",'
    '"reply":"one sentence reacting to that particular detail"}. '
    "Use their phrase in the reply. They experienced it. Let the cause and surroundings stay open."
)


def _invitation(text):
    return bool(_WALK.search(text) and _REQUEST.search(text))


def noticing_walk(text, recent_users):
    """recent_users is newest first, from this chat's existing prompt history."""
    if not text:
        return PracticalAnswer()
    current = unquoted_text(text)
    if _invitation(current):
        return PracticalAnswer(WALK_INVITE)
    previous = unquoted_text(recent_users[0]) if recent_users else ""
    just_invited = _invitation(previous)
    if not (just_invited or (
        len(recent_users) > 1 and _RETURN.fullmatch(previous)
        and _invitation(unquoted_text(recent_users[1]))
    )):
        return PracticalAnswer()
    if _DECLINE.fullmatch(current):
        return PracticalAnswer("Accept the change of plan.", "Fair enough.")
    if just_invited and _RETURN.fullmatch(current):
        return PracticalAnswer("Invite their own observation.",
                               "Welcome back. Did anything catch your attention?")
    if "?" not in current and _OBSERVED.search(current):
        return PracticalAnswer(FIELD_NOTE)
    if "?" not in current and re.match(r"My\s+\w+\s+(?:just|finally)\b", current, re.I):
        return PracticalAnswer("They have fresh news to share. Let the previous invitation go. "
                               "Reply just to the news, in their terms.")
    return PracticalAnswer()
