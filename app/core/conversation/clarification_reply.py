"""Render a model's request for clarification as one grounded question."""

import re

from app.core.conversation.adjacent_news import NEWS_HANDOFF, adjacent_status
from app.core.conversation.alternative import alternative_guidance
from app.core.conversation.choice_evidence import COUNT_CUTOFF
from app.core.conversation.conversation_link import (
    CONNECTION_GUIDANCE, REPORT_CONTRACT, asks_for_connection,
)
from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import terms
from app.core.conversation.personal_milestone import personal_step, shared_sight
from app.core.conversation.playful_reply import (
    CALLBACK_GUIDANCE, OFFER_GUIDANCE, asks_for_personal_callback,
)
from app.core.conversation.shared_item import shared_item_guidance
from app.core.conversation.lookup_request import LOOKUP_GUIDANCE, asks_for_lookup


CLARIFICATION_GUIDANCE = (
    "Decide whether the latest request can be answered from the conversation and any tool "
    "results. If the user has already answered a clarification, use their answer. For a clear "
    "request or a harmless default, give the useful answer directly. Don't add a question just "
    "to close a concrete answer. When recalling something, stick to the reported facts and "
    "keep unknown causes and outcomes open.\n"
    "If two plausible referents, an unclear goal, or a missing essential input block the "
    "answer, the entire reply must be one of these tags. The app turns it into a short "
    "question. Output the tag alone, with no guesses, examples, greeting, or explanation. "
    "Even a question can imply a shared past. Ask for the missing detail without inventing "
    "a connection to yourself.\n"
    "[[clarify:reference]] — which person, thing, or event?\n"
    "[[clarify:goal]] — what does the user want to accomplish?\n"
    "[[clarify:time]] — what time? [[clarify:place]] — where?\n"
    "[[clarify:requirement]] — what requirement? [[clarify:detail]] — another essential detail.\n"
    "Two drafts and the user says 'review that one': [[clarify:reference]]\n"
    "User says 'help with my project' without asking for an outcome: [[clarify:goal]]\n"
    "A message needs an exact time the user hasn't provided: [[clarify:time]]\n"
    "User says 'use the second draft and suggest a heading': suggest one heading."
)

CURRENT_REPLY_GUIDANCE = (
    "Reply to the latest user message. A necessary clarification is a single [[clarify:…]] tag, "
    "with no lead-in or guessed options. Otherwise give the requested answer. When they ask "
    "what happened, give the remembered action and observed result without diagnosis or advice. "
    "For everyday news, an earlier wish can stay in the background. More time, money or "
    "space alone leaves open whether another activity fits and whether they chose it.\n"
    "Answer a simple fact directly. Only allude to shared history with a specific supporting "
    "message or recalled exchange. Let a relevant detail fit naturally, keeping the speaker "
    "and limits of the account intact. Otherwise omit the callback. For a straightforward "
    "question, one friendly sentence is enough."
)

SHARED_PAST_GUIDANCE = (
    "Check who actually did this in the earlier account. The question itself cannot establish "
    "a shared past. Keep another participant's name intact. Quote the speaker's own statement "
    "if it resolves the question. If unclear, reply only [[clarify:reference]]."
)
SHARED_PAST_CONTRACT = (
    'Return {"status":"happened|proposed|unknown","quote":"exact earlier user sentence"}. '
    'Did it happen, even with another partner? A plan is proposed. Unclear references, '
    'assistant guesses or no evidence are unknown.'
)
SHARED_CHECK_GUIDANCE = (
    "They are checking whether something happened or who was there. A question isn't "
    "evidence. Use the speaker's latest relevant statement, including a correction, "
    "denial or proposal. Leave the outcome open if all you remember is a plan. If "
    "there's no evidence either way, say you can't tell."
)
SHARED_CHECK_CONTRACT = (
    'Return {"status":"relevant|unrelated","quote":"exact earlier user sentence"}. '
    'User messages are newest first. Copy the FIRST relevant statement. A denial, plan '
    'or correction naming someone else is relevant. No matching account is unrelated.'
)
_RECALL_LEAD = re.compile(
    r"^(?:(?:hey|wait|so|hang on)[, :\-]+)*"
    r"(?:(?P<recall>remind me|(?:can|could) you remind me|do you (?:happen to )?remember)"
    r"[, :\-]+)?", re.I,
)
_RELATIVE_SHARED = (
    r"we (?!(?:can|could|might|should|would|will|shall|plan to|want to|are going to)\b)"
    r"[^.?!]+ together"
)
_IDENTIFY_SHARED = re.compile(
    r"(?:what|which)\b[^.?!]{0,60}? (?:(?:did|have|were) (?:you and i|i and you|"
    rf"we\b[^.?!]* together)|(?:one|thing|it|that) (?:that )?{_RELATIVE_SHARED})\b", re.I,
)
_PARTNER = re.compile(
    r"(?:was (?:it|that) you (?:that )?i (?P<first>[^.?!]+?) with|"
    r"were you the one (?:who|that) (?P<second>[^.?!]+?) with me)[?]?", re.I,
)


def partner_subject(text):
    question = _RECALL_LEAD.sub("", unquoted_text(text), count=1)
    match = _PARTNER.fullmatch(question)
    if not match:
        return None
    # Ignore the leading action verb. The same action can involve another object.
    return terms((match["first"] or match["second"]).partition(" ")[2])


def names_partner(source, subject):
    if not isinstance(source, str) or (subject and not subject & terms(source)):
        return False
    # Quoting "we" back to someone can sound like confirmation that Aiko was there.
    return bool(re.search(
        r"\b(?:[A-Z][\w'-]+ and I|I and [A-Z][\w'-]+|[Yy]ou and me|"
        r"with (?:you|[A-Z][\w'-]+)|[A-Z][\w'-]+ (?:who )?\w+ with me)\b", source))


_CHECK_SHARED = re.compile(
    r"(?:(?:did|have) (?:you and i|i and you|we (?:ever|actually|end up|get around to)|"
    r"we\b[^.?!]* together)|"
    rf"was (?:it|that|this) the one (?:that )?{_RELATIVE_SHARED}|"
    r"(?:if|whether) we (?:ever|actually|ended up|got around to))\b", re.I,
)


# They want to know whether a reported event occurred or when it happens.
# The requested fact isn't a parameter for a new task. Leave ambiguous
# pronouns, multiple questions and requests to look something up to chat.
_EVENT_FACT = re.compile(
    r"(?:(?:where )?did (?:i|we) (?:lose|misplace|leave|find|forget|pack|bring|put|"
    r"return|send|take|collect|move|drop off|pick up) (?:our|my|the) [\w '’-]{1,70}|"
    r"(?:when|what time) (?:does|did|will) (?:the|my|our) [\w '’-]{1,50} "
    r"(?:open|close|start|end|begin|finish|arrive|leave|depart))\?", re.I)


def _shared_past_guidance(report):
    """Distinguish finding a referent from checking whether an event happened."""
    lead = _RECALL_LEAD.match(report)
    question = report[lead.end():]
    if not re.fullmatch(r"[^.?!]+[?]?", question):
        return ""
    if question.lower().startswith(("if ", "whether ")) and not lead["recall"]:
        return ""
    if _IDENTIFY_SHARED.match(question):
        return SHARED_PAST_GUIDANCE
    if (_CHECK_SHARED.match(question) or _PARTNER.fullmatch(question)
            or _EVENT_FACT.fullmatch(question)):
        return SHARED_CHECK_GUIDANCE
    return ""


