"""Select a conversation-local response to what the storyteller cared about."""
from itertools import islice
import re

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.perspective_sources import terms


_STAKE = re.compile(
    r"\b(?:I (?:really |just )?(?:want(?:ed)?|hope[ds]?|promised|care[ds]? about|"
    r"was (?:hoping|counting on|looking forward to|worried|nervous))|"
    r"it (?:matters|mattered|means a lot) to me)\b", re.I,
)
_OUTCOME = re.compile(
    r"\b(?:finished|ended up|went back|picked|chose|chosen|made|got|landed|"
    r"turned (?:up|out)|accepted|declined|ran out|showed up|left out|"
    r"worked|won|lost|cancelled|canceled|didn't|did not|finally)\b", re.I,
)
_COMMON = set(
    "the and for with that then said they them there their this from just have had has "
    "but her she his him you were was very some back went really wanted hope hoping "
    "promised like after before would didn't made ended finished got finally first last".split()
)
STAKE_GUIDANCE = (
    "The storyteller has just given the outcome. Use a single warm line. Connect this "
    "specific event to what the user explicitly wanted. The same person in a different "
    "story is insufficient. Stay within the facts: others' feelings, things happening off "
    "stage, and a next step actually taking place are all unknown."
)


def _anchors(text):
    return set(re.findall(r"[^\W\d_]{3,}", text.casefold())) - _COMMON


_ANTICIPATION = re.compile(
    r"(?:^|[.!?;,]\s*|\bbut\s+)I(?:['’]m| am) (?:really |still )?"
    r"(?:excited|looking forward|happy|thrilled|pleased)\b|"
    r"\bI (?:can['’]t wait|love the idea)\b", re.I)
_CONCERN = re.compile(
    r"\bI(?:['’]m| am) (?:a (?:little|bit) |still )?(?:worried|nervous|uneasy|concerned)\b|"
    r"\bI (?:just |still )?worry\b|\b(?:and|but) (?:a (?:little|bit) )?"
    r"(?:worried|nervous|uneasy|concerned) (?:about|that)\b", re.I)
_PLEASURE = re.compile(
    r"(?:^|[.!?]\s+)I(?:(?:['’]m| am| was) (?:really )?looking forward to| can['’]t wait to) "
    r"(?P<subject>[^.!?;]+)[.!]?(?=$|\s)", re.I)
_MISSED = re.compile(
    r"(?:^|[.!]\s+)(?:(?:it['’]s |what )?a shame |shame |too bad |I wish )?"
    r"(?:I|we) (?:never (?:got to|heard|saw|caught)|didn['’]t (?:get to|hear|see|catch)|"
    r"missed(?: out on)?|"
    r"hadn['’]t missed) (?P<subject>[^.!?;]+)[.!]*$", re.I)
_EXPERIENCE_WORDS = {"hear", "heard", "hearing", "seeing", "see", "saw", "watch",
                     "watching", "telling", "tell", "think", "missed", "getting"}
_PRACTICAL_ASK = re.compile(
    r"(?:^|[.!?]\s+)(?:which [\w -]{1,35} (?:do I|should I|gets|goes)|"
    r"where (?:is|do|should|can)|what time|"
    r"how (?:do|can) I)\b[^?!.]*\?", re.I)
PRACTICAL_FIRST = (
    "They have a practical question. Give the answer using the information they supplied. "
    "If the essential detail is missing, ask for it. Your earlier anticipation can wait. "
    "Speak to them from the conversation. Leave carrying things or physically guiding them "
    "to someone on the scene."
)
MISSED_GUIDANCE = (
    "They have chosen to come back to something they missed. Compare it with what you "
    "personally looked forward to. You may share a little disappointment or just hear "
    "theirs. Anticipating their account lets you care about how it turned out. It gives "
    "you no firsthand experience of the event. Treat a practical update literally. "
    "If they say a task is finished, any further outcome is theirs to tell you."
)


