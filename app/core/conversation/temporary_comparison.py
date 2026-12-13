"""A user-defined comparison for the current exchange, never a persistent alias."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.services.history_metadata import strip_history_age_prefix

_MARK = re.compile(r"\b(?:in (?:this|our|the)|stay with (?:our|the)|using (?:our|the)) "
                   r"(?:metaphor|analogy)\b", re.I)
_END = re.compile(r"\b(?:real|actual|literally|forget|drop|enough|leave|stop|anyway|"
                  r"changing the subject|new topic|worried|scared|urgent)\b", re.I)
_PAIR = re.compile(
    r"(?:^|[.,:;]\s*)(?:the |a |an )?([\w-]+(?: [\w-]+)?) "
    r"(?:stands for|represents|is|means) ((?:(?:my|our|the|a|an) )?[\w'-]+"
    r"(?: [\w'-]+){0,5})(?=[.;,]|$)", re.I)
_ASK = re.compile(r"\b(?:which (?:task|one)|what (?:does|is)|which should|"
                  r"what should|what would)\b", re.I)
_PLAIN = re.compile(r"\b(?:plain (?:answer|language)|in plain words|plainly)\b", re.I)
_GUIDE = (
    "Use the temporary metaphor only to reason about the real tasks behind it. "
    "Follow their latest mapping. Give one short answer to the question, naming "
    "the real task. Never treat the comparison as an event or perform an action."
)
PLAY = (
    "The user explicitly invites reasoning inside a passing comparison. Use the latest "
    "meaning they supplied. Follow one implication of the picture back to their actual "
    "concern. Both the scene and any movement inside it are figurative. Stay out of "
    "personal history. No tools, actions, lasting nickname, promises or tags."
)
PLAY_CONTRACT = (
    'Return {"quote":"copy the task","reply":"name that task and suggest one playful '
    'first step for it using the image"}. No tags.'
)


def play_task(latest, sources):
    current = unquoted_text(latest)
    pairs = _mapping(current, list(reversed(sources[:-1])))
    tasks = [v for k, v in pairs.items() if re.search(r"\b" + re.escape(k) + r"\b", current, re.I)]
    return tasks[0] if len(tasks) == 1 and len(tasks[0]) <= 80 else ""


def _mapping(current, prior):
    turns = [current]
    for raw in prior[:3]:
        earlier = unquoted_text(strip_history_age_prefix(raw))
        if _END.search(earlier):
            break
        if _MARK.search(earlier) or _PAIR.search(earlier):
            turns.append(earlier)
        else:
            break
        if _MARK.search(earlier):
            break
    if not any(_MARK.search(t) for t in turns):
        return {}
    mapping = {}
    for turn in reversed(turns):
        statements = " ".join(line for line in re.split(r"(?<=[.!?])\s+", turn)
                              if not line.endswith("?"))
        for match in _PAIR.finditer(statements):
            key, task = match.groups()
            revision = r"\b(?:actually|correction|instead|means|represents|stands for)\b"
            if key.casefold() in mapping and not re.search(revision, turn, re.I):
                continue
            if key.casefold() not in {"what", "which", "it", "that", "this"}:
                mapping[key.casefold()] = task
    return mapping


def figurative_evidence(text, quote, prior=()):
    """Keep the same short-lived mapping for chat and cited memory evidence."""
    marked = _MARK.search(text)
    if not marked and not _PAIR.search(text):
        return False
    active = _mapping("", prior) if not marked else {}
    if not marked and not active:
        return False
    quote = " ".join(quote.casefold().split())
    for clause in re.split(r"(?<=[.!?])\s+", " ".join(text.casefold().split())):
        if _END.search(clause):
            active = {}
            marked = False
        if quote not in clause and clause not in quote:
            continue
        mapped = re.match(r"(?:the |an? )[\w -]+ (?:is my |means |represents |stands for )",
                          clause)
        if _MARK.search(clause) or (marked and mapped):
            return True
        for pair in _PAIR.finditer(clause):
            key, task = pair.groups()
            if key not in active:
                continue
            # A repeated noun alone is weak evidence. Require an explicit
            # correspondence or reuse of one of the established meanings.
            if (re.search(r"\b(?:represents|stands for|means)\b", pair[0])
                    or task in {value.casefold() for value in active.values()}):
                return True
    return False


def recalled_comparison(text, db, session, mid):
    """Recognize a recalled swap even when the opening turn missed the search."""
    prior = []
    if not _MARK.search(text):
        if not (_PAIR.search(text) and session and mid and hasattr(db, "get_messages_before")):
            return ""
        rows = db.get_messages_before(session, before_id=mid, limit=6)
        prior = [row.content for row in reversed(rows) if row.role == "user"]
    # Label only the leading image. Leave a following literal report in its own quote.
    end = 0
    for part in re.finditer(r".+?(?:(?<=[.!?])(?=\s)|$)", text, re.S):
        if not figurative_evidence(text, part[0], prior):
            break
        end = part.end()
    return text[:end]


def comparison_ownership(text, system):
    """Match a direct ownership question to a recalled image, not its literal task."""
    if not text or " said in a temporary comparison:" not in system:
        return ""
    question = re.fullmatch(
        r"(?:did I (?:ever )?(?:say|mention|tell you) (?:that )?|do )I (?:actually )?"
        r"own (?:an? |the )?([\w-]+(?: [\w-]+)?)\s*\?", text.strip(), re.I)
    if not question:
        return ""
    item = question[1].casefold()
    for line in system.splitlines():
        if line.startswith("- ") and " said in a temporary comparison:" in line:
            quote = line.partition('comparison: "')[2].partition('"')[0]
            if any(key.casefold() == item for key, _ in _PAIR.findall(quote)):
                return item
    return ""


def literal_accounts(item, originals):
    """Apply the same distinction to raw turns still in the short conversation."""
    prior, statements = [], []
    for role, words in originals:
        if role != "user":
            continue
        for part in re.split(r"(?<=[.!?])\s+", words):
            if (re.search(r"\b" + re.escape(item) + r"\b", part, re.I)
                    and not figurative_evidence(words, part, prior)):
                statements.append(part)
        prior.insert(0, words)
    return statements


def comparison_answer(text, prior):
    if not text or not _ASK.search(text) or "?" not in text:
        return PracticalAnswer()
    current = unquoted_text(text)
    if (_END.search(current) or not _ASK.search(current)
            or not (_MARK.search(current) or _PLAIN.search(current)
                    or re.search(r"\bstand for\b", current, re.I))):
        return PracticalAnswer()
    mapping = _mapping(current, prior)
    if not mapping:
        return PracticalAnswer()
    named = [k for k in mapping if re.search(r"\b" + re.escape(k) + r"\b", current, re.I)]
    if len(named) != 1:
        return PracticalAnswer()
    key = named[0]
    target = key
    if re.search(r"\b" + re.escape(key) + r" can wait\b", current, re.I) and re.search(
        r"\bfirst\b", current, re.I
    ):
        if len(mapping) != 2:
            return PracticalAnswer()
        target, = mapping.keys() - {key}
    elif re.search(r"\bwhat (?:should|would)\b", current, re.I) and not _PLAIN.search(current):
        return PracticalAnswer(PLAY)
    elif not re.search(r"\b(?:stand for|represent|which task is that)\b", current, re.I):
        return PracticalAnswer()
    task = re.sub(r"^my ", "your ", mapping[target], flags=re.I)
    answer = task[:1].upper() + task[1:] + "."
    if not _PLAIN.search(current) and target != key:
        answer = f"The {target} first — {task}."
    return PracticalAnswer(_GUIDE, answer)