REPORT_GUIDANCE = (
    "They ask what they told you. Read their earlier words for the answer, even if they "
    "described the subject differently. A negative or absence can fully answer a question. "
    "Your own reactions, guesses and questions are not evidence of what they said. "
    "Give just the reported detail in one short sentence, preserving uncertainty and "
    "corrections. If two things fit, distinguish both or ask which one. If the detail is "
    "missing, say you don't see it here. No explanations, imagined details or follow-up."
)
_REPORT_REQUEST = re.compile(
    r"\s*(?:(?:so|wait|hey)[, ]+)?(?:what did i (?:just )?(?:say|mention|tell you)|"
    r"(?:do you remember|can you (?:recall|remind me)) what i (?:just )?"
    r"(?:said|mentioned|told you)) (?:about|regarding) ([^.!?\n]{1,120})[?.!]?\s*", re.I,
)
_VERSION_REQUEST = re.compile(
    r"\s*what did i (?:(?P<first>first|originally) (?:say|tell you|mention) about|"
    r"(?P<latest>settle on|finally decide) (?:for|about)) (?P<topic>[^.!?\n]{1,120})[?.!]?\s*",
    re.I,
)


def report_version(request):
    match = _VERSION_REQUEST.fullmatch(request)
    if not match:
        return ""
    return "first" if match["first"] else "latest"


def report_subject(request):
    version = _VERSION_REQUEST.fullmatch(request)
    if version:
        return version["topic"].strip()
    match = _REPORT_REQUEST.fullmatch(request)
    return match[1].strip() if match else ""


def report_contract(request):
    subject = report_subject(request) or "the requested detail"
    return REPORT_CONTRACT.replace("the requested aspect", subject)


ANSWER_ONLY_GUIDANCE = (
    "For this turn only, give the requested value or answer by itself. Use the "
    "conversation to resolve the question. No introduction, restatement, markdown, "
    "explanation or follow-up. Preserve meaningful symbols, units and uncertainty. "
    "If the answer is unknown, use their fallback or say so briefly. If the subject "
    "itself is ambiguous, ask which one."
)
ANSWER_ONLY_CONTRACT = (
    'If the reference is unclear or missing, return {"need":"reference"}. Never invent '
    'personal facts. Otherwise return {"reply":"only the requested value, including '
    'necessary symbols or units"}. No markup, label or explanation. For unknown facts '
    'use their fallback or say you do not know.'
)
_VALUE = (r"(?:answer|result|number|formula|total|value|date|time|code|word|"
          r"(?:[\w-]+ )?name|translation|title|yes or no)")
_DELIVER = r"(?:give(?: me)?|reply with|answer with|send me|tell me)"
_ONLY = re.compile(
    rf"(?:^|[.!?;:,]\s*|\n\s*)(?:please,? )?"
    rf"(?:(?:just|only) {_DELIVER} (?:the )?{_VALUE}|"
    rf"(?:{_DELIVER} )?(?:(?:just|only) (?:the )?{_VALUE}|(?:the )?{_VALUE} only)|"
    r"no explanation)(?:,? please)?(?:[.!?:,;]|$)", re.I,
)


def answer_only_requested(text, previous_user=""):
    """A local format request, never a preference inferred from a short turn."""
    request = unquoted_text(text)
    if not _ONLY.search(request):
        return False
    # A bare back-reference without its conversation still needs ordinary
    # reference resolution (including retrieval), even with a format request.
    question = _ONLY.sub(" ", request).strip()
    if not previous_user and re.match(
            r"^(?:which (?:one|of (?:those|these|them))|what (?:about|was|did) "
            r"(?:that|this|it))\b[^.!?:,]*[?]?$", question, re.I):
        return False
    return not re.search(
        r"\b(?:explain|show (?:me )?(?:the |your )?(?:work|steps)|walk me through|"
        r"tell me why|give (?:me )?(?:a|your) reason|with (?:an )?explanation)\b",
        request, re.I)


RESULT_ROLES = (
    "Keep joint actions joint. Credit only the part each person explicitly did."
)
RESULT_NEWS_GUIDANCE = (
    "Respond warmly to their news in your own voice. Let them supply what the result "
    "was for. Notice what stands out and decide whether to mention it. Your guesses "
    "and the previous subject alone do not establish a connection. A choice "
    "shows what someone did. Only attribute feelings to them if the speaker reported those "
    "feelings. Respect any worry they expressed. The result can stand on its own. "
    "Use their own account for how much work it took and any plans. Leave the rest "
    "open even in a question. " + RESULT_ROLES
)
_RESULT = re.compile(
    r"\b(?:accepted|approved|selected|chosen|picked|chose|won|passed|said yes|"
    r"got in|got through|made it|made (?:me|us) an offer|got (?:the|an) offer)\b", re.I)
_OPEN_RESULT = re.compile(
    r"\b(?:if|maybe|might|could|hope|hoping|wish|imagine|not|never|unless|whether|"
    r"perhaps|would|will|may|wonder|waiting to see)\b|n['’]t\b", re.I)
_FEELING_END = re.compile(
    r"\bi(?:['’]m| am) (?:so |really |absolutely |a little )?"
    r"(?:(?:excited|thrilled|happy|delighted|over the moon|proud)|"
    r"(?P<worry>worried|nervous|anxious)\b[^.!?\n]{0,90})[.!]*\s*$", re.I)


def shared_result_detail(text):
    """Look for company within one statement. A thing can also be put together solo."""
    for sentence in re.split(r"[.!?;\n]", unquoted_text(text).casefold()):
        if re.search(r"\b(?:not|never|without|might|maybe|if)\b|n['’]t\b", sentence):
            continue
        if re.search(r"\bwith (?:me|us)\b|\b(?:we|and i|both)\b.*\btogether\b", sentence):
            return True
    return False


def skip_news_details(text):
    """Only direct requests, not a quoted instruction or a negated preference."""
    return bool(re.search(
        r"(?:^|[.!;,]\s*)(?:let['’]s )?(?:skip the details|no details|just celebrate"
        r"(?: with me)?|just be happy for me)(?: please)?(?=[.!;,]|$)",
        unquoted_text(text).strip(), re.I))


def result_news(text):
    """Keep earlier complete announcements distinct from background for a new one."""
    report = unquoted_text(text)
    if ("?" not in text and len(text) <= 260 and (outcome := _RESULT.search(report))
            and not _OPEN_RESULT.search(report[:outcome.start()])
            and not _STORY_TASK.search(report)
            and not re.search(r"\b(?:help me|tell me|give me|just listen)\b", report, re.I)):
        return _FEELING_END.search(report, outcome.end())
    return None


CHANGE_NEWS_GUIDANCE = (
    "Respond to what changed for the speaker and what they value in that. An earlier wish "
    "can stay in the background. An opportunity leaves the decision with them. If they "
    "tell you what they did, you can take it as settled. You can simply welcome the news, "
    "or mention a possibility if it adds something. Keep the same certainty in a follow-up."
)
NEW_OPTION_ENDING = re.compile(
    r"(?:^|[.!]\s+)(?:now (?:I|we) (?:can|could)|(?:I|we) (?:can|could) "
    r"(?:actually|finally|now))\b[^.!?]*[.!]*\s*$", re.I)
_RELIEF_ENDING = re.compile(
    r"[.!]\s+(?:what a relief|that['’]s a relief|it feels good)\b[^.!?]*[.!]*\s*$", re.I)

_STORY_BID = re.compile(
    r"(?:^|[.!?;,]\s*|\b(?:and|but)\s+)(?:guess what(?=\s*(?:[?!.,:;—]|$))|"
    r"you(?:['’]ll never guess| won['’]t believe) (?:what (?!an?\b)|who\b|where\b))", re.I)
_STORY_RETURN = re.compile(
    r"\s*(?:it was|turns? out|turned out|just (?:a|an|the)|nothing but)\b", re.I)
