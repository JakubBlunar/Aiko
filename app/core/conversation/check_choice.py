"""Small comparisons for explicit requests to distinguish two possible causes."""
from dataclasses import dataclass
import re

from app.core.infra import timephrase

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
        if PAST_QUESTION.fullmatch(self.question):
            return (f"{self.question} If the issue persisted, {self.yes} fits better. "
                    f"If it disappeared, {self.no} fits better.")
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


def _alternatives(text):
    if not text or len(text) > 160 or text.casefold().count(" or ") != 1:
        return None
    match = re.fullmatch(
        r"(?:how (?:can|could|do|would) (?:I|we|you) (?:tell|check|work out|figure out) "
        r"(?:whether|if)|what (?:one |single )?(?:test|check) (?:would|could) tell "
        r"(?:me|us) (?:whether|if)) ([^.!?]+?) (?:caused by|due to|coming from|"
        r"because of|down to) ([^.!?]+?) or ([^.!?]+?)\?", text.strip(), re.I,
    )
    if not match or re.search(r",\s*(?:and|can|could|please|also|then|what|how)\b", text, re.I):
        return None
    return match.groups()


def check_options(text):
    """Match both named alternatives in either order. Leave other problems in chat."""
    parts = _alternatives(text)
    if not parts:
        return {}
    subject, *causes = parts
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


# Interchangeable inputs, not a catalogue of questions. Restrict generation
# to low-stakes activities where repeating a small sample is reversible.
_MATERIALS = {"pen", "pencil", "marker", "brush", "stamp", "eraser", "crayon",
              "paper", "cardstock", "sketchbook", "ink pad", "paint", "ink"}
_DIGITAL = {"font", "text editor", "browser", "viewer", "document", "image", "file",
            "spreadsheet", "template", "typeface", "editor", "pdf viewer"}
_REPEAT = re.compile(
    r"(?:draw|write|sketch|stamp|paint|shade|trace|make|print|type|open|view|display|"
    r"render|copy|paste|read|preview|zoom|scroll|select|highlight|format|compare|"
    r"repeat|mark|rub|erase) [a-z0-9][a-z0-9 '-]{2,62}", re.I)


@dataclass(frozen=True)
class RepeatTrial:
    symptom: str
    items: tuple[str, str]
    replaceable: tuple[str, ...]
    retrospective: bool = False

    def past_contract(self):
        choices = " or ".join(self.replaceable)
        return (
            f'Consider only this question. Could {self.items[0]} vary independently '
            f'of {self.items[1]}? If they mean the same thing, are inseparable, '
            'high stakes, personal motives, or no comparison helps, return {"skip":true}. '
            'Otherwise compare past examples. Return JSON with two fields only. '
            f'"change": choose exactly {choices}. The other is already fixed. '
            '"match": invent a THIRD factor to hold similar for fairness '
            '(short singular noun, neither named cause). No actions or results.')

    def past_option(self, change, match):
        # A shared term may describe one factor twice. Don't invent independence.
        if self.overlapping:
            return None
        if isinstance(change, str):
            change = change.strip().lower().replace("_", " ")
        if change not in self.replaceable or not isinstance(match, str):
            return None
        match = re.sub(r"^(?:the |a |an )", "", match.lower().strip().replace("_", " "))
        if (not re.fullmatch(r"[a-z][a-z -]{1,34}", match)
                or timephrase.has_relative_deictic(match)
                or re.search(r"\b(?:and|or|if|then|change|same|different|try|use|you)\b", match)
                or any(re.search(rf"\b{re.escape(item)}\b", match)
                       for item in (*self.items, self.symptom[4:]))):
            return None
        keep = next(item for item in self.items if item != change)
        question = (f"With the same {keep} but a different {change}, did you still notice "
                    f"{self.symptom} with similar {match}?")
        if len(question) > 160:
            return None
        return CheckOption(question, "the " + keep, "the " + change, (
            f"the {keep} would predict {self.symptom} persisting",
            f"the {change} would predict {self.symptom} disappearing"))

    @property
    def overlapping(self):
        first, second = (item.split() for item in self.items)
        shared = set(first) & set(second)
        if not any(len(word) >= 3 and word not in {"the", "for", "from", "with"}
                   for word in shared):
            return False
        # Parallel descriptions can name distinct parts or measurements.
        # Allow the model to judge those, but keep containment and rewordings
        # like "departure time" vs "time we left" out of the comparison.
        if len(first) == len(second):
            contrast = [(a, b) for a, b in zip(first, second, strict=True) if a != b]
            if len(contrast) == 1 and not shared.intersection(contrast[0]):
                return False
        return True

    def option(self, change, task):
        if change not in self.replaceable or not isinstance(task, str):
            return None
        task = re.sub(r" (?:on|with|in|using)$", "", task.strip().rstrip(".?").lower())
        if (not _REPEAT.fullmatch(task) or timephrase.has_relative_deictic(task)
                or re.search(r"\b(?:and|or|then|instead|without|different|another|new|"
                             r"switch|swap|change|replace|other|both|still|again|not|"
                             r"when|if|unless|disappears?|persists?|stops?|gone)\b", task)
                or any(re.search(rf"\b{re.escape(item)}\b", task.partition(" ")[2])
                       for item in self.items)):
            return None
        keep = next(item for item in self.items if item != change)
        question = (f"Keeping the same {keep} and changing only the {change}, "
                    f"do you still notice {self.symptom} when you {task}?")
        if len(question) > 160:
            return None
        return CheckOption(question, "the " + keep, "the " + change, (
            f"the {keep} would leave {self.symptom} visible",
            f"the {change} would make {self.symptom} disappear"))