def anticipated_pleasure(text, earlier_remarks):
    """Pair her anticipation with the speaker's words about what they missed."""
    if "?" in text or not (missed := _MISSED.search(text.strip())):
        return None
    subject = terms(missed["subject"]) - _EXPERIENCE_WORDS
    for remark in earlier_remarks:
        own = re.sub(r'“[^”]*”|"[^"]*"', "", remark)
        for match in _PLEASURE.finditer(own):
            if subject & terms(match["subject"]):
                return match[0].lstrip(".!? ").strip(), missed[0].lstrip(".! ").strip()
    return None


def recall_anticipation(words):
    """Put her original first-person remark in the past when she chooses to share it."""
    words = re.sub(r"^I(?:['’]m| am) ", "I was ", words, count=1, flags=re.I)
    return re.sub(r"^I can['’]t wait to ", "I'd hoped to ", words, count=1, flags=re.I)


MIXED_OUTLOOK = (
    "You expressed anticipation about one part of this situation and concern about another. "
    "Read the speaker's update for what actually happened. A completed check can settle the "
    "specific worry it tested. A plan or a partial check leaves the result open. Enjoy good "
    "news about a different part on its own. Follow the subject they chose. You can leave "
    "the other feeling unspoken. If asked how things stand, use their latest report about "
    "that particular cause. Keep the reply conversational."
)
_WAY_OUT = re.compile(
    r"(?:^|[.!?;]\s+)(?:(?:we|you) (?:can|could)|(?:we|you) (?:always )?have the option to|"
    r"what if (?:we|you))\s+[^.!?;]{0,100}?\b(?:leave|stop|skip|switch|cancel|"
    r"head (?:out|home|back)|take a break|opt out|turn back|change (?:our|your) mind)\b", re.I)
_OFFER_FOLLOWUP = re.compile(
    r"\b(?:does (?:that|having .{2,40}) (?:help|change|make)|how does that feel|"
    r"how do you feel (?:now|about (?:that|it|going|trying)\s*\?)|"
    r"would you (?:feel|be) .{0,15}(?:better|comfortable|interested)|still (?:worried|nervous))\b",
    re.I)
_DEPENDENCY = re.compile(
    r"\b(?:if|unless|provided|assuming|as long as|depends? on|only (?:way|option)|"
    r"confirm(?:s|ed|ation)?|fell through|cancelled|canceled|no longer|can['’]t|cannot)\b", re.I)


_INDIRECT_OPTION = re.compile(
    r"(?P<option>(?:there(?:['’]s| is| are)|we(?:['’]ve| have) (?:booked|got|arranged)|"
    r"the) [^.!?;“”\"\n]{0,110}\b(?:shuttles?|buses|bus|trains?|ride|lift|way home|"
    r"exit|refund|break|backup|alternative|escape route|return ticket)\b"
    r"[^.!?;“”\"\n]{0,100}[.!])\s+"
    r"(?:does that help|does that make you feel (?:any )?better|how does that feel)\?", re.I)


def fallback_offer(text):
    """Identify the proposal sentence for routing and quote verification."""
    if indirect := _INDIRECT_OPTION.fullmatch(text.strip()):
        return indirect["option"]
    for sentence in re.split(r"(?<=[.!?;])\s+", re.sub(r'“[^”]*”|"[^"]*"', "", text)):
        offer = _WAY_OUT.match(sentence.strip())
        if offer and not re.search(r"\b(?:not|never|no|cannot|can['’]t|unable)\b", offer[0], re.I):
            return sentence.strip()
    return ""


def qualified_fallback(report):
    return bool(_INDIRECT_OPTION.fullmatch(report.strip())
                or _DEPENDENCY.search(re.sub(r"\bwhat if\b", "", report, flags=re.I)))


def fallback_reaction(result, followup):
    """Keep her chosen reaction consistent with her reading of the option's availability."""
    available = result.get("available")
    reassured = result.get("reassured")
    if ("available" not in result or available is not None and type(available) is not bool
            or type(reassured) is not bool):
        return ""
    if followup:
        if available is None:
            return ("A little, if it works out." if reassured else
                    "I'm still uneasy until I know we can actually do that.")
        if available:
            return ("Yeah, having the choice helps." if reassured else
                    "I still feel uneasy, even with that option.")
        return ("It's easier knowing where we stand, but that way out is gone." if reassured else
                "I still have the same worry, especially with that option gone.")
    if available is None:
        return ("It helps a little to know it might work. I wouldn't count on it yet."
                if reassured else "I'd want to know whether that's possible before going.")
    if available:
        return ("Knowing we have that choice makes me more comfortable giving it a try."
                if reassured else "I like having the choice. I'm still uneasy, though.")
    return ("It helps to know where we stand, even if that option has fallen through."
            if reassured else "I'd still worry about going without that way out.")


