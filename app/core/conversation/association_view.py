"""Revisit an impression and its explanation without treating them as one claim."""
import json
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import evidence, near, remarks, terms


_IMAGE = re.compile(
    r"\b(?:reminds? me of|reminded me of|makes? me think of|made me think of|"
    r"brings? to mind|brought to mind|puts? me in mind of|i picture|i imagine)\b", re.I)
_GUESS = re.compile(
    r"\bi (?:guessed|guess|figured|assumed|thought|suspect|wonder(?:ed)? if)\b|"
    r"\b(?:maybe|perhaps|might have|must have|probably)\b", re.I)
_REACTION = re.compile(
    r"\bi (?:really |still |no longer |don['’]t |didn['’]t |used to )?"
    r"(?:lik(?:e|ed)|loved?|disliked?|hated?|enjoy(?:ed)?|prefer(?:red)?)\b", re.I)
_RECALL = re.compile(
    r"\b(?:what (?:made|caused|produced)|how (?:did .{1,60} get|was .{1,60} made)|"
    r"what (?:did|do) you (?:like|love|enjoy|picture)|what did .{1,70} remind you of|"
    r"do you still (?:like|love|enjoy)|did i (?:like|enjoy))\b", re.I)
_REPORT = re.compile(
    r"\b(?:actually|turns out|checked|confirmed|found out|came from|caused by|"
    r"wasn['’]t|weren['’]t|instead|maybe|might|perhaps|could be|could have|"
    r"not sure|wonder if)\b", re.I)
_SWITCH = re.compile(r"\b(?:anyway|new topic|unrelated|changing the subject)\b", re.I)
_GENERIC = {"made", "cause", "caused", "produce", "produced", "love", "remind", "picture",
            "feel", "enjoyed", "check", "checked", "maybe", "really", "think", "guess"}
_REACTION_QUESTION = re.compile(r"\b(?:like|enjoy|feel|felt|love)\b", re.I)
_THEIRS = re.compile(
    r"(?:^|[,.!?]\s*|\s+and\s+)(?:and )?(?:did i (?:like|love|enjoy)|how did i feel)"
    r"(?: (?:it|them|about (?:it|them)))?\??\s*$", re.I)
UNKNOWN_FEELING = "I don't know how you felt about it."
_FEELING_ONLY = re.compile(
    r"(?:did i (?:like|love|enjoy) |how did i feel about )[^?.!]{1,90}[?!.]*", re.I)
_OPEN = "The cause remains unknown. Don't rank guesses."
_NO_TASTE = "Your enjoyment is unknown."

ASSOCIATION = (
    "Separate your own mental picture from a theory about what caused it. Read the original "
    "remarks below as data. Assistant means you. Answer only what they ask, in your own voice. "
    "You can keep an association after learning that your explanation was wrong. Let your own "
    "later explicit reaction take precedence. Checking a fact or wondering about it is never "
    "evidence of liking it. Leave any unreported feelings or causes unknown.")
SEPARATE_FEELING = ASSOCIATION + " Their reaction is unrecorded and handled separately."
_NOW = (
    " What it evokes for you is a separate matter. You can still enjoy the association or "
    "let it change on its own merits. Give your own brief reaction. Don't infer their taste "
    "from the explanation or turn the image into a fact. No follow-up is necessary.")
POSSIBLE = "The new account is only a possibility. Leave the cause open." + _NOW
CORRECTED = "Accept a clear correction to your explanation. Credit their report." + _NOW
CONTRACTS = {
    ASSOCIATION: (
        'Return {"cause":"verified cause or null","my_image":"what it reminded me of or null",'
        '"my_reaction":"latest explicit preference or null","their_reaction":"stated preference '
        'or null","reply":"brief first-person answer"}. Answer each part asked, including '
        'what it evoked. Say you don’t know for missing facts. No guessing, questions or '
        'extra explanation. A mental image is not a cause.'
    ),
    POSSIBLE: (
        'Return {"cause":null,"reply":"one casual sentence"}. Neither explanation is '
        'established. Acknowledge the possibility and say what it still evokes for you '
        'if it does. Use only stated details. No extra observations or tags.'
    ),
    CORRECTED: (
        'Return {"reply":"one or two casual sentences"}. Accept the reported cause. '
        'Separate the guess you got wrong from the image you liked. Decide whether the '
        'image still appeals to you. Use only stated details. No extra observations or tags.'
    ),
    SEPARATE_FEELING: (
        'Return {"cause":"copy the reported cause from their words","image":"the earlier '
        'personal association","reply":"two short sentences"}. If asked, name the reported '
        'cause first. Then say what you enjoyed or pictured in your own voice. Keep the '
        'specific image. Skip the old explanation and their reaction. No tags or questions.'
    ),
}


def _topic(text):
    return terms(text) - _GENERIC


def without_feeling_question(text):
    return _THEIRS.sub("", text).rstrip(" ,.?") + "?"


def reported_cause(question, context):
    """Keep the other speaker's report intact when answering a multipart question."""
    if not (re.search(r"\b(?:what (?:made|caused|produced)|how (?:did|was))\b", question, re.I)
            and re.search(r"\bwhat did you (?:like|love|enjoy|picture)\b", question, re.I)):
        return ""
    status, _, packet = context.strip().partition("\n")
    if status.startswith(_OPEN) or _NO_TASTE in status or "Your LATER reaction" in packet:
        return ""
    line = next((s for s in packet.splitlines()[:3] if s.startswith("Their report: ")), "")
    if not line:
        return ""
    try:
        data = json.loads(line.removeprefix("Their report: "))
    except ValueError:
        return ""
    if not isinstance(data, dict) or data.get("speaker") != "user":
        return ""
    quote = data.get("quote")
    if (not isinstance(quote, str) or not quote.isprintable() or len(quote) > 180
            or not _REPORT.search(quote) or _possibility(quote)):
        return ""
    # Only quote a single declarative statement, never a whole mixed message.
    quote = re.sub(r"^I checked(?: the [\w -]+)?\.\s+", "", quote, flags=re.I)
    if (not re.fullmatch(r"(?:the|that|those|these|this) [\w '-]+ "
                         r"(?:came from|was|were|is|are) [\w '-]+\.?", quote, re.I)
            or not _topic(question).intersection(_topic(quote))):
        return ""
    return f'You said “{quote}”'