def repeat_trial(text):
    parts = _alternatives(text)
    if not parts:
        return None
    subject, first, second = (part.lower() for part in parts)
    symptom = re.fullmatch(r"(?:the |my )?([a-z][a-z -]{2,36}) (?:is|are|was|were)", subject)
    if not symptom or timephrase.has_relative_deictic(subject):
        return None
    second, *limits = re.split(r",\s*| (?=without |with no |from )", second, maxsplit=1)
    items = tuple(re.sub(r"^(?:a |an |the |my )", "", c.strip()) for c in (first, second))
    if len(set(items)) != 2:
        return None
    past = not any(set(items) <= group for group in (_MATERIALS, _DIGITAL))
    if past:
        # A compact pair of named factors can support an observational question.
        # Keep personal symptoms, mixed requests and existing technical checks out.
        if (subject.startswith("my ") or check_options(text)
                or not all(re.fullmatch(r"[a-z][a-z -]{1,24}", c) for c in items)
                or re.search(r"\b(?:and|but|not|instead|maybe|either|both|if|you|i|"
                             r"network|rendering|microphone|call app)\b", " ".join(items))
                or any(timephrase.has_relative_deictic(c) for c in items)):
            return None
    replaceable = items
    if limits:
        limit = limits[0]
        fixed = re.fullmatch(r"without (?:changing|swapping|replacing) (?:the |my )?(.+)",
                             limit.strip())
        if fixed and fixed[1] in items:
            replaceable = tuple(c for c in items if c != fixed[1])
        elif EVIDENCE_ONLY.search(limit):
            replaceable = ()
        else:
            return None
    return RepeatTrial("the " + symptom[1], items, replaceable, retrospective=past)


def selected_check(request, spoken):
    """Reconstruct only a complete, unedited prediction from the original exchange."""
    trial = repeat_trial(request)
    if not trial and EVIDENCE_ONLY.search(request):
        return None
    for option in check_options(request).values():
        if spoken == option.reply():
            return option
    if trial and trial.retrospective:
        match = spoken.partition(" with similar ")[2].partition("?")[0]
        for change in trial.replaceable:
            option = trial.past_option(change, match)
            if option and spoken == option.reply():
                return option
    elif trial and " when you " in spoken:
        task = spoken.partition(" when you ")[2].partition("?")[0]
        for change in trial.replaceable:
            option = trial.option(change, task)
            if option and spoken == option.reply():
                return option
    return None