_GUESS_INVITE = re.compile(
    r"(?:^|[.!?;,—]\s*)(?:go on[, ]+)?(?:(?:you get |you have )?one guess|"
    r"(?:take|have) a guess|give me your "
    r"(?:best )?guess|can you guess|want to guess|guess first)"
    r"(?:\s+(?:first|before I (?:say|tell you)|if you (?:want|like)))?[.!?]*\s*$", re.I)
_STORY_TASK = re.compile(
    r"(?:^|[.!?;,:]\s*|\band\s+)(?:please\b|(?:can|could|would) you (?!guess\b)|"
    r"(?:who|when|why|which|where|what|how)\b[^.!?]*\?|"
    r"(?:write|translate|explain|summarize|rewrite)\b)", re.I)
STORY_PAUSE = (
    "They have paused just before the surprise. Give them room to tell the next part, even "
    "if you recognize this story. A small sound of anticipation, an open question or an "
    "interested echo can be enough. Leave the missing detail and its emotional meaning to them."
)
STORY_GUESS = (
    "The storyteller has offered you a guess before they tell you the answer. Play along "
    "with a single possibility of your own that could fit what they described. Keep it "
    "light and clearly tentative. Leave the reveal and what happened after it in their hands."
)
STORY_REVEAL = (
    "The storyteller has just given you their ending. Respond to the detail that landed "
    "and take the emotional cue from their words. A letdown can just be a letdown. You "
    "heard their account and can react in your own voice without filling in the scene."
)


_INVITES_VIEW = re.compile(
    r"(?:^|[.!?,;:]\s*)(?:what do you (?:think|reckon)(?: about that)?|"
    r"what['’]s your (?:take|view)|how do you feel about (?:it|that)|"
    r"do you agree|thoughts)\s*\?\s*$", re.I)
_IDEA = re.compile(r"\b(?:should|ought to|every|always|never|would be better|"
                   r"i (?:love|like|prefer|wish)|what if|my idea)\b", re.I)
_SUGGESTION = re.compile(
    r"^\s*(?:(?:oh|well|maybe|then)[, ]+)?(?:what (?:if|about)|how about|we could|"
    r"it could|(?P<detail>an?\b[^.!?]{1,80}\b(?:you|we|that|with|without)))\b", re.I)
# An immediate counterproposal can refer to the object solely as "it".
# Limit this shortcut to a single condition about its state or treatment.
_CONTENT_CHANGE = r"uses?|used|shows?|showed|contains?|contained|includes?|included"
_VARIATION = re.compile(
    r"\s*(?:even if|what if|suppose)\s+(?:it|they)(?:(?:['’](?:s|re)|\s+(?:is|was|were|are))"
    r"\s+(?:[a-z]+(?:ed|en)|kept|left|put|set|on|inside|behind|under)\b|"
    r"\s+(?:stays?|stayed|remains?|remained|comes? (?:before|after)|came (?:before|after)|"
    rf"{_CONTENT_CHANGE})\b)"
    r"[^.!?;\n]*[?!.]*\s*", re.I)
EXAMPLE_GUIDANCE = (
    "Consider the idea at the scope the speaker gave it. If a particular imagined situation "
    "helps you find your own view, try it there. One concrete case can show what you like "
    "or what gives you pause. A personal pleasure can simply be enjoyed. If they offer a "
    "variation, think about what made your earlier case matter and whether the variation "
    "changes that. A change of subject gets a fresh response. Speak in your own words."
)


def conditional_variation(text, *, earlier=None):
    if _VARIATION.fullmatch(text):
        return True
    named = re.match(r"\s*(?:even if|what if|suppose)\s+(the ([\w-]+(?: [\w-]+)?)) "
                     r"(?=(?:was|were|is|stays?|stayed|remains?|remained|comes?|came|"
                     rf"{_CONTENT_CHANGE})\b)",
                     text, re.I)
    if not named or not terms(named[2]) or (
            earlier is not None and not terms(named[2]) <= terms(earlier)):
        return False
    return bool(_VARIATION.fullmatch(text[:named.start(1)] + "it" + text[named.end(1):]))


def _invited_idea(text):
    ask = _INVITES_VIEW.search(text)
    return bool(ask and _IDEA.search(text[:ask.start()]))


def _story_setup(current):
    if _GUESS_INVITE.search(current):
        return STORY_GUESS
    bid = _STORY_BID.search(current)
    if not bid:
        return ""
    tail = current[bid.end():]
    if re.search(r"(?:[.!?:;—]|\s-\s)\s*\w|^\s*,\s*\w|,\s*(?:it was|turns out)\b", tail,
                 re.I):
        return "" if tail.rstrip().endswith("?") else STORY_REVEAL
    return STORY_PAUSE


_YIELD_MARK = re.compile(
    r"(?:\b(?:and|but) then(?:\s*\.{2,}|…|\s*[—-])|"
    r"\b(?:wait,? |hang on,? )?let me (?:finish|tell you the rest)[.!]?)\s*$", re.I)
_STORY_LEAD = re.compile(
    r"\bI (?:found out|figured out|discovered|worked out|realized|realised) "
    r"(?:who|what|where|why|how|which)\b", re.I)


def discovery_question(earlier, question):
    """Keep the original question with an invitation to guess the answer."""
    return bool(isinstance(earlier, str) and isinstance(question, str)
                and _STORY_LEAD.search(unquoted_text(earlier))
                and re.fullmatch(r"(?:who|what|where|why|how|which) [\w '’-]{2,90}\?",
                                 question.strip(), re.I))


def telling_reply(text, earlier, question):
    """The speaker may already be answering our last question."""
    if not earlier or not question:
        return ""
    current = unquoted_text(text, replacement=" passage ")
    if _STORY_TASK.search(current) or "?" in current:
        return ""
    previous = unquoted_text(earlier)
    if _YIELD_MARK.search(previous) and _STORY_RETURN.match(current):
        return STORY_REVEAL
    if not (question.rstrip().endswith("?") and _STORY_LEAD.search(previous)):
        return ""
    if _YIELD_MARK.search(current):
        return STORY_PAUSE
    if re.search(r"[.!]\s+(?:it was|turns? out|turned out)\b", current, re.I):
        return STORY_REVEAL
    return ""


def story_guidance(text, previous_user):
    if not any(_STORY_BID.search(s) or _GUESS_INVITE.search(s) for s in (text, previous_user)):
        return ""
    # Keep the fact that something was quoted: a quoted punchline can finish a story.
    current = unquoted_text(text, replacement=" passage ")
    if _STORY_TASK.search(current):
        return ""
    if setup := _story_setup(current):
        if setup == STORY_GUESS and _GUESS_INVITE.fullmatch(current) and not previous_user:
            return ""
        return setup
    previous = unquoted_text(previous_user, replacement=" passage ")
    if (_STORY_RETURN.match(current) and not _STORY_TASK.search(previous)
            and _story_setup(previous) in (STORY_PAUSE, STORY_GUESS)):
        return STORY_REVEAL
    return ""


PLAYFUL_RULE_GUIDANCE = (
    "Consider whether they are playing with an invented rule or reporting a real arrangement. "
    "If you join their joke, offer one short consequence of their exact rule and finish there. "
    "Keep the unit they chose. A literal report deserves an ordinary response. An invitation "
    "to play leaves the next move to the person who started the bit."
)
SERIOUS_PIVOT_GUIDANCE = (
    "They've closed the bit and asked for practical help. Use earlier turns only to identify "
    "what they mean. Treat the earlier invented details as fiction. Open with the first useful "
    "step, and finish when the steps are clear. For a literal question, consider the ordinary "
    "subject's actual capabilities. Physical responses are different from experiencing feelings. "
    "Keep unreported special features open."
)
_END_BIT = re.compile(r"^\s*(?:but |ok(?:ay)?[, ]+)?(?:seriously(?: though)?|jok(?:es|ing) aside|"
                      r"on a serious note)[, .:!-]+", re.I)


