"""Small, reversible checks for explicit requests to distinguish two technical causes."""
from dataclasses import dataclass
import re


CHECK_CHOICE = (
    "Decide whether a single safe observation could distinguish the two causes. "
    "Respect the user's limits. If the available evidence can't separate them and "
    "there's no useful check within those limits, say why and stop. If already "
    "answered, use the result. Otherwise choose the simplest reversible comparison "
    "that changes just one relevant condition. Keep the same affected item. "
    "Ask one concrete yes/no question about the symptom under that condition. "
    "Then give the two tentative predictions in this form: If yes, [short cause] "
    "fits better. If no, [other cause] fits better. Use plain text, no lead-in. "
    "A past incident is only a clue. Don't assume the test has happened."
)
CHECK_CONTRACT = (
    'Choose ONE useful check. Respect their limits and avoid repeating a known '
    'result. Return {"check":"key"} or, if none would help, return only '
    '{"reply":"explain what can be concluded, no new task"}. Available checks: '
)
EVIDENCE_ONLY = re.compile(
    r"\b(?:no (?:more |further |additional )?(?:tests?|checks?|testing)|"
    r"without (?:any |more |further )*(?:tests?|checks?|testing|trying|changing)|"
    r"from [^?]{1,60} alone)\b", re.I,
)
CHECK_LIMIT_CONTRACT = (
    'Return only {"reply":"your short explanation"}. Use only the evidence they '
    'allow. If either cause could give that observation, say why it cannot '
    'distinguish them. No questions, tasks, suggestions or assumptions.'
)


@dataclass(frozen=True)
class CheckOption:
    question: str
    yes: str
    no: str
    predictions: tuple[str, str]

    def reply(self):
        return f"{self.question} If yes, {self.yes} fits better. If no, {self.no} fits better."


_FILE = {
    "offline": CheckOption(
        "Is the same file still slow to open from a fully downloaded copy offline "
        "in the same viewer?",
        "local rendering", "a network delay",
        ("local rendering would still be slow offline",
         "a network delay would leave the downloaded copy quick to open offline")),
    "transfer": CheckOption(
        "Is the same file slow to download on its own, without opening it?",
        "a network delay", "local rendering",
        ("a network delay would slow the download itself",
         "local rendering would leave the download quick")),
}
_INPUT = {
    "local": CheckOption(
        "Can you still hear the noise in a local recording from the same microphone "
        "outside the call app?",
        "the microphone input", "the call app",
        ("the microphone input would leave noise in the local recording",
         "the call app would leave the local recording clean")),
    "swap": CheckOption(
        "If you have a known good spare, does the noise persist with a different microphone "
        "on the same call?",
        "the call app", "the microphone input",
        ("the call app would still produce noise with the spare",
         "the microphone input would leave the spare sounding clean")),
}


def check_options(text):
    """Match both named alternatives in either order. Leave other problems in chat."""
    if not text or len(text) > 160 or text.casefold().count(" or ") != 1:
        return {}
    match = re.fullmatch(
        r"(?:how (?:can|could|do|would) (?:I|we|you) (?:tell|check|work out|figure out) "
        r"(?:whether|if)|what (?:one |single )?(?:test|check) (?:would|could) tell "
        r"(?:me|us) (?:whether|if)) ([^.!?]+?) (?:caused by|due to|coming from|"
        r"because of|down to) ([^.!?]+?) or ([^.!?]+?)\?", text.strip(), re.I,
    )
    if not match:
        return {}
    subject, *causes = match.groups()
    if re.search(r",\s*(?:and|can|could|please|also|then|what|how)\b", text, re.I):
        return {}
    pair = {re.sub(r"^(?:a |the |my )", "", re.split(
        r",| from | without ", c.lower(), maxsplit=1)[0].strip()) for c in causes}
    if (re.search(r"\b(?:slow|delay|lag|sluggish|slowly)\b", subject, re.I)
            and re.search(r"\b(?:preview|file|document|image|photo|pdf)\b", subject, re.I)
            and pair & {"network", "network delay", "network lag", "network latency"}
            and pair & {"rendering", "local rendering", "local rendering delay"}):
        if re.search(r"\bwithout (?:opening|viewing|rendering)\b", text, re.I):
            return {"transfer": _FILE["transfer"]}
        return _FILE
    if (re.search(r"\b(?:clicks?|crackling|hiss|buzz|hum|noise|static)\b", subject, re.I)
            and pair & {"microphone", "mic", "microphone input"}
            and pair & {"call app", "calling app", "call software"}):
        if re.search(r"\bwithout (?:recording|making a recording)\b", text, re.I):
            return {"swap": _INPUT["swap"]}
        if re.search(r"\b(?:no spare|without (?:a spare|switching|changing|swapping))\b",
                     text, re.I):
            return {"local": _INPUT["local"]}
        return _INPUT
    return {}


def check_contract(text):
    if EVIDENCE_ONLY.search(text):
        return CHECK_LIMIT_CONTRACT
    choices = [f"{key}: {choice.question}" for key, choice in check_options(text).items()]
    return CHECK_CONTRACT + " ".join(choices)


def check_reply(result, request):
    reply = result.get("reply")
    if isinstance(reply, str) and reply.strip() and not result.get("check"):
        return reply.strip() if len(reply) <= 450 and not re.search(r"[?\[\]<>]", reply) else ""
    key = result.get("check")
    if not isinstance(key, str) or EVIDENCE_ONLY.search(request):
        return ""
    choice = check_options(request).get(key)
    return choice.reply() if choice else ""
