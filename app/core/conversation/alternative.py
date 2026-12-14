"""Consider different means to a stated end when the speaker invites ideas."""
import re

from app.core.conversation.implicit_need import MODE_WITNESS, explicit_reply_mode, unquoted_text
from app.core.services.history_metadata import strip_history_age_prefix


_ASK = re.compile(
    r"(?:^|[.!?,;:\n]\s*|\b(?:so|then|got|do you have) )(?:any (?:other )?"
    r"(?:ideas|suggestions|alternatives)|"
    r"what (?:else )?(?:could|can|should|would) (?:I|we|you) (?:do|try|suggest|recommend)|"
    r"(?:is there|can you (?:suggest|think of)) (?:a different|another|any other) way|"
    r"how (?:else )?(?:could|can) (?:I|we) (?:still |instead )?\w+|"
    r"(?:please )?suggest (?:an alternative|another way)|do I need to change anything)\b",
    re.I,
)
_AIM = re.compile(
    r"\b(?:(?:I|we) (?:really |mainly |still )?(?:want(?:ed)?|need(?:ed)?|planned|"
    r"hoped?|was hoping|were hoping|care about)|(?:my|our|the) (?:goal|aim|point|purpose)|"
    r"what matters(?: most)?|(?:I|we)['’]d (?:like|love)|so (?:that )?(?:I|we) can)\b", re.I,
)
_REFUSAL = re.compile(
    r"\b(?:said no(?=\s+to\b|\s*[.!?,;]|\s*$)|"
    r"refus\w*|declined?|opted out|(?:don['’]t|doesn['’]t|do not|does not) "
    r"(?:want|agree|consent))\b", re.I,
)
_BAN = re.compile(
    r"\b(?:forbidden|prohibited|banned|not allowed|(?:don't|doesn't) allow|"
    r"no [\w -]{1,50} allowed)\b", re.I,
)
_LIMIT = re.compile(r"\b(?:but|except|without|only|can(?:not|'t)|won't|couldn't|must)\b", re.I)
_SHIFT = re.compile(r"\b(?:(?:different|new) (?:topic|subject)|unrelated|changing the subject|"
                    r"by the way|anyway|on another note)\b", re.I)
_DECLINE = re.compile(r"\bno (?:more )?(?:advice|ideas|suggestions|solutions)\b", re.I)

ALTERNATIVE_GUIDANCE = (
    "Consider the user's latest stated aim separately from the way they first proposed. "
    "Respect refusals and rules at every step. Leave out any option that would do the "
    "forbidden thing even briefly, secretly, indirectly or before undoing it. "
    "Check what the person would actually end up with. If the original works, it can stand. "
    "Otherwise offer one concrete way to keep the part that matters. If the exact result "
    "is impossible, say so plainly and be honest about what a substitute would lose. "
    "Leave unstated priorities, permissions and resources open. Ask only if it matters. "
    "Speak briefly as a friend. This is a suggestion, not an action."
)
ALTERNATIVE_CONTRACT = (
    'Return {"quote":"exact words from the user about what matters most",'
    '"reject":"which option directly violates that priority and why, or none",'
    '"reply":"name the better option and its cost in ONE short sentence"}. '
    'Use the remaining option as described. Accept its cost. Never change the facts '
    'to make the rejected one work. Keep a working plan. If unclear, ask. No tags.'
)


_JOINT_CONTRACT = (
    'Compare the meanings of A and B in ordinary English. The same person, event '
    'and objects are meant. Does A mean the person also does B? '
    'Return {"relation":"conflict" if A entails B, "independent" if B is optional, '
    '"unsure" otherwise}. Synonyms count as the same action and are blocked. '
    'Different roles at one event are independent. Compare what this person does.'
)

_COLLECTIVE = re.compile(r"\b(?:everyone|everybody|each person|each participant)['’]s\b", re.I)
_CONTRIBUTION_CONTRACT = (
    'Return {"route":"originals, writing, or unsure"}. What do they want from each '
    'person? For existing physical work, choose originals if they could ask to keep '
    'the work alone with permission. For opinions or ideas, choose writing if '
    'optional private input is possible. If neither would work, choose unsure. '
    'Respect refusals. No tags.'
)
_ORIGINALS_CONTRACT = (
    'Return {"route":"originals or unsure"}. If permission to keep the original '
    'material itself would preserve the desired contributions without breaking '
    'the rule, choose originals. If keeping it is banned or fails the aim, '
    'choose unsure. No copies, devices or workarounds.'
)
_CONTRIBUTION_CHOICES = (_CONTRIBUTION_CONTRACT, _ORIGINALS_CONTRACT)


