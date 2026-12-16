"""Separate an offer made for somebody's sake from what each speaker wants."""
import json
import re
from datetime import timedelta

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.spoken_count import COUNT, count_value
from app.core.infra import timephrase


_EXPLANATION = re.compile(
    r"(?:^|[.!]\s+)(?:oh,? |actually,? |honestly,? )?i (?:only |just )?"
    r"(?:suggested|offered|picked|chose|said|thought we could)\b[^.!?\n]{1,110}?\b"
    r"(?:because i (?:thought|figured|assumed) you\b|for your sake\b|to make it easier for you)",
    re.I,
)
_OFFER = re.compile(
    r"(?:^|,\s+but\s+|[.!]\s+)(?:we (?:can|could)|i(?:'m| am) happy to|let's)\b[^.!?\n]{0,100}"
    r"\bif (?:you(?:'re| are| want| would|'d| need| feel| prefer)|"
    r"(?:that|it|this) (?:(?:suits|helps) you|works for you)|"
    r"(?:that|it|this)(?:'s| is) (?:easier|better|more convenient) for you)\b|"
    r"\bi (?:only |just )?(?:suggested|offered) [^.!?\n]{1,60}for your sake\b", re.I,
)
_LOOK_BACK = re.compile(
    r"(?:(?:thinking|looking) back to (?:the |that |our )?(?P<subject>[^,.?!]{1,65}),\s*)?"
    r"(?:what did (?:we (?:each |both )?want|i (?:say i )?want(?:ed)?,? and "
    r"what did you want)|did either of us (?:actually )?(?:prefer|want) "
    r"(?P<option>[\w' -]{1,60}))\?", re.I,
)
_WISH = re.compile(
    r"^i(?:'d| would) (?:really )?(?:love|like|rather|prefer)\b|"
    r"^i (?:really )?(?:want|prefer)\b", re.I,
)
_LIMIT = re.compile(r"\bI (?:do |really )?(?:need to|have to|must|can't|cannot)\b", re.I)
_FLEXIBLE = re.compile(r"\b(?:either(?:'s| is| works)|fine (?:with|by) me|no preference)\b", re.I)
_ASKED_BEFORE = re.compile(r"(?:^|[.!]\s+)(?:had|did) you (?:actually |ever )?(?:say|said) you "
                           r"wanted [\w' -]{1,80}\?$", re.I)
_OFFER_ONLY = "I offered to go along with you. That offer left my own preference open."
_BARE_EITHER = re.compile(r"(?:honestly,? )?(?:either(?:'s| is) fine(?: with me)?|"
                          r"either works(?: for me)?|i have no preference)[.!]?", re.I)
CHOICE_GUIDANCE = (
    "Two people are choosing what they think the other wants. Start with the user's own "
    "clarification. Answer in first person as Aiko, with your own earlier wish when the "
    "source establishes it. A considerate offer can differ from a private wish. Acknowledge "
    "a practical constraint immediately. Let either person have a different preference. "
    "Stay with this one decision and speak naturally in one or two sentences."
)
CHOICE_CONTRACT = ('Return {"quote":"their final wish, constraint or flexibility verbatim",'
                   '"reply":"one or two sentences"}. When they state a preference, begin with '
                   'YOUR earlier wish in first person and take theirs as stated. For a '
                   'constraint, accept it without pressure. If either works, choose freely. '
                   'End there without inventing logistics or reasons.')
LIMIT_GUIDANCE = ("A considerate offer has met a real constraint. Accept what the person "
                  "needs to do. Leave extra time, others' actions and success open unless "
                  "confirmed. Their hopes alone settle none of those.")
LIMIT_CONTRACT = ('Return {"quote":"their exact constraint","reply":"brief acceptance"}. '
                  'Acknowledge ONLY the action they need to take now. Stop there. '
                  'No promises, predictions, alternatives or questions.')


_URGENT = re.compile(
    r"(?:but )?i (?:do |really )?(?:need to|have to|must) "
    r"(?P<action>[\w '’-]{2,65}?) (?:right )?now"
    r"(?: (?:to|for) [\w '’-]{2,65})?[.!]?", re.I)
_STAY = re.compile(r"(?:should|shall|could|can) we (?:stay|wait|leave|go)\?", re.I)


