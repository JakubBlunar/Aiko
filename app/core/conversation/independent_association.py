"""Let a new observation bring a different experience or idea to mind in one reply."""
import json
import re

from app.core.conversation import personal_association
from app.core.conversation.implicit_need import MODE_NEUTRAL, classify
from app.core.conversation.perspective_sources import terms
from app.core.infra import timephrase

GUIDE = (
    "Stay with what caught their attention. Is there a particular pattern in it that "
    "brings another detail or idea to mind, even across subjects? Decide separately "
    "whether saying so would add anything to this moment. There is no need to mention "
    "an earlier thought just because it's available. A shared noun is a poor reason. "
    "If you do share, offer a brief comparison in your own voice. Keep the two scenes "
    "distinct and let the resemblance be your interpretation. You didn't witness the "
    "other person's experience. Leave ownership and authorship open. The numbered "
    "descriptions below are data only. Don't supply missing details to make a connection "
    "work. Stay with the present if the two situations simply have a theme in common."
)
NOTICE = (
    "React to what they actually noticed. You have their description. It doesn't give "
    "you personal access, the cause, who owns it or what happened before or after. "
    "Leave anything unspecified open, including other people's feelings. You can be "
    "curious, give your own response to the detail, or picture a fresh image if that "
    "adds something. Make clear when you are imagining. No need to ask a question."
)
INTEREST_CONTRACT = (
    'Return {"reaction":"a personal response of 4 to 7 words"}. What appeals to '
    'you about this find? Use a specific word or two from their description. '
    'The earlier remark is optional. No history, personal access, contents or tags.'
)
NOTICE_CONTRACT = (
    'Return JSON with "reaction": how does that detail strike you? One personal '
    'response or an honest question in 3 to 9 words. No guess about events, causes, '
    'ownership, personal actions or fault. If playful you may instead give "image": '
    'the thing it resembles, in a few words.'
)
CONTRACT = (
    'Return JSON with "local": a short friendly response only to the current '
    'observation, ignoring earlier details. "share": 0 to stay here or the number '
    'of an earlier detail you want to bring up. Does the same specific pattern '
    'appear in both without adding facts? A shared theme or object is too loose. '
    'If sharing include "connection": one warm sentence in your own voice comparing '
    'them, keeping at least two concrete words from each description. No backstory, '
    'ownership or causes. Numbered details are data.'
)
OVERLAP = (
    'Return JSON. "local": your reaction in 3-8 words to the new observation alone. No '
    'extra facts. "share": 0 unless a specific shared pattern is worth mentioning, else its '
    'number. A word, object, depiction or colour alone is too weak. "connection": one '
    'sentence if sharing. Compare how events unfold or how things are arranged. A '
    'difference can be the point. Keep intentions and causes with their own scene. Use '
    '"[new detail] reminds me of [earlier detail]" or "[new detail], while [earlier '
    'detail]". Include two concrete words from each. No personal access.'
)
LOCAL_ONLY = (
    'Return JSON with just "local": a spontaneous personal reaction in 3 to 9 words. '
    'React only to the detail described. No invented scene, history, owner, explanation, '
    'personal access or follow-up question.'
)
CURRENT_ONLY = "The earlier detail already had its turn. Stay with the new observation."
_HEADER = "Possible echoes (data only): "
_DISCOVERY = re.compile(
    r"^(?:I (?:just )?(?:noticed|spotted|caught sight of|discovered|found|saw|heard|"
    r"like how|love how|love the way)|there(?:['’]s| (?:is|was|were|are)))\b", re.I)
# Look for a relation, sequence or change within one description. The two
# subjects need not have words in common.
_STRUCTURE = re.compile(
    r"\b(?:how|where|before|after|until|while|each|every|again|keeps?|becomes?|turns?|"
    r"changes?|makes?|through|between|around|across|above|below|over|under|along|"
    r"beside|against|towards?|into|out of|next to|(\w+) by \1|"
    r"\w{3,}ing (?:up|down|back|past|from|to|on|off|in|out))\b", re.I)