def contribution_source(result, contract, sources):
    """Use only the speaker's own goal as evidence for a bounded comparison."""
    if contract == _JOINT_CONTRACT:
        label = result.get("relation") if isinstance(result, dict) else None
        blocked = label == "conflict" if label in ("conflict", "independent") else None
        return {"quote": _joint_goal(sources) or None, "blocked": blocked}
    if contract not in _CONTRIBUTION_CHOICES or not isinstance(result, dict):
        return result
    aims = [re.split(r"[.!?\n]", match.string[match.start():], maxsplit=1)[0].strip()
            for source in sources if isinstance(source, str)
            for match in _COLLECTIVE.finditer(unquoted_text(source))]
    if len(aims) != 1:
        return None
    return {"quote": aims[0], "route": result.get("route")}


_MEANS = re.compile(
    r"^((?:I|We) (?:wanted|planned|hoped|was hoping|were hoping) [^.!?\n]{2,130}) "
    r"because (?=(?:what (?:I|we) |(?:I|we) (?:really |mainly )?want |"
    r"what matters |(?:my|our) (?:aim|goal) ))", re.I,
)
_REPLACE = re.compile(
    r"^(?:actually,? )?[^.!?\n]{1,100}\b(?:doesn['’]t|don['’]t|does not|do not) matter "
    r"(?:to (?:me|us) )?anymore[.!]\s+(?=(?:I|we) (?:really )?(?:want|need) )", re.I,
)
_JOINT = re.compile(
    r"\b(?:everyone|all|every(?:body)?)\b[^.!?\n]{0,80}\b(?:together|at once|"
    r"simultaneously|in person|at the same time)\b", re.I,
)
_LOCATE = re.compile(r"\b(?:remember|find|know|locate|mark|exactly|precisely) (?:where|when)\b",
                     re.I)


def focus_on_aim(text: str) -> str:
    """Keep the original circumstances while separating the proposed means from the end."""
    method = _MEANS.match(text)
    if method and not any(p.search(method[0]) for p in (_LIMIT, _REFUSAL, _BAN)):
        return "First idea: " + method[1] + "\nPriority: " + text[method.end():]
    return text


def _refused_step(sources):
    """Isolate one named refusal. A bare no leaves its scope unresolved."""
    parts = [s for s in sources if isinstance(s, str)]
    if parts and _SHIFT.search(unquoted_text(parts[-1])):
        parts = parts[-1:]
    limits = [m for s in parts for m in _REFUSAL.finditer(unquoted_text(s))]
    if len(limits) != 1:
        return ""
    match = limits[0]
    tail = re.split(r"[.!?,;\n]|\s+(?:but|although|yet)\b",
                    match.string[match.end():], maxsplit=1, flags=re.I)[0].strip()
    # A short disjunction can explicitly rule out the requested activity in
    # either position. Never promote just one unrelated half of the refusal.
    pair = re.fullmatch(r"to (\w+) or (?:to )?(\w+)", tail, re.I)
    if pair:
        action = _group_action(_joint_goal(parts))
        for verb in pair.groups():
            if action.casefold().startswith(verb.casefold() + " together"):
                return "to " + verb
    if not tail or len(tail) > 90 or re.search(r"\b(?:and|or)\b", tail, re.I):
        return ""
    return tail


def _joint_goal(sources):
    for text in reversed(sources):
        if not isinstance(text, str):
            continue
        raw = unquoted_text(strip_history_age_prefix(text))
        goal = focus_on_aim(raw).split("\nPriority: ")[-1]
        aims = [part.strip() for part in re.split(r"[.!?\n]", goal)
                if _JOINT.search(part) and not _REFUSAL.search(part)]
        if aims or _AIM.search(raw):
            return aims[0] if len(aims) == 1 and len(aims[0]) <= 150 else ""
    return ""


def _joint_input(latest, contract, sources):
    if contract == _JOINT_CONTRACT:
        step = _refused_step(sources)
        goal = _joint_goal(sources)
        if goal and step:
            action = _group_action(goal) or goal
            action = re.sub(r"\s+together$", "", action, flags=re.I)
            return "A: " + action + "\nB: " + step.removeprefix("to ")
    return latest


def _group_action(goal):
    joint = _JOINT.search(goal)
    if joint:
        phrase = re.search(r"\bto ([\w -]{1,60}?\btogether\b[\w -]{0,50})$",
                           goal[joint.start():], re.I)
        if phrase:
            return phrase[1]
    return ""


