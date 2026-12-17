"""Connect a concrete first-person report with an earlier goal in the user's own words."""
import json
import re

from app.core.conversation.perspective_sources import evidence, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.group_options import feeling_line


_GOAL = re.compile(r"(?:^|[.!?]\s+)(?:my goal is to|i want to|i hope to|"
                   r"i['’]d (?:love|like) to)\s+(?:be able to |learn to )?", re.I)
_ACTIONS = (
    (r"(?:make (?:a |the )?(?:phone )?call|phone|call|ring)", r"(?:phoned|called|rang)"),
    (r"(?:play|perform)", r"(?:played|performed)"),
    (r"(?:cook|make|bake)", r"(?:cooked|made|baked)"),
    (r"(?:swim)", r"(?:swam)"),
    (r"(?:ride|cycle)", r"(?:rode|cycled)"),
    (r"(?:read)", r"(?:read)"),
    (r"(?:run)", r"(?:ran)"),
)
_PAIRS = [(re.compile(rf"^(?:{goal})\b", re.I),
           re.compile(rf"(?:^|[.!?,;]\s*|\bso\s+)I (?:finally |actually )?{done}\b", re.I))
          for goal, done in _ACTIONS]
_QUALIFIERS = (
    re.compile(r"\b(?:script\w*|rehears\w*|writing out every (?:sentence|word)|"
               r"write out every (?:sentence|word))\b", re.I),
    re.compile(r"\b(?:notes?|sheet music|score|from memory)\b", re.I),
    re.compile(r"\b(?:help|assistance|myself|on my own)\b", re.I),
)
_UNAIDED = re.compile(r"\b(?:without|no time to|no need (?:for|to)|unscripted|"
                      r"unrehearsed|from memory|on my own|by myself)\b", re.I)
_DROP = re.compile(r"\b(?:no longer|gave up|dropped|every week|all the time|already "
                   r"routine|don't want|don’t want)\b", re.I)
_GENERIC = {"every", "everybody", "sentence", "word", "first", "phone", "them", "script",
            "writing", "without", "help", "own", "myself", "note", "out", "from", "memory"}

_DOWNPLAY = re.compile(r"\bi (?:barely did anything|hardly (?:did|had to do) anything|"
                       r"did(?:n['’]t| not) (?:have to )?do (?:much|anything)|"
                       r"had (?:almost )?nothing to do)\b", re.I)
_PREPARATION = re.compile(r"\b(?:in (?:case|advance)|ahead of|beforehand|so (?:that |"
                          r"(?:(?:the|my|our|their) )?[\w-]+ (?:could|would|wouldn['’]t))|"
                          r"because|to (?:avoid|prevent|"
                          r"help|make sure))\b", re.I)
# A previous intention or somebody else's work cannot support personal credit.
_DID_WORK = re.compile(r"^i(?:['’]ve| have| had)? (?:already )?(?P<work>put (?!off\b)|set up|"
                       r"made|wrote|left|sent|bought|brought|built|laid|packed|checked|"
                       r"prepared|arranged|booked|labelled|labeled|marked|printed|"
                       r"tested|installed|cleared|cleaned|organised|organized|moved)\b", re.I)
# Timing alone is weak evidence. Only offer clear setup actions without a stated purpose.
_SETUP = {"prepared", "arranged", "set up", "checked", "tested", "installed", "packed"}
_BEFORE_EVENT = re.compile(r"\bbefore (?:the|our|my|their) [\w -]+$", re.I)
_REVISION = re.compile(r"\b(?:actually|turns out|instead|never|didn['’]t|did not|but|"
                       r"correction|was wrong|except|although|ended up|after all)\b", re.I)
_BACKGROUND = {"barely", "hardly", "almost", "anything", "nothing", "everyone", "everybody",
               "people", "tonight", "yesterday", "today", "much", "evening", "work", "found",
               "room", "went", "smoothly", "community", "last", "night"}


PREPARATION = (
    "This excerpt is something they already did before the occasion. You may appreciate "
    "that work or just enjoy the quiet outcome. Keep preparation separate from its effect. "
    "Only the speaker can tell you who noticed it or benefited. Leave open what would have "
    "happened without it. A brief reaction is plenty."
)
REVISED_EFFECT = (
    "Their latest observation can replace any earlier guess. They reported what happened. "
    "Reporting it gives them no special role in making it happen. A brief reaction to their "
    "discovery is enough. Stick to the people and actions in their latest message."
)
QUIET_OUTCOME = (
    "There isn't a clear account of the speaker doing the preparation for this occasion. "
    "React to how the occasion went. Leave who helped "
    "and whether the preparation was needed open."
)
_SOURCE_LABEL = "Their words from the earlier conversation: "
_APPRECIATION = re.compile(
    r"(?:(?:that(?:'s| was| is)|how|very|so|really) )?(?:(?:really|very|so) )?"
    r"(?:thoughtful|smart|kind|considerate|well planned|good thinking|nice work|"
    r"well done|good call|great job)(?: of you)?[.!]*", re.I)