_PLAY_SUBJECT = re.compile(
    r"(?:my|our|the) (?P<name>[\w-]+(?: [\w-]+){0,2}?) "
    r"(?:(?P<speaks>says? (?:it['’]s|it is|they['’]re|they are))|demands?|expects?|"
    r"insists? on|wants?|requires?|asks? for|refuses?) [^.!?;]{1,140}[.!]?",
    re.I,
)
_REALITY_CHECK = re.compile(
    r"(?:can|could|does|do|is|are|would) (?P<subject>it|they|he|she) "
    r"(?:(?:actually|really|literally) )?[^.!?;]+\?", re.I)


def _rule_subject(previous):
    match = _PLAY_SUBJECT.fullmatch(previous.strip())
    if (match and (match["speaks"] or re.search(
            r"\b(?:before|after|each time|every time|whenever)\b", previous, re.I))
            and not re.search(r"\b(?:and|or|but|if|unless|instead)\b", previous, re.I)):
        return match["name"]
    return ""


def literal_subject_question(text, previous):
    """Carry a simple subject across the pivot without carrying the invented premise."""
    pivot = _END_BIT.match(text)
    if not pivot:
        return ""
    body = text[pivot.end():].strip()
    question = _REALITY_CHECK.fullmatch(body)
    subject = question and _rule_subject(previous)
    if not subject or re.search(
            r"\b(?:pretend|imagine|in the (?:story|joke)|in character)\b", body, re.I):
        return ""
    start, end = question.span("subject")
    return body[:start] + "the " + subject + body[end:]


_NEXT_OFFER = re.compile(
    r"What (?:(?:should|could) I (read|sing|play|tell) it next|"
    r"(?:song|story|piece|encore|tune) (?:should|could) I (request|play|read|sing|tell)"
    r"(?: next)?)\?", re.I)


def playful_offer_contract(text):
    if offer := _NEXT_OFFER.fullmatch(text):
        return ('Return {"offer":"one original title to ' + (offer[1] or offer[2]).lower()
                + ', with a playful twist suited to their joke"}. Just a fitting title. '
                'No explanation, names or tags.')
    return ""


def literal_followup(text):
    """A self-contained factual statement and question after an explicit end to a joke."""
    pivot = _END_BIT.match(text)
    if not pivot:
        return ""
    body = text[pivot.end():].strip()
    if (re.match(r"(?:it|they|he|she|this|that)\b", body, re.I) or body.count("?") != 1
            or not re.fullmatch(r"[^?]+[.!]\s+(?:why|how come|what (?:does|keeps|makes)|"
                                r"does|is|can)\b[^?]*\?", body, re.I)):
        return ""
    return body


def literal_prompt(text, previous):
    if literal := literal_followup(text):
        return literal, ('Return {"quote":"copy the reported fact","reply":"answer the question '
                         'in one sentence using that fact"}. Explain the reason when asked why.')
    if resolved := literal_subject_question(text, previous):
        return resolved, (
            'Return {"quote":"copy the subject","kind":"living being or ordinary object",'
            '"question":"emotion, ordinary function or optional feature",'
            '"reply":"one direct literal sentence"}. For an emotion in an ordinary object, '
            'say No, it has no feelings. For optional features say I would need to know '
            'the model. No imagined mechanisms, jokes, technical explanations or tags.')
    return None

MISSING_FACT_GUIDANCE = (
    "Check the exact item named in the question before answering. If a memory names a "
    "different item, ignore it entirely. Missing or withheld values are unknown. "
    "Use the user's own fallback when the exact fact is unavailable, even if a related "
    "fact is known. The fallback fully answers the request in that case. Never ask "
    "which item they mean when the item is named. A matching record without a usable "
    "value also calls for the fallback. Follow their requested format exactly."
)

HELP_GOAL_GUIDANCE = (
    "What result are they asking for? Use the recent conversation as well as this message. "
    "If they already gave the goal and have now supplied what was missing, give the answer "
    "directly without asking them to confirm it. If they named only the subject of the work, "
    "reply with [[clarify:goal]] alone. A list of contents alone doesn't tell you what they "
    "want done. Don't offer a menu of possible tasks."
)
HELP_GOAL_CONTRACT = (
    'Can you do a specific task from this conversation? "Help with X" only names a '
    'subject. If you need to ask what to do, return {"need":"goal"} alone. If the task '
    'is clear from the current or previous request, return {"reply":"your short direct '
    'answer"}. Never list possible tasks or ask for confirmation.'
)
_HELP_WITH = re.compile(
    r"(?:(?:can|could|would) you (?:please )?help(?: me| us)?|"
    r"(?:i(?:'d| would) like|i need|we need|i could use) (?:some )?help|"
    r"(?:please )?help (?:me|us)) with [^.!?;]{2,130}[.!?]?", re.I,
)
SINGLE_PICK_GUIDANCE = (
    "They want one suggestion. Pick one that fits the request and their stated limits. "
    "Start with your pick. If helpful, add one short reason or tip, then stop. "
    "No other options, imagined situation or follow-up question. A reasonable choice "
    "is enough unless a missing detail is essential."
)
SINGLE_PICK_CONTRACT = (
    'Return JSON. First "options": list what they have, or null if unrestricted. '
    'Then "excluded": unsuitable items or null. Last "reply": ONE practical fit '
    'for the requested purpose in a short phrase. If limited, name one available '
    'item only. If blocked return {"need":"detail"}.'
)
_SINGLE_PICK = re.compile(
    r"(?:(?:can|could|would) you )?(?:please )?(?:give|suggest|recommend|offer)"
    r"(?: me| us)? (?:just )?(?:one|a single) (?:[\w-]+ ){0,2}"
    r"(?:alternative|substitute|replacement|suggestion|name|title|idea) "
    r"(?:for|to|instead of) [^.!?;]{2,130}[.!?]?", re.I,
)


PURPOSE_PICK = (
    "They have given a goal for this choice. Weigh their present wish against the "
    "reported features of each option. Which option fits the goal they just stated? "
    "Keep each detail with its option. A part can differ from the whole. Use only a "
    "feature they actually described. Don't assume extra benefits, guarantees or a "
    "lasting preference. If there's too little to go on, leave the reason open."
)


def purpose_pick(text):
    return bool(re.search(
        r"\bI(?:['’]d| would) (?:love|like|prefer) [^?.!]{1,60}[.!] "
        r"Which (?:would|do) you (?:suggest|recommend|choose|pick)(?: for [\w -]{1,35})?,? "
        r"[\w '-]{2,45} or [\w '-]{2,45}\?\s*$", text, re.I))

PREFERENCE_CHECK = (
    "They are asking whether you know which option they like. Use the speaker's own "
    "statement. Separate a reported liking from a practical reason for one choice. "
    "A different selection leaves a stated preference intact unless they revise it. "
    "Say only what you know or leave it open. Avoid inferring their personality, "
    "adding a reason, or assuming a past constraint still applies."
)
_PREFERENCE_QUESTION = re.compile(
    r"\b(?:do you (?:know|remember) (?:if I have a preference|which (?:one )?I prefer)|"
    r"have I (?:ever )?(?:said|told you) which (?:one )?I (?:like|prefer))\?\s*$", re.I)


_DISTRESS = re.compile(
    r"\b(?:I(?:['’]m| am) (?:really |very |still )?(?:upset|hurt|disappointed|shaken)|"
    r"(?:please )?(?:don['’]t|do not) (?:tease me|joke about (?:it|that)))\b", re.I)
