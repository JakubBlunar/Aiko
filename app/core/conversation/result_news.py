"""Compare Aiko's own readings of a result against the speaker's words."""
import re

from app.core.conversation import social_response
from app.core.conversation.adjacent_news import bare_status_text, reported_action
from app.core.conversation.personal_association import imagined_comparison
from app.core.conversation.perspective_sources import terms
from app.core.services.history_metadata import strip_history_age_prefix
from app.core.services.response_text_service import strip_all_meta_tags


_GENERIC_LEAD = re.compile(
    r"^(?:that(?:['’]s| is)|this is|what) (?:such |so |really |absolutely |just |a |an )*"
    r"(?:amazing|wonderful|incredible|fantastic|great|awesome|exciting|brilliant|huge)"
    r"(?: news)?[!.]+\s+", re.I)
_INFERENCE = re.compile(
    r"\b(?:must (?:be|have|feel)|probably|clearly|obviously|finally|"
    r"(?:means|shows|proves) (?:they|he|she|someone|everyone)|(?:we|i) (?:won|got in)|"
    r"my (?:own|work)|imagine|picture you|resonat\w* with|touch(?:ed|es) (?:them|him|her))\b",
    re.I)
_INCLUDES_LISTENER = re.compile(
    r"\b(?:you and (?:i|me)|(?:me|i) and you|(?:worked|teamed up) with you|you helped)\b")
_FIRST_PLURAL = re.compile(r"\b(?:we|us|our|ours)\b", re.I)
_APPEARANCE = re.compile(
    r"\b(?:both (?:in|on|appear|featured|pictured|shown)\b|"
    r"looks?(?: (?:so|really|absolutely))? "
    r"(?:amazing|great|good|beautiful|lovely|stunning|perfect|fantastic|adorable)\b)", re.I)
_REACTION = re.compile(
    r"\b(?:(?i:they|everyone|someone|he|she|the (?!fact that )(?:\w+ ){0,2}\w+)|"
    r"(?!(?:I|You|We|Your|So|How|Really|Very|Absolutely)\b)[A-Z]\w+)\s+"
    r"(?:(?:is|are|seems?|seemed|was|were|really|so|very|absolutely|truly|"
    r"do|does|did|will|would|must|be|have|going to)\s+)*"
    r"(?i:love[sd]?|liked|likes|want\w*|felt|thrilled|excited|proud|happy|"
    r"impressed|delighted|touched|moved|enjoy\w*|unsure|nervous|connected|resonat\w*|"
    r"appreciat\w*|adore[sd]?|disappointed|relieved|surprised)\b")
_EFFORT = re.compile(
    r"\b(?:hard work|work(?:ed|ing) (?:so |really )?hard|hard you worked|effort|dedication|"
    r"perseverance|paid off|persistence|work(?:ed|ing) toward\w*|working on|"
    r"worked for (?:it|this|that)|(?:really |well )?earned (?:it|this|that)|"
    r"(?:serious|real|hard|all that) (?:work|practice|preparation)|"
    r"put (?:in )?(?:a lot of |so much |some serious )?work|"
    r"(?:really |so )?(?:skilled|talented|dedicated)|commitment|well[- ]prepared|"
    r"(?:put|poured) (?:your|their|his|her) heart|how much \w+ poured|poured into|"
    r"(?:really |so )?(?:fast|quick) (?:at|with)|efficient|speed record|"
    r"(?:incredibly|really|so|very) (?:fast|quick)|"
    r"how long you|late nights?|long hours?|"
    r"(?:all the|all that|how much|so much) work|went all out|no small feat|"
    r"takes? (?:some |real |serious |a lot of )*(?:hustle|work|practice)|"
    r"must(?: have|['’]ve) taken|took (?:so much|a lot of|some serious) (?:work|time)|"
    r"(?:easy|effortless) (?:win|victory)|made it look easy)\b", re.I)