_TESTIMONY = re.compile(
    r"(?:^|[.!?]\s+)((?:one|two|three|four|five|some|several|a few|both|\d+) "
    r"[a-z]+) told me (?:that )?the [\w -]+ helped them\b", re.I)
_DECLINES_CREDIT = re.compile(
    r"(?:^|[,.!;]\s*)(?:please[,]?\s+)?(?:no (?:compliments?|praise|credit)"
    r"(?=[.! ,]*$|[.!]| (?:please|about|for me)\b)|(?:don['’]t|do not) "
    r"(?:praise|compliment|credit|thank) me\b)|\bI (?:wasn['’]t|was not|am not) "
    r"(?:looking|asking) for (?:praise|credit|thanks)\b", re.I)


def quiet_outcome_reply(reading):
    """Keep a standalone reaction, even if the draft goes on to guess what caused it."""
    reply = reading.get("reply")
    if isinstance(reply, str):
        first = re.split(r"(?<=[.!?])\s+", reply.strip(), maxsplit=1)[0]
        first = re.sub(r", [A-Z][a-z]+([.!])$", r"\1", first)
        if reaction := feeling_line({"reply": first}, []):
            return reaction
    return "I hear you."


def preparation_reply(reading, context, news, *, revision=False):
    """Keep factual credit in the actor's words. Let the reader choose the focus."""
    reaction = feeling_line(reading, [])
    if revision:
        return reaction or "Ah, that explains it."
    if _DECLINES_CREDIT.search(re.sub(r'“[^”]*”|"[^"]*"', "", news)):
        return "I hear you."
    # A specific account of benefit says something a smooth outcome alone cannot.
    # Don't extend it to anyone beyond the people who actually told the speaker.
    testimony = _TESTIMONY.search(news)
    if testimony and not _REVISION.search(news):
        return reaction or "It's good to hear that directly from them."
    if reading.get("mention_preparation") is True:
        try:
            action, _ = json.JSONDecoder().raw_decode(context.partition(_SOURCE_LABEL)[2])
        except ValueError:
            return ""
        if (not isinstance(action, str) or not _DID_WORK.match(action)
                or re.search(r'[\[\]<>\n"“”]', action)):
            return ""
        # A quoted remark can contain other people's words or other actors.
        # Leave complex attributions to chat instead of rewriting their pronouns.
        if re.search(r"\b(?:she|he|they|you|we|us|our|ours|me|mine|said|told|I)\b",
                     action[1:], re.I):
            return reaction or "That preparation counts, too."
        address = re.sub(r"^I\b", "You", action, flags=re.I)
        address = re.sub(r"\bmy\b", "your", address, flags=re.I)
        address = re.sub(r"\bmyself\b", "yourself", address, flags=re.I)
        praise = reading.get("reply")
        if isinstance(praise, str) and _APPRECIATION.fullmatch(praise.strip()):
            reaction = praise.strip().rstrip(".!") + "!"
        return address.rstrip(".!?") + ". " + (reaction or "That counts, too.")
    return quiet_outcome_reply(reading)


def _preparation_in(source, subjects):
    """Use one account for the actor, work and occasion. Never join separate actions."""
    if not subjects & terms(source):
        return None
    if _REVISION.search(source):
        return PracticalAnswer(QUIET_OUTCOME)
    for line in reversed(re.split(r"[.!?;]\s+|\n+", source.strip())):
        line = line.strip().rstrip(".!")
        if not subjects & terms(line):
            continue
        purpose = _PREPARATION.search(line)
        if not purpose and not _BEFORE_EVENT.search(line):
            continue
        # The goal can identify the occasion, but is not evidence of its effect.
        action = line[:purpose.start()].rstrip(" ,") if purpose else line
        completed = _DID_WORK.match(action)
        if (not completed or (not purpose and completed["work"].casefold() not in _SETUP)
                or re.search(r"\b(?:and|while|then|if|unless|not|almost|said|told)\b|"
                             r'[,?:"“”]', action, re.I)):
            return PracticalAnswer(QUIET_OUTCOME)
        return PracticalAnswer(
            PREPARATION + "\n" + _SOURCE_LABEL + json.dumps(action, ensure_ascii=False))
    if _PREPARATION.search(source) or _BEFORE_EVENT.search(source.rstrip(".!")):
        return PracticalAnswer(QUIET_OUTCOME)
    return None


