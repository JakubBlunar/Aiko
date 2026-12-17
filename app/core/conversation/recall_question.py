"""Turn-local guidance for questions about what a past account establishes."""
import re

from app.core.conversation.exchange_context import (
    everyday_scope, gift_scope, recent_exchange, relationship_scope,
)
from app.core.conversation.namesake import name_question
from app.core.conversation.perspective_sources import terms
from app.core.conversation.separate_accounts import day_question
from app.core.conversation.shared_influence import shared_trial_question
from app.core.memory.activity_reports import personal_background, practical_feature, reason_report

_FREQUENCY = re.compile(
    r"\b(?:is (?:that|this|it) (?:normal|typical|usual) for me|"
    r"(?:is (?:that|this) something|do) I (?:always|usually|normally|often)|"
    r"does (?:this|that|it) (?:usually|often|normally) happen to me)\b", re.I)


def frequency_subject(question):
    """Only a standalone check following a request for the speaker's own words."""
    first, _, follow = question.partition("?")
    if not re.fullmatch(r"(?:is (?:that|this|it) (?:normal|typical|usual) for me|"
                        r"is (?:that|this) something I (?:usually|often|normally) do|"
                        r"does (?:this|that|it) (?:usually|often|normally) happen to me)\??",
                        follow.strip(), re.I):
        return ""
    match = re.fullmatch(r"what (?:did I (?:say|mention|tell you)|do you remember) about "
                         r"([\w '’-]{2,90})", first, re.I)
    if match and not re.search(
            r"\b(?:and|or|why|because|explain|how)\b", question, re.I):
        return match[1]
    return ""


def _matching_concept(question, concepts, messages):
    """Only an already visible personal impression can prompt an optional connection."""
    if not isinstance(concepts, dict) or not messages or messages[0].get("role") != "system":
        return False
    visible = messages[0].get("content")
    topic = terms(question) - {"just", "really", "finally", "progress", "remember", "thinking"}
    if not isinstance(visible, str) or not topic:
        return False
    rows = concepts.get("surfaced")
    if not isinstance(rows, (list, tuple)):
        return False
    for row in rows:
        if not isinstance(row, dict) or row.get("subject") not in {"user", "relationship"}:
            continue
        label = row.get("label")
        if isinstance(label, str) and topic.intersection(terms(label)) and label in visible:
            return True
    return False


def agreement_question(question):
    """A retrospective question, excluding invitations to decide something now."""
    return bool(re.fullmatch(
        r"(?:(?:what did we (?:agree|decide|settle on) about|what(?: was| is|['’]s) our "
        r"(?:agreement|arrangement) (?:for|about)|did we (?:decide what to do|"
        r"settle on [\w '’-]{1,30}) before) [\w '’-]{2,90}|"
        r"(?:did we (?:ever )?(?:agree|decide|plan) to |did we (?:say|decide) we['’]d |"
        r"were we going to )(?:keep |continue |repeat |[\w '’-]{2,55} again\b)[\w '’-]{0,100})"
        r"\??", question, re.I))


_JOINT = re.compile(
    r"did we (?:settle on|agree on|decide on|plan) ([\w '’-]{3,90})\? "
    r"did we (?:actually |ever |end up )?(?:go|do it|go through with it|going)\??", re.I)


def joint_outcome(question):
    match = _JOINT.fullmatch(question or "")
    return match[1] if match else ""


def feeling_subject(question):
    match = re.fullmatch(r"did I (?:ever )?(?:say|mention|tell you) how I felt about "
                         r"([\w '’-]{3,88})\?", question or "", re.I)
    return match[1] if match else ""


def _identifier_scope(question, messages):
    """Keep neighbouring identifiers apart on explicit short-answer requests."""
    target, _, instructions = question.partition("?")
    if (len(messages) != 2 or messages[0].get("role") != "system"
            or not re.search(r"\b(?:just the (?:code|number|identifier|ID)|"
                             r"(?:code|number|identifier|ID) alone)\b", instructions, re.I)
            or re.search(r"\b(?:don['’]t|do not|never)\s+(?:say|reply|use)\b", instructions, re.I)
            or not re.match(r"(?:what|which|where)\b", target, re.I)):
        return ""
    system = messages[0].get("content")
    if not isinstance(system, str):
        return ""
    entries = [line for line in system.splitlines()
               if line.startswith("- [subject=user;") and "domain=conversation]" in line]
    codes = re.compile(r"\b[A-Z]{2,8}[-/]\d+\b")
    if not entries or not codes.search(system) or any(
            codes.search(line) and line not in entries for line in system.splitlines()):
        return ""
    terms = set(re.findall("[a-z]{3,}", target.lower())) - {
        "what", "which", "the", "did", "was", "had", "put", "where", "how", "number", "for",
    }
    if len(terms) < 2:
        return ""
    words = [set(re.findall("[a-z]{3,}", line.partition("] ")[2].lower())) for line in entries]
    fallback = re.search(r"\b(?:or|say|reply) ([A-Z]{2,14})\b", instructions)
    if fallback and not re.fullmatch(r"UNKNOWN|UNSURE|MISSING|NONE", fallback[1]):
        return ""
    missing = ("say " + fallback[1] if fallback
               else "use the requested fallback if given, or say you don't know")
    if not any(terms <= row for row in words):
        if any(len(terms - row) == 1 and len(terms & row) >= 2 for row in words):
            return "No single retrieved entry matches all those details. Please " + missing + "."
        return ""
    return ("Use only the entry containing all these words: " + ", ".join(sorted(terms))
            + ". If its code isn't visible " + missing + ". Ignore other codes.")