FALLBACK_GUIDANCE = (
    "They offered an option while you were considering something. Recall the specific reason "
    "you felt uneasy. Read their whole message for what the option depends on and whether "
    "that has come through. Decide whether it changes how willing you feel to try. "
    "A choice about staying can matter even before anyone uses it. Another person's problem "
    "may be untouched by the offer. Keep an offered fallback distinct from a decision, a "
    "completed event or a guarantee. A nearby service alone leaves its route, booking and "
    "suitability open. A brief personal reaction is enough."
)


def mixed_outlook_guidance(text, history):
    """A shared practical worry belongs to this exchange, not to relationship affect."""
    if not text.strip():
        return ""
    if anticipated_pleasure(text, (r.content for r in reversed(history[-5:])
                                   if r.role == "assistant")):
        return MISSED_GUIDANCE
    if (history and history[-1].role == "assistant" and _PRACTICAL_ASK.search(text)
            and _PLEASURE.search(re.sub(r'“[^”]*”|"[^"]*"', "", history[-1].content))):
        return PRACTICAL_FIRST
    # Cover the update and one immediate follow-up using the original exchange.
    for offset, row in enumerate(reversed(history[-3:])):
        if row.role != "assistant":
            continue
        own = re.sub(r'“[^”]*”|"[^"]*"', "", row.content)
        if not _CONCERN.search(own):
            continue
        if offset == 0 and (offer := fallback_offer(text)):
            last = re.split(r"(?<=[.!?])\s+", text.strip())[-1]
            if last.endswith("?") and last != offer and not _OFFER_FOLLOWUP.search(last):
                return ""
            return FALLBACK_GUIDANCE
        if (offset == 2 and history[-2].role == "user" and history[-1].role == "assistant"
                and _OFFER_FOLLOWUP.match(text.strip()) and text.rstrip().endswith("?")
                and not re.search(r"[.!?]\s+|[,;]|\b(?:now that|given that|even if)\b", text, re.I)
                and fallback_offer(history[-2].content)):
            return FALLBACK_GUIDANCE
        if not _ANTICIPATION.search(own):
            continue
        if offset or "?" in text:
            shared_words = _anchors(own) & _anchors(text) - {
                "feel", "feeling", "still", "worried", "excited", "looking", "forward"}
            if not shared_words and not re.search(
                r"\b(?:how (?:do you feel|are you feeling) (?:about (?:it|that)|now)|"
                r"does that (?:help|change)|still worried about (?:it|that))\b", text, re.I
            ):
                continue
        return MIXED_OUTLOOK
    return ""


def concern_clause(text):
    """The part of a mixed outlook that actually names the concern."""
    match = _CONCERN.search(text)
    return re.split(r"[.!?;]", text[match.start():], maxsplit=1)[0] if match else ""


def expressed_outlook(text):
    own = re.sub(r'“[^”]*”|"[^"]*"', "", text)
    return own if _ANTICIPATION.search(own) and _CONCERN.search(own) else ""


_PORTION = re.compile(r"\bI promised (my \w+|[A-Z][\w'-]*) the last "
                      r"(bowl|slice|piece|portion|serving|cup) of ([\w-]+)\b")
_HELPING = re.compile(r"([A-Z][\w'-]*) (?:went back for seconds|had another helping) and "
                      r"(?:finished|emptied) the (pot|dish|pan|bowl|plate)"
                      r"(?: of ([\w-]+))?[.!]?")
_SELECTION = re.compile(r"My ([\w-]+) made the (set list|lineup|programme|program)[.!]?", re.I)
_SUPPORT = re.compile(r"I(?:['’]m| am) (?:really )?(?:rooting|cheering) for "
                      r"([\w’'-]+(?: [\w’'-]+){0,5})[.!]?", re.I)