def _immediate_need(text):
    """Acknowledge one direct obligation without predicting anyone else's response."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    if _STAY.fullmatch(parts[-1]):
        parts.pop()
    if parts and re.fullmatch(r"I hope [^.!?]+[.!]?", parts[-1], re.I):
        parts.pop()
    if not parts or not (need := _URGENT.fullmatch(parts.pop())):
        return ""
    # Don't settle a revised, hypothetical or multi-part decision from one clause.
    if any(not _EXPLANATION.match(p) and not re.fullmatch(
            r"(?:my|our|the) [\w-]+ said they (?:can't|cannot) [\w -]+[.!]", p, re.I)
            for p in parts):
        return ""
    if re.search(r"\b(?:if|unless|but|or|and|maybe|except|actually|instead|not|"
                 r"you|your|me|myself)\b|n['’]t\b", need[0][need.start("action"):], re.I):
        return ""
    if need["action"].casefold() in {"leave", "go", "head out"}:
        return "Of course. I won't keep you."
    action = re.sub(r"\bmy\b", "your", need["action"], flags=re.I)
    if action.casefold().startswith("go "):
        return f"I'll let you {action}."
    return f"You need to {action} now. That comes first."


_DURATION = rf"({COUNT}) (seconds?|minutes?|hours?)"
_WINDOW = re.compile(
    rf"(?:^|[.!] +)(?:my (?:only |last )?[\w-]+ (?:leaves|starts|departs) in "
    rf"|I have ){_DURATION}(?: left)? (?:and|but) (?:the |our )?[\w -]{{1,40}} "
    rf"(?:takes|lasts|is) {_DURATION}(?: long)?[.!] *"
    r"(?:(?:shall|should|can|could) we (?:stay|go|leave|wait|fit it in)\?)?$", re.I)


_WAIT_OFFER = re.compile(
    r"(?:(?P<hope>i (?:hope|think|guess) )(?:my|our|the) [\w-]+ (?:will|can)|"
    r"(?:my|our|the) [\w-]+ (?:(?P<maybe>might|may)|"
    r"(?:confirmed|said) they(?:'ll| will)|agreed to)) wait"
    rf"(?: (?:for )?{_DURATION})?[.!]", re.I)


def _seconds(n, unit):
    scale = {"hour": 3600, "minute": 60, "second": 1}
    return count_value(n) * scale[unit.lower().rstrip("s")]


def _waiting_time(text, wishes):
    """Distinguish a reported commitment from a possibility in a simple exchange."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip().replace("’", "'"))
    if not _STAY.fullmatch(parts[-1]):
        return ""
    parts.pop()
    if parts and _EXPLANATION.match(parts[0]):
        parts.pop(0)
    if not parts or not (offer := _WAIT_OFFER.fullmatch(parts[0])):
        return ""
    activity = None
    if len(parts) == 2:
        activity = re.fullmatch(
            rf"(?:the|our) [\w -]{{1,40}} (?:takes|lasts) ({COUNT})(?: (minutes?|hours?|"
            r"seconds?))?[.!]", parts[1], re.I)
        if not activity:
            return ""
    elif len(parts) > 2:
        return ""
    wish = (wishes[-1].rstrip(".!") + ". " if wishes and
            terms(wishes[-1]) & terms(parts[-1]) else "")
    if offer["hope"] or offer["maybe"]:
        return wish + "I wouldn't count on extra time until they've agreed to wait."
    duration = f" {offer[3]} {offer[4]}" if offer[3] else ""
    answer = wish + f"They said they'd wait{duration}."
    if activity and activity[2] and not offer[3]:
        return answer + f" Would that cover the full {activity[1]} {activity[2]}?"
    if activity and activity[2] and offer[3]:
        spare = _seconds(offer[3], offer[4]) - _seconds(activity[1], activity[2])
        if spare < 0:
            for unit, scale in (("hour", 3600), ("minute", 60), ("second", 1)):
                if spare % scale == 0:
                    gap = -spare // scale
                    return answer + f" We'd be {gap} {unit}{'s' if gap != 1 else ''} short."
        if spare == 0:
            return answer + " That's just enough for the activity itself, with no time to spare."
        return answer + " The activity itself fits in that time."
    return answer


def _time_conflict(text, wishes):
    """Compare only an explicit remaining window and the full activity duration."""
    pair = _WINDOW.search(text.strip())
    if not pair:
        return ""

    if _seconds(pair[1], pair[2]) >= _seconds(pair[3], pair[4]):
        return ""
    conflict = (f"The full {pair[3]} {pair[4]} won't fit in the "
                f"{pair[1]} {pair[2]} you have left.")
    if wishes and terms(wishes[-1]) & terms(pair[0]):
        return f"{wishes[-1].rstrip('.!')}, but {conflict[0].lower()}{conflict[1:]}"
    return conflict