_NEXT = re.compile(
    r"\b(?:you['’]ll|you will|you(?:['’]re| are) (?:going to|about to)|"
    r"now you (?:can|have to|get to)|when you|once you|(?:all |already )?ready for|"
    r"can['’]t wait (?:for you|to see|to hear)|(?:is|are) going to|going to be|next up|"
    r"all set (?:up|for|to)|(?:bright|great|promising) future|will (?:finally|soon|definitely)|"
    r"i['’]ll (?:be|come|join)|we['’]ll)\b",
    re.I)
_PLAN = re.compile(r"\bi(?:['’]ll| will| plan to|['’]m going to| am going to)\s+([^,.;!?]+)")
_UNCERTAIN = re.compile(
    r"\b(?:might|could|may|unsure|not|never|possibly|maybe|perhaps|if|unless|whether)\b|n['’]t\b")
_MY_WORK = re.compile(
    r"\b(?:(?:i|we)(?:['’]ve| have)? (?:worked|been working|put in|spent|struggled|devoted|"
    r"kept|tried|stayed|was working|were working)|(?:my|our) (?:effort|hard work))\b")
_HARD_WORK = re.compile(r"\b(?:hard work|work(?:ed|ing) (?:so |really )?hard|hard you worked)\b")
_WORKER = re.compile(
    r"\b([\w-]+)(?:['’](?:s|ve)| (?:has|have|was|were))?(?: been)?(?: really)? $")
_DURATION = re.compile(
    r"\b(\w+ (?:minutes|hours|days|weekends|weeks|months|years)) of "
    r"(?:work|practice|effort|hard work)\b",
    re.I)


def _worker(prefix):
    """Keep the worker attached to direct praise, including possessive forms."""
    actor = _WORKER.search(prefix)
    if not actor:
        return ""
    who = actor[1]
    return {"my": "i", "our": "we", "your": "you", "their": "they",
            "his": "he", "her": "she"}.get(who, who)


def _unreported_work(line, stated):
    """Duration alone and another person's work cannot establish difficulty."""
    work = [s for s in stated if _MY_WORK.search(s)]
    if any(not any(m[1] in s for s in work) for m in _DURATION.finditer(line)):
        return True
    for cue in _EFFORT.finditer(line):
        phrase = cue[0]
        if _HARD_WORK.fullmatch(phrase) or phrase == "paid off":
            prefix = line[:cue.start()]
            if phrase == "paid off":
                prefix = re.sub(r"hard work (?:really )?$", "", prefix)
            actor = _worker(prefix)
            if phrase == "hard you worked" or actor in ("", "of", "that", "the", "you"):
                owners = {"i", "we"}
            else:
                owners = {actor}
            if not any(_worker(s[:m.start()]) in owners for s in stated
                       for m in _HARD_WORK.finditer(s)):
                return True
        elif not any(phrase in s for s in work):
            return True
    return False


def _beyond_report(line, evidence):
    """A win cannot supply its own backstory or turn a possibility into a commitment."""
    stated = [s for s in evidence if not _UNCERTAIN.search(s)]
    if _unreported_work(line.casefold(), stated):
        return True
    for cue in _NEXT.finditer(line):
        # Match the actual activity, not just a shared future tense or date.
        activity = re.split(r"[,!?.;]", line[cue.end():], maxsplit=1)[0].strip().casefold()
        if not activity or not any(
            m[1].strip() == activity for s in stated for m in _PLAN.finditer(s)
        ):
            return True
    return False


def _unsettled_details(report):
    """Keep words unique to an undecided clause out of a definite celebration."""
    open_terms, known = set(), set()
    for part in re.split(r"[.!?;\n]|, (?:but |and )?", report.casefold()):
        (open_terms if _UNCERTAIN.search(part) else known).update(terms(part))
    return open_terms - known - {"might", "may", "maybe", "perhaps", "unsure", "possibly"}


def _statements(text):
    return [s.casefold() for s in re.split(r"(?<=[.!?])\s+|\n", text)
            if "?" not in s and not re.search(
                r"\b(?:if|maybe|perhaps|guess|wonder|think|hope)\b", s, re.I)]


