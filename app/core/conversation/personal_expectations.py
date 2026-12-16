"""Help distinguish a report from what the speaker had a chance to choose."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer


_REQUEST = re.compile(
    r"\b(?:what|which|did|have)\b[^?]{0,60}\bi (?:ever |actually |specifically )?"
    r"(?:ask(?:ed)?|tell|told) you\b", re.I,
)
_INFERENCE = re.compile(
    r"\b(?:what (?:did|can|have) you (?:learn(?:ed)?|tell|infer|guess) about (?:my|me|how i)\b|"
    r"how much can you tell about (?:how i|my|me)\b|"
    r"(?:tell (?:you |us )?whether|shows?|suggests?|would you say) "
    r"(?:that )?i(?:['’]m| am| like| prefer| enjoy| want| need)\b|"
    r"what (?:does|did|would) (?:that|this) (?:tell|say|show|suggest) .*about me\b|"
    r"why do i\b[^?]{1,90}\b(?:those|that|always|usually)\b|"
    r"which (?:one )?do i (?:like|prefer|enjoy)\b)", re.I,
)
_NARROW = re.compile(
    r"\b(?:or\b[^?]{1,60}\?|(?:just |only |give me |in )?(?:one|a single|a) "
    r"(?:word|number|letter|option)\b|pick one\b|no (?:reasons?|explanation)\b)", re.I,
)
_LIMIT = re.compile(
    r"\b(?:can['’]t|could(?:n['’]t| not)|had to|no choice|only option|unavailable|"
    r"(?:got |was |were )(?:cancelled|canceled|closed|broken|unavailable))\b", re.I,
)
_THANKS = re.compile(r"\b(?:thanks?|thank you|glad you|appreciate)\b", re.I)
_ASK = re.compile(r"\b(?:please|could you|would you|i (?:want|need) you to)\b", re.I)


_DECLARED = re.compile(
    r"\b(?:I (?:now )?(?:prefer|enjoy|love|want|need)|I like .+ better|my favourite)\b", re.I,
)
_CAUSE = re.compile(r"\b(?:because|so that|that's why|the reason|had to|wanted to)\b", re.I)
_REFERENCE = re.compile(r"\b(?:it|this|that|those|them|do so|same)\b", re.I)
_SKIP = {"asked", "when", "what", "about", "does", "just", "there", "your", "this",
         "have", "that", "please", "which", "with", "time", "like", "from", "think"}


def _terms(text):
    aliases = {"choice": "decision", "decide": "decision", "choose": "decision"}
    words = (word.removesuffix("s") for word in re.findall(r"[a-z]{4,}", text.lower())
             if word not in _SKIP)
    return {aliases.get(word, word) for word in words}


def _answer(reply):
    return PracticalAnswer("Answer only from the user's recent words. Preserve their limits.",
                           reply)


def _request_read(question, rows):
    # A reaction is informative only for the exchange it belongs to.
    index = max(i for i, (role, _) in enumerate(rows) if role == "user")
    line = rows[index][1]
    if (not line or len(line) > 200 or "?" in line or index == 0
            or rows[index - 1][0] != "assistant"):
        return PracticalAnswer()
    context = rows[index - 1][1]
    if not (_terms(question) & _terms(line + " " + context)
            or re.search(r"\b(?:do|say|keep doing) (?:that|this|it)\b", question, re.I)):
        return PracticalAnswer()
    if _ASK.search(line) and re.search(r"\b(?:when|while|for|during|if|unless)\b", line, re.I):
        return _answer(f'You said, “{line}”')
    if (_THANKS.search(line) and not _ASK.search(line)
            and not re.search(r"\b(?:next|always|keep|every|continue|again|should)\b", line, re.I)
            and not any(_ASK.search(words) for role, words in rows[:index] if role == "user")):
        return _answer(f'You said, “{line}” I took that as appreciation for that moment. '
                       "I wouldn't assume you want it every time.")
    return PracticalAnswer()


def clarifies_preference(text):
    return bool(text and "?" not in text and len(text) <= 240 and _DECLARED.search(text)
                and re.search(r"\b(?:when|while|if)\b", text, re.I)
                and re.search(r"\b(?:but|whereas|makes me want|on the other hand)\b", text, re.I)
                and unquoted_text(text) == text.strip().replace("’", "'"))


def resolved_hunch(text, subject, label):
    """Set aside a competing guess on this turn only. Never change its standing."""
    if subject != "user" or not clarifies_preference(text):
        return False
    shared = _terms(text) & _terms(label)
    return bool(shared - {"would", "might", "prefer", "love", "want", "need", "while", "enjoy"})


def personal_reading(text, history):
    """Answer explicit questions about what can be inferred from this exchange."""
    if clarifies_preference(text):
        return PracticalAnswer(
            "They just clarified a contrast. Briefly reflect both halves in the speaker's "
            "own concrete terms. Match each circumstance to its stated preference. "
            "Stop there. Skip explanations, metaphors, and guesses about what applies now.")
    if "?" not in text or len(text) > 200 or text.count("?") != 1:
        return PracticalAnswer()
    question = unquoted_text(text)
    request = _REQUEST.search(question)
    if not request and not _INFERENCE.search(question):
        return PracticalAnswer()
    window = history[-10:]
    rows = [(m.role, unquoted_text(m.content)) for m in window]
    reports = [line for role, line in rows if role == "user"]
    if (not reports or any(not words or words != m.content.strip().replace("’", "'")
                           or re.search(r"[\[\]<>]", words)
                           for m, (_, words) in zip(window, rows, strict=True))):
        return PracticalAnswer()
    if request:
        return _request_read(question, rows)
    # A direct preference can stand on its own. Never overrule one with
    # a reading inferred from the length of the reply or an unavailable option.
    if (re.fullmatch(r"which (?:one )?do i (?:like|prefer|enjoy)(?: now| these days)?\?",
                     question, re.I)
            and _DECLARED.search(reports[-1]) and len(reports[-1]) <= 140
            and re.search(r"\b(?:now|these days|better|instead)\b", reports[-1], re.I)
            and "?" not in reports[-1]):
        return _answer(f'You said, “{reports[-1]}”')
    if any(_DECLARED.search(line) for line in reports):
        return PracticalAnswer()
    pairs = [(a, b) for (speaker, a), (other, b) in zip(rows, rows[1:], strict=False)
             if speaker == "assistant" and other == "user" and 0 < len(b.split()) <= 3]
    if len(pairs) >= 2 and len(pairs) == len(reports) and _REFERENCE.search(question):
        if all(_NARROW.search(a) for a, _ in pairs):
            return _answer("I was the one narrowing the choices. A few words answered what "
                           "I asked, so I can't tell much about your usual style from that.")
        if (all(a.endswith("?") for a, _ in pairs)
                and re.search(r"\b(?:chat|talk|communicate|conversation)\b", question, re.I)):
            return _answer("You kept those answers short. I don't know whether that's how "
                           "you usually like to chat.")
    last = reports[-1]
    if len(last) > 180 or "?" in last or len(reports) < 2:
        return PracticalAnswer()
    if (_LIMIT.search(last) and (_REFERENCE.search(question) or _terms(last) & _terms(question))):
        return _answer(f'You said, “{last}” I can’t tell what you’d have preferred '
                       'if you’d had the choice.')
    if (re.match(r"why do i\b", question, re.I) and re.search(r"\bthose\b", question, re.I)
            and _terms(question) & _terms(" ".join(reports[-2:]))
            and all(re.search(r"\bI\b", line) and "?" not in line for line in reports[-2:])
            and not any(_CAUSE.search(line) for line in reports)):
        return _answer("I can see what you did in those examples. I can't tell why from "
                       "that alone.")
    return PracticalAnswer()