WIN_GUIDANCE = (
    "They just told you the outcome for someone they were rooting for. You can share their "
    "delight about this win. Let the news carry the reply. The announcement alone tells you "
    "nothing about the performance or your personal taste."
)


def _reading(ending, sources, relevant):
    # These two relations can be phrased from the narrated observations alone.
    # Extra conditions, corrections or a different item stay in ordinary chat.
    if any(re.search(r"\b(?:unless|actually|instead|if|but|used to|no longer|changed my mind|"
                     r"set aside|saved some|already saved)\b", s, re.I) for s in sources):
        return ""
    if any(re.search(r'["“”]|\b(?:said|wrote|quoted)\s*[:,]', s, re.I) for s in relevant):
        return ""
    selection = _SELECTION.fullmatch(ending)
    if selection and len(relevant) == 1:
        item, listing = selection.groups()
        subject = "your " + item.lower()
        obj = re.escape(item)
        hope = re.match(rf"I (?:really )?(?:hoped|was hoping) they'd "
                        rf"(leave my {obj} out|(?:play|include|feature) my {obj})"
                        rf"(?: at the [\w-]+)?[.!]", relevant[0], re.I)
        if hope and "leave" in hope[1].lower():
            return f"So {subject} made the {listing}, even though you'd hoped they'd leave it out."
        if hope:
            return f"There's {subject} on the {listing}. One step closer to what you hoped for."
    helping = _HELPING.fullmatch(ending)
    if not helping:
        return ""
    person = helping[1]
    approval = any(
        re.search(rf"\b{re.escape(person)}'s [\w-]+\.", s)
        and re.search(r"\bI (?:really )?wanted (?:him|her|them) to like it[.!]", s, re.I)
        for s in relevant)
    promises = [m for s in relevant for m in _PORTION.finditer(s)]
    if len(promises) > 1:
        return ""
    if not promises:
        return f"Sounds like {person} liked it. Those seconds are a pretty good sign." \
            if approval else ""
    promise = promises[0]
    if helping[3] and helping[3].casefold() != promise[3].casefold():
        return ""
    if helping[2] == "pot" and promise[2] in ("slice", "piece"):
        return ""
    recipient = promise[1].replace("my ", "your ", 1)
    portion = promise[2]
    # A later statement from the named recipient can settle the promise. A
    # pronoun, an ambiguous update or a new serving arrangement needs the model.
    for s in sources:
        if promise.string == s:
            break
        if re.fullmatch(rf"{re.escape(promise[1])} (?:(?:called to say|said|texted that) "
                        r"(?:she|he|they) (?:already ate and )?)?"
                        r"(?:didn't want|did not want|didn't need) any[.!]?", s, re.I):
            return f"Good thing {recipient} had already passed on that last {portion}."
        if s and (s in relevant or _anchors(s) & _anchors(promise.string)
                  or re.search(r"\b(?:some|any|she|her|he|him|they|them|put it|saved it)\b",
                               s, re.I)):
            return ""
    if approval:
        return (f"Seconds sound like a good sign from {person}. "
                f"Did you get to set that last {portion} aside for {recipient}?")
    return (f"Ah, and you'd promised that last {portion} to {recipient}. "
            "I hope you got to save some.")


_PURPOSE = re.compile(
    r"(?:^|[.!]\s+)(?:I|we) [^.!?;]{2,100}?\b(?:so (?:that )?(?:I|we) (?:could|can|would)|"
    r"in order to) (?P<aim>[^.!?;]+)", re.I)
_REVISED = re.compile(r"\b(?:changed (?:my|our) mind|no longer|decided against|"
                      r"gave up on|never mind|forget that)\b", re.I)
_PROGRESS = re.compile(r"\b(?:left|arrived|approved|confirmed|reopened|opened|started|missed|"
                       r"managed to|came through|went ahead|fell through)\b", re.I)