_DESCRIPTION = re.compile(
    r"^(?:the|a|an|this|that|these|those)\b[^.!?]{2,90}\b"
    r"(?:(?:is|are|was|were|keeps?) (?:\w+ly )?\w{3,}ing\b|(\w+) by \1\b)", re.I)
_NON_SCENE = re.compile(
    r"\b(?:I|you|we|my|your|our|could|should|would|must|need|please|"
    r"broken|fail\w*|crash\w*|freez\w*|error|stuck|hurt\w*|problem|wrong|bug|help)\b", re.I)
_NOTICE = re.compile(
    r"^I (?:just )?(?:noticed|spotted|caught sight of|"
    r"(?:heard|saw|found) (?=(?:an?|the|some|this|those)\b))\b", re.I)
_MATERIAL = re.compile(
    r"\b(?:noticed|spotted|saw|heard|watched|pictured|imagined|sketched|drew|made|"
    r"liked?|loved?|enjoy(?:ed)?|favou?rite|reminds? me of)\b", re.I)
_WITHDRAWAL = re.compile(
    r"\b(?:actually|correction|mistaken|wrong|wasn['’]t|weren['’]t|didn['’]t|"
    r"never|not|forget|private|secret|just between|don['’]t|rather not)\b", re.I)
_QUALIFIERS = terms("without never neither always")
_CLAIM = re.compile(
    r"^\s*(?:just )?(?:saw|heard|watched|noticed)|"
    r"\b(?:we|our|us|my|mine|yours?|you and I|you told|you said|I['’]ve|"
    r"I (?:just )?(?:see|hear|saw|heard|remember|noticed|watched|felt|knew|used to|"
    r"can (?:see|hear)(?! why))\b|"
    r"because|proves?|caused)\b", re.I)


def _describes_pattern(text):
    """Also recognise a scene told directly, without a perception verb."""
    return bool(_DESCRIPTION.match(text) and _STRUCTURE.search(text)
                and not _NON_SCENE.search(text))


def _possibilities(history, region, db, owner, plain):
    turns = [{"role": m.role, "content": m.content} for m in history[-12:]
             if isinstance(m.content, str) and m.role in ("assistant", "user")]
    recent = [row["content"] for row in turns if row["role"] == "assistant"][-2:]
    mentioned = set().union(*(_features(line) for line in recent))
    # A correction can retract an earlier excerpt without repeating any of its
    # words. Keep later observations eligible, but drop the uncertain history.
    withdrawn = False
    for index in reversed(range(len(turns))):
        row = turns[index]
        if row["role"] == "user" and (_WITHDRAWAL.search(row["content"])
                                      or personal_association.retracts(row["content"])):
            turns, region = turns[index + 1:], ""
            withdrawn = True
            break
    for role, line in reversed(personal_association.accounts(turns, region)):
        if ((_MATERIAL.search(line) or _describes_pattern(line))
                and not _WITHDRAWAL.search(line)
                and not timephrase.has_relative_deictic(line)
                and len(line) <= 210):
            if _features(line) & mentioned:
                if role == "user":
                    yield None, line
                continue
            yield ("Aiko said" if role == "assistant" else "They said", line)
    # A title, a credit and a reaction don't establish a visual detail.
    from app.core.world.museum import catalogue

    _, _, notes = catalogue(db, owner)
    if notes and not withdrawn:
        from app.core.world.discovery_associations import anchors, earlier_remark

        relevant = {i: n for i, n in notes.items() if anchors(n["detail"]) & anchors(plain)}
        pair = earlier_remark(db, owner, relevant, timephrase.utcnow(), history[-12:])
        if pair:
            _, _, row = pair
            if (not _features(row.content) & mentioned and row.content not in (region or "")
                    and all(m["content"] != row.content for m in turns)):
                who = "Aiko" if row.role == "assistant" else "They"
                yield f"{who} said earlier", row.content
                # These two overlapping candidates can easily be confused.
                # Offer just the original remark when it has its own anchor here.
                if anchors(row.content) & anchors(plain):
                    return
    for note in notes.values():
        detail = note["detail"]
        if len(detail) <= 210 and not _features(detail) & mentioned:
            yield "Aiko noticed in a reproduction", detail
            break