def alternative_input(context, latest, sources):
    """Keep the original turns intact for chat and citation checks."""
    latest = strip_history_age_prefix(latest)
    if _SHIFT.search(unquoted_text(latest)):
        sources = sources[-1:]
    else:
        sources = sources[-2:]
    if len(sources) == 2 and isinstance(sources[0], str):
        previous = strip_history_age_prefix(sources[0])
        if (aim := focus_on_aim(previous)) != previous:
            context = list(context)
            for i in reversed(range(len(context))):
                if context[i]["role"] == "user":
                    context[i] = {**context[i], "content": sources[0].removesuffix(previous) + aim}
                    break
    if (revision := _REPLACE.match(latest)) and not any(
        p.search(revision[0]) for p in (_REFUSAL, _BAN, _LIMIT)
    ):
        # A retracted wish cannot validate an answer. Earlier limits still apply.
        latest = latest[revision.end():]
        contract = alternative_contract([*sources[:-1], latest])
        if (contract == _CONTRIBUTION_CONTRACT and re.search(r"\bwritten\b", latest, re.I)
                and _REFUSAL.search(latest)):
            contract = (
                'Return {"quote":"exact wording of their new priority",'
                '"reply":"one simple sentence offering an optional way to contribute '
                'independently, if feasible"}. Respect the refusal. If it blocks '
                'the new goal too, say why. No pressure, new commitments, disclosure '
                'of identities or assumptions about consent. No tags.'
            )
        prompt = _joint_input("Revised priority: " + latest, contract, [*sources[:-1], latest])
        if contract == _JOINT_CONTRACT:
            context = []
        return context, prompt, [latest], contract
    contract = alternative_contract(sources)
    if contract == _JOINT_CONTRACT:
        context = []
    return context, _joint_input(focus_on_aim(latest), contract, sources), sources, contract


def alternative_contract(sources):
    evidence = " ".join(unquoted_text(s) for s in sources if isinstance(s, str))
    current = unquoted_text(sources[-1]) if sources else ""
    if _REFUSAL.search(evidence):
        # The aim and the refusal can arrive on separate turns. A replacement
        # aim in the current turn takes precedence over the earlier one.
        priority = current if _AIM.search(current) else evidence
        if _JOINT.search(priority):
            if (not _refused_step(sources) or
                    (_group_action(_joint_goal(sources)) and not _BAN.search(evidence))):
                return _JOINT_CONTRACT
            return (
                'Return {"quote":"exact words requiring the full group",'
                '"blocked":true or false,"reply":"only if feasible, how can everyone '
                'take part without the declined activity?"}. Mark blocked if the '
                'exact aim requires anyone to do what they declined. A substitute '
                'or partial group fails. No pressure or workarounds. No tags.'
            )
        if _COLLECTIVE.search(priority) and not _BAN.search(evidence):
            return _CONTRIBUTION_CONTRACT
        return (
            'Return {"quote":"exact wording of their latest priority alone",'
            '"loss":"say briefly what is impossible given who declined and why",'
            '"reply":"one suggestion that works after those who declined have left",'
            '"missing":"null if it keeps their priority, otherwise copy the missing '
            'part from quote"}. Keep those who declined absent from every step. '
            'Use work on its own with permission or invite optional contributions '
            'in another form. No tags.'
        )
    if _BAN.search(evidence):
        if (_COLLECTIVE.search(evidence) and not _JOINT.search(evidence)
                and re.search(r"\b(?:in|on) the [\w-]+", evidence, re.I)
                and not _LOCATE.search(evidence)):
            return _ORIGINALS_CONTRACT
        if _LOCATE.search(evidence):
            return (
                'Return {"quote":"exact words from their latest priority",'
                '"reference":"a stable position within the work or sequence",'
                '"reply":"one short sentence saying what to write down for each entry '
                'so they can find it days later"}. Keep each item paired with its '
                'position on paper. A count alone loses the locations. Respect the ban '
                'across all devices. No tags.'
            )
        if re.search(r"\b(?:the exact|identical|perfect replica|word for word)\b", evidence, re.I):
            return (
                'Return {"quote":"exact wording of their latest priority alone",'
                '"lost":"what quality cannot be reproduced from memory?",'
                '"reply":"one sentence explaining which specific detail a reminder '
                'cannot reproduce exactly"}. Use simple words. A memory is approximate. '
                'Respect the ban across all devices. '
                'No workarounds or tags.'
            )
        return (
            'Return {"quote":"copy exact words from their latest priority",'
            '"loss":"tell them in one sentence what cannot be saved and why",'
            '"reply":"one practical idea that needs no devices, with permission",'
            '"missing":"copy ONLY words from the quote that the suggestion fails to '
            'deliver, or null"}. First consider keeping original materials with '
            'permission. Respect the ban across all devices. No tags.'
        )
    if _LIMIT.search(evidence) and any(
        _MEANS.match(strip_history_age_prefix(s)) for s in sources if isinstance(s, str)
    ):
        return (
            'Return {"quote":"copy the exact priority",'
            '"reply":"one simple idea to get that result through a different activity"}. '
            'Leave out the original activity completely. Use what is available. No tags.'
        )
    if _LIMIT.search(current) and re.match(r"(?:I|we) (?:wanted|planned|hoped) .+? but ",
                                           current, re.I):
        return (
            'Return {"quote":"the original aim in their own words",'
            '"reply":"a question about which part matters most if unclear, otherwise '
            'one conditional suggestion"}. Respect the whole limit, even for a small '
            'substitute. Do not invent a purpose, resources or permission. No tags.'
        )
    return ALTERNATIVE_CONTRACT


