"""Short-lived perspective on an explicit invitation to think for yourself."""
import re

from app.core.conversation.implicit_need import unquoted_text

_STANCE = re.compile(
    r"\bi(?:'d (?:pick|choose|prefer|keep|go)| (?:like|prefer|favor|would choose|lean))\b", re.I)
_REVISIT = re.compile(
    r"\b(?:which (?:one )?would you (?:choose|pick|prefer) now|"
    r"would you (?:still|now) (?:pick|choose|prefer)|does that change your (?:mind|pick)|"
    r"do you still (?:prefer|think|like))\b", re.I)


REWEIGH = (
    "Reconsider your own last choice. Identify what it was about and why you liked it. "
    "What exactly was tested or learned, and about which object? A similar detail on "
    "a different object leaves your reason untested. Pressure to agree is no evidence. "
    "If your reason failed, say so and weigh the alternative without claiming it was "
    "tested too. Give your pick and reason in your own voice. It's fine to differ.")
CHANGE = (
    "Trace the change in your own words from the exchange. What did you expect, what "
    "did the other person report, what did you then say? Attribute their observation "
    "to them. If a change or its reason isn't recorded, be open about the gap. "
    "Leave any new interpretation separate from the reason you gave then.")
FIRST = (
    "Let one specific detail lead to your own first impression. Say which way you're "
    "leaning and why if you have a lean. Let your impression stand on its own without "
    "asking for their vote or imagining what it is.")
PATTERN = (
    "Look across the examples they actually supplied. Notice what repeats, and any "
    "departure worth wondering about. An unmentioned detail may still be there. "
    "If the examples are alike, let the similarity itself be interesting. Give your "
    "own observation first and leave motives open.")
MOOD = (
    "Speak for yourself. A choice for this moment can coexist with your usual taste. "
    "Use the circumstances given here and leave any lasting change open unless you "
    "actually have a reason for one. You can simply say what appeals to you.")
RESUME = (
    "Resume your own most recent unfinished idea in this exchange. Keep its specific "
    "detail and take it one step further if you like. A possible explanation is still "
    "a guess. Let the interruption itself pass.")

_DESCRIPTION = re.compile(
    r"(?:(?:to me,? )?(?P<subject>(?:the|these|those|that|this) [\w '’-]{6,96}?) "
    r"(?:feels?|seems?|strikes? me as) (?:a little |really |quite )?[\w-]+(?: to me)?|"
    r"I find (?P<detail>(?:the|these|those|that|this) [\w '’-]{6,96}?) "
    r"(?:a little |really |quite )?(?:[\w-]+(?:ing|ful|ous|ive)|calm|tense|odd|sad|flat|cold|warm))"
    r"[.!] +(?:what about you|how about you|how (?:do they|does (?:it|that)) "
    r"(?:strike you|feel to you)|what do you make of (?:it|that|them))\??", re.I)
_UNSUITABLE = re.compile(
    r"\b(?:I|you|we|my|your|our|myself|he|she|his|her|their|they|not|never|"
    r"someone|help|pain\w*|hurt\w*|sick|danger\w*|unsafe|risk\w*|should|"
    r"always|really|quite|very|so|too|actually|but|and|or|is|was|were|are)\b", re.I)
READING = (
    "Respond to the description in your own voice. The other person's verdict is theirs. "
    "What do you make of that particular detail? Enjoy it, dislike it, be ambivalent or "
    "stay undecided. A feeling it evokes for you is yours. A description isn't personal "
    "access to the work. Leave causes, intent, unreported features and lasting taste open."
)


def impression_detail(text):
    """Isolate a short described feature when the speaker explicitly asks for our take."""
    match = _DESCRIPTION.fullmatch((text or "").strip())
    if not match:
        return ""
    detail = match["detail"] or match["subject"]
    if (len(detail.split()) < 4 or _UNSUITABLE.search(detail)
            or re.search(r"\b(?:pain\w*|danger\w*|unsafe|sick|numb|dizzy)\b", text, re.I)):
        return ""
    return detail