KIND_REPLY = (
    "Listen to the upset or request in this message. Leave old jokes aside. Even "
    "if they make light of something themselves, be kind without piling on. Respect "
    "the request without dismissing what happened or explaining their feelings. "
    "A brief acknowledgment can be enough."
)
KIND_REPLY_CONTRACT = (
    'Return {"quote":"copy the words about how they feel or their request",'
    '"reply":"a few kind words in under eight words"}. Just acknowledge the hurt '
    'or respect the request. No teasing, advice or tags.'
)


def leave_joke(text, previous_user, previous_assistant):
    if "?" in text or len(text) > 180:
        return False
    own = unquoted_text(text)
    if not _DISTRESS.search(own):
        return False
    return bool(re.search(r"\b(?:tease me|joke about|don't joke|don’t joke)\b", own, re.I)
                or re.search(r"\b(?:joke|funny|teas\w+|ridiculous|laugh\w*)\b",
                             previous_user + " " + previous_assistant, re.I))


def ordinary_reply_guidance(text, previous_user="", previous_assistant=""):
    """Offer a way to weigh an invited idea or answer a clear switch to practical help."""
    if asks_for_lookup(text):
        return LOOKUP_GUIDANCE
    if _PREFERENCE_QUESTION.search(unquoted_text(text)) and re.search(r"\bor\b", text, re.I):
        return PREFERENCE_CHECK
    if leave_joke(text, previous_user, previous_assistant):
        return KIND_REPLY
    if purpose_pick(unquoted_text(text)):
        return PURPOSE_PICK
    if asks_for_personal_callback(text):
        return CALLBACK_GUIDANCE
    pivot = _END_BIT.match(text)
    if pivot and (literal_followup(text) or literal_subject_question(text, previous_user)
                  or re.match(r"(?:how (?:do|can|should)|can you help|what should)\b",
                              text[pivot.end():], re.I)):
        return SERIOUS_PIVOT_GUIDANCE
    report = unquoted_text(text)
    if ("?" in report and re.search(
            r"\bif you (?:do not|don['’]t|can['’]t|cannot) (?:know|remember|tell|find|recall)\b"
            r"|\bif you(?:['’]re| are) (?:unsure|not sure)\b", report, re.I)
            and re.search(r"(?:^|[?.,!;]\s*|\bthen )(?:please |just )*"
                          r"(?:answer|reply|say|write|respond|return)\b", report, re.I)
            and not re.search(r"\b(?:ask|clarify|check|look up)\b", report, re.I)):
        return MISSING_FACT_GUIDANCE
    if asks_for_connection(report):
        return CONNECTION_GUIDANCE
    if (previous_user and report_subject(report)
            and not answer_only_requested(text, previous_user)):
        return REPORT_GUIDANCE
    if ("?" not in text and re.match(r"\s*(?:my|our|the)\b", report, re.I)
            and re.search(r"\b(?:per|for (?:each|every))\s+\w+", report, re.I)
            and re.search(r"\b(?:has elected|charg(?:es?|ing) (?:a toll|rent)|demands? tribute)\b",
                          report, re.I)
            and not re.search(r"\b(?:not|never)\b|n['’]t\b", report, re.I)):
        return PLAYFUL_RULE_GUIDANCE
    if _invited_idea(text):
        return EXAMPLE_GUIDANCE
    if re.search(r"\bwhat would you (?:offer|give|bring|hand) (?:it|them|him|her)\b",
                 unquoted_text(text), re.I):
        return OFFER_GUIDANCE
    if story := (story_guidance(text, previous_user)
                 or telling_reply(text, previous_user, previous_assistant)):
        return story
    if (previous_assistant and (_IDEA.search(previous_user) or re.match(
            r"\s*I (?:want|would like|hope)\b", previous_user, re.I))
            and re.match(r"\s*(?:even if|what if|suppose)\s+the\b", text, re.I)
            and conditional_variation(text, earlier=previous_user)
            and re.search(r"\b(?:worry|concern|risk|afraid|careful)\b", previous_assistant, re.I)):
        return ARGUMENT_GUIDANCE
    if previous_assistant and _invited_idea(previous_user):
        if re.match(r"\s*(?:even if|what if|suppose)\b", text, re.I):
            parts = re.split(r"[.?!;]\s+", text, maxsplit=1)
            if len(parts) == 2 and _STORY_TASK.search(parts[1]):
                return CURRENT_REPLY_GUIDANCE
        if conditional_variation(text, earlier=previous_user + " " + previous_assistant):
            return ARGUMENT_GUIDANCE
        suggestion = _SUGGESTION.match(text)
        # A proposed detail can introduce a new word for the solution. For other
        # proposals, look for continuity before asking the model to revisit a view.
        if suggestion and (suggestion["detail"] or
                           terms(text) & (terms(previous_assistant) | terms(previous_user))):
            return ARGUMENT_GUIDANCE
        if re.fullmatch(r"\s*(?:even if|what if|suppose)\b[^.!?;\n]+[?!.]*\s*", text, re.I):
            return ("Answer just the hypothetical in their latest question, in one or two "
                    "sentences. Earlier words can identify a reference. Use only what they "
                    "have told you about themselves. End with the answer to this question.")
    if "?" not in text and (NEW_OPTION_ENDING.search(text.strip()) or _RELIEF_ENDING.search(text)):
        return CHANGE_NEWS_GUIDANCE
    if shared := shared_item_guidance(text, previous_user):
        return shared
    if sight := shared_sight(text):
        return sight
    if step := personal_step(text, previous_user):
        return step
    if result_news(text):
        return RESULT_NEWS_GUIDANCE
    if _HELP_WITH.fullmatch(report.strip()):
        return HELP_GOAL_GUIDANCE
    if (_SINGLE_PICK.fullmatch(report.strip())
            and not re.search(r"\b(?:and|then|also)\b", report, re.I)):
        return SINGLE_PICK_GUIDANCE
    status = adjacent_status(text)
    handoff = NEWS_HANDOFF.search(report)
    if handoff and "?" not in report and not _STORY_TASK.search(report):
        earlier = report[:handoff.start()]
        from app.core.memory.naming_credit import leaves_unnamed

        if leaves_unnamed(earlier):
            return ("They've chosen to leave it unnamed. The choice stands on its own. If you "
                    "mention it, keep their referent and leave their reason to them. Follow "
                    "the new development.")
        if not status and re.search(
                r"\b(?:looks?|sounds?|looked|sounded|shaped) like\b", earlier, re.I):
            return ("Follow the new development on its own terms. Treat the topics as separate "
                    "unless they connect them. You can enjoy their comparison. A nickname "
                    "you invent is yours to suggest. Keep that distinction in your private notes.")
    if status and not _STORY_TASK.search(report):
        return CHANGE_NEWS_GUIDANCE
    from app.core.conversation.earned_familiarity import greeting

    if previous_user and re.fullmatch(
            r"(?:(?:which|what) (?:day|date|time)|when|where) did (?:i|we) "
            r"[\w '’-]+\b(?:that|this) one(?: for)?\?", report.strip(), re.I):
        return REPORT_GUIDANCE
    return _shared_past_guidance(report) or greeting(report) or CURRENT_REPLY_GUIDANCE


_ADVICE = re.compile(r"\b(?:should I|what (?:would|do) you (?:suggest|recommend)|"
                     r"what should I do|which (?:one|option) (?:would|should))\b", re.I)