def ungrounded_limit(result, sources):
    """Avoid a second unconstrained suggestion after a failed reading of a hard limit."""
    if not any(p.search(unquoted_text(s)) for s in sources if isinstance(s, str)
               for p in (_BAN, _REFUSAL)):
        return False
    quote = result.get("quote") if isinstance(result, dict) else None
    return not (isinstance(quote, str) and 3 <= len(quote.strip()) <= 300
                and any(isinstance(s, str) and quote.strip() in s for s in sources))


def alternative_reply(result, contract=None, *, sources=()):
    """A lost feature of the method need not be a loss of the stated aim."""
    quote, missing = result.get("quote"), result.get("missing")
    if contract in _CONTRIBUTION_CHOICES:
        # A proposed workaround can put a person back in the very activity
        # they declined. Keep the model's choice separate from participation.
        if result.get("route") == "originals":
            item = re.search(r"\b(?:on|in) (the [\w-]+(?: [\w-]+){0,3})$", quote or "")
            if item:
                return f"Could you ask permission to keep {item[1]}?"
            return "If there's original work to keep, could you ask permission to keep it?"
        if contract == _CONTRIBUTION_CONTRACT and result.get("route") == "writing":
            return "Could anyone who wants to contribute send you a private note instead?"
        return "I'm not sure how to include everyone's contribution on those terms."
    if contract == _JOINT_CONTRACT:
        step = _refused_step(sources)
        if not step:
            return "Which part did they say no to?"
        if not (isinstance(quote, str) and _JOINT.search(quote)):
            return "Which part needs everyone together?"
        action = _group_action(quote)
        if action and re.match(re.escape(step) + r"(?:\s+together\b|$)", "to " + action, re.I):
            return f"If they've said no, you can't {action} as a full group."
        if result.get("blocked") is False and action:
            return f"You could still {action} if everyone's up for it."
        if result.get("blocked") is not True:
            return "Which part did they say no to?"
    if result.get("blocked") is True and isinstance(quote, str) and _JOINT.search(quote):
        return "Some people said no, so we can't do that with everyone. I'd leave it there."
    if isinstance(quote, str) and isinstance(missing, str):
        part = missing.strip(" .!?").casefold()
        if len(part) >= 3 and re.search(r"(?<!\w)" + re.escape(part) + r"(?!\w)", quote.casefold()):
            return result.get("loss")
    return result.get("reply")


def alternative_guidance(text: str, previous: str = "") -> str:
    """Use the existing reply slot. Do not copy dialogue into instructions or choose a plan."""
    if not text or not _ASK.search(text):
        return ""
    current = unquoted_text(text)
    if (not _ASK.search(current) or _DECLINE.search(current)
            or explicit_reply_mode(current, vent_counts_as_listening=True) == MODE_WITNESS):
        return ""
    prior = unquoted_text(previous) if previous and not _SHIFT.search(current) else ""
    if not (_AIM.search(current) or _AIM.search(prior)):
        return ""
    if not (any(p.search(s) for s in (current, prior) for p in (_LIMIT, _BAN, _REFUSAL))
            or re.search(r"\b(?:instead|another way|change anything)\b", current, re.I)):
        return ""
    return ALTERNATIVE_GUIDANCE
