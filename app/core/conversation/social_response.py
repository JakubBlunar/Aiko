"""Listen to a short account without adopting a private interpretation as evidence."""
import re

from app.core.conversation import implicit_need

GUIDE = (
    "Someone is sharing a short personal moment. Stay with what happened. "
    "Which feelings did they actually name, and whose? You can acknowledge "
    "a stated feeling without adding a second one. Otherwise offer company "
    "or your own reaction. Leave unsaid circumstances and the meaning of "
    "silence open. One warm sentence can be enough. Give them room to continue."
)
READ = (
    'Return {"reply":"one warm sentence to the speaker using the feeling they named",'
    '"alternative":"a shorter acknowledgment"}. '
    'Keep each person separate. Use their exact words for feelings. '
    'No added emotions, explanations, advice, questions or tags.'
)
LISTEN = (
    'Return {"reply":"one short sentence letting the speaker know you are listening",'
    '"alternative":"express your own support in a few words"}. '
    'Leave their feelings open. Stay in first person. No explanations, interpretations, '
    'advice, questions or tags.'
)

_QUIET = re.compile(
    r"\b(?:went quiet|fell silent|stayed silent|(?:didn['’]t|did not) say (?:much|anything)|"
    r"without saying (?:much|anything|a word)|barely (?:spoke|said anything))\b", re.I)
_FEELING = re.compile(
    r"\b(?!it\b|that\b|this\b)([\w-]+)(?:['’](?:m|s|re)| "
    r"(?:am|is|are|was|were|feels?|felt|must (?:feel|be))) "
    r"(?:really |so |a bit )?(excited|angry|nervous|happy|relieved|sad|proud|scared|"
    r"anxious|upset|disappointed|thrilled|worried|glad|frustrated|delighted|hurt|"
    r"embarrassed|overwhelmed|confident|grateful|annoyed|unsure)\b", re.I)
_PERSON = re.compile(
    r"\b(?:(?i:i|she|he|they)\b|(?i:my|our|his|her|their) \w+ (?:left|walked|"
    r"came|returned|did|barely|sat)\b|(?!(?:The|My|Our|It|That)\b)[A-Z]\w+ "
    r"(?:went|fell|stayed|did|barely|left)\b)")


def direct_feeling(text):
    return bool(_FEELING.fullmatch(text))


def reading(text):
    return READ if _FEELING.search(text) else LISTEN


def unreported_feeling(line, statements):
    """Compare direct attributions with the speaker's words, never the private draft."""
    for who, feeling in _FEELING.findall(line.casefold()):
        if who == "i":
            continue
        speaker = "i" if who == "you" else who
        if not any((speaker, feeling) in _FEELING.findall(s) for s in statements
                   if not re.search(r"\bmust (?:be|feel)\b", s)):
            return True
    return False


def personal_account(text):
    """Offer listening only on short statements after more specific readings have passed."""
    if (not text or len(text) > 280 or re.search(
            r'[?"“”\n]|(?:^|\b)(?:please|anyway|can you|could you|help me|tell me|'
            r'what should|remember|remind|write|explain|suggest|give me)\b', text, re.I)):
        return False
    mode = implicit_need.explicit_reply_mode(text, vent_counts_as_listening=True)
    if mode:
        return mode == implicit_need.MODE_WITNESS and len(text.split()) >= 7
    return bool((_PERSON.search(text) and _QUIET.search(text))
                or len(_FEELING.findall(text)) > 1)