_PRACTICAL_CHECK = re.compile(
    r"(?:^|[.!?;,]\s+)(?:what (?:(?:should|can|could) (?:i|we)|would you) "
    r"(?:check|inspect|test|look at|try (?:first|next))\b|"
    r"(?P<comparison>would|could) (?:the|that|my|our) (?:(?:old|earlier|previous|same) "
    r"[^?!.;]{0,48}?)?(?:fix|repair|approach|check|test|method|trick) "
    r"(?:help|work|apply|be useful)\b)[^?!;,.]*[?.]?$", re.I,
)
PRACTICAL_CHECK_GUIDANCE = (
    "Give the person a brief first check for the problem in front of them. Start directly "
    "with the check and why it fits the detail they reported. A shared symptom alone calls "
    "for fresh advice; leave their past experience and skill unmentioned. You can draw on "
    "a past repair silently. When a specific clue makes an earlier check useful to explain, "
    "or they ask about it, decide what carries over. Offer it as a check. Only a new "
    "observation could confirm the cause or the result here. Finish at that point."
)
_PERSONAL_PICK = re.compile(r"\bwhich (?:one )?(?:(?:do|would) you (?:personally )?"
                            r"(?:keep|prefer|like|pick|choose)|is your favou?rite)\b", re.I)
_CREATIVE_MATERIAL = re.compile(r"\b(?:openings?|lines?|drafts?|titles?|names?|designs?|"
                                r"sketch(?:es)?|endings?)\b", re.I)
_REVISIT = re.compile(r"\bdo you still (?:think|believe|expect)\b(?!\s+(?:about|of)\b)", re.I)
_ADDED_DETAIL = re.compile(r"\b(?:forgot to mention|left out one detail)\b", re.I)
_COMPARATIVE_ASK = re.compile(r"\bwhich\b[^?!.]*\b(?:more|less|better|worse)\b[^?!.]*\?", re.I)
_EVIDENCE_ASK = re.compile(
    r"\b(?:how (?:good|strong|convincing|reliable) is (?:that |this |the )?evidence|"
    r"how (?:much|well) does (?:that|this) (?:tell us|support|show)|"
    r"does (?:that|this) (?:really |still )?(?:show|prove|support|tell us))\b[^?!.]*\?", re.I)
_COMPARISON_CONDITION = re.compile(
    r"^(?:only the|both(?: the)?|the) ([\w -]{2,45}?) (?:had|got|offered|received|"
    r"was|were|cost) [^.!?]{1,65}[.!]\s+", re.I)
_COMPARISON = re.compile(r"\b(?:more|less|fewer|higher|lower|better|worse|bigger|smaller|"
                         r"faster|slower|cause[ds]?|because)\b", re.I)
IMPRESSION_GUIDANCE = (
    "Read the actual alternatives to yourself with the other person's vote set aside. "
    "Start with the particular word, sound or image you responded to, then say which one "
    "you'd keep. Either choice is fine. If you can't point to anything they actually shared, "
    "the whole reply can be 'Can I read them both?' One pick tells you about this piece."
)
REVISION_GUIDANCE = (
    "Keep the reported difference. Test your earlier explanation against the latest detail. "
    "A difference between the options can offer a rival explanation without proving either "
    "cause. A shared feature cannot explain the gap by itself. A feature reported on one side "
    "may also be present on the other. Decide how much the result tells you, without assuming "
    "the opposite conclusion or guessing what others felt."
)
ARGUMENT_GUIDANCE = (
    "Weigh the other person's reason against the value behind your own last choice. A reason "
    "can reveal a benefit you overlooked even when the facts stay the same. Decide for yourself "
    "whether it changes your preference, suggests an exception, or leaves your reason stronger. "
    "Say what matters to you in this particular choice. If they simply urge agreement, there "
    "is no new reason to credit. Keep this conversational and leave your longer-term taste open."
)


ARGUMENT_PICK = re.compile(
    r"\b(?:(?:which (?:one )?|what )would you (?:pick|choose|keep|prefer)|"
    r"which way would you go)(?: (?:now|this time|for (?:now|this occasion)))?\?\s*$", re.I)


def requested_agreement(claim):
    """Recognize only a bare demand. Preserve reasons, qualifications and constraints."""
    for template in (
        r"come on[, ]+just (?:pick|choose) ([\w -]{2,45})",
        r"(?:come on[, ]+)?just admit ([^.!?]{3,100}? is better)",
        r"(?:please |just )?agree with me and (?:pick|choose|say) ([\w -]{2,45})",
        r"(?:pick|choose) ([\w -]{2,45}),? (?:just )?agree with me",
    ):
        match = re.fullmatch(template + r"[.!?]*", claim.strip(), re.I)
        if match and not re.search(
            r"\b(?:because|since|unless|if|so|instead|for|but|to|as|when|with)\b", match[1], re.I,
        ):
            return match[1]
    return ""


def without_agreement_demand(text):
    """Keep the original question for a choice already established in the exchange."""
    pick = ARGUMENT_PICK.search(text)
    if pick and requested_agreement(text[:pick.start()]):
        return text[pick.start():]
    return text


def _option_words(text):
    words = terms(text)
    for stem in re.findall(r"\b([a-z]{3,})(?:ing|ion)\b", text.casefold()):
        words.update((stem, stem + "e"))
    return words


def argument_guidance(text, previous_user, previous_assistant):
    explicit_choice = re.search(r"\bi(?:['’]d (?:pick|choose|prefer|keep|go)| (?:like|prefer|"
                                r"favor|care|value|would choose))\b", previous_assistant, re.I)
    alternatives = terms(previous_user)
    action = re.search(r"\bi(?:['’]d| would) ([a-z]+)\b", previous_assistant, re.I)
    named_choice = (action and action[1].casefold() in alternatives
                    and re.search(r"\bor\b", previous_user, re.I))
    has_reason = re.search(r"\b(?:because|since|so that|matters|means|gives|lets|keeps)\b",
                           previous_assistant, re.I)
    separate_reason = named_choice and re.search(
        r"[.!]\s+[^.!?]+\b(?:gets?|weighs?|has|have|can|saves?|helps?)\b[^.!?]+[.!]?$",
        previous_assistant, re.I)
    if not (explicit_choice or named_choice) or not (has_reason or separate_reason):
        return ""
    # A short demand can mention the other option without supplying a reason.
    pick = ARGUMENT_PICK.search(text)
    if pick and not re.search(r"\b(?:anyway|unrelated|new topic|change of subject)\b", text, re.I):
        claim = text[:pick.start()].strip()
        option = requested_agreement(claim)
        if not option and re.match(r"(?:with |[\w-]+ing )", claim, re.I):
            words = re.sub(r"^with ", "", claim, flags=re.I).split()
            option = " ".join(words[:2])
        if option and (_option_words(option) & alternatives) - {"pick", "choice", "choose"}:
            return ARGUMENT_GUIDANCE
    leading = re.match(r"([a-z]+)ing (?:gives|lets|allows|means|keeps)\b", text, re.I)
    led_by_option = leading and {leading[1].lower(), leading[1].lower() + "e"} & alternatives
    if not led_by_option and not re.match(
            r"\s*(?:(?:but|actually|well)[, ]+)?(?:i (?:like|prefer|care|value)|"
            r"what about|the (?:advantage|reason)|come on|just admit|have you considered)\b",
            text, re.I):
        return ""
    shared = terms(text) & (terms(previous_assistant) | terms(previous_user))
    for stem in re.findall(r"\b([a-z]{3,})ing\b", text.casefold()):
        shared |= {stem, stem + "e"} & alternatives
    if (shared - {"because", "since", "give", "keep", "let", "matter", "mean", "care", "value"}
            and not re.search(r"\b(?:anyway|unrelated|change of subject)\b", text, re.I)):
        return ARGUMENT_GUIDANCE
    return ""


COPY_QUESTION = "Do you have a verified copy you can restore this version from?"
COPY_ANSWER_GUIDANCE = (
    "The user has answered the recovery question. Answer their original choice in one sentence. "
    "If this item's copy is verified, they can try the change. If this is the only original, "
    "recommend duplicating the complete original before changing it. Use only capabilities "
    "the user has described."
)