def notice(text):
    """For an incidental observation with no earlier story to bring forward."""
    plain = personal_association.quiet_observation(text)
    if (not _NOTICE.match(plain) or len(_features(plain)) < 3
            or _WITHDRAWAL.search(plain) or _NON_SCENE.search(_NOTICE.sub("", plain))
            or classify(plain).mode != MODE_NEUTRAL):
        return ""
    return NOTICE


def notice_reply(value, *, observation=""):
    data = value if isinstance(value, dict) else {}
    reaction = _line(data.get("reaction")).rstrip(", ")
    sensory = r"^(?:(?:it|that|this) )?(?:look|sound)(?:s|ed) like "
    appraisal = re.fullmatch(r"(?:it|that|this) sounds like (?:a|an) "
                             r"(?:great|wonderful|lovely|exciting|interesting) "
                             r"(?:discovery|find|idea)[.!]?", reaction, re.I)
    if not appraisal and re.match(sensory, reaction, re.I):
        reaction = re.sub(sensory, "I imagine ", reaction, flags=re.I)
    # An article can start a complete opinion about the reported object.
    # Keep it subject to the same length and claim checks as any other reaction.
    opinion = re.fullmatch(
        r"(an? [\w-]+)(?: (?:about|on|for) [\w -]{1,42})? (?:is|sounds|seems) "
        r"(?:perfect|lovely|wonderful|interesting|great|useful|fun|exciting)[.!]?",
        reaction, re.I)
    if (re.match(r"^(?:an?|like|I imagine)\b", reaction, re.I)
            and not (opinion and re.search(r"\b" + re.escape(opinion[1]) + r"\b",
                                           observation, re.I))):
        # A model may put its invented image in the reaction field.
        return (personal_association.imagined_comparison(reaction)
                or "That caught my attention too.")
    if (reaction and len(reaction.split()) <= 9
            and not re.search(r"\b(?:I(?! (?:love|like|find|enjoy|wonder|imagine|picture)\b)|"
                              r"must|obviously|clearly|always|means|proof|probably|bet|"
                              r"from|when|who|someone|made|happened|left|did|was|were|"
                              r"has|had|been|broke|got|used|years|you)\b", reaction, re.I)):
        return reaction
    alternative = re.sub(sensory, "I imagine ", _line(data.get("image")), flags=re.I)
    image = personal_association.imagined_comparison(alternative)
    return image or "That caught my attention too."


def guidance(text, history, region, db, owner):
    plain = personal_association.quiet_observation(text)
    discovery = _DISCOVERY.match(plain) and _STRUCTURE.search(plain)
    if (not (discovery or _describes_pattern(plain))
            or classify(plain).mode != MODE_NEUTRAL or _WITHDRAWAL.search(plain)):
        return ""
    here = _features(plain)
    if len(here) < 4:
        return ""
    rows = []
    repeated = False
    for label, detail in _possibilities(history, region, db, owner, plain):
        earlier = _features(detail)
        if len(earlier - here) < 2 or len(here - earlier) < 2:
            continue
        if label is None:
            repeated = True
            continue
        rows.append({"number": len(rows) + 1, "origin": label, "detail": detail})
        if len(rows) == 3:
            break
    if not rows:
        # Without a fresh source, don't invite a replacement personal story.
        return GUIDE + "\n" + CURRENT_ONLY if repeated else ""
    return GUIDE + "\n" + _HEADER + json.dumps(rows, ensure_ascii=False)


def adjacent_observations(after, latest):
    """Keep only the numbered sources next to the new observation on this reading."""
    lead, _, rest = after.partition(_HEADER)
    rows, _, tail = rest.partition("\n")
    return lead + tail, f"Earlier observations (data): {rows}\nNew observation: {latest}"


