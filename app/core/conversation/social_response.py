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

WORK_GUIDE = (
    "They told you what happened. They may also have described the work. React to "
    "the part that catches your interest. A duration says how long it took. "
    "A result says what happened. Neither measures ability, persistence or "
    "difficulty. You can acknowledge effort or ease when they actually describe "
    "it for that person. Leave the rest open, even in a question."
)
WORK = (
    'Return {"quote":"copy their latest message exactly",'
    '"reply":"one short warm reaction to the fact in their words",'
    '"alternative":"your own simple reaction in five words"}. '
    'Work, talent and speed are separate. A duration is just a duration. '
    'No conclusions, plans, guesses, questions or tags.'
)
DONE = (
    'Return {"reply":"your short reaction to what they finished",'
    '"alternative":"a simple acknowledgment in your own words"}. '
    'You may express your own interest. Leave their feelings, the process, '
    'difficulty and quality open. No advice, predictions or tags.'
)
_DONE = re.compile(
    r"i(?:['’]ve| have)? (?:just )?(?:finished|completed|submitted|sent in|handed in) "
    r"(?:my|the|an?|our) (?!.*\b(?:and|but|so|because|after|with|for|in|before)\b)"
    r"[\w’' -]{1,70}[.!]*", re.I)
DURATION = (
    'Return {"alternative":"a complete sentence to them about the event alone",'
    '"reply":"a short conversational response with or without the time"}. '
    'Both should fit whether it was easy or hard. No evaluation of the person, '
    'skill or pace. No interpretations, questions or tags.'
)
_TIME_DETAIL = re.compile(
    r"[.!;]\s+(?:it|that|this) (?:only |just )?took (?:me |us |her |him |them )?"
    r"(?:only |just )?(?:\w+ )?(?:minutes?|hours?|days?|weekends?|weeks?|months?|years?)$",
    re.I)
_WORK_DETAIL = re.compile(
    r"[.!;]\s+(?:it|that|this) came easily(?: to [\w-]+)?$"
    r"|[.!;]\s+[\w-]+ worked (?:really |so )?hard(?: on it)?$",
    re.I)
_WORK_MENTION = re.compile(
    r"\b(?:worked (?:so |really )?hard|hard work|effort|how (?:long|hard|much work)|"
    r"(?:took|spent) (?:\w+ ){1,2}(?:minutes|hours|days|weeks|months|years))\b", re.I)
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


def work_reading(text):
    if _DONE.fullmatch(text):
        return DONE
    if _TIME_DETAIL.search(text.rstrip(".! ")):
        return DURATION
    if _WORK_MENTION.search(text) or _WORK_DETAIL.search(text.rstrip(".! ")):
        return WORK
    return ""


def duration_account(text):
    """Keep their exact words, distinguishing what happened from elapsed time."""
    split = _TIME_DETAIL.search(text.rstrip(".! "))
    if not split:
        return text
    boundary = split.start() + 1
    return "Event: " + text[:boundary] + "\nElapsed time only:" + text[boundary:]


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


def guidance(text):
    """Only on short statements after more specific readings have passed."""
    if (not text or len(text) > 280 or re.search(
            r'[?"“”\n]|(?:^|\b)(?:please|anyway|can you|could you|help me|tell me|'
            r'what should|remember|remind|write|explain|suggest|give me)\b', text, re.I)):
        return ""
    mode = implicit_need.explicit_reply_mode(text, vent_counts_as_listening=True)
    if mode:
        return GUIDE if mode == implicit_need.MODE_WITNESS and len(text.split()) >= 7 else ""
    if (_PERSON.search(text) and _QUIET.search(text)) or len(_FEELING.findall(text)) > 1:
        return GUIDE
    if (_DONE.fullmatch(text) or _WORK_DETAIL.search(text.rstrip(".! "))
            or _TIME_DETAIL.search(text.rstrip(".! "))):
        return WORK_GUIDE
    return ""