def stated_plan(report):
    """A first-person intention can be echoed as a plan, never as an accomplished step."""
    return any(_PLAN.search(s) and not _UNCERTAIN.search(s) for s in _statements(report))


def _opening(text):
    match = re.search(r"[^\W\d_]+", strip_history_age_prefix(text).casefold())
    return match[0] if match else ""


def _asks_question(line, context, report):
    # A short echo of the speaker's words can be an exclamation of delight.
    # Don't demote it like a request for information or an invented premise.
    lead, mark, rest = _GENERIC_LEAD.sub("", line).casefold().partition("?")
    if not mark:
        return False
    if not rest.strip() or "?" in rest or not 1 <= len(lead.split()) <= 5:
        return True
    if any(not _UNCERTAIN.search(s) and re.search(r"\b" + re.escape(lead.strip()) + r"\b", s)
           for s in context):
        return False
    # A short echo can name the thing referred to as "it" in the
    # immediately following sentence. Keep the relation and word order.
    echo = re.fullmatch(r"(?:a|an|the) (\w+) (in|on|with|at) ((?:an? |the )?\w+)", lead)
    if not echo:
        return True
    subject, relation, obj = echo.groups()
    pair = rf"\b{subject}[.!]+\s+[\w'’ ]+ it {relation} (?:the \w+ of )?{obj}\b"
    return bool(_UNCERTAIN.search(report)) or not re.search(pair, report)


_REACTION_WORDS = set(
    "oh ooh wow yay yes ah hey nice great good wonderful lovely awesome exciting fantastic "
    "excellent brilliant cool sweet neat glad happy delighted pleased excited relieved love "
    "like hear hearing tell telling thanks thank me i i'm im that that's it's it this to so "
    "for about really such what a an the how very news update confirmation incredibly "
    "delightful".split()
)


def announcement_reaction(result, history, update):
    """Keep Aiko's reaction and any simple event or action the speaker actually reported."""
    action = reported_action(update)
    fact = action or bare_status_text(update)
    if not fact:
        return news_line(result, history, update)
    recent = [strip_history_age_prefix(m["content"]).strip().casefold() for m in history[-6:]
              if m["role"] == "assistant" and isinstance(m.get("content"), str)]
    recent_openings = {_opening(line) for line in recent}
    if action and not _UNCERTAIN.search(action):
        image = imagined_comparison(result.get("image"))
        if image and _opening(image) not in recent_openings:
            return image

    # A model can turn even its short alternative into praise for taking part.
    # Her own complete exclamation can carry the reply when the next clause adds a scene.
    literal_fact = re.compile(r"\b" + re.escape(fact) + r"\b", re.I)
    allowed = (_REACTION_WORDS | {"sounds", "cozy", "beautiful", "fun"}
               if action else _REACTION_WORDS)
    grounded = []
    for key in ("reply", "alternative"):
        line = result.get(key)
        if not isinstance(line, str):
            continue
        parts = re.split(r"(?<=[.!?])\s+", strip_all_meta_tags(line).strip())
        safe = []
        for part in parts:
            extra = literal_fact.sub("", part).lower().replace("’", "'")
            if re.fullmatch(r"(?:how (?:do you feel|are you feeling) about (?:that|it|the news)|"
                            r"what does (?:that|this) mean for you|how did you (?:find out"
                            r"(?: about (?:it|that|the (?:news|confirmation|approval)))?|"
                            r"hear (?:about (?:it|that)|the news))|were you (?:hoping|waiting) "
                            r"for (?:that|this)(?: news)?)\?", part, re.I):
                if not any(part.casefold() in line for line in recent):
                    safe.append(part)
            elif (re.search(r"\w", part) and not part.endswith("?")
                  and not re.search(r"[<>{}\[\]\d]", extra)
                  and set(re.findall(r"[\w'-]+", extra)) <= allowed):
                safe.append(part)
        if safe:
            grounded.append(" ".join(safe))
    if grounded:
        fresh = [line for line in grounded if _opening(line) not in recent_openings]
        choices = fresh or [line for line in grounded if line.casefold() not in recent]
        if choices:
            chosen = news_line({"reply": choices[0], "alternative": choices[-1]}, history, update)
            if chosen:
                return chosen
    # Echo the reported status or action if neither draft can stand on its own.
    return fact[0].upper() + fact[1:] + ("!" if update.endswith("!") else ".")