PURPOSE_GUIDANCE = (
    "The storyteller has just given an update. Read the latest fact against their reason "
    "for taking an earlier step. If they changed their mind or moved to another subject "
    "that shares a word, let the old purpose go. Otherwise, a step going well might give "
    "them a chance at what they wanted. Leave open whether they took that chance unless "
    "they tell you. Respond to a reported success or setback directly. One warm line "
    "is enough. Avoid assuming they were there or adding scene details."
)


def purpose_contract(update):
    # A named destination can occur in an enabling step. A separate clause
    # can describe success or disappointment without repeating any goal words.
    if re.search(r"\b(?:was|got|is|has been) cancell?ed[.!]*$", update, re.I):
        return ('Return {"quote":"copy NEWS verbatim","reply":"brief sympathy about the '
                'cancellation alone"}. The event itself was called off. No other claims '
                'about me or my plans. Plain words, without a question or tags.')
    if re.search(r"\bbut |, yet ", update, re.I):
        return ('Return {"quote":"copy NEWS verbatim","reply":"brief reaction to the last clause"}'
                '. Respond as the person hearing their story. Address them as you. Keep yourself '
                'outside the reported event. No question, metaphor, guess or tags.')
    if re.fullmatch(r"(?:the|my|our) (?!.*\b(?:and|though|I|we|never|too late|missed|"
                    r"without|not|cancelled|canceled)\b)[^,;.!?]+? (?:left|arrived|"
                    r"opened|reopened|started|got approved|approved|got confirmed|"
                    r"confirmed|came through)\b"
                    r"[^,;.!?]*[.!]*", update, re.I):
        return ('Return {"quote":"copy NEWS verbatim","reply":"one short hope addressed '
                'to me as you"}. Only the preliminary step is known. Wish me the chance '
                'to do exactly what I wanted. Copy the original activity word for word, '
                'without a question, extra details, emoji or tags.')
    return ('Return {"quote":"copy NEWS verbatim","reply":"a short conversational '
            'reaction to the final fact in NEWS"}. Give me a warm acknowledgment in '
            'under eight words, without a question, explanation or assumptions. No '
            'scene details, times, tags or recap.')


def story_purpose(ending, sources) -> str | None:
    """Return an aim, an empty string for news alone, or None for ordinary chat."""
    if re.search(r"\b(?:if|unless|might|maybe|suppose|would|could)\b", ending, re.I):
        return None
    subject = terms(ending) - {"left", "got", "made", "finally", "just", "early", "right"}
    revised = bool(_REVISED.search(ending))
    for source in sources:
        source = re.sub(r'“[^”]*”|"[^"]*"', "", source)
        for reason in reversed(list(_PURPOSE.finditer(source))):
            shared = subject & terms(reason[0])
            if not shared:
                continue
            if revised or _REVISED.search(source[reason.end():]):
                return ""
            # A shared modifier can introduce a different subject ("park"
            # versus "park entrance"). Don't supply an old aim on that alone.
            noun = re.match(r"(?:the|my|our) (\w[\w -]*?) (?:reopened|opened|left|arrived|"
                            r"started|closed)\b", ending, re.I)
            if noun and not terms(noun[1].split()[-1]) & shared:
                return ""
            return reason["aim"]
        revised |= bool(_REVISED.search(source))
    return None


REPEAT_REASON = (
    "They gave the reason for the repeat request. Take that explanation as it stands. "
    "React briefly to that detail alone. Leave any opinion about the work open. "
    "No invented motives, pronouns or follow-up questions.")


_PERSON = r"(?:[Mm]y [\w-]+|[A-Z][a-z]+)"
_APPROVAL = re.compile(
    rf"I (?:really )?(?:wanted ({_PERSON}) to|hoped ({_PERSON}) would) "
    r"(?:enjoy|like|love) (?:my|our|the) (?P<work>[\w -]{1,60})[.!]?")
_REPEAT = re.compile(
    rf"({_PERSON}) asked (?:me to (play|sing|read|show|perform|tell) it (again|twice|once more)"
    r"|for (seconds|(?:another|a second) (?:helping|serving|slice|portion|piece))"
    r"|to (see|hear|watch|read|try) (?P<object>it|the [\w -]{1,60}) again)[.!]*")