def _exchange(history, end, explanation):
    if end == 0 or history[end - 1].role != "assistant":
        return None
    offer = history[end - 1].content
    if not _OFFER.search(unquoted_text(offer)) or len(offer) > 400:
        return None
    stamp = timephrase.parse_iso(history[end - 1].created_at)
    if not stamp:
        return None
    rows = [row for row in history[max(0, end - 4):end]
            if (at := timephrase.parse_iso(row.created_at))
            and timedelta() <= stamp - at <= timedelta(minutes=15)]
    body = unquoted_text(explanation)
    if not _EXPLANATION.search(body):
        if (len(rows) < 2 or rows[-2].role != "user"
                or not _OFFER.search(unquoted_text(rows[-2].content))):
            return None
        # A short answer can settle two adjacent offers without explaining them again.
        if not (_BARE_EITHER.fullmatch(body) or _LIMIT.match(body) and "?" not in body
                and terms(body) & terms(rows[-2].content + " " + offer)):
            return None
    if any("[[" in line or "<|" in line or "\n" in line for line in
           [explanation, *(row.content for row in rows)]):
        return None
    wishes = []
    for row in rows:
        if row.role == "assistant" and len(row.content) <= 400:
            for sentence in re.split(r"(?<=[.!?])\s+", row.content):
                # Keep the wish preceding a conditional offer in the same sentence.
                offer_clause = _OFFER.search(sentence)
                if offer_clause and offer_clause.group().startswith(","):
                    sentence = sentence[:offer_clause.start()].strip()
                if re.match(r"(?:actually,? )?(?:never mind|i (?:changed my mind|no longer|"
                            r"don't want))\b",
                            unquoted_text(sentence), re.I):
                    wishes.clear()
                if (_WISH.match(unquoted_text(sentence)) and len(sentence) <= 180
                        and not re.search(r"\bif\b", sentence, re.I)):
                    wishes.append(sentence)
    return rows, wishes, offer, explanation


def _named_exchange(lookup, history, explanation):
    exchange = _exchange(history, len(history), explanation)
    if exchange:
        topic = terms(" ".join(row.content for row in exchange[0]) + " " + explanation)
        if (lookup["subject"] and not terms(lookup["subject"]) <= topic
                or lookup["option"] and not (terms(lookup["option"]) & topic)):
            return None
    return exchange


def _archived_choices(lookup, db, owner, key, current_id):
    subject = terms(lookup["subject"] or "")
    if not db or not subject:
        return []
    histories = {}
    found = []
    for row in remarks(db, owner, key, current_id):
        if row["session_id"] == key:
            continue
        last = histories.setdefault(row["session_id"], [])
        body = unquoted_text(row["content"])
        if (row["role"] == "user" and last and last[-1]["role"] == "assistant"
                and _OFFER.search(unquoted_text(last[-1]["content"]))
                and (_EXPLANATION.search(body) or _BARE_EITHER.fullmatch(body)
                     or _LIMIT.match(body))
                and subject <= terms(" ".join(r["content"] for r in last) + " " + body)):
            prior = db.get_messages_before(row["session_id"], before_id=row["message_id"], limit=4)
            clarified = timephrase.parse_iso(row["created_at"])
            offered = timephrase.parse_iso(prior[-1].created_at) if prior else None
            if (clarified and offered
                    and timedelta() <= clarified - offered <= timedelta(minutes=15)):
                match = _named_exchange(lookup, prior, row["content"])
                if match:
                    found.append(match)
                    if len(found) == 2:
                        break
        last[:] = [*last[-3:], row]
    return found


STATED_WISHES = "Both have now stated a preference. Work from those two wishes alone."


def _present_wish(message, wishes):
    """Retire a courtesy option only when both speakers have stated a clear wish."""
    first, separator, last = message.partition(". ")
    if (len(wishes) != 1 or not separator or not _EXPLANATION.match(first)
            or not _WISH.match(last)
            or re.search(r"\b(?:but|need|must|can't|have to|cannot|unless|except)\b", first, re.I)):
        return ""
    if any(not re.fullmatch(r"[\w'’ -]{4,100}[.!]?", line)
           or re.search(r"\b(?:if|unless|but|or|that|it|either|instead|need|must|can't|"
                        r"only|except|have to|cannot|then|one)\b", line, re.I)
           for line in (last, wishes[0])):
        return ""
    return last


_MY_PICK = re.compile(
    r"(?:that works[.!] )?(?:what (?:suits|works for) you|"
    r"(?:what|which)(?: time| one| option)? (?:would|do) you prefer(?: yourself)?)\?", re.I)


def _own_followup(message, history):
    if (len(history) < 4 or history[-1].role != "assistant" or history[-2].role != "user"
            or not _MY_PICK.fullmatch(message.strip())):
        return ""
    last = history[-1]
    if re.search(r"\b(?:actually|changed my mind|instead|now I|rather|no longer)\b",
                 last.content, re.I):
        return ""
    previous = _exchange(history, len(history) - 2, history[-2].content)
    if not previous or not _present_wish(previous[3], previous[1]):
        return ""
    started = timephrase.parse_iso(history[-3].created_at)
    ended = timephrase.parse_iso(last.created_at)
    if not started or not ended or not timedelta() <= ended - started <= timedelta(minutes=15):
        return ""
    return previous[1][0]