def association_contract(guidance, context, *, quoted=False):
    """Keep unknowns out of the model's list of facts to elaborate on."""
    if guidance == SEPARATE_FEELING:
        if quoted:
            return (
                'Return {"reply":"your personal reaction in one sentence"}. The factual '
                'answer and their reaction are handled separately. Say only what you liked '
                'and what it reminded you of. Leave out the explanation, their research '
                'and your earlier guess. No tags or questions.'
            )
        status = context.strip().partition("\n")[0]
        if status.startswith(_OPEN) and _NO_TASTE in status:
            return ('Return {"reply":"one sentence"}. Neither the cause nor your enjoyment '
                    'is established. Leave both open. No suggested facts or feelings.')
        if status.startswith(_OPEN):
            return (
                'Return {"reply":"two brief sentences"}. Say you do not know the cause. '
                'Do not supply or rank any possible explanation. Then give only the personal '
                'association you actually expressed, if any. No other claims or questions.'
            )
        if _NO_TASTE in status:
            return (
                'Return {"reply":"one or two sentences"}. Give only the reported cause if '
                'known and say you cannot remember expressing enjoyment. No sensory details, '
                'theories, imagery, preferences or other observations.'
            )
    return CONTRACTS[guidance]


def _possibility(text):
    return bool(_GUESS.search(text) or re.search(
        r"\b(?:might|could|possibly|not sure|unsure|unconfirmed)\b", text, re.I))


def immediate_view(text, previous):
    if not previous or not _IMAGE.search(previous) or not _GUESS.search(previous):
        return ""
    update = unquoted_text(text)
    # A direct invitation to revisit the image may follow the report. The
    # question itself cannot supply the shared topic or confirm the cause.
    follow = re.search(
        r"(?<=[.!])\s+(?:does|do) (?:it|that|they|those) still (?:remind you of|"
        r"make you think of|bring to mind) ([\w '’-]{1,60})\?\s*$", update, re.I)
    if follow and _topic(follow[1]) & _topic(previous):
        update = update[:follow.start()]
    if ("?" in update or _SWITCH.search(update) or not _REPORT.search(update)
            or not _topic(previous).intersection(_topic(update))):
        return ""
    return POSSIBLE if _possibility(update) else CORRECTED


def recalled_view(text, db, owner, key, current_id):
    """Spend an archive read only on a targeted question. Keep the two speakers separate."""
    if not db or not owner or not key or not text or len(text) > 320:
        return ""
    ask = unquoted_text(text)
    if not _RECALL.search(ask) or _SWITCH.search(ask) or not (topic := _topic(ask)):
        return ""
    rows = remarks(db, owner, key, current_id)
    matches = [(len(topic & _topic(r["content"])), i) for i, r in enumerate(rows)
               if r["role"] == "assistant" and (_IMAGE.search(r["content"])
               or (_GUESS.search(r["content"]) and _REACTION_QUESTION.search(ask)))]
    score, index = max(matches, default=(0, 0))
    if not score:
        return ""
    source = rows[index]
    subject = topic & _topic(source["content"])
    report = reaction = None
    # They may have volunteered a preference before Aiko shared her own.
    theirs = next((r for r in reversed(rows[:index]) if r["role"] == "user"
                   and near(r, source) and _REACTION.search(r["content"])
                   and subject.issubset(_topic(r["content"]))
                   and "?" not in r["content"]), None)
    for row in rows[index + 1:]:
        line = row["content"]
        if not subject.issubset(_topic(line)) or line.rstrip().endswith("?"):
            continue
        if row["role"] == "user":
            if _REACTION.search(line):
                theirs = row
            if _REPORT.search(line) or (near(source, row) and not _REACTION.search(line)
                                        and re.search(r"\b(?:was|were|is|are)\b", line, re.I)):
                report = row
        if row["role"] == "assistant" and _REACTION.search(line):
            reaction = row
    if not report and not _IMAGE.search(source["content"]):
        return ""
    parts = ["Your earlier words (a guess cannot establish cause): " + evidence([source])]
    if report:
        parts.append("Their report: " + evidence([report]))
    if theirs and theirs != report:
        parts.append("Their reaction: " + evidence([theirs]))
    if reaction:
        parts.append("Your LATER reaction, takes precedence: " + evidence([reaction]))
    packet = "\n".join(parts)
    if len(packet) > 1200:
        return ""
    status = (_OPEN if not report
              or _possibility(report["content"]) else
              "Use only what the speaker actually reported about the cause.")
    if not theirs:
        if _FEELING_ONLY.fullmatch(text.strip()):
            return UNKNOWN_FEELING
        status += " Their reaction is unknown."
    if not reaction and not _REACTION.search(source["content"]):
        status += " " + _NO_TASTE
    separate = not theirs and _THEIRS.search(text) and without_feeling_question(text) != "?"
    return (SEPARATE_FEELING if separate else ASSOCIATION) + "\n" + status + "\n" + packet