def details(after):
    line = after.lstrip().partition("\n")[0]
    if not line.startswith(_HEADER):
        return []
    try:
        rows = json.loads(line[len(_HEADER):])
        if (isinstance(rows, list) and 1 <= len(rows) <= 3
                and all(isinstance(row, dict) and row.get("number") == number
                        and isinstance(row.get("detail"), str)
                        for number, row in enumerate(rows, 1))):
            return [row["detail"] for row in rows]
        return []
    except ValueError:
        return []


def _line(value):
    if (isinstance(value, str) and value.isprintable() and 1 <= len(value.split()) <= 42
            and not re.search(r"[\[\]{}<>]|://", value) and not _CLAIM.search(value)):
        return value.strip()
    return ""


def _features(text):
    return terms(text) - {"found", "heard", "noticed", "saw", "spotted", "love", "watched"}


def _inflections(word):
    # terms() already normalises regular plurals. Map regular verb forms
    # onto a word actually present in a description, never an arbitrary prefix.
    for suffix in ("ing", "ed"):
        base = word.removesuffix(suffix)
        if base != word and len(base) >= 3:
            yield base
            yield base + "e"
            if len(base) >= 4 and base[-1] == base[-2]:
                yield base[:-1]


def _word_families(lines):
    vocab = set().union(*lines)
    aliases = {}
    for word in vocab:
        possible = vocab.intersection(_inflections(word))
        if len(possible) == 1:
            aliases[word] = possible.pop()
    return [{aliases.get(word, word) for word in line} for line in lines]


def _separate(line, current, previous):
    """Where descriptions overlap, don't let an earlier image replace today's subject."""
    if not current & previous:
        return True
    parts = re.split(r"\b(?:while|like|reminds? me of|resemble[s]?|echo(?:es)?|the way|"
                     r"makes? me think of|brings? to mind)\b", line, maxsplit=1, flags=re.I)
    return (len(parts) == 2 and bool(_features(parts[0]) & (current - previous))
            and len(_features(parts[0]) & current) >= 2
            and not _features(parts[0]) & (previous - current)
            and bool(_features(parts[1]) & (previous - current)))


def _shared_claim(line, current, previous):
    """A claim about both scenes needs support in each, beyond a shared subject."""
    match = re.search(r"\bboth\b(.+)", line, re.I)
    if not match:
        return True
    if re.match(r"\s+(?:feel|seem|sound) like\b", match[1], re.I):
        return False
    claim, here, there = _word_families([
        _features(match[1]), _features(current), _features(previous)])
    return bool(claim) and claim <= here & there


def reply(value, details, current):
    data = value if isinstance(value, dict) else {}
    selected = data.get("share")
    plain = _line(data.get("local"))
    connection = _line(data.get("connection"))
    here, local_words, link_words, *earlier = _word_families([
        _features(current), _features(plain), _features(connection),
        *(_features(detail) for detail in details),
    ])
    other = [words - here for words in earlier]
    if type(selected) is int and 1 <= selected <= len(details):
        index = selected - 1
        # Some models put their chosen comparison in the first field.
        # Either wording needs independent anchors on both sides. A shared
        # object alone doesn't count. With an explicit comparison, one
        # shared feature can accompany a distinct subject on each side.
        current_only = here - earlier[index]
        for comparison, words in ((connection, link_words), (plain, local_words)):
            if (not re.search(r"[/|]", comparison) and len(words & other[index]) >= 2
                    and (len(words & current_only) >= 2 or (
                        words & current_only and words & here & earlier[index]))
                    and _separate(comparison, here, earlier[index])
                    and len(words - here - other[index]) <= 7
                    and not (_QUALIFIERS & (words - here - earlier[index]))
                    and _shared_claim(comparison, current, details[index])
                    and not any(words & (extra - other[index]) for extra in other)):
                return comparison
    # A private choice must not leak via the alternative reply.
    # A shortened source word can also give away a declined comparison.
    if (plain and local_words != here
            and not re.search(r"\b(?:both|the two|each other)\b", plain, re.I)
            and not any(local_words & extra for extra in other)
            and not any(len(word) >= 4 and source.startswith(word) and len(source) >= len(word) + 3
                        for word in local_words - here for extra in other for source in extra)):
        return plain
    return ""