def check_contract(text):
    trial = repeat_trial(text)
    if trial and trial.replaceable:
        if trial.retrospective:
            return trial.past_contract()
        choices = " or ".join(trial.replaceable)
        verbs = ("type, display, view, preview" if trial.items[0] in _DIGITAL
                 else "draw, write, shade, stamp, paint")
        return (
            'This is a new problem. Return JSON with exactly two fields. '
            f'"change": choose one of {choices}. "task": what tiny pattern, shape or '
            f'text would show {trial.symptom}? Describe what to make in 3-6 words: '
            f'verb ({verbs}) + specific content. Never say what to use or what '
            'surface to use it on. No setup or results. '
            'I will ask them to repeat your task after changing only that input. '
            'If no useful comparison return {"skip":true}.')
    if EVIDENCE_ONLY.search(text):
        return CHECK_LIMIT_CONTRACT
    choices = [f"{key}: {choice.question}" for key, choice in check_options(text).items()]
    return CHECK_CONTRACT + " ".join(choices)


def check_reply(result, request):
    trial = repeat_trial(request)
    if trial and not trial.replaceable:
        return "The symptom alone doesn't distinguish those two causes. I'd leave both open."
    if trial and trial.retrospective:
        if trial.overlapping:
            return "Those descriptions might refer to the same thing. What sets them apart?"
        option = trial.past_option(result.get("change"), result.get("match"))
        if (option and result.get("skip", False) is False
                and not result.keys() - {"change", "match", "skip"}):
            return option.reply()
        return "I can't separate those two from that alone. I'd leave both possibilities open."
    if trial:
        option = trial.option(result.get("change"), result.get("task"))
        if option and set(result) == {"change", "task"}:
            return option.reply()
        return "I can't tell which of those two is responsible from that alone."
    reply = result.get("reply")
    if isinstance(reply, str) and reply.strip() and set(result) == {"reply"}:
        return reply.strip() if len(reply) <= 450 and not re.search(r"[?\[\]<>]", reply) else ""
    key = result.get("check")
    if not isinstance(key, str) or EVIDENCE_ONLY.search(request):
        return ""
    choice = check_options(request).get(key)
    return choice.reply() if choice else ""


SAMPLE_QUESTION = re.compile(
    r"Keeping the same ([a-z ]+) and changing only the ([a-z ]+), "
    r"do you still notice the ([a-z -]+) when you .+\?")
PAST_QUESTION = re.compile(
    r"With the same ([a-z -]+) but a different ([a-z -]+), "
    r"did you still notice the ([a-z -]+) with similar ([a-z -]+)\?")


def repeat_result(question, observation):
    """Resolve direct symptom reports without asking either reader to infer causality."""
    past = PAST_QUESTION.fullmatch(question)
    trial = SAMPLE_QUESTION.fullmatch(question) or past
    if not trial:
        return None
    kept, changed, symptom = map(re.escape, trial.groups()[:3])
    # Match the entire report. A plan, hedge or additional change cannot be
    # discarded just because the final words describe a familiar outcome.
    switch = (rf"(?:(?:i |we )?(?:changed|swapped|replaced) (?:only |just )?(?:the )?"
              rf"{changed}|(?:with |using )?(?:a )?(?:different|new) {changed})")
    fixed = rf"(?:(?:i |we )?kept )?(?:the )?same {kept}"
    *setup, result_text = re.split(r"(?:[.,:] | and )", observation.strip().lower())
    if past:
        matched = rf"(?:the )?(?:same|similar) {re.escape(past[4])}"
        if len(setup) != 3 or not any(re.fullmatch(matched, s) for s in setup):
            return None
        setup = [s for s in setup if not re.fullmatch(matched, s)]
    if not 1 <= len(setup) <= 2 or not any(re.fullmatch(switch, s) for s in setup):
        return None
    if len(setup) == 2 and not any(re.fullmatch(fixed, s) for s in setup):
        return None
    for index, result in enumerate((
        rf"(?:(?:i|we) still (?:see|notice) the {symptom}|the {symptom} "
        rf"(?:(?:is|are|was|were) still there|persists?|remains?|persisted|remained))",
        rf"(?:(?:i|we) no longer (?:see|notice) the {symptom}|the {symptom} "
        rf"(?:(?:is|are) gone|disappeared))",
    )):
        if re.fullmatch(result + r"[.!]?", result_text):
            return index
    return None