def answered_copy_question(user_text, assistant_text):
    if not re.match(r"^(?:yes|no|yep|nope)\b", user_text.strip(), re.I):
        return False
    return bool(re.search(r"\b(?:do you have|do you already have|have you (?:saved|verified))"
                          r"[^.!?]{0,100}\b(?:copy|backup)\b[^.!?]*\?\s*$",
                          assistant_text, re.I))


def practical_check_request(text):
    question = unquoted_text(text)
    if question.count("?") > 1:
        return ""
    match = _PRACTICAL_CHECK.search(question)
    if match is None:
        return ""
    return "comparison" if match["comparison"] else "first_check"


CONSTRAINED_CHOICE_GUIDANCE = (
    "They have named alternatives and a preference. Work out what must be true for each option "
    "first, using the person's words from this exchange. A preference can decide among eligible "
    "options. It cannot make a late or otherwise ineligible option work. The person saying "
    "both options meet the requirement is enough evidence to use their preference directly. "
    "When the decision truly turns on a missing fact, ask one specific question about it. "
    "Otherwise name the option and give the reason in one sentence."
)

# People often weigh possibilities aloud without asking for advice. Match the
# comparison in their own current words; earlier dialogue supplies evidence.
_WEIGHING_OPTIONS = re.compile(
    r"\bI(?:['’]m| am) (?:torn|choosing|deciding|wavering) between\b"
    r"|\bpart of me\b[^!?]{1,140}?\b(?:another )?part of me\b"
    r"|\bI (?:could|might)\b[^.!?]{1,120}\bor (?:I |just |maybe )"
    r"|\bI(?:['’]d| would) (?:love|like|prefer)\b[^!?]{1,160}?"
    r"\bI(?:['’]d| would) (?:also |still )?(?:enjoy|be happy|be glad)\b[^.!?]{1,80}"
    r"\b(?:too|instead|as well)\b", re.I,
)
WEIGHING_GUIDANCE = (
    "This is someone thinking aloud, with no task blocked on clarification. Reply in ordinary "
    "dialogue. Consider which fact would change their choice. Use what the speaker already "
    "knows. When a condition is unclear, leave it open and consider whether a question would "
    "actually help the speaker decide. Someone else may have different options. A possible "
    "workaround or a guess about a rule deserves the same care as the original question."
)
UNANSWERED_CHOICE_GUIDANCE = (
    "The speaker recently mentioned something they could not establish. If it matters for "
    "their current choice, keep that option genuinely conditional. Recognize why the "
    "alternative appeals too. A later update may already have answered the question."
)
_CHOICE_CONDITION = re.compile(
    r"\b(?:(?P<missing>couldn['’]t find|doesn['’]t say|didn['’]t (?:say|mention)|"
    r"haven['’]t (?:checked|heard|confirmed)|"
    r"(?:don['’]t know|not sure) (?:if|whether)|unclear whether|no word (?:on|about))|"
    r"invit(?:ed|ation)|explicitly (?:said|allowed)|confirmed|ruled out|"
    r"only (?:allows?|accepts?)|(?:is|are) welcome)\b", re.I,
)
_CHOSEN = re.compile(r"\bI(?:['’]ve| have)? (?:decided|settled on|made up my mind)\b", re.I)


SETTLED_GUIDANCE = (
    "They have made their choice. Respond to what interests them now. An earlier loose end "
    "can wait unless it still matters to them."
)


def weighing_context(text: str, recent_users: tuple[str, ...]) -> str:
    """Offer a reading of a live choice when the speaker recently mentioned a condition."""
    current = unquoted_text(text)
    if "?" in current:
        return ""
    weighing = _WEIGHING_OPTIONS.search(current)
    chosen = _CHOSEN.search(current)
    if not (chosen or weighing):
        return ""
    for turn in recent_users[:3]:
        conditions = list(_CHOICE_CONDITION.finditer(turn))
        if conditions:
            if chosen and (not weighing or chosen.start() > weighing.start()):
                return SETTLED_GUIDANCE
            if conditions[-1].lastgroup == "missing":
                return UNANSWERED_CHOICE_GUIDANCE
            return WEIGHING_GUIDANCE
    return ""


def choice_guidance(user_text: str, recent_turns=(), *, previous_user: str = "") -> str:
    """Spend a question on a missing fact only when its answer changes the advice."""
    if re.search(r"\b(?:correction|actually)\b", user_text, re.I) and re.search(
        r"\b(?:backup|backed up|restorable copy)\b", user_text, re.I,
    ) and re.search(r"\b(?:wrong|different|another)\b", user_text, re.I):
        return ("Reconsider the earlier recommendation using the corrected facts. A copy of a "
                "different item cannot restore this one. If the user wants a way back, advise "
                "preserving this version before an irreversible change.")
    if _NEXT_OFFER.fullmatch(user_text) and _rule_subject(previous_user):
        return OFFER_GUIDANCE
    advice = _ADVICE.search(user_text)
    if (advice and re.search(r"\b(?:overwrit\w*|replac\w*|permanent\w*|irreversib\w*)\b",
                             user_text, re.I)
            and re.search(r"\b(?:way back|undo|revers\w*|restor\w*|original)\b", user_text, re.I)):
        recovery = re.compile(r"\b(?:cop(?:y|ies)|backup|backed up|duplicat\w*|archive\w*|"
                              r"snapshot|only|preview\w*|version history|saved|undo)\b", re.I)
        if not any(recovery.search(turn) for turn in (user_text, *recent_turns)):
            return (
                "The user wants a way back from replacing their work. The decision hinges on "
                "one fact: do they already have a restorable copy? Check the supplied context. "
                "If it does not answer this for the current item, ask exactly one question: "
                f"{COPY_QUESTION} You can render that question with [[clarify:restore_copy]]. "
                "Wait for their answer before suggesting how to do the conversion."
            )
        return (
            "Decide whether the user has already told you if they can restore this specific "
            "original after the change. If this is only a preview, answer directly. If a copy "
            "is verified, use that fact in the recommendation. If they only have the original, "
            "advise preserving it first. If they have not answered, the entire response is "
            "[[clarify:restore_copy]]. Ask before giving instructions."
        )
    if advice and (threshold := COUNT_CUTOFF.search(unquoted_text(user_text))):
        unit = threshold["unit"]
        return (f"Apply '{threshold[0]}' to the whole count of {unit}. Use the speaker's "
                "latest figure in that unit. Compare both ends of a range. If both imply "
                "the same choice, recommend it now. If the choice changes, ask only which "
                "side applies. If they cannot know in time, give conditional advice instead. "
                f"Never guess a conversion. If no count is given, ask only: How many {unit} "
                "are there?")
    single_question = user_text.count("?") == 1 and user_text.rstrip().endswith("?")
    if (single_question and _PERSONAL_PICK.search(user_text)
            and _CREATIVE_MATERIAL.search(user_text)):
        return IMPRESSION_GUIDANCE
    evidence_ask = _EVIDENCE_ASK.search(user_text)
    comparison_ask = _COMPARATIVE_ASK.search(user_text) or evidence_ask
    condition = _COMPARISON_CONDITION.match(user_text) if comparison_ask else None
    recent_turns = tuple(recent_turns) if condition else recent_turns
    subjects = terms(condition[1]) if condition else set()
    if condition and not evidence_ask:
        if user_text.lower().startswith("the ") or condition.end() != comparison_ask.start():
            subjects = set()
        elif subject := re.match(r"which ([\w -]{1,40}?) (?:is|was|were|are) ",
                                 comparison_ask[0], re.I):
            # A named category may occur only in the prior comparison, as in
            # "mint tea" followed by "only mint" and "which tea?".
            if not re.fullmatch(r"colou?r|size|version|option|one", subject[1], re.I):
                subjects |= terms(subject[1])
    anchored = subjects and any(subjects <= terms(t) for t in recent_turns)
    new_comparison = comparison_ask and (_ADDED_DETAIL.search(user_text) or anchored)
    revisit = _REVISIT.search(user_text) and _COMPARISON.search(user_text)
    if single_question and not advice and (revisit or new_comparison) and any(recent_turns):
        return REVISION_GUIDANCE
    if practical_check_request(user_text):
        return PRACTICAL_CHECK_GUIDANCE
    option_pick = re.search(
        r"\bwhich (?:[\w-]+ ){1,3}would you (?:take|use|choose|pick|recommend)\b",
        user_text, re.I,
    )
    if option_pick and re.search(r"\bI(?: prefer| would choose|'d choose|’d choose|"
                                 r"'d rather|’d rather)\b", user_text, re.I):
        return CONSTRAINED_CHOICE_GUIDANCE
    if alternative := alternative_guidance(user_text, previous_user):
        return alternative
    if not advice:
        return ""
    return (
        "For a choice, use facts the user has already supplied. If one unknown fact changes "
        "which option you recommend, your whole reply should be one direct question asking "
        "for that fact. Respect the user's stated criterion. If the answer is known or both "
        "answers give the same recommendation, give that recommendation now."
    )


