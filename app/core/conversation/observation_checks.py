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
    r"\b(?:how (?:would|could|should|can) (?:you|I|we) (?:check|tell|measure|test|find out)|"
    r"what (?:would|could|should|can) (?:you|I|we) (?:check|try|measure|test))\b", re.I,
)
_CHANGE = re.compile(
    r"(?:^|(?<=[.!?] ))([a-z]+ing [\w '’-]{2,43}) (?:mutes|disables|silences|stops|changes|resets|"
    r"releases|clears|disturbs|removes|blocks|hides|lets|alters|erases) [\w '’-]{2,50}\.",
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
    choose = _CHECK.search(text)
    if not choose and not (_REPORT.search(text) and _CHECK.search(previous or "")
                           and re.search(r"\b(?:I|we)\b", text, re.I)):
        return ""
    source = text if choose else previous
    if not choose and not _overlap(text, previous):
        return ""
    facts = list(_CHANGE.finditer(source))
    if len(facts) != 1 or len(facts[0].group()) > 85:
        return ""
    fact, action = facts[0].group(), facts[0][1]
    if choose:
        return (
            'Return {"quote":"a short verbatim excerpt from their latest message",'
            '"reply":"your answer in 1-2 short sentences"}. Respect the stated interference: '
            + fact + " Choose their non-interfering way to check. Explain what to observe "
            "before disturbing it."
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
            "Say just what the reading suggests at that moment, without assuming any prior "
            "state, other actions or causes."
        )
    return (
        'Given fact: ' + fact + ' Return {"quote":"copy the method actually used from the '
        'latest message","interference":"did that change happen? yes/no/unclear","reply":'
        '"one sentence explaining what the result means"}. If yes, cite that fact to '
        'explain why the original state is unknown. If no, stick to the observed sample. '
        'No new causes.'
    )
