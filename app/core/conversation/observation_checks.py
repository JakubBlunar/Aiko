"""Interpret a measurement in light of an explicitly stated disturbance."""
import re

from app.core.conversation import trial_comparison

GUIDE = (
    "Use the observation that changes the situation least. Compare the state they wanted "
    "to check with the state actually measured. A quiet reading after a change that could "
    "silence the symptom cannot settle whether it was there beforehand. A clean reading "
    "without interference is evidence for that sample only. Use their actual method. Do "
    "not supply a diagnosis or introduce a new experiment if they just want the result."
)
_CHECK = re.compile(
    r"\b(?:how (?:do|would|could|should|can) (?:you|I|we) (?:check|tell|measure|test|find out)|"
    r"what (?:would|could|should|can) (?:you|I|we) (?:check|try|measure|test))\b", re.I,
)
_CHANGE = re.compile(
    r"(?:^|(?<=[.!?] ))([a-z]+ing [\w '’-]{2,43}) (?:mutes|disables|silences|stops|changes|resets|"
    r"releases|clears|disturbs|removes|blocks|hides|lets|alters|erases|activates|"
    r"enables|turns (?:on|off)|switches (?:on|off)) [\w '’-]{2,50}\.",
    re.I,
)
_REPORT = re.compile(
    r"\bwhat (?:can (?:we|I|you) (?:tell|conclude|infer)|"
    r"does (?:that|this|it) (?:tell|mean|show|suggest|prove))\b", re.I,
)


def observation_guidance(text, previous):
    if trial_comparison.interaction_contract(text, previous):
        return trial_comparison.GUIDE
    return GUIDE if observation_contract(text, previous) else ""


def _overlap(text, previous):
    def terms(line):
        return set(re.findall(r"\b[a-z]{4,}\b", line.lower())) - {
            "what", "that", "there", "before", "after", "this", "does", "they", "just",
            "would", "could", "should", "have", "when", "which", "with", "without", "from",
            "checking", "checked", "tell", "check", "test", "whether", "still", "about",
        }
    return terms(text) & terms(previous)


def observation_contract(text, previous=""):
    """Use one stated effect, never the assistant's proposed method as a report."""
    if not text or not text.endswith("?") or text.count("?") != 1:
        return ""
    if (previous and len(previous) < 280 and re.search(
            r"\b(?:maybe|perhaps|could be|might be)\b[^.!?]+\bor\b[^.!?]+[.?]$",
            previous, re.I) and re.search(
                r"(?:^|[.!] )what(?:['’]s| is) (?:one thing (?:I|we) (?:can|could) check|"
                r"still worth checking|one (?:check|test) (?:we|I) could do)\?$", text, re.I)):
        return ('Return {"quote":"copy a few words from the question","reply":"one check"}. '
                "Consider their two possibilities. Suggest comparing one measurable thing "
                "before and after that isn't already known. Give only the comparison. "
                "Stop before interpreting any hypothetical result.")
    choose = _CHECK.search(text)
    if not choose and not (_REPORT.search(text) and _CHECK.search(previous or "")
                           and re.search(r"\b(?:I|we)\b", text, re.I)):
        return ""
    source = text if choose else previous
    if (choose and previous and not _CHANGE.search(text)
            and _CHANGE.fullmatch(previous.strip())
            and re.search(r"\bbefore \w+ing\b", text, re.I)
            and _overlap(text, previous)):
        # A separate observation method can arrive on the next turn. Require
        # the same interfering action and an explicit reference to the prior state.
        action = previous.split()[0].casefold()
        if re.search(r"\bbefore " + re.escape(action) + r"\b", text, re.I):
            source = previous.strip() + " " + text
    if not choose and not _overlap(text, previous):
        return ""
    facts = list(_CHANGE.finditer(source))
    if len(facts) != 1 or len(facts[0].group()) > 85:
        return ""
    fact, action = facts[0].group(), facts[0][1]
    if choose:
        # An alternative introduced after the interfering method may be
        # the only available way to observe the original state.
        alternative = source[facts[0].end():].strip().split(". ")[0]
        if (len(alternative) <= 90 and ". " in source[facts[0].end():]
                and not re.search(r"\b(?:not|cannot|can't|never|unless|if|after|once|by)\b",
                                  alternative, re.I) and re.fullmatch(
                r"I can (?:also )?(?:see|read|hear|watch|view|observe) [\w '’-]+",
                alternative, re.I) and not _overlap(alternative, action)):
            return (
                'Return {"quote":"copy the alternative","reply":"one suggestion"}. '
                "Avoid " + action.lower() + ". Suggest just this instead: "
                + alternative + ". No other actions, results or assumptions."
            )
        return (
            'Return {"quote":"a short verbatim excerpt from their latest message",'
            '"reply":"your answer in 1-2 short sentences"}. Respect the stated interference: '
            + fact + " If no way to observe it beforehand is given, say so plainly. "
            "No invented tools or follow-up actions."
        )
    method, _, reading = text.partition(".")
    if len(method) > 85 or not reading or not _overlap(method, previous):
        return ""
    if (re.search(r"\b(?:only|without)\b", method, re.I)
            and not _overlap(method.lower().split(" without ")[0], action)
            and _overlap(method, previous.replace(fact, ""))):
        # The report highlights an alternative. Don't infer that the suggested
        # disruptive step also happened merely because it was discussed.
        return (
            'Return {"quote":"copy a few words verbatim from the actual check",'
            '"reply":"one sentence about this reading"}. Actual check: ' + method + ". "
            "They used the alternative alone. Give just the measured result for that "
            "sample. No extra actions, mechanisms or diagnosis."
        )
    return (
        'Given fact: ' + fact + ' Return {"quote":"copy their actual check",'
        '"interference":"did they do that?","reply":"one sentence"}. If so, the '
        'reading came AFTER that change. Explain why the prior state stays unknown. '
        'Otherwise state only the observation. No diagnosis.'
    )