def check_preparation(text, previous_user, db, owner, key, current_id):
    """Offer original context when someone discounts their work after a quiet outcome."""
    if "?" in text:
        return PracticalAnswer()
    if not _DOWNPLAY.search(text):
        if _DOWNPLAY.search(previous_user) and re.match(
                r"\s*(?:actually|turns out|it turns out|in fact)\b", text, re.I):
            return PracticalAnswer(REVISED_EFFECT)
        return PracticalAnswer()

    subjects = terms(_DOWNPLAY.sub("", text)) - _BACKGROUND
    if not subjects and re.search(r"\b(?:back from|finished|wrapped up)\b", previous_user, re.I):
        subjects = terms(previous_user) - _BACKGROUND - {"finished", "wrapped"}
    if not subjects:
        return PracticalAnswer()
    recent = _preparation_in(previous_user, subjects)
    if recent and recent.guidance == QUIET_OUTCOME:
        return recent
    # Across sessions a generic quiet outcome is not enough to identify the occasion.
    # The ordinary chat history remains available even without a named archival match.
    for row in reversed(remarks(db, owner, key, current_id)):
        if row["role"] == "user":
            if offer := _preparation_in(row["content"], subjects):
                return offer
    return PracticalAnswer()


def _subject(text):
    # Quantities are part of the achievement ("run 10 miles" vs "run 2 miles").
    return (terms(text) - _GENERIC) | set(re.findall(r"\d+(?:[.,]\d+)?", text))


def _features(text):
    return {i for i, pattern in enumerate(_QUALIFIERS) if pattern.search(text)}


MILESTONE = (
    "Respond to the current news in the speaker's words. You can connect this specific "
    "occasion to their earlier wish if that feels natural. You heard about it from them. "
    "Leave how it looked or felt, effort, progress, firsts and future ability open. "
    "Keep practical news in focus. The dated user remark is historical evidence only."
)
MILESTONE_CONTRACT = (
    'Return {"emphasize_condition":true or false,"mention_goal":true or false,'
    '"reaction":"one short spoken phrase of delight"}. Choose whether to highlight how '
    'they did it and whether to recall their earlier wish. Use ordinary words, no facts '
    'or tags.'
)
OCCASION = (
    "React briefly to the specific action they reported. Keep it with the person who did it. "
    "A part can be worth noticing on its own. Leave earlier goals, ability, feelings, "
    "witnesses and consequences open. Any other news stands separately."
)
_PORTION = re.compile(
    r"\b(?:opening|ending|intro(?:duction)?|first|last|middle|final|chapter|verse|"
    r"movement|chorus|passage|excerpt|segment|stretch|leg|section|page|scene|bar|"
    r"paragraph|portion|mile|lap|length|minute)s?\b[^.!?;]{0,28}\bof\b", re.I)


OCCASION_CONTRACT = (
    'Return {"emphasize_condition":true or false,"reaction":"a short warm phrase '
    'in your own words"}. Choose whether to highlight how it was done. Give just your '
    'feeling in a few words, no names, claims or tags.'
)
_ACTIVITY = re.compile(
    r"(?P<actor>I|my [\w-]+) (?P<action>(?:finally |actually )?(?:"
    + "|".join(done for _, done in _ACTIONS)
    + r") [\w '’-]{1,110} (?P<condition>from memory|without (?:a break|stopping|help|"
      r"notes|sheet music)|with (?:the |my )?(?:score|notes|script|sheet music)(?: open)?))"
      r"[.!]?(?: (?P<news>The [\w -]{1,35} (?:opened|reopened|closed|"
      r"started|ended) at [\w: ]{1,20})[.!])?", re.I)


def _activity(text):
    match = _ACTIVITY.fullmatch(text.strip())
    if match and not re.search(
            r"\b(?:I|they|my|me|she|he|you|we|us|our|but|except|unless|if|almost|"
            r"not|never|instead|until|failed|pretend|said|told)\b", match["action"], re.I):
        return match
    return None


