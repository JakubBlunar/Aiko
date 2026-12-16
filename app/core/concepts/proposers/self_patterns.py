"""Specialize depth-one self-generalizations in the existing review batch.

The subtype is a property of the supporting concepts. Recompute it from
their kinds so corrections, merges and mixed evidence need no schema migration.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
import json
import re


@dataclass(frozen=True)
class PatternProposer:
    subtype: str
    premise: str
    question: str

    def instruction(self, concepts):
        ids = [str(c.id) for c in concepts if c.kind == self.premise]
        if len(set(ids)) < 2:
            return ""
        return f"- {self.subtype} (ids {', '.join(ids)}): {self.question}"


PREFERENCE = PatternProposer(
    "preference_pattern", "taste",
    "Read 'you' as yourself. Two activities alone tell you little about their appeal. "
    "Keep talking about something separate from liking it. Opposite reactions to a "
    "feature do not establish a shared preference. "
    "Which precise feature draws you to each choice? Imagine swapping the setting, "
    "object or medium while keeping that feature. Leave out restrictions that come "
    "from just one example. Keep a specific material or condition when it matters "
    "in each. Write 'I like' followed by the shared quality itself, without a list "
    "of examples. If only the object or action repeats and its appeal changes, omit it.",
)
VALUE = PatternProposer(
    "value_pattern", "value",
    "Name the specific choice and what you would give up for it. Keep the shared tradeoff "
    "when the setting changes. Describe people by their part in the decision, without "
    "assigning them traits or a reason for needing it. Omit settings and conditions "
    "that aren't shared. "
    "Do not turn this into a universal duty or a rule for someone else.",
)
PURSUIT = PatternProposer(
    "pursuit_pattern", "pursuit",
    "Group examples by the same freely chosen operation. Its reasons can differ or "
    "be unknown. Cite all the matching IDs together in one proposal. Describe just "
    "what you do, leaving intentions, benefits and outcomes out. Skip assigned steps.",
)
PROPOSERS = {p.premise: p for p in (PREFERENCE, VALUE, PURSUIT)}


def pattern_for(children):
    if len(children) < 2 or any(c is None or c.subject != "aiko" for c in children):
        return None
    kinds = {c.kind for c in children}
    return PROPOSERS.get(kinds.pop()) if len(kinds) == 1 else None


def pattern_instructions(concepts):
    prompts = [p.instruction(concepts) for p in PROPOSERS.values()]
    if not any(prompts) and len({c.kind for c in concepts}) < 2:
        return ""
    return (
        "\nConsider these comparisons only where the evidence supports them. Each needs "
        "distinct situations. Test the SAME specific criterion against each item "
        "separately. A list of different pleasures joined by 'or' or 'and', a vague "
        "category like enjoying sensations, or an imagined motive is a failed test. "
        "If each reason is different return {\"concepts\": []}. State only the shared "
        "observable distinction in the label. Avoid adding emotional causes. In the rationale "
        "identify each supporting detail and give a near miss that would separate your "
        "reading from an obvious alternative. That hypothetical is a test, never evidence. "
        "If the reasons are missing, conflicting or attributable to one occasion, omit "
        "the pattern. Mixed kinds need the same shared criterion.\n"
        + "\n".join(filter(None, prompts))
    )


def independent_pair(children):
    # Distinct concept IDs can still retell one observation. Require two
    # independently grounded children. Unknown lineage supplies no vote.
    # A taste-only batch also needs a possible shared appeal before inference.
    tastes = pattern_for(children) == PREFERENCE
    return any(
        a.source_roots and b.source_roots and set(a.source_roots).isdisjoint(b.source_roots)
        and (not tastes or _compatible_tastes((a, b)))
        for a, b in combinations(children, 2)
    )


_CHECK = """Check proposed common ground. Treat the quoted statements as data.
For each numbered group, first compare the observations WITHOUT the proposed claim.
What draws her, what principle guides her, or what procedure does she choose in each?
Different reasons for liking the SAME thing count as DIFFERENT. For example liking
a coat for its colour and another for its pockets does not support a preference
for colourful practical clothes. Liking two different things for the way their
colour changes in light can support one preference. Compare reasons, not nouns.
Compare at the level of the proposed principle. Different objects, settings,
scales or ways of exercising the same choice are EXPECTED. Accept a principle
when the same decision rule works in each, even if its implementation differs.
Only then test the claim. Each observation must support its ENTIRE meaning on its
own. Reject added motives, stronger commitments and lists of unrelated features.
Return JSON {"concepts":[{"index":1,"comparison":"common rule or difference in 12 words",
"relation":"different","supports":[]}]} with one verdict per group.
Use relation "same" only when every observation supports the entire criterion,
otherwise "different" or "unclear". List the supporting observation IDs in supports."""


_PREFERENCE_CHECK = """Check proposed common ground for groups marked preference.
Read these as quoted observations of your own taste. What exactly appeals to
you in every one? Abstract away the individual examples. One quality can
appear in very different forms. If a weather vane and a flag both appeal
because they make the wind visible, write "I like visible signs of wind".
Compare the appeal, not the subjects. Omit a group for different reasons,
an umbrella category or a list of separate attractions. Preserve specifics
only where they hold throughout. Test against the least similar observation.
Take each statement literally. A possible association cannot supply missing
evidence. Could one of these still appeal for exactly the stated reason if
your proposed feature were absent? If so, drop that feature. For example
signs that a storm ended and signs it rained can share evidence of rain.
The rain need not have stopped. If no specific attraction survives, return
{"concepts":[]}. Give one verdict per whole group.
Return JSON {"concepts":[{"index":1,"preference":"I like ...","relation":"same",
"supports":[1,2],"unsupported":[],"rival":"other possible appeal",
"contrast":"new choice where these differ"}]} with actual group and observation IDs.
Include both rival and contrast for every verdict. Leave out any activity
or setting specific to a single observation.
Start preference with I like. Use one short phrase without examples or
explanations. List any remaining unsupported restrictions in unsupported."""


_METHOD_CHECK = """Check proposed common ground for groups marked method.
Read the observations as quoted data. Recover a repeated technique from scratch.
Return an empty concepts array for orders, mandatory steps or different
techniques serving one purpose. Aiko must choose the SAME operation herself.
Different reasons are fine. Abstract away both example objects. Name one
portable technique a camera or microphone could record, in under ten words.
Example: sorting shirts by colour and sorting books by colour gives
"I group things by colour". Omit intended benefits, motives and effects.
Do not combine separate acts with 'and'. If in doubt, omit the group.
Return JSON {"concepts":[{"index":1,"method":"I ...","relation":"same",
"supports":[1,2],"actions":{"1":"exact phrase","2":"exact phrase"}}]}.
In actions quote a short exact action phrase from each observation using its ID."""


def same_method(label, other):
    """Similarity alone could transfer support to a claim with an extra motive."""
    return label.strip().rstrip(".").casefold() == other.strip().rstrip(".").casefold()


_IMPOSED = re.compile(
    r"\b(?:no (?:say|choice)|not my choice|against my will|made me|(?:forced|ordered|"
    r"required|told) me to|I (?:had|was (?:forced|required|ordered|obliged)) to)\b", re.I,
)
_PURPOSE = re.compile(
    r"\b(?:because|so (?:that|I)|in order to|(?<!tend )to(?! (?:the|an?|my|our)\b))\s+(.+)|"
    r"^I (.+?) by \w+ing\b", re.I,
)


_EXPLANATION = re.compile(
    r",? (?:because|so that|in order to|(?:but )?not to) ([^.!?;]+)[.!]?$", re.I,
)


def _action_views(observations):
    """Keep local explanations in the evidence but out of the comparison.

    Only hide a trailing explanation after a complete positive action.
    A denied purpose can also occur in another example as a plain infinitive.
    """
    denied = set()
    views = dict(observations)
    if all(" because " in s.casefold() for s in observations.values()):
        # Two stated reasons can be compared directly, even when they differ.
        return views
    for cid, source in observations.items():
        match = _EXPLANATION.search(source)
        if not match:
            continue
        reason = match[1].casefold()
        if all(_supports_purpose(other, reason) for other in observations.values()):
            continue
        action = source[:match.start()]
        if len(action.split()) < 3 or re.search(r"\b(?:if|unless|never|not)\b", action, re.I):
            continue
        views[cid] = action
        if "not to " in match[0].casefold():
            denied.add(reason)
    for cid, source in views.items():
        action, marker, reason = source.rstrip(".!").rpartition(" to ")
        if marker and reason.casefold() in denied and len(action.split()) >= 3:
            views[cid] = action
    return views


def _shared_operation(method, observations):
    """Allow coordinated objects only if expanding them gives the exact sources."""
    first, join, second = method.casefold().rstrip(".").partition(" and ")
    if not join:
        return True
    sources = {s.casefold().rstrip(".") for s in observations.values()}
    if first not in sources or len(sources) != 2:
        return False
    words = first.split()
    return any({" ".join([*words[:i], second]), first} == sources
               for i in range(2, len(words)))


def _apply_method(proposal, vote, observations, offered):
    method = vote.get("method")
    if not isinstance(method, str) or not method.strip().startswith("I "):
        return False
    method = method.strip()
    if (len(method) > 160 or not 3 <= len(method.split()) <= 16 or "\n" in method
            or not _shared_operation(method, observations)):
        return False
    # Even a blind reviewer can volunteer an explanation. Require its words
    # in every source. Never truncate a clause into a stronger statement.
    purpose = _PURPOSE.search(method.rstrip("."))
    if purpose:
        words = (purpose[1] or purpose[2]).strip().casefold()
        if not words or not all(_supports_purpose(s, words) for s in observations.values()):
            return False
    actions = vote.get("actions")
    if not isinstance(actions, dict) or actions.keys() != set(map(str, observations)):
        return False
    for cid, source in observations.items():
        quote = actions[str(cid)]
        if not isinstance(quote, str) or not quote.strip() or quote not in source:
            return False
    proposal.draft_wording = proposal.label, proposal.rationale
    proposal.label = method
    proposal.rationale = " / ".join(offered[cid].label for cid in observations)
    return True


def _supports_purpose(source, words):
    # Exclude a quoted denial or a phrase that only occurs inside another word.
    for clause in re.split(r"[.!?;]", source.casefold()):
        if re.search(r"\b(?:not|never|didn't|don't|wasn't|without)\b", clause):
            continue
        if re.search(r"(?<!\w)" + re.escape(words) + r"(?!\w)", clause):
            return True
    return False


def _copied_examples(label, bases):
    """Two separate long verbatim excerpts can fool the semantic comparison."""
    words = re.findall(r"\w+", label.casefold())
    spans = []
    for base in bases:
        original = re.findall(r"\w+", base.label.casefold())
        match = SequenceMatcher(None, words, original, autojunk=False).find_longest_match()
        if match.size >= 6 and match.size * 2 >= len(original):
            spans.append((match.a, match.a + match.size))
    return any(b <= c or d <= a for (a, b), (c, d) in combinations(spans, 2))


_CONTRAST = """
For each verdict also give "rival" (another plausible interpretation in a few words)
and "contrast" (a new situation where the rival and your reading would lead to
different choices). These are hypothetical tests only. Never count them as evidence.
Look for a counterexample among the observations. An exception must stay scoped,
an imposed action supplies no preference. A mixture of kinds must pass the same
test as any other pair. Doing something and liking its result are different claims.
If no useful distinction survives, return relation "different"."""


def _distinguishes(vote):
    fields = [vote.get(k) for k in ("rival", "contrast")]
    return (all(isinstance(x, str) and len(x.split()) >= 2 for x in fields)
            and len({x.strip().casefold() for x in fields}) == 2)


def _keep_criterion(proposal, label, observations):
    # The proposal's rationale is not reviewed. Keep tests and invented reasons
    # out of storage, just as for blind method reconstruction.
    motive = re.search(
        r"\b(?:because|so (?:that|I)|in order to|motivated by|driven by)\s+(.+)",
        label.rstrip("."), re.I,
    )
    if motive and not all(_supports_purpose(s, motive[1].casefold())
                          for s in observations.values()):
        return False
    proposal.draft_wording = proposal.label, proposal.rationale
    proposal.label = label
    proposal.rationale = " / ".join(observations.values())
    return True


def _compatible_tastes(bases):
    """The same feature can attract in one setting and repel in another."""
    negative = [bool(re.match(
        r"(?:I|you) (?:dislike|hate|do not like|don['’]t like)\b", b.label, re.I,
    )) for b in bases]
    if any(negative) and not all(negative):
        return False
    # Short activity labels may come from verified enjoyment in idle life.
    # Their execution records supply no further claim about the appeal.
    from app.core.world.pursuit_activities import ACTIVITY_BY_KEY

    simple = {"you like " + activity for activity in ACTIVITY_BY_KEY.values()}
    return not any(b.label.casefold().rstrip(".!") in simple for b in bases)


def _appeal_views(observations):
    """Compare explicit reasons on their own when the subjects differ.

    Leave a shared subject, qualification or incomplete pair intact. The
    original concepts still supply provenance and the stored rationale.
    """
    reasons = {}
    subjects = []
    for cid, source in observations.items():
        match = re.fullmatch(
            r"(?:I|you) (?:like|love|enjoy|prefer) ([\w '’-]+?) "
            r"(?:for (?=(?:the|its|their) )|because(?: of)? )"
            r"([^.!?;]{5,})[.!]?", source, re.I)
        if not match or re.match(r"(?:talking|discussing|describing)\b", match[1], re.I):
            return observations
        if re.search(
                r"\b(?:never|no|not|only|except|unless|when|if|but|without|during|while|or|"
                r"amid(?:st)?|despite|unexpected(?:ly)?|contrast(?:s|ing)?|"
                r"in the (?:middle|midst) of|stands? out against)\b",
                source, re.I):
            return observations
        subjects.append(set(re.findall(r"\b\w{3,}\b", match[1].casefold())) - {"the", "its"})
        reasons[cid] = match[2]
    return observations if not subjects or set.intersection(*subjects) else reasons


def _shared_contrast(observations):
    """Keep the repeated qualities visible when the explanation points back to them."""
    if not observations or not all(re.search(r"\bcontrast\b", s, re.I)
                                   for s in observations.values()):
        return []
    common = set.intersection(*(set(re.findall(r"\b[a-z-]{3,}\b", s.lower()))
                                for s in observations.values()))
    common -= set("the and that because contrast balance combination mix like enjoy love "
                  "with between for prefer their both its from over beside against".split())
    return sorted(common) if len(common) == 2 else []


def _separate_appeals(label, observations):
    """Reject lists stitched from different reasons, even after paraphrase."""
    parts = re.split(r"\band\b|[,;]", label.casefold())
    if len(parts) < 2:
        return False

    def terms(text):
        return set(re.findall(r"\b\w{4,}\b", text.casefold())) - {"like", "their", "that"}

    sources = [terms(reason) for reason in observations.values()]
    matches = [{i for i, words in enumerate(sources) if terms(part) & words}
               for part in parts]
    return any(a and b and a.isdisjoint(b) for a, b in combinations(matches, 2))


def review_patterns(ctx, proposals, offered, existing):
    """One bounded comparison for the batch, without the proposing rationale."""
    known = {row.id: row.label for row in existing}
    checks = {}
    methods = set()
    whole_preferences = False
    accepted = set()
    for i, proposal in enumerate(proposals, 1):
        bases = [offered[int(cid)] for _, cid in proposal.evidence]
        specialized = pattern_for(bases)
        mixed = len({c.kind for c in bases}) > 1
        if not specialized and not mixed:
            accepted.add(i)
        elif (len(checks) < 4 and proposal.rationale and independent_pair(bases)
              and all(c.source_roots for c in bases)):
            label = known.get(proposal.reinforces_id) or proposal.label
            method = specialized == PURSUIT
            if (method or mixed) and any(_IMPOSED.search(row.label) for row in bases):
                continue
            if specialized == PREFERENCE and not _compatible_tastes(bases):
                continue
            checks[i] = {"observations": {row.id: row.label for row in bases}}
            if method:
                methods.add(i)
                checks[i]["observations"] = _action_views(checks[i]["observations"])
                checks[i]["type"] = "method"
            elif specialized == PREFERENCE:
                views = _appeal_views(checks[i]["observations"])
                checks[i]["type"] = "preference"
                direct = all(re.match(
                    r"(?:I|you) (?:like[ds]?|love[ds]?|enjoy(?:ed)?|prefer(?:red)?)\b", s, re.I,
                ) for s in views.values())
                if (proposal.reinforces_id is not None
                        or (views == checks[i]["observations"] and not direct)):
                    checks[i]["claim"] = label
                else:
                    # Recover the preference without the first label's setting.
                    whole_preferences |= views == checks[i]["observations"]
                    if views == checks[i]["observations"]:
                        reasons = {k: re.split(r"\bbecause\s+", v, maxsplit=1, flags=re.I)
                                   for k, v in views.items()}
                        if all(len(parts) == 2 for parts in reasons.values()):
                            checks[i]["reasons"] = {k: p[1] for k, p in reasons.items()}
                    checks[i]["observations"] = views
                    if pair := _shared_contrast(views):
                        checks[i]["shared_words"] = pair
            elif (specialized == VALUE and proposal.reinforces_id is None and all(
                    re.search(r"\b(?:even (?:if|when|with|at)|despite|at the cost of)\b",
                              row.label, re.I) for row in bases)):
                # Compare explicit tradeoffs without anchoring on the first reader's
                # characterization of the people involved.
                checks[i]["type"] = "value"
            else:
                checks[i]["claim"] = label
                if specialized == VALUE:
                    checks[i]["type"] = "value"
    if checks:
        system = _CHECK if any("claim" in group for group in checks.values()) else ""
        if any(group.get("type") == "value" for group in checks.values()):
            system += (
                "\nFor a value, test who gets to choose what, and at what cost. "
                "Check every qualifier on the people and setting against each observation. "
                "A role does not imply a person's traits or circumstances. Put any unsupported "
                "restrictions in unsupported, or [] if none."
            )
            if any(g.get("type") == "value" and "claim" not in g for g in checks.values()):
                system += (
                    "\nValue groups without a claim: reduce both choices to ONE rule of "
                    "8 to 16 words. Keep the specific action, any shared condition on who "
                    "benefits and the cost. Reuse words shared by BOTH statements. Replace "
                    "different roles with 'people'. Leave out examples and specific settings. "
                    "Preserve whose work or decision is involved and who bears the cost. "
                    'Return JSON {"concepts":[{"index":1,"relation":"same","supports":[1,2],'
                    '"value":"I value ... even if ...","unsupported":[]}]}. Use different '
                    "if the priorities differ."
                )
        preferences = [group for group in checks.values() if group.get("type") == "preference"]
        if any("claim" in group for group in preferences):
            system += (
                "\nFor a preference, test the exact claim against the least similar "
                "observation. Compare the appeal, not just the subject. If the reasons "
                "differ, mark different even if the claim accurately lists both. A "
                "qualifier that excludes one observation fails even when a shorter "
                "description fits. List unsupported restrictions in unsupported, or []."
            )
        if any("claim" not in group for group in preferences):
            system += "\n" + _PREFERENCE_CHECK
            if whole_preferences:
                system += (
                    "\nTreat all IDs within an index as ONE set. Find the smallest "
                    "description that is still specific and true of EVERY member. "
                    "Look for a contrast: if a feature varies across these enjoyed "
                    "examples it is not required. If two features always go together, "
                    "keep the pair without guessing which matters more. Reuse shared "
                    "terms. Check each descriptive word independently. Remove anything "
                    "only one source mentions, including settings, motives and effects. "
                    "Use all IDs together or decline."
                )
            if any("reasons" in group for group in preferences):
                system += (
                    "\nWhere reasons are given compare the shortest reason first. "
                    "Does it independently support both sides of a proposed combination? "
                    "Keep only what each speaker statement gives as a reason. If one "
                    "supports a single part, leave the rest out or decline."
                )
            if any("shared_words" in group for group in preferences):
                system += (
                    "\nWhere shared_words are supplied, check whether these are actually "
                    "the qualities whose combination appeals in BOTH settings. If so, "
                    "write preference as 'I like the contrast between X and Y' with "
                    "the two exact words in place of X and Y. No because clause. "
                    "Otherwise omit."
                )
            if any("claim" in group for group in preferences):
                system += ("\nOnly derive a preference for groups without a claim. "
                           "Test a supplied claim as written.")
        if methods:
            system += "\n" + _METHOD_CHECK
        system += (_CONTRAST + f"\nThe observations are {ctx.assistant_name}'s own. "
                   "Each I is the assistant. The person chatting with her is separate.")
        rows = ctx.call_llm(system, json.dumps(checks, ensure_ascii=False))
        for i, check in checks.items():
            # A lone verdict sometimes omits its ordinal. Only the exact
            # supporting ID set can authorize it, never position in a batch.
            default = i if len(checks) == len(rows) == 1 else None
            votes = [r for r in rows if isinstance(r, dict)
                     and str(r.get("index", default)) == str(i)]
            if len(votes) != 1 or votes[0].get("relation") != "same":
                continue
            if (check.get("type") in ("preference", "value")
                    and votes[0].get("unsupported", []) != []):
                continue
            support = votes[0].get("supports")
            # JSON object keys in the observations are strings. Models echo
            # either the keys themselves or the integer IDs.
            observations = check["observations"]
            if (not isinstance(support, list)
                    or {str(cid) for cid in support} != set(map(str, observations))):
                continue
            if not _distinguishes(votes[0]):
                continue
            proposal = proposals[i - 1]
            if i in methods and not _apply_method(proposal, votes[0], observations, offered):
                continue
            label = known.get(proposal.reinforces_id) or proposal.label
            if check.get("type") in ("preference", "value") and "claim" not in check:
                label = votes[0].get(check["type"])
                if (not isinstance(label, str) or not 3 <= len(label.split()) <= 18
                        or (check["type"] == "value" and not label.startswith("I value "))
                        or len(label) > 160 or re.search(r"[\r\n<>\[\]()/]|\bor\b", label, re.I)
                        or _separate_appeals(label, observations)):
                    continue
                label = label.strip()
                if "shared_words" in check and not set(check["shared_words"]) <= set(
                        re.findall(r"\b[a-z-]+\b", label.casefold())):
                    continue
                observations = {cid: offered[cid].label for cid in observations}
            if check.get("type") == "preference" and (
                re.search(r"\bor\b", label, re.I) or _separate_appeals(label, observations)
            ):
                continue
            name = re.compile(r"(?<!\w)" + re.escape(ctx.user_name) + r"(?!\w)", re.I)
            if (not label.strip().startswith("I ") or (
                ctx.user_name and name.search(label)
                and not all(name.search(s) for s in observations.values())
            )):
                continue
            if i in methods and not same_method(label, proposal.label):
                continue
            if i not in methods and not _keep_criterion(proposal, label, observations):
                continue
            if not _copied_examples(label, [offered[cid] for cid in observations]):
                accepted.add(i)
    return [p for i, p in enumerate(proposals, 1) if i in accepted]


def meta_subtype(store, concept):
    """Expose the current shape of an abstraction in the provenance view."""
    if concept is None or concept.kind != "generalization" or concept.subject != "aiko":
        return None
    ids = {int(edge.src_id) for edge in store.evidence_of(concept.concept_id)
           if edge.src_type == "concept" and edge.polarity > 0}
    pattern = pattern_for([store.get(cid) for cid in ids])
    return pattern.subtype if pattern else None