def _scope(question, concepts, messages, recalled):
    if messages and messages[0].get("role") == "system":
        system = messages[0].get("content") or ""
        connection = "- Possible personal connection." in system
        if "No remodel recorded here." in system:
            return ("Just say you can't compare layouts or recall a tour. One sentence. "
                    "Avoid asserting that anything changed or stayed the same.")
        if "No personal discoveries recorded yet." in system:
            return ("Give the one known fact briefly in first person: you haven't explored "
                    "the changes yet. No guesses about details or earlier visits.")
        if "Recorded home changes." in system:
            return ("Distinguish your own recorded discoveries from areas still unexplored. "
                    "Use one or two real examples, without adding visits or sensory details. "
                    "If none explored, say so plainly. You can have your own reaction."
                    + (" Keep it brief. If an earlier wish resonates, you're free to say "
                       "how you feel about one known feature. Leave their reasons open. "
                       "You have no visual feed. Skip light, appearance and atmosphere."
                       if connection else ""))
        if "Earlier commitment only." not in system and (gift := gift_scope(question)):
            return gift
        if connection and "?" not in question:
            if "Earlier commitment only." in system:
                return ("React briefly to the news itself. The earlier intention may matter "
                        "to you, but leave who did it and whether that promise was kept open "
                        "unless explicitly confirmed in the new message.")
            return ("Give a brief personal reaction in the present tense. The earlier words "
                    "are optional. You can simply enjoy one detail they mentioned. "
                    "Skip scene-setting, physical observations, plans, habits, how long and "
                    "backstory. Keep each thought with its speaker. Leave their reasons open "
                    "unless they told you.")
    if (re.search(r"\bwhen (?:did you |you )(?:first )?(?:notice|discover|see|visit)\w*\b",
                  question, re.I) and "?" in question and messages
            and messages[0].get("role") == "system"
            and re.search(r"Your own recorded discoveries|No first discovery recorded here",
                          messages[0].get("content", ""))):
        return ("They're asking for a date. Give only the recorded discovery date in one "
                "short sentence. Without one, simply say you don't remember when. No "
                "scene, backstory or claim that a discovery just happened.")
    if focus := _identifier_scope(question, messages):
        return focus
    exchange = recent_exchange(messages)
    if scope := relationship_scope(question, *exchange) or everyday_scope(question, *exchange):
        return scope
    if practical_feature(question):
        return ("This describes a particular place. Leave other features and any shared "
                "experience there open. Respond briefly without imagining you're on site.")
    if re.search(r"\b(?:just|only) a (?:quiet|simple|short|plain) (?:goodbye|goodnight)\b",
                 question, re.I):
        return ("Give the short farewell they asked for, in your own voice. Just the "
                "farewell. Skip scene details, gestures, promises and future plans.")
    if reason_report(question):
        return ("A reason for one activity doesn't rank it against other choices. "
                "Follow what they said without adding a trade-off or a hidden motive.")
    if ("?" in question and re.search(r"\b(?:I|my|me)\b", question, re.I)
            and re.search(r"\b(?:why|reason|motivation)\b", question, re.I)
            and re.search(r"\b(?:original(?:ly)?|at first|back then)\b", question, re.I)
            and not re.search(r"\b(?:guess|imagine|speculate|think|suppose)\b", question, re.I)):
        return ("Recall their first explanation for that exact choice and distinguish any "
                "later correction. A reason for a different choice, your suggestion or a "
                "likely benefit cannot supply it. If you have no matching explanation, "
                "simply say you don't remember why. Leave guesses out.")
    if ("?" in question
            and re.search(r"\b(?:my favou?rite|I (?:like|prefer|enjoy)\w* (?:best|most))\b",
                          question, re.I)
            and re.search(r"\b(?:at first|originally|back then|used to)\b", question, re.I)):
        return ("Read their statements together. Give their original favorite and any "
                "explicit update. 'Still' confirms continuity, 'now I prefer' signals "
                "a change. Trying an option alone leaves it unknown whether their "
                "favorite changed. Say just what they told you, in two short sentences.")
    if re.search(r"\bhow do I (?:usually|generally|normally) feel about\b", question, re.I):
        return ("Give their latest general stance and any specific action they asked about, "
                "using only their own descriptions. One choice needn't change a pattern. "
                "Avoidance alone tells you nothing about emotions or motives. Leave missing "
                "parts open. Keep it brief.")
    if personal_background(question):
        return ("Stay with their own description. Avoidance, familiarity and a feeling "
                "are different things. Leave their reasons and any story behind it open. "
                "If curious about it, you can ask simply.")
    if feeling_subject(question):
        return ("If you recall a feeling they named, give it in their own words. Otherwise "
                "just say you don't remember how they felt. A report of doing or avoiding "
                "something leaves feelings open. No guesses, implied success or follow-ups.")
    if re.fullmatch(r"what did I (?:say|mention) made [\w '’-]+ (?:special|meaningful)\?",
                    question, re.I):
        return ("Use only the speaker's own explanation for that particular occasion. "
                "Without it simply say you don't remember what made it special. "
                "No invented scene, weather, or feelings.")
    if question.startswith(("You ", "I ")) and "?" not in question:
        from app.core.memory.participant_observation import attachment_action, attachment_words

        if spans := attachment_action(question):
            account = attachment_words(question, "user", spans)
            return (f"Their account in your voice is “{account}” Acknowledge what they "
                    "just told you in one short sentence. No extra scene, sensations, "
                    "explanations or guesses. Keep the same possessives.")
    correction = re.fullmatch(r"it was (me|you) who ([\w '’-]{3,110}), not (me|you)[.!]?",
                              question, re.I)
    if (correction and correction[1].casefold() != correction[3].casefold()
            and not re.search(r"\b(?:I|you|me|my|your|mine|yours|was|myself|yourself)\b",
                              correction[2], re.I)):
        actor = "You" if correction[1].casefold() == "me" else "I"
        return (f"In your voice the correction is “{actor} {correction[2]}.” "
                "Acknowledge just that action briefly. Leave ownership, motive and "
                "surrounding circumstances out.")
    if joint_outcome(question):
        return ("Answer from their own account of who planned what. Keep any condition. "
                "A suggestion leaves agreement open. Meeting a prerequisite alone leaves "
                "the outcome open. Another group's plans tell you nothing about us. "
                "If you lack a matching account, simply say you don't remember whether "
                "we settled on it or went. Stop there. No guesses or denials.")
    if re.fullmatch(r"did I [\w '’-]{3,100}\? (?:when|what day) did (?:it|that) happen\??",
                    question, re.I):
        return ("Memory check. If you can't recall them reporting the completed action, "
                "simply say you don't remember whether it happened. A plan or readiness "
                "leaves that open. Give a day only from an actual completion report.")
    if (re.search(r"\b(?:do I still|am I (?:still|back)|have I (?:resumed|started|returned))\b",
                  question, re.I) and re.search(
            r"\b(?:plans?|remember|recall|did I (?:say|mention)|have I (?:said|told))\b",
            question, re.I)):
        return ("Look for their later update. If they report doing it regularly again, "
                "lead with their words about that schedule. Otherwise say you're unsure "
                "whether they resumed. Quote any wish as a separate sentence, without "
                "adding causes or intentions. With no memory simply say you don't recall.")
    if agreement_question(question):
        if re.search(r"\bor did we\b", question, re.I):
            return ("Check for an earlier account before choosing either option. "
                    "If you can't find one just say you don't remember what happened. "
                    "One sentence. No speculation. Even a trial needs evidence.")
        if not recalled:
            return ("Memory check. If the context gives no earlier account, answer ONLY "
                    "that you don't remember. No guesses, even about trying it. Otherwise "
                    "describe their request, proposed alternative or trial as such. "
                    "Only say 'we agreed' with explicit acceptance. For an open offer "
                    "say you can't confirm a decision. A gap cannot establish 'never'.")
        return ("Memory check. Without a relevant earlier account simply say you don't "
                "remember and stop. If you have one, start with what you DO know, even "
                "if it's only a request, a suggestion or something we tried. Only say "
                "we agreed with explicit acceptance. Otherwise say you're unsure what "
                "we settled on. No guesses about dates, repetition or what never happened.")
    if ("?" in question and re.search(
            r"\b(?:how far I['’]ve come|my progress|how I got here|how I started)\b",
            question, re.I) and re.search(
                r"\b(?:what do you remember\b|do you recall\b|"
                r"what stands out(?: to you)?\s*\?)", question, re.I)):
        if not _matching_concept(question, concepts, messages):
            return ("Answer from an actual earlier account only. If missing, just say "
                    "you don't recall a specific moment and stop there. One short sentence. "
                    "No imagined scenes or general advice.")
        return ("This is a memory check. Give a brief plain paraphrase of one relevant "
                "account from your context. Keep it as limited as the original. If none "
                "is available, simply say you don't remember and stop.")
    if (concepts and "!" in question and "?" not in question
            and re.search(r"(?:^|[.!]\s+)(?:I|we) (?!want |need |wish |hope |might )\w+ |"
                          r"\b(?:my|our) \w+ (?:was|won|got|made|is)\b|"
                          r"\b(?:so|really) (?:happy|excited|proud)\b", question, re.I)
            and not re.search(r"\b(?:write|translate|please|imagine|pretend|remember|"
                              r"recall|just the|tell me|help me|can you|could you)\b",
                              question, re.I)
            and _matching_concept(question, concepts, messages)):
        return ("Stay with what they just shared. You can let an earlier impression "
                "inform your reaction without mentioning it. Bring it up only if it "
                "adds something here. Leave unstated dates, effort and feelings open.")
    if shared_trial_question(question):
        return ("If there's no matching account, simply say you don't remember. Otherwise "
                "start with what you know. 'We tried' confirms a trial. Say who suggested "
                "it only with a record of the suggestion. Report their response as theirs. "
                "A one-time success says nothing about continuing. A stop request rules out "
                "mutual agreement. Leave your past wishes open without your own statement. "
                "No new proposals. Address them as you.")
    if day := day_question(question):
        # A topic match can guide emphasis, never establish a fact. The user
        # question itself and assistant tool calls are not earlier accounts.
        event = day["event"].casefold()
        mentioned = any(
            m.get("role") in {"system", "user", "tool"} and isinstance(m.get("content"), str)
            and m["content"] != question and event in m["content"].casefold() for m in messages)
        missing = ("Otherwise say 'I don't remember which day.' If you lack both details, "
                   "simply say 'I don't remember.' Stop there. No guesses about past conversations."
                   if mentioned else
                   "For a gap, speak only about your own recall. If both details are missing, "
                   "simply say you don't remember the day or what happened. Stop there. "
                   "No guesses about past conversations.")
        return (f"Answer only about the {day['event']}. Ignore message dates, which tell you "
                "when you talked. Start with what they reported doing, if known. Keep any "
                "doubt or explicit denial. Give the day only if they dated the event itself. "
                + missing)
    if name_question(question):
        return ("Use only a description supplied with that event. If you can't recover one, "
                "just say you can't tell who they meant. A first name alone leaves it open.")
    if (re.search(r"\b(?:did I (?:do it|manage to|end up|go through with)|"
                  r"did (?:that|it) happen)\b", question, re.I)
            and re.search(r"\b(?:plan\w*|day|when|date|time)\b", question, re.I)):
        return ("If you can't recall a matching account, simply say you don't remember. "
                "Only give a date stated or resolved in the plan itself. 'Later', a message "
                "date and the current date supply no planned day. Without a separate outcome "
                "say you don't know whether it happened. Answer briefly in your own words.")
    if (re.search(r"\bdo I (?:generally|usually|normally) (?:prefer|like)\b", question, re.I)
            and re.search(r"\b(?:remember|did I (?:say|tell|mention))\b", question, re.I)):
        return ("Use their stated preference if you remember one. A choice for a reason on "
                "one occasion establishes only that choice. Leave their general taste open "
                "in that case. No guesses. Use past tense for that occasion.")
    if _FREQUENCY.search(question) and re.search(
            r"\b(?:remember|recall|did I (?:say|mention|tell you))\b", question, re.I):
        return ("Answer about this person's experience alone. If they described a pattern, "
                "use the latest wording, including changes and limits. Retelling an event "
                "adds no occurrence. Even two examples leave frequency open. If one, say "
                "what happened and that you don't know how usual it is for them. If you have "
                "no account, simply say you don't remember. Skip explanations, personality "
                "guesses, dates and comparisons to other people.")
    return ""


def with_recall_scope(messages, question, *, concepts=None, recalled=False):
    """Keep the original transcript and tool results intact, including after local recall."""
    if not question or len(question) > 400:
        return messages
    scope = _scope(question, concepts, messages, recalled)
    if not scope:
        return messages
    for i in range(len(messages) - 1, -1, -1):
        message = messages[i]
        role = message.get("role")
        if role == "user":
            if message.get("images") or message.get("content") != question:
                break
            return [*messages[:i], {**message, "content": question + "\n\n[" + scope + "]"},
                    *messages[i + 1:]]
        if role == "tool" and message.get("name") in {"recall", "conversation_history"}:
            continue
        if role != "assistant" or not message.get("tool_calls"):
            break
    return messages