def activity_reply(reading, text, *, goal):
    """The model chooses the focus and warmth. Only the report supplies factual content."""
    match = _activity(text)
    if not match:
        return ""
    actor = match["actor"].lower()
    personal = actor == "i"
    subject = "You" if personal else "Your " + actor[3:]
    claim = subject + " " + match["action"] + "!"
    if (personal and not match["news"] and reading.get("emphasize_condition") is True
            and not match["condition"].lower().startswith("with ")
            and not _PORTION.search(match["action"])
            and not re.search(r"\b(?:part|some|half|only|section|page)\b", match["action"], re.I)):
        condition = match["condition"]
        claim = condition[0].upper() + condition[1:] + "!"
    reaction = reading.get("reaction")
    if isinstance(reaction, str):
        reaction = re.split(r"(?<=[.!])\s+", reaction.strip(), maxsplit=1)[0]
    if not isinstance(reaction, str) or not (
            _APPRECIATION.fullmatch(reaction) or feeling_line({"reply": reaction}, [])
            or re.fullmatch(r"(?:wow|nice|yay|amazing|incredible|impressive|fantastic|"
                            r"I(?:'m| am) (?:so |really )?(?:happy|glad|delighted)(?: for you)?|"
                            r"I love (?:that|this|hearing that)|that makes me (?:smile|happy)|"
                            r"that's (?:huge|amazing|incredible|impressive))[.!]*",
                            reaction, re.I)):
        reaction = ""
    if goal and personal and reading.get("mention_goal") is True:
        response = ("That's what you were aiming for." if claim.startswith("You ")
                    else "You did it just like you wanted.")
    else:
        response = reaction.rstrip(".!") + "!" if reaction else ""
    news = match["news"]
    if news:
        news = f"Got it, {news[0].lower()}{news[1:]}."
    return " ".join(filter(None, (news, claim, response)))


def personal_step(text, previous):
    """Distinguish a reported change from the word 'finally' on its own."""
    from app.core.memory.activity_reports import step_report

    if (not step_report(text.strip())
            or re.search(r"\b(?:not|but|instead|although|except|because)\b", text, re.I)):
        return ""
    if (re.match(r"I(?:['’]ve| have) been (?:avoiding|putting off) ", previous, re.I)
            and (terms(previous) & terms(text)) - {"finally", "made", "been", "have"}):
        return EARLIER_BARRIER
    # The workaround itself may be the thing repeated. Compare only
    # the avoided activity, never the description of the workaround.
    avoid = re.fullmatch(r"I [\w '’-]{3,110} to avoid ([a-z]+ing) "
                         r"(across |over )?(the [\w-]{4,})[.!]?", previous, re.I)
    if avoid and not re.search(r"\b(?:not|never|didn['’]t|wasn['’]t|if|unless|but|or|and|"
                               r"might|should|could|would|told|asked|want)\b", previous, re.I):
        action = {"driving": "drove", "walking": "walked", "riding": "rode",
                  "running": "ran", "visiting": "visited", "calling": "called",
                  "reading": "read", "trying": "tried"}.get(avoid[1].lower())
        target = (r"(?:across|over) " if avoid[2] else "") + re.escape(avoid[3])
        if action and re.fullmatch(rf"I finally {action} {target}[.!]?", text, re.I):
            return EARLIER_BARRIER
    return ORDINARY_STEP


EARLIER_BARRIER = (
    "Notice the action they had been putting off. Respond briefly. You can acknowledge "
    "the change without assigning them a feeling, a motive or a breakthrough. Leave "
    "the difficulty, outcome and what comes next open."
)
ORDINARY_STEP = (
    "They reported doing something. Finally can mean it took a while to get around to. "
    "React briefly without assuming a victory, assigning a feeling, or guessing how "
    "it went. A familiar activity can be ordinary."
)

STEP_CONTRACTS = {
    EARLIER_BARRIER: (
        'Return {"quote":"copy words from the latest message","reply":"notice that they '
        'did it this time in five words or less"}. No character judgments, praise, guesses or '
        'tags.'),
    ORDINARY_STEP: (
        'Return {"quote":"copy words from the latest message","reply":"show interest in five '
        'words or less, perhaps ask how it went"}. No judgement, achievements, guesses or tags.'),
}


_SHARED_SIGHT = re.compile(
    r"(?:look|hey look|look here|oh look)[,!] (?:my|our|the) first [\w’'-]{2,24}[!.]+"
    r"(?: (?P<extra>I just wanted to show you[.!]?|"
    r"(?:is it (?:fully |quite )?(?:open|ripe|in bloom|level|straight|dry|even)(?: yet)?|"
    r"does it look [\w -]{2,28})\?))?", re.I)


def shared_sight(text):
    if re.search(r"\b(?:injury|accident|mistake|failure|loss|fine|rejection|complaint)\b",
                 text, re.I):
        return ""
    if match := _SHARED_SIGHT.fullmatch(text.strip()):
        return SIGHT_QUESTION if (match["extra"] or "").endswith("?") else SHARED_SIGHT
    return ""