def check_consideration(text, history, *, db=None, owner="", key="", current_id=None):
    if not text or len(text) > 400:
        return PracticalAnswer()
    body = unquoted_text(text)
    if wish := _own_followup(text, history):
        return PracticalAnswer("Give your stated wish for this choice.", wish)
    recalling = False
    if _EXPLANATION.search(body) or _BARE_EITHER.fullmatch(body) or _LIMIT.match(body):
        exchange = _exchange(history, len(history), text)
    elif (lookup := _LOOK_BACK.fullmatch(body)):
        # A later question can refer to an exchange still in the conversation.
        # Do not let the generated acknowledgment replace either speaker's source.
        exchange = None
        if (len(history) >= 3 and history[-1].role == "assistant" and history[-2].role == "user"
                and len(history[-2].content) <= 400):
            exchange = _named_exchange(lookup, history[:-2], history[-2].content)
        if not exchange:
            found = _archived_choices(lookup, db, owner, key, current_id)
            if len(found) > 1:
                reply = "Which occasion do you mean? I remember more than one choice there."
                return PracticalAnswer(reply, reply)
            exchange = next(iter(found), None)
        recalling = True
    else:
        return PracticalAnswer()
    if not exchange:
        return PracticalAnswer()
    _, wishes, offer, explanation = exchange
    sources = json.dumps({"your earlier personal preference": wishes,
                          "your considerate offer": offer, "their clarification": explanation},
                         ensure_ascii=False)
    if recalling:
        instruction = ("Report what each person said about this occasion. Say who offered what "
                       "for whose sake. The user's guess is their reason for offering. "
                       "Their actual preference comes from their clarification. A constraint "
                       "establishes what they needed to do. Either option is a complete answer. "
                       "Keep any unreported preference or eventual outcome open.")
        # Quote a contiguous source span. A final question adds no preference.
        stated = re.sub(r"(?<=[.!])\s+[^.!?]+\?$", "", explanation.strip())
        own = f'I said, “{wishes[-1]}”' if wishes else _OFFER_ONLY
        if stated and not stated.endswith("?"):
            return PracticalAnswer(instruction + "\n" + sources, f'You said, “{stated}” {own}')
    elif _ASKED_BEFORE.search(body):
        instruction = ("Answer their factual question about what you had said before this turn. "
                       "If you only made a considerate offer, say plainly that you hadn't said "
                       "which you wanted in that exchange. Do not invent a private feeling.")
        if not wishes and body.count("?") == 1 and " and " not in body.split(".")[-1].lower():
            return PracticalAnswer(instruction + "\n" + sources, _OFFER_ONLY)
    elif conflict := _time_conflict(body, wishes):
        return PracticalAnswer(LIMIT_GUIDANCE + "\n" + conflict + "\n" + sources, conflict)
    elif _LIMIT.search(body):
        guidance = LIMIT_GUIDANCE + "\nTheir original words: " + json.dumps(
            explanation, ensure_ascii=False)
        return PracticalAnswer(guidance, _immediate_need(explanation))
    elif re.search(r"\b(?:wait|hold|extend|extension|extra time)\b", body, re.I):
        if reply := _waiting_time(explanation, wishes):
            return PracticalAnswer(CHOICE_GUIDANCE + "\n" + sources, reply)
        instruction = ("Distinguish a confirmed arrangement from hoped-for extra time. "
                       "Count only confirmed time. If uncertain, keep any suggestion "
                       "conditional. The user's arrangements belong to them. Express your "
                       "preference without claiming what someone else is doing now.")
    elif len(re.findall(r"\b(?:minutes?|hours?|seconds?)\b", body, re.I)) >= 2:
        instruction = ("Compare the time needed with the time available first. If it won't "
                       "fit, respect their deadline even if you wish you could stay. "
                       "If it fits, decide for yourself. Don't invent another arrangement.")
    elif current := _present_wish(explanation, wishes):
        facts = {"your earlier personal preference": wishes, "their clarification": current}
        return PracticalAnswer(CHOICE_GUIDANCE + "\n" + STATED_WISHES + "\n"
                               + json.dumps(facts, ensure_ascii=False))
    elif _FLEXIBLE.search(body):
        instruction = ("They are fine with either option. Speak for yourself and make your own "
                       "choice if you want to. Leave their private leanings open.")
    else:
        instruction = ("Tell them YOUR wish directly in the first person, using your own earlier "
                       "words if they fit. Then respond to what they actually want now. If the "
                       "two wishes agree, say so naturally. Keep this to one or two sentences.")
    return PracticalAnswer(CHOICE_GUIDANCE + "\n" + instruction
                           + " Your offer shows consideration. "
                           "Ground any claim about your earlier wish in your own words. "
                           "Quoted conversation evidence:\n" + sources)
