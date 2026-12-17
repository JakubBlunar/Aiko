"""Turn-local comparison of a baseline, two individual trials and their combination."""
import json
import re

GUIDE = (
    "Distinguish a pattern in several observations from a diagnosis. Compare neither "
    "condition with each alone and both together, holding the rest fixed. If a combination "
    "is missing, consider what trying it could tell you. With all four results, check "
    "whether either condition alone already shows the problem. Keep the implications "
    "limited to the reported trials. Don't treat the last change as a cause or add "
    "mechanisms."
)

_OFF = re.compile(r"\bboth (?:[\w-]+ )?(?:off|disabled|shut|closed|inactive|absent)\b", re.I)
_ASK = re.compile(r"\b(?:try|check|test|compare) next\?$", re.I)
_ONLY = re.compile(r"\bwith (?:just|only) (?:the )?([\w-]+)\b", re.I)
_JOINED = re.compile(
    r"(?:it's|it is|it's still|the result is) ([\w-]+) (with (?:just|only) [\w-]+) "
    r"and ([\w-]+) (with (?:just|only) [\w-]+)\.", re.I,
)
_BOTH = re.compile(r"with (?:both (?:[\w-]+ )?(?:on|open|enabled|active)|"
                   r"(?:both )?([\w-]+) and ([\w-]+) (?:together|on|open|enabled|active))\b", re.I)


_FOUR = re.compile(
    r"(?:the [\w-]+|it) (?:is )?([\w-]+) with neither (?:[\w-]+), "
    r"([\w-]+) with ([\w-]+) alone, ([\w-]+) with ([\w-]+) alone,? "
    r"and ([\w-]+) with both\. (?:what (?:does (?:that|this) (?:suggest|tell us|show)|"
    r"can (?:we|I) (?:infer|conclude))|what['’]s the pattern)\?", re.I,
)


def interaction_contract(text, previous=""):
    """Keep the original single results next to the fourth trial, including shared clauses."""
    if not text or not text.endswith("?") or text.count("?") != 1:
        return ""
    if compact := _FOUR.fullmatch(text):
        baseline, first, left, second, right, joint = compact.groups()
        if left.casefold() == right.casefold() or joint.casefold() == baseline.casefold():
            return ""
        outcomes = {baseline.casefold(), joint.casefold()}
        if not {first.casefold(), second.casefold()} <= outcomes:
            return ""
        matches = [name for label, name in ((first, left), (second, right))
                   if label.casefold() == joint.casefold()]
        if matches:
            citation = (first if left in matches else second) + " with " + matches[0] + " alone"
            pattern = f"{joint} with " + " alone and with ".join(matches) + " alone AND with both"
        else:
            citation = joint + " with both"
            pattern = f"{joint} only with both, {baseline} separately"
        return ('Return {"quote":' + json.dumps(citation) + ',"reply":"one sentence"}. '
                f"Simply paraphrase this observation: {pattern}. Stop there. No explanation.")
    asking = _ASK.search(text)
    setup = text if asking else previous
    if not setup or not _ASK.search(setup) or not _OFF.search(setup):
        return ""
    parts = setup.split(". ")
    if (len(parts) not in (3, 4) or not (off := _OFF.search(parts[0]))
            or setup.lower().count("both") != 1
            or re.search(r"\b(?:no|never|not|instead|except|unless|haven't|cannot|can't|"
                         r"couldn't|unsafe|if|wouldn't)\b", setup, re.I)):
        return ""
    trials = ". ".join(parts[1:-1]) + "."
    names = {name.lower() for name in _ONLY.findall(trials)}
    if len(names) != 2 or len(trials) > 140 or len(_ONLY.findall(trials)) != 2:
        return ""
    first = text.partition(". ")[0] + "."
    if len(first) > 100 or not first.isascii() or not re.fullmatch(r"[\w.,' -]+", first):
        return ""
    instruction = (
        'Return {"quote":' + json.dumps(first) + ',"reply":"give only one short sentence"}. '
    )
    if asking:
        return (instruction + "The untested case is both together. "
                "Suggest that next test. No prediction.")
    match = _BOTH.match(first)
    if not match or not re.search(r"\b(?:pattern|suggest|tell|conclude|infer)\b", text, re.I):
        return ""
    if match[1]:
        if {word.lower() for word in match.groups()} != names:
            return ""
    elif match[0][5:].lower().rsplit(" ", 1)[0] != off[0].lower().rsplit(" ", 1)[0]:
        return ""
    result = re.fullmatch(r",? (it|the [\w-]+) ([a-z]+)\.", first[match.end():], re.I)
    if result and result[1].lower() != "it" and not re.search(
            rf"\b{re.escape(result[1])}\b", ". ".join(parts[:-1]), re.I):
        return ""
    if result and len(parts) == 4:
        alone = [m[1] for line in parts[1:3] if (m := re.fullmatch(
            r"with (?:just|only) (?:the )?([\w-]+)(?: enabled| on| open)? it "
            + re.escape(result[2]), line, re.I))]
        if len(alone) == 1:
            return (instruction + f"It {result[2]} with {alone[0]} alone and with both. "
                    "Repeat those two observations. No explanation, causes or theory.")
    if joined := _JOINED.fullmatch(trials):
        # A repeated observation can be expressed as a property and a verb.
        # Only compare a single predicate, never a negated or qualified result.
        if result and joined[1].lower() != joined[3].lower():
            for i, other in ((1, 3), (3, 1)):
                label = joined[i].lower()
                root = label.removesuffix("ing").removesuffix("y")
                normal = {"fine", "clean", "normal", "smooth", "steady", "clear", "stable", "ok"}
                if (len(root) >= 4 and result[2].lower() in (label, root + "s", root + "es")
                        and label not in normal and joined[other].lower() in normal
                        and re.search(r"\b(?:problem|issue|error|fail\w*|glitch\w*|"
                                      r"crash\w*|lag\w*|stutter\w*|nois\w*|fault\w*|"
                                      r"flicker\w*|stall\w*|freeze\w*|smear\w*)\b",
                                      first, re.I)):
                    name = joined[i+1].split()[-1]
                    return (instruction + f"The problem already happens with {name} alone. "
                            "The other alone works. It happens with both together too. "
                            "Paraphrase just that pattern. No diagnosis.")
        trials = f"{joined[2]}: {joined[1]}. {joined[4]}: {joined[3]}."
    return (instruction + "Compare with these single trials: " + trials
            + " Describe when the symptom appeared across these runs only. Include the "
            "combined result. Say what happened, never why.")
