"""A surfaced question can receive a clue without becoming a firsthand memory."""
import json
import re

from app.core.conversation.perspective_sources import terms


CLUE_GUIDANCE = (
    "They invite an association. An open question in Quiet curiosity is a possible "
    "connection. Consider whether their report contains a change that could explain "
    "the very feature in that question. A resemblance alone cannot explain anything. "
    "You may leave the link unspoken. An old question establishes neither personal "
    "participation nor a known cause. Speak briefly and leave its answer open."
)
CLUE_CONTRACT = (
    'Return {"connect":true or false,"observation":1,"feature":"copy ONE shared word",'
    '"question":"copy the old question"}. Choose false for mere resemblance or a '
    'different puzzle. Give the number of the sentence describing an observed change '
    'to that feature. Choose freely whether the clue is worth sharing.')
_INVITE = re.compile(r"\b(?:does (?:that|this|it) remind you of anything|does "
                     r"(?:anything|something) come to mind)(?: we['’]ve seen)?\?\s*$", re.I)
_QUESTION = re.compile(r"(?m)^- ([^\r\n]{2,100})\n  Possible direction: (Why [^\n?]{5,199}\?)$")
_CHANGE = re.compile(r"\b(?:stopped|started|fixed|prevented|improved|reduced|"
                     r"disappeared|steadied|became|instead|after|when I|otherwise|"
                     r"no longer|so (?:it|the|I)|worked)\b", re.I)
_UNCERTAIN = re.compile(r"\b(?:if|maybe|might|imagine|suppose|perhaps|could|would|"
                        r"still|unchanged|didn['’]t|did not)\b", re.I)


_BEFORE = re.compile(r"^(?:the|my|our) ([\w -]{2,60}) (?:was|were) [\w -]{2,40}[.!]$", re.I)
_RESULT = re.compile(
    r"^(?:I|we) (?:added|changed|swapped|adjusted|replaced|removed|moved|cleaned) "
    r"[\w -]{2,65} and (?:the|my|our) ([\w-]+(?: [\w-]+){0,2}) \w+ed \w+ly[.!]?$", re.I)


def _linked_change(text):
    """A prior state and an observed result on the same named part."""
    first, *rest = re.split(r"(?<=[.!?])\s+", text)
    if len(rest) != 1 or _UNCERTAIN.search(text) or re.search(r"\b(?:not|never)\b", text, re.I):
        return False
    before, result = _BEFORE.fullmatch(first), _RESULT.fullmatch(rest[0])
    return bool(before and result and terms(result[1]) and terms(result[1]) <= terms(before[1]))


def invited_clue(text, block):
    return bool(_INVITE.search(text or "") and _QUESTION.search(block or ""))


def clue_input(text, prompt):
    block = prompt.partition("Quiet curiosity:\n")[2].split("\n\n", 1)[0]
    questions = _QUESTION.findall(block)
    news = _INVITE.sub("", text).strip()
    observations = []
    previous = ""
    for sentence in re.split(r"(?<=[.!?])\s+", news):
        pair = previous + " " + sentence
        if previous and _linked_change(pair):
            observations.append(pair)
        elif _CHANGE.search(sentence) and not (_UNCERTAIN.search(sentence)
                                               or sentence.endswith("?")):
            observations.append(sentence)
        previous = sentence
    return questions, observations, json.dumps([q for _, q in questions], ensure_ascii=False)


def clue_reply(data, questions, observations):
    absent = "Nothing specific comes to mind."
    if not isinstance(data, dict) or data.get("connect") is not True:
        return absent
    index, feature = data.get("observation"), data.get("feature")
    if type(index) is not int or not 1 <= index <= len(observations):
        return absent
    change = observations[index - 1]
    # A descriptive match can jog a memory. Calling it a possible explanation also
    # needs a reported change, separate from the thing that merely looks familiar.
    if (not (_CHANGE.search(change) or _linked_change(change))
            or not isinstance(feature, str) or _UNCERTAIN.search(change)):
        return absent
    for subject, question in questions:
        words = terms(feature) - {"why", "where", "what", "look", "looks", "that", "there", "seem"}
        shared = (terms(change) & terms(question)) - terms(subject)
        common = shared - {"why", "where", "what", "look", "looks", "there", "seem", "change",
                   "part", "side", "thing", "different", "corner", "edge"}
        # A model sometimes copies a JSON field description. Independent overlap
        # still has to identify the feature in the particular observation it chose.
        if (question != data.get("question") or not common
                or not (words & common or len(shared) >= 2)
                or re.search(r"[\[\]<>!?]", subject)):
            continue
        if (len(subject.split()) > 7 or re.search(r"['’]s\b|\b(?:I|you|your|my|our|their|"
                                                  r"his|her|we|they|me|myself)\b", subject, re.I)):
            return "That could be a clue to the earlier question, too."
        article = "" if subject.lower().startswith(("the ", "a ", "an ")) else "the "
        return f"That could be a clue about {article}{subject}, too."
    return absent