def _repeat_request(ending, setup):
    """Only connect a voluntary repeat to the named person's hoped-for reaction."""
    event, _, reason = ending.partition(" because ")
    request = _REPEAT.fullmatch(event)
    aim = _APPROVAL.fullmatch(setup)
    if not request or not aim or re.search(r"\b(?:if|unless|but|instead|and|or)\b", setup):
        return PracticalAnswer()
    target = aim[1] or aim[2]
    if any(w in {"He", "She", "They", "It", "Someone"} for w in (request[1], target)):
        return PracticalAnswer()
    person = re.sub(r"^[Mm]y ", "your ", request[1])
    if reason:
        return PracticalAnswer(REPEAT_REASON)
    subject = person[0].upper() + person[1:]
    if request[4]:
        reaction = request[4][0].upper() + request[4][1:] + "!"
    elif request[5]:
        reaction = f"{subject} asked to {request[5]} {request['object']} again!"
    else:
        reaction = f"{subject} wanted you to {request[2]} it {request[3]}!"
    same_work = request["object"] in (None, "it", "the " + aim["work"])
    if same_work and request[1].casefold() == target.casefold():
        reply = f"{reaction} That's an encouraging sign, given what you were hoping for."
    elif request[4]:
        reply = f"{reaction} I love that {person} asked for more."
    else:
        reply = f"{reaction} I love that."
    return PracticalAnswer(STAKE_GUIDANCE, reply)


def check_stakes(text, recent_users=()):
    if not text or "?" in text or not (
            " asked " in text or _OUTCOME.search(text) or _PROGRESS.search(text)):
        return PracticalAnswer()
    if re.search(r"(?:^|[.!]\s+)(?:please|write|tell me|explain|translate|summarize|"
                 r"help|imagine|what if)\b", text, re.I):
        return PracticalAnswer()
    sentences = re.split(r"(?<=[.!])\s+|\n+", text.strip())
    ending = sentences[-1]
    if " asked " in ending and len(sentences) <= 2:
        recent_users = tuple(islice(recent_users, 5))
        setup = sentences[0] if len(sentences) == 2 else next(iter(recent_users), "")
        response = _repeat_request(ending, setup.strip())
        if response.guidance:
            return response
    outcome = _OUTCOME.search(ending)
    if not outcome and not _PROGRESS.search(ending):
        return PracticalAnswer()
    anchors = _anchors(ending)
    setup = " ".join(sentences[:-1])
    sources = [setup, *islice(recent_users, 5)]
    # Only link an explicit, still-current declaration of support to its named winner.
    support = _SUPPORT.fullmatch(next((s.strip() for s in sources if s.strip()), ""))
    if support and re.fullmatch(re.escape(support[1]) + r" (?:just |finally )?won"
                                r"(?: (?:a|an|the|her|his|its|their)(?: [\w’'-]+){0,5} "
                                r"(?:award|prize|trophy|contest|competition|final))?[.!]*",
                                ending, re.I):
        return PracticalAnswer(WIN_GUIDANCE)
    relevant = [s for s in sources if outcome and _STAKE.search(s) and anchors & _anchors(s)]
    if not relevant:
        return PracticalAnswer(PURPOSE_GUIDANCE if story_purpose(ending, sources) is not None
                               else "")
    notes = [STAKE_GUIDANCE]
    if any(re.search(r"\bI promised\b", s, re.I) for s in relevant):
        notes.append("A promise was made. Check whether the intended recipient later released "
                     "it. If so, treat it as settled. Otherwise, if the outcome uses up what "
                     "was promised, acknowledge the tension. Whether any was saved is unknown.")
    if len(relevant) > 1:
        notes.append("Two earlier stakes may matter at once. In one line acknowledge both "
                     "the welcome part of this outcome and its possible cost.")
    if re.search(r"\b(?:list|shortlist|lineup|programme|program|picked|chosen|selected)\b",
                 ending, re.I):
        notes.append("Selection is the event. Compare inclusion with the direction of the "
                     "user's wish. The performance itself is still unreported.")
    return PracticalAnswer(" ".join(notes), _reading(ending, sources, relevant))