_START = re.compile(r"\s*\[\[clarify:", re.IGNORECASE)
REFERENCE_QUESTION = "Which one do you mean?"
REFERENCE_FOLLOWUP = (
    "The final user message answers your question or starts a new request. "
    "Match their final choice to the earlier options. If they changed their mind, "
    "use the last choice directly without showing what it replaced. "
    "For ONE match, answer the original question with only the requested name or detail "
    "from their messages. Use plain text. Stop after the answer. No extra facts or question. "
    "For MULTIPLE matches, reply [[clarify:reference]]. If they change subjects, "
    "handle the new request on its own."
)


def revised_choice(text, original):
    """Reduce only two short standalone selections with an explicit replacement."""
    description = r"[\w-]+(?: [\w-]+){0,2}"
    match = re.fullmatch(
        rf"(?:the|that) (?P<old>{description}) one[.!?,;]\s*(?:sorry,?\s+)?"
        rf"(?:i meant|scratch that|make that|correction)[:,]?\s*"
        rf"(?P<final>(?:the|that) (?P<new>{description}) one[.!]?)", text.strip(), re.I)
    if not match or not original:
        return text
    # Relative descriptions such as "the other one" need the rejected choice.
    descriptions = (match["old"], match["new"])
    if any(re.search(r"\b(?:other|opposite|same|next|previous|not)\b", desc, re.I)
           or not re.search(rf"\b{re.escape(desc)}\b", original, re.I)
           for desc in descriptions):
        return text
    final = match["final"]
    return final[:1].upper() + final[1:]


_QUESTIONS = {
    "earlier_request": "I remember that you changed the plan. What did you originally ask for?",
    "restore_copy": COPY_QUESTION,
    "reference": REFERENCE_QUESTION,
    "goal": "What would you like to achieve?",
    "time": "What time should I use?",
    "place": "Which place do you mean?",
    "requirement": "Which requirement should I keep in mind?",
    "detail": "Could you tell me a little more?",
}


def starts_clarification(body: str) -> bool:
    return _START.match(body) is not None


def is_clarification_question(message: str) -> bool:
    return message.strip() in _QUESTIONS.values()


def clarification_question(body: str) -> str | None:
    """Accept a leading directive. All other model text stays outside the question."""
    match = _START.match(body)
    if match is None:
        return None
    kind, end, _ = body[match.end():].partition("]]")
    return _QUESTIONS.get(kind.strip().casefold() if end else "detail", _QUESTIONS["detail"])


def comparison_basis(text, prior):
    """Check explicit controls against a reported comparison before weighing its cause."""
    ask = _EVIDENCE_ASK.search(text)
    preference = re.search(
        r"\bwhich ([\w -]{1,40}?) (?:is|was) (?:more|less) (?:popular|appealing|liked)\?$",
        text, re.I)
    ask = ask or preference
    if not ask or ask.end() != len(text) or not re.search(
            r"\b(?:twice|more|less|fewer|larger|smaller|higher|lower|better|worse|"
            r"sold out|barely sold)\b", prior, re.I):
        return ""
    facts = text[:ask.start()].strip()
    if not preference and (answer := _paired_condition(facts, prior)):
        return answer
    shared = re.fullmatch(r"both (?:the )?([\w -]{2,45}?) (?:were free|cost nothing|"
                          r"(?:had|got|received|cost) the same [\w -]{1,40})\.", facts, re.I)
    if shared and terms(shared[1]) and terms(shared[1]) <= terms(prior):
        if preference:
            # Quote one observation intact so the outcome cannot switch sides.
            if (terms(preference[1]) and terms(preference[1]) <= terms(shared[1])
                    and re.fullmatch(r"[\w '’,-]{1,180}[.!]?", prior.strip())
                    and not re.search(r"\b(?:if|maybe|suppose|might|could)\b", prior, re.I)):
                return (f'You said, "{prior.strip()}" That gives me a clue, but even with '
                        "that in common I can't tell which people prefer overall.")
            return ""
        return ("That was the same for both, so it doesn't explain the difference. "
                "I'd want another comparison before saying what caused it.")
    if preference:
        return ""
    cost = r"the ([\w -]{2,45}?) cost (nothing|money|[\w -]+ (?:euros?|dollars?|pounds?))\."
    pair = re.fullmatch(cost + " " + cost, facts, re.I)
    if pair:
        left, right = terms(pair[1]), terms(pair[3])
        if (left and right and left != right and (left | right) <= terms(prior)
                and (pair[2].lower() == "nothing") != (pair[4].lower() == "nothing")
                and not re.search(r"\b(?:zero|no|0)\b", facts, re.I)):
            return ("Price varied too. I'd compare them at the same price before "
                    "putting the difference down to anything else.")
    return ""


def _paired_condition(facts, prior):
    """Distinguish a reported difference from a report about just one option."""
    pair = re.fullmatch(r"the ([\w -]{2,45}?) had (?:more|fewer|less) ([\w -]{2,45}) "
                        r"than the ([\w -]{2,45})[.!]?", prior.strip(), re.I)
    if not pair or re.search(r"\b(?:not|maybe|if|unless|but|or|might)\b", facts, re.I):
        return ""
    left, right = pair[1].casefold(), pair[3].casefold()
    if left == right or not terms(left) or not terms(right):
        return ""
    detail = re.fullmatch(r"the ([\w -]{2,45}?) ((?:was|were) the only (?:one|ones) with|"
                          r"both had|had) ([\w -]{2,45})[.!]", facts, re.I)
    if not detail or re.search(r"\b(?:also|too|more|less|than|and|same|only|both)\b",
                               detail[3], re.I) or terms(detail[3]) & terms(pair[2]):
        return ""
    subject, relation = detail[1].casefold(), detail[2].casefold()
    if relation == "both had":
        if terms(subject) != terms(left + " " + right) or " and " not in subject:
            return ""
        return ("That's true of both, so it can't explain the gap on its own. "
                "I'd still keep the cause open.")
    if subject not in (left, right):
        return ""
    if relation == "had":
        return (f"Did the {right if subject == left else left} have that too? "
                "I'd want to know before drawing a conclusion.")
    return ("I'm less sure of my first explanation. That could have made a difference "
            "too, and this comparison can't separate the two.")