def news_line(result, history, report="", *, prefer_brief=False):
    """Prefer grounded lines, breaking ties by how recently the opening was used."""
    reply, other = result.get("reply"), result.get("alternative")
    if not isinstance(reply, str):
        return reply
    previous = [strip_history_age_prefix(m["content"]).strip().casefold()
                for m in reversed(history[-6:]) if m["role"] == "assistant"
                and isinstance(m.get("content"), str)]
    recent = [_opening(line) for line in previous]
    endings = {tuple(words[-4:]) for old in previous
               if len(words := re.findall(r"\w+", old)) >= 4}
    prior = next((m["content"] for m in reversed(history) if m["role"] == "user"
                  and isinstance(m.get("content"), str)), "")
    earlier = _statements(strip_history_age_prefix(prior))
    current = _statements(report)
    evidence = [s for s in earlier + current if not _UNCERTAIN.search(s)
                and not re.search(r"\b(?:doubt|suppose|assume|probably)\b", s)]
    # Don't transfer work on a different subject or revive a plan after
    # the speaker has qualified it. Only consider connected earlier clauses.
    anchors = terms(report) - {"chosen", "picked", "accepted", "excited", "happy", "thrilled"}
    context = current.copy()
    unsettled = _unsettled_details(report)
    if not _UNCERTAIN.search(report.casefold()):
        context.extend(s for s in earlier if anchors & terms(s))
    # "We" in a friend's story doesn't automatically include the listener.
    # A description of participating also doesn't give us a view of the scene.
    included = any(_INCLUDES_LISTENER.search(s) and not _UNCERTAIN.search(s) for s in context)
    options = []
    greetings = []
    for line in ((other, reply) if prefer_brief else (reply, other)):
        if not isinstance(line, str) or not 1 <= len(line.strip()) <= 700:
            continue
        line = strip_all_meta_tags(line).strip()
        if not line or re.search(r"\[\[|\]\]|[<>]|\b1[.)].*\b2[.)]", line, re.S):
            continue
        detail = _GENERIC_LEAD.sub("", line)
        if detail != line:
            greetings.append(line[:-len(detail)].strip())
        if (len(detail.split()) >= 4 and not detail.endswith("?")
                and _opening(line) in recent):
            line = detail
        options.append(line)
    if not options:
        return ""

    def rank(line):
        start = _opening(line)
        repetition = (3 - recent.index(start)) if start in recent[:3] else 0
        unsupported = social_response.unreported_feeling(line, evidence) or any(
            not any(m[0].casefold() in s for s in evidence) for m in _REACTION.finditer(line)
            if not social_response.direct_feeling(m[0]))
        participant = not included and bool(_FIRST_PLURAL.search(line))
        witness = any(not any(m[0].casefold() in s and not _UNCERTAIN.search(s) for s in context)
                      for m in _APPEARANCE.finditer(line))
        # A leading question can smuggle in praise just as easily as a claim.
        # Prefer a complete reaction when both are available.
        repeated = (line.casefold() in previous
                    or tuple(re.findall(r"\w+", line.casefold())[-4:]) in endings)
        promoted = bool(unsettled) and any(
            terms(part) & unsettled and not _UNCERTAIN.search(part)
            for part in re.split(r"[.!?;\n]", line.casefold()))
        return (unsupported or _beyond_report(line, context), promoted, participant or witness,
                repeated, bool(_INFERENCE.search(line)),
                _asks_question(line, context, report.casefold()), repetition)

    best = min(options, key=rank)
    # If both drafts add unsupported context, a complete exclamation Aiko
    # already wrote can stand on its own. Never clip a qualification mid-sentence.
    if any(rank(best)[:2]) and greetings:
        return min(greetings, key=rank)
    return best