SHARED_SIGHT = (
    "This may be an invitation to share delight. A small warm response to their news "
    "can stand alone. No need to ask for a picture, advice or another detail. Let them "
    "describe it. Leave appearance, effort and ownership open."
)
SIGHT_QUESTION = (
    "Answer their question. A text mention alone leaves the appearance and condition "
    "open. Say what you can tell from the supplied information, and what you would "
    "need to know. Avoid guessing how it looks."
)

SIGHT_CONTRACTS = {
    SHARED_SIGHT: (
        'Return {"quote":"copy words from the latest message","reply":"spontaneous '
        'exclamation, three words or less"}. Use no adjectives, descriptions, questions or tags.'),
    SIGHT_QUESTION: (
        'Return {"quote":"copy their question","reply":"one short question about its '
        'appearance"}. You cannot tell from the text alone. No guess or description.'),
}


def occasion_guidance(text):
    """Keep an ordinary report with its actor even when there is no personal goal to recall."""
    if _activity(text):
        return OCCASION
    return ""


def _meets_condition(target, report):
    condition = _UNAIDED.search(target)
    if not condition:
        return True
    offered = _UNAIDED.search(report)
    if not offered:
        return False
    detail, actual = target[condition.start():], report[offered.start():]
    actual = re.split(r",|\bwith\b", actual, maxsplit=1, flags=re.I)[0]
    required = _features(detail)
    return required <= _features(actual) if required else terms(detail) <= terms(actual)


def _uncertain(text):
    return ("?" in text or re.search(r"\b(?:if|suppose|imagined?|would have|almost|pretend|"
                                 r"couldn['’]t|could not|failed|no answer|didn['’]t get through)\b",
                                 text, re.I))


def _attempts(text, report):
    """Keep the task and condition together for both new and archived reports."""
    for action in report.finditer(text):
        clause = re.split(r"[!?;]|\.(?!\d)", text[action.end():], maxsplit=2)
        event = clause[0]
        if re.search(r"\b(?:part of|some of|half of|except|only|but|until|instead of|"
                     r"not|never|and|one (?:section|part|page) of)\b", event, re.I):
            continue
        qualifier = event
        if len(clause) > 1 and _UNAIDED.match(clause[1].lstrip()):
            qualifier += " " + clause[1]
        yield event, qualifier


def _retired(text, report, required, portion, target):
    if not required <= _subject(text) or _uncertain(text):
        return False
    if any(_DROP.search(line) and required <= _subject(line)
           for line in re.split(r"[!?;]|\.(?!\d)", text)):
        return True
    return any(required <= _subject(event) and (portion or not _PORTION.search(event))
               and _meets_condition(target, qualifier)
               for event, qualifier in _attempts(text, report))


def check_milestone(text, db, owner, key, current_id):
    # Keep archive reads off unrelated turns. A request for a practical action has priority.
    if _uncertain(text):
        return PracticalAnswer()
    for goal_verb, report in _PAIRS:
        event, qualifier = next(_attempts(text, report), ("", ""))
        topics = _subject(event)
        if not topics:
            continue
        rows = remarks(db, owner, key, current_id)
        later = []
        for row in reversed(rows):
            if row["role"] != "user":
                continue
            content = row["content"]
            goal = _GOAL.search(content)
            aim = re.split(r"[!?;]|\.(?!\d)", content[goal.end():], maxsplit=1)[0] if goal else ""
            verb = goal_verb.match(aim)
            if verb:
                target = aim[verb.end():]
                task = re.split(r"\b(?:without|from memory|on my own|by myself)\b", target,
                                maxsplit=1, flags=re.I)[0]
                required = _subject(task)
                portion = _PORTION.search(task)
                if required and required <= topics and (portion or not _PORTION.search(event)):
                    if any(_retired(p, report, required, portion, target) for p in later):
                        return PracticalAnswer()
                    if not _meets_condition(target, qualifier):
                        return PracticalAnswer()
                    guidance = MILESTONE + "\n" + evidence([row])
                    # For a simple logistical update the actual news can be acknowledged
                    # verbatim. Avoid inferring how smoothly the reported action went.
                    news = re.split(r"[.!]\s+", text.strip().rstrip(".!"))[-1]
                    if re.fullmatch(r"(?:the |our )?(?:doors?|recital|meeting|show|event|"
                                    r"practice|class|rehearsal) (?:opens?|starts?|ends?|finished|"
                                    r"moved|is at)\b[^!?;]{1,70}", news, re.I):
                        return PracticalAnswer(guidance, f"Got it, {news[0].lower()}{news[1:]}. "
                                               f"You got to {aim} just like you hoped.")
                    return PracticalAnswer(guidance)
            later.append(content)
        return PracticalAnswer()
    return PracticalAnswer()