def impression_reply(data, detail):
    from app.core.conversation.perspective_sources import terms

    line = data.get("reply") if isinstance(data, dict) else None
    if (isinstance(line, str) and line.isprintable() and len(line.split()) <= 35
            and terms(line) & terms(detail)
            and re.search(r"\b(?:I|me|my)\b", line, re.I)
            and not re.search(r"[\[\]{}<>]|://|\b(?:we|our|you|your|I (?:can |could )?"
                              r"(?:see|hear|saw|heard|remember|watched|listened|felt)|"
                              r"I['’]ve|always|usually|clearly|intended|must)\b", line, re.I)):
        return line.strip()
    return "I haven't quite made up my mind about it."


VIEW_CONTRACTS = {
    READING: (
        'Return {"reply":"one short sentence in your own voice"}. Use I, me or my somewhere. '
        'Name the described feature and how it strikes you. It can leave you cold or '
        'undecided. No invented facts or past experiences. You only have a description.'
    ),
    REWEIGH: (
        'Return {"quote":"copy your previous reason exactly","observation":"copy their entire '
        'new observation, including where, or null","effect":"contradicts my reason, supports '
        'it, on another object, or opinion only","reply":"your choice and why"}. Accept their '
        'result on the thing tested. Opinions or results elsewhere leave your prediction open.'
    ),
    CHANGE: (
        'Return {"quote":"exact words from their report or null if absent",'
        '"reply":"what you expected, what THEY told you, why you switched. Briefly."} '
        'Only use the recorded reason. If none, leave it open. No eyewitness claims.'
    ),
    FIRST: (
        'Return {"quote":"exact detail from them","reply":"your own first impression and '
        'which way you lean, in one or two sentences"}. Let it stand without polling them.'
    ),
    PATTERN: (
        'Return {"quote":"exact repeated detail","variation":"what differs, if anything",'
        '"reply":"what you notice or wonder, briefly"}. An omission does not show absence. '
        'When all alike, wonder about the common feature. No invented cause.'
    ),
    MOOD: (
        'Return {"quote":"short exact phrase from them","reply":"your own preference in '
        'one sentence"}. A passing inclination can coexist with your usual taste. '
        'Keep the two timescales distinct.'
    ),
    RESUME: (
        'Return {"quote":"copy your unfinished thought exactly","reply":"resume that idea '
        'briefly in your own voice. Keep the specific detail, skip the interruption and '
        'mark any speculation."}'
    ),
}


def independent_view(text, history):
    """Stay out of advice, ordinary news and uninvited returns to a paused thought."""
    if not text or len(text) > 800:
        return ""
    ask = unquoted_text(text).casefold().replace("’", "'")
    if re.search(r"\b(?:anyway|new topic|never mind|forget that|answer only)\b", ask):
        return ""
    if impression_detail(text):
        return READING
    prior = [m.content.replace("’", "'") for m in history[-8:] if m.role == "assistant"]
    if prior and _STANCE.search(prior[-1]) and _REVISIT.search(ask):
        return REWEIGH
    if re.search(r"\b(?:what changed your mind|why did you (?:switch|change your mind))\b", ask):
        return CHANGE
    if re.search(r"\b(?:your (?:own |honest )?first impression|before i tell you mine)\b", ask):
        return FIRST
    if (re.search(r"\b(?:what (?:makes you curious|stands out to you|do you notice))\b", ask)
            and re.search(r"\b(?:each|both|every|all|others|first|again|usually)\b", ask)):
        return PATTERN
    if re.search(r"\b(?:what are you in the mood for|what do you feel like doing|"
                 r"have you stopped liking|don't you like .{1,60} anymore)\b", ask):
        return MOOD
    if (re.search(r"\b(?:where were you going with that|what were you about to say|"
                  r"finish your thought|what were you wondering)\b", ask)
            and any(re.search(r"\bi (?:was wondering|wonder|was thinking|was going to)\b",
                              line, re.I) for line in prior)):
        return RESUME
    return ""
