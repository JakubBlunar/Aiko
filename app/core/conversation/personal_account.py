"""Read verified personal accounts without giving a guess the speaker's voice."""
from dataclasses import dataclass
import json
import re
import sqlite3

from app.core.conversation.perspective_sources import terms
from app.core.conversation.recall_delivery import (
    activity_report, occasion, personal_line, repeated_report,
)
from app.core.conversation.namesake import event_identity, name_question
from app.core.conversation.shared_influence import shared_trial_question
from app.core.memory.shared_trial import (
    asks_to_continue, continuation_report, partial_trial, trial_topic,
)
from app.core.infra import timephrase
from app.core.memory.claim_fidelity import stated_pattern
from app.core.conversation.recall_question import (
    agreement_question, feeling_subject, frequency_subject, joint_outcome,
)
from app.core.memory.actor_revision import corrected_actor
from app.core.memory.day_account import named_day
from app.core.conversation.separate_accounts import day_question
from app.core.memory.activity_reports import (
    activity_update, former_activity, personal_background, regular_return, step_report, stopped,
)
from app.core.memory.participant_observation import attachment_action, attachment_words
from app.core.memory.reported_action import who_acted
from app.core.memory.reported_timing import named_conditional, shared_plan_kind
from app.core.memory.personal_response import response_to_moment

# Restrict extractive replies to short factual checks. Other questions, including
# requests for speculation, keep the full conversational reply.
_RECALL = re.compile(r"\b(?:remember|recall|did i (?:ever )?(?:say|tell|mention)|"
                     r"what do you (?:actually )?know about my|whose|originally)\b", re.I)
_REASON = re.compile(r"\b(?:why|my (?:original )?(?:reason|motivation)|what made me)\b", re.I)
_CHOICE = re.compile(r"\b(?:which|what) (?:one )?(?:appeals to you|would you "
                     r"(?:choose|pick|prefer|go for)|do you (?:prefer|like))\b", re.I)
_OTHER = re.compile(r"\b(?:guess|imagine|might|maybe|suppose|think|should|advice|"
                    r"recommend|why do you|pretend|write|quote|exactly|instead|changed|corrected|"
                    r"explain|also|compare|lately|yesterday|date|how long|what time)\b", re.I)
_CAUSE = re.compile(r"\b(?:because|so (?:that |I |we )|in order to|to [a-z]+ (?:the|my|a) )", re.I)
_TASTE = re.compile(
    r"(?:(?:how|what|when|which)(?: [\w-]+)? do I (?:prefer|like)\b"
    r"|is that how I (?:always|usually)\b)[\w '’-]{0,110}\??", re.I)

_SWAP = {"i": "you", "me": "you", "you": "I", "my": "your", "your": "my",
         "mine": "yours", "yours": "mine", "i was": "you were", "you were": "I was",
         "i am": "you are", "you are": "I am"}


@dataclass(frozen=True)
class Account:
    answer: str
    choice: str = ""


def choice_recall_prompt(messages, question):
    """Keep Aiko's own reasoning separate when no checked account resolved the question."""
    if (not question or not messages
            or messages[-1].get("role") != "user" or messages[-1].get("images")
            or not isinstance(messages[-1].get("content"), str)):
        return messages
    if agreement_question(question):
        return messages  # Shared with the post-lookup reply in with_recall_scope.
    if re.fullmatch(r"did we (?:ever )?(?:agree(?: on)?|decide(?: on)?|settle on|plan)"
                      r" [\w '’-]{2,100}\?(?: (?:do we have|did we (?:pick|set)|what(?:'s| is))"
                      r" (?:a |the )?(?:time|date|day)\??)?", question, re.I):
        note = ("\n\n[Check the original words. Without a matching plan or suggestion just say "
                "you don't remember an arrangement. A reminder to check something says nothing "
                "about agreeing to go. If they floated an idea, call it a possibility, even if "
                "you liked it. For a conditional plan include the condition. Give a date only "
                "if someone actually set one for this event. Keep it brief.]")
    elif kind := shared_plan_kind(question):
        note = (f"\n\n[They {kind}. React freely to the idea while keeping its condition "
                "open. You can show interest without promising to monitor anything or "
                "treating a suggestion as a decision.]")
    elif _TASTE.fullmatch(question):
        note = ("\n\n[Use the speaker's own words about their taste, including any limits. "
                "A single choice or an unverified impression leaves a general preference "
                "open. If missing, acknowledge the gap briefly. Skip guesses and advice.]")
    elif _CHOICE.search(question) and _RECALL.search(question) and _REASON.search(question):
        note = ("\n\n[Name your own pick briefly. Then report only their stated reason for "
                "that activity. If missing, end with 'I don't remember why.' No speculation, "
                "imagined experiences or claims about what they never said.]")
    else:
        return messages
    return [*messages[:-1], {**messages[-1], "content": messages[-1]["content"] + note}]


def _tool_words(message):
    """Only original complete messages, never the tool's synthesis or a memory label."""
    name = message.get("name")
    if name not in {"conversation_history", "recall"}:
        return None
    try:
        page = json.loads(message.get("content"))
    except (ValueError, TypeError):
        return None
    if not isinstance(page, dict) or page.get("error"):
        return None
    if name == "conversation_history" and (
            page.get("status") == "no_topic_match"
            or (page.get("status") in ("missing_overviews", "empty_range")
                and page.get("overviews") == [] and not page.get("messages")
                and not page.get("context"))):
        return []  # An empty lookup cannot invalidate a visible report.
    if page.get("status", "ok") != "ok":
        return None
    keys = ("hits",) if name == "recall" else ("messages", "context")
    found = []
    for key in keys:
        rows = page.get(key, [])
        if not isinstance(rows, list):
            return None
        for row in rows:
            if not isinstance(row, dict):
                return None
            if key == "hits" and row.get("source") == "memory":
                original = row.get("original_report")
                if not isinstance(original, dict) or original.get("speaker_role") != "user":
                    continue
                ids = row.get("source_message_ids")
                if (not isinstance(ids, list) or len(ids) != 1
                        or row.get("text_complete") is not True
                        or row.get("source_state") != "receipts_present"):
                    return None
                found.append((ids[0], row.get("source_session"), original.get("quote")))
                continue
            if row.get("role") != "user" or key == "hits" and row.get("source") != "message":
                continue
            if row.get("text_complete") is not True:
                return None
            mid = row.get("source_id" if key == "hits" else "message_id")
            found.append((mid, row.get("session_id"), row.get("text")))
    return found


def _roots(text):
    """Only for topic matching. Never use a stem to change the recalled wording."""
    anchors = terms(text) - {
        "remember", "recall", "reason", "say", "said", "told", "tell", "ever",
        "mention", "special", "motivation", "whose", "happened", "made",
    }
    return {word.removesuffix("ing").removesuffix("ed").removesuffix("e")
            for word in anchors}


def _verified_accounts(question, records, db, session, current_id, history, *, include_pair=False):
    owner = session.partition(":")[0]
    topic = _roots(question)
    accounts = {}
    seen = set()
    for mid, key, words in records:
        if not isinstance(words, str):
            return ()
        if not include_pair and not topic.intersection(_roots(words)):
            # An elliptical revision may point back at the topic but does not
            # identify the detail. Don't confidently repeat a stale answer.
            if _UNRESOLVED.match(words):
                return ()
            continue
        if (not isinstance(key, str) or not key.startswith(owner + ":") or key == owner + ":"
                or key.endswith(":noremember")):
            return ()
        if not str(mid).isascii() or not str(mid).isdecimal() or len(str(mid)) > 18:
            return ()
        if int(mid) == current_id or (int(mid), key, words) in seen:
            continue
        try:
            row = db.get_message_row(int(mid))
        except (AttributeError, sqlite3.Error):
            return ()
        if (row is None or row.session_id != key or row.role != "user"
                or row.content != words or int(mid) >= current_id):
            return ()
        seen.add((int(mid), key, words))
        stamp = timephrase.parse_iso(row.created_at)
        if stamp is None:
            return ()
        accounts[stamp, int(mid)] = words
    # Rank and tool order are not chronology. Collapse duplicate citations,
    # retaining a repeated statement after a different intervening account.
    reports = []
    for key in sorted(accounts):
        if not reports or reports[-1] != accounts[key]:
            reports.append(accounts[key])
    if not reports:
        return ()
    # Don't resolve an old account over newer context this reader didn't verify.
    for msg in history:
        if msg.get("role") != "user":
            continue
        text = str(msg.get("content"))
        if text not in reports and (topic.intersection(_roots(text)) or _UNRESOLVED.match(text)):
            return ()
    return tuple(reports)


def _perspective(words):
    """Switch once, only where the grammatical role is unambiguous."""
    # Retain a causal link if the speaker supplied one in a second sentence.
    words = re.sub(r"\. That['’]s why ", ". That is why ", words)
    if not re.fullmatch(r"[A-Za-z -]+(?:\. [A-Za-z -]+)?[.!]?", words):
        return ""
    if re.search(r"\b(?:if|unless|would|could|might|said|told|asked|wish|"
                 r"yourselves|ourselves|myself|yourself|imagine|dreamed|think|"
                 r"plan|never|often|maybe)\b", words, re.I):
        return ""
    parts = []
    for sentence in words.rstrip(".!").split(". "):
        if not re.match(r"(?:I|You|We) |The [a-z -]+ was when |That is why ", sentence):
            return ""
        # An embedded 'you' could be subject or object. Accept it only at a
        # clause boundary. Do not silently drop an unparsed second sentence.
        for token in re.finditer(r"\byou\b", sentence, re.I):
            if token.start() and not re.search(
                    r"\b(?:when|until|after|before|while|because) $", sentence[:token.start()]):
                return ""
        result = re.sub(r"\b(?:I was|you were|I am|you are|I|you|my|your|mine|yours|me)\b",
                        lambda m: _SWAP[m[0].lower()], sentence, flags=re.I)
        parts.append(result[0].upper() + result[1:] + ".")
    return " ".join(parts)


def _answer(question, words):
    if (not words or len(words) > 200 or not words.isprintable()
            or timephrase.has_relative_deictic(words)):
        return ""
    if re.search(r"\bwhose\b", question, re.I) and not _REASON.search(question):
        if not re.search(r"\b(?:remember|recall|did|was|were|[a-z]+ed)\b", question, re.I):
            return ""
        spans = attachment_action(words)
        if (not spans or "actor" not in spans or words[slice(*spans["actor"])] not in {"I", "You"}
                or re.search(r"\b(?:their|his|her|our)\b", words, re.I)):
            return ""
        reply = attachment_words(words, "user", spans)
        for obj, owner in (("item", "owner"), ("target", "target_owner")):
            noun = words[slice(*spans[obj])]
            if not re.search(rf"\b{re.escape(noun)}\b", question, re.I):
                return ""
            if owner not in spans:
                reply += f" I don't know whose {noun} it was."
        return reply
    if _REASON.search(question) and words.startswith("Yes, I "):
        # A restated action after a leading question does not confirm its premise.
        words = words.removeprefix("Yes, ")
    reply = _perspective(words)
    if not reply:
        return ""
    if _REASON.search(question) and words.startswith("I ") and ". " not in words:
        # A destination in the question ("my reason for going to the ...")
        # is part of the action. It cannot itself supply the missing reason.
        activity = re.search(r"\b(?:reason|motivation) for ([a-z]+ing) (.+?)\?$", question, re.I)
        verb, _, rest = words[2:].rstrip(".!").partition(" ")
        if (activity and rest.casefold() == activity[2].casefold()
                and activity[1].casefold() in {verb.lower() + "ing",
                                               verb.lower().removesuffix("e") + "ing"}):
            return "I remember " + reply[0].lower() + reply[1:-1] + ", but not why."
        if _CAUSE.search(words):
            return "You told me " + reply[0].lower() + reply[1:]
        # A destination can be part of the very action under discussion.
        action = words.rstrip(".!").casefold()
        if (action in question.casefold() or not re.search(
                r"\b(?:for|from|since|so|to|as|due|avoid|want|like|love|hate)\b", words)):
            return "I remember " + reply[0].lower() + reply[1:-1] + ", but not why."
    if re.search(r"\b(?:who \w+ first|which (?:one )?of us \w+ first)\b", question, re.I):
        if " first" in words and re.search(r"\b(?:until|after|before)\b", words):
            return reply
        if words.startswith("We ") and not re.search(r"\b(?:first|then|before|after)\b", words):
            return reply + " I can't tell who went first."
    if (re.search(r"\b(?:made|meant|mattered|feel|felt|meaning)\b", question, re.I)
            and re.search(r"\bwhen\b", words) and "I felt " in words):
        return reply
    return ""


_LEAD = re.compile(r"^(?:actually|correction|i meant|i changed my mind|on second thought)"
                   r"(?:[,:.]? )", re.I)
_UNRESOLVED = re.compile(r"^(?:actually|correction|i meant|i was wrong|scratch that|"
                         r"i changed my mind|no)[,:.]? (?:it|that|this|the other|i meant)\b"
                         r"|^(?:i changed my mind|scratch that|i take that back)[.!]?$", re.I)
_QUALIFIER = re.compile(r" (?:only (?:when|if|on|in|for|at|with|during)|except|unless|when) ")
_UNSAFE = re.compile(r"\b(?:would|might|could|imagine|dreamed|said|told|asked|perhaps|"
                     r"maybe|guess|think|someone|another time|probably|unsure)\b", re.I)


def _attachment(original, updates):
    """Edit a slot in the speaker's words. Let the usual reader switch perspective once."""
    roles = attachment_action(original)
    if not roles or "actor" not in roles or len(updates) > 3:
        return ""
    changes = {}
    actor = original[slice(*roles["actor"])]
    if actor not in {"I", "You"}:
        return ""
    action = original[slice(*roles["action"])]
    item = original[slice(*roles["item"])]
    target = original[slice(*roles["target"])]
    if item == target or re.search(r"\b(?:his|her|their|our)\b", original, re.I):
        return ""
    for update in updates:
        clause = _LEAD.sub("", update).casefold()
        who = corrected_actor(clause, action, item)
        if who:
            changes[tuple(roles["actor"])] = who
            continue
        # A contrast explicitly naming another object doesn't change this one.
        other = re.fullmatch(
            rf"it was (you|me) who {re.escape(action)} the ([a-z-]+), not (me|you)", clause)
        if (other and other[1] != other[3] and other[2] not in item.split()
                and other[2] not in target.split()):
            continue
        for noun, owner, obj in ((item, "owner", "item"), (target, "target_owner", "target")):
            name = re.escape(noun)
            claim = re.fullmatch(rf"(?:the |that ){name} (?:was|is) (mine|yours)", clause)
            uncertain = re.fullmatch(
                rf"i (?:don['’]t know|do not know|am not sure) whose {name} it (?:was|is)", clause)
            if not (claim or uncertain):
                continue
            end = roles[obj][0] - 1
            start = roles[owner][0] if owner in roles else original.rfind(" ", 0, end) + 1
            if original[start:end] not in {"my", "your", "the", "a", "an"}:
                return ""
            value = {"mine": "my", "yours": "your"}[claim[1]] if claim else "the"
            prior = changes.get((start, end), original[start:end])
            if (claim and prior in {"my", "your"} and prior != value
                    and not _LEAD.match(update)):
                return ""  # A conflicting assertion alone does not establish a correction.
            changes[start, end] = value
            break
        else:
            return ""
    for (start, end), value in sorted(changes.items(), reverse=True):
        original = original[:start] + value + original[end:]
    return original


def _preference(question, old, new):
    # Work in reply perspective throughout, including inside any condition.
    first = _perspective(old).removeprefix("You prefer ").rstrip(".")
    if not first or not old.startswith("I prefer ") or _QUALIFIER.search(old):
        return ""
    revised = _LEAD.sub("", new)
    current = re.fullmatch(r"I prefer (.+?)(?: now)?", revised)
    shared = _roots(old) & _roots(revised) & _roots(question)
    if len(shared) < 2:
        return ""
    if not current:
        # Keep a single past choice in the past without treating it as a new taste.
        if re.match(r"I (?:took|chose|picked|tried|used|ordered|bought|went with) ", new):
            report = _perspective(new)
            if report:
                return f"You said you prefer {first}. {report}"
        return ""
    # The repeated action or context must be the same, not just the word "prefer".
    later = _perspective("I prefer " + current[1]).removeprefix("You prefer ").rstrip(".")
    if not later:
        return ""
    general = _QUALIFIER.split(later, maxsplit=1)[0]
    contexts = re.compile(r" (?:on|in|at|for|during|with) .+$")
    if contexts.findall(first) != contexts.findall(general):
        return ""
    if _QUALIFIER.search(later):
        if revised != new:
            return ""
        return f"You said you prefer {first}, and you prefer {later}."
    if revised != new or revised.endswith(" now"):
        if re.search(r"\b(?:originally|before|first|used to)\b", question, re.I):
            return (f"You originally said you preferred {first}. "
                    f"Later you told me you prefer {later}.")
        return f"You told me you prefer {later}."
    return (f"You've said you prefer {first} and also that you prefer {later}. "
            "I'm not sure which you prefer now.")


_ORIGINAL_ACTION = re.compile(
    r"(?:(?:why did I |(?:do you remember|can you recall|did I (?:say|mention)) why I )"
    r"originally |what was my original (?:reason|motivation) for )"
    r"(?P<verb>[a-z]+) (?P<object>[\w '’-]{2,90})\?", re.I)


def _original_explanation(ask, accounts):
    """Keep the first account distinct from a later correction to that exact action."""
    verb, obj = (s.casefold() for s in ask.groups())
    if re.search(r"\b(?:that|it|this|and|or|but|because|instead|then)\b", obj):
        return ""
    past = {"choose": "chose", "take": "took", "buy": "bought", "go": "went",
            "make": "made", "get": "got", "keep": "kept", "leave": "left"}
    action = verb
    if ask[0].lower().startswith("what was"):
        if not verb.endswith("ing"):
            return ""
        stem = verb[:-3]
        action = past.get(stem) or past.get(stem + "e") or stem + "ed"
    elif ask[0].lower().startswith("why did"):
        action = past.get(verb, verb.removesuffix("e") + "ed")
    target = "i " + action + " " + obj
    first = correction = ""
    for words in accounts:
        line = words.removeprefix("Yes, ").rstrip(".!")
        statement = _LEAD.sub("", line)
        revised = line != statement
        comparison = statement.casefold()
        detail = comparison.removeprefix(target)
        if detail and not (comparison.startswith(target) and (
                detail.startswith(" because ") or re.match(r" to [a-z]+ (?:the|my|a) ", detail))):
            # A different object can share the same verb. A variation on
            # this object, or an elliptical update, needs a fuller reading.
            if (revised or obj in comparison or _UNRESOLVED.match(words)
                    or not comparison.startswith("i " + action + " ")):
                return ""
            continue
        if (_UNSAFE.search(words) or timephrase.has_relative_deictic(words)
                or not (report := _perspective(statement))):
            return ""
        if revised:
            if (not first or correction or comparison == target
                    or not line.startswith(("Actually ", "Correction, "))):
                return ""
            correction = report
        elif not first:
            first = statement
        elif comparison != target:
            return ""
    if not first:
        return ""
    if correction:
        if " because " not in first:
            return ""
        original = _perspective(first).removeprefix("You ")
        return f"You first said you {original} Then you corrected that. {correction}"
    return _answer(ask[0], first)


def _reason(question, old, new):
    """Require the same complete action, not merely two reports mentioning a topic."""
    action, _, reason = old.partition(" because ")
    if not action.startswith("I ") or not _perspective(old):
        return ""
    topic = _roots(question)
    if len(topic) < 2 or not topic <= _roots(action):
        return ""
    if not reason:
        # A later explanation for the identical action can fill an earlier gap.
        if new.startswith(action + " because "):
            return _answer(question, new)
        return ""
    if new == action:
        return _answer(question, old)
    if new.startswith("I was wrong about ") and ". " in new:
        withdrawn, replacement = new.split(". ", 1)
        if (replacement == action + " for another reason"
                and _roots(withdrawn) & _roots(reason)):
            return ("You took back the earlier explanation. "
                    "I don't know what the other reason was.")
        return ""
    clause = _LEAD.sub("", new)
    addition = clause.startswith("I also ")
    base = re.sub(r"^I (?:also|only) ", "I ", clause)
    if not base.startswith(action + " "):
        return ""
    if addition and clause == new and base.startswith((action + " because ", action + " to ")):
        earlier, later = _perspective(old), _perspective(clause)
        if earlier and later:
            return earlier + " " + later
    if (clause != new or " only " in clause) and base.startswith(
            (action + " because ", action + " to ", action + " so ")):
        # Keep any explicit rejection with the new reason, including its scope.
        report = _perspective(clause.replace(", not ", " not "))
        if ", not " in clause and report.count(" not ") == 1:
            report = report.replace(" not ", ", not ")
        if report:
            return "You said " + report[0].lower() + report[1:]
    return ""


def _revised_answer(question, accounts):
    reason_question = _REASON.search(question)
    if not 2 <= len(accounts) <= 4 or any(
            len(line) > 200 or not line.isprintable() or _UNSAFE.search(line)
            or re.search(r'[?<>\[\]{}"]', line) for line in accounts):
        return ""
    old, *updates = [line.rstrip(".!") for line in accounts]
    if re.search(r"\bwhose\b", question, re.I) and not reason_question:
        return _answer(question, _attachment(old, updates))
    if reason_question and len(updates) > 1:
        # A bare occurrence before the explanation or repeated afterwards
        # contributes no reason. Never collapse a qualification or a denial.
        lines = [old, *updates]
        action = next((line.partition(" because ")[0] for line in lines
                       if " because " in line), "")
        topic = _roots(question)
        if (action.startswith("I ") and len(topic) >= 2 and topic <= _roots(action)
                and not _QUALIFIER.search(action) and " only " not in action):
            old, *updates = [line for line in lines if line != action]
            if not updates:
                return _answer(question, old)
    if len(updates) != 1:
        return ""
    new = updates[0]
    if any(timephrase.has_relative_deictic(line.removesuffix(" now")) for line in (old, new)):
        return ""
    if reason_question:
        return _reason(question, old, new)
    if re.search(r"\bprefer(?:red|ence)?\b", question, re.I):
        return _preference(question, old, new)
    return ""


def _taste_answer(question, words):
    """Only direct questions whose subject is present in the complete user report."""
    topic = _roots(re.sub(r"\b(?:exactly|while|always|usually)\b", "", question, flags=re.I))
    if (not topic or timephrase.has_relative_deictic(words)
            or re.search(r"\b(?:and|why|explain|before|after|still|now|originally|you)\b",
                         question, re.I)):
        return ""
    reply = _perspective(words)
    if not reply:
        return ""
    if question.lower().startswith("is that how"):
        return ""
    if (topic <= _roots(words) and re.match(r"I (?:prefer|like|love|enjoy) ", words)
            and not re.search(r"\b(?:or|than|more|less|best|most)\b", question, re.I)):
        return reply
    return ""


_DID = re.compile(
    r"did I (collect|pack|return|move|order|repair|deliver|finish|paint|mail|post|visit|"
    r"clean|wash|pick up|drop off) ((?:the|my) [a-z-]+(?: [a-z-]+){0,3})\?"
    r"( (?:when|what day) did (?:it|that) happen\??)?", re.I)


def _past_action(action):
    verb, _, particle = action.lower().partition(" ")
    past = verb + ("d" if verb.endswith("e") else "ed")
    if verb == "drop":
        past = "dropped"
    if particle:
        past += " " + particle
    return past


def _past_confirmation(check, words):
    """A complete affirmative sentence can confirm the identical action and object."""
    expected = re.escape(f"{_past_action(check[1])} {check[2]}")
    if (re.search(r"\b(?:or|if|and|yet|when|again|before|after|today|yesterday)\b",
                  check[2], re.I)
            or not (match := re.fullmatch(
                r"I (?:actually )?" + expected + r"(?:( on (?:[A-Za-z]+ \d{1,2}, \d{4}|"
                r"\d{4}-\d\d-\d\d|(?:mon|tues|wednes|thurs|fri|satur|sun)day))|"
                r"(\. I (?:forget|forgot|don['’]t remember) (?:which|what) day))?[.!]?",
                words, re.I))):
        return ""
    action = words[:match.start(2)] if match[2] else words
    if direct := personal_line(action):
        if match[2]:
            return direct[:-1] + ", but you couldn't remember which day."
        if check[3] and not match[1]:
            return direct[:-1] + ", but I don't recall which day."
        return direct
    missing = check[3] and not any(match.groups())
    return f'You said, “{words}”' + (" I don't recall which day." if missing else "")


def _joint_report(subject, accounts):
    topic = _roots(subject)
    if not topic or len(accounts) > 2:
        return ""
    if not topic <= _roots(re.split(
            r" (?:if|once|unless|provided that|as soon as) ", accounts[0], flags=re.I)[0]):
        return ""
    if len(accounts) == 1 and named_conditional(accounts[0]):
        return (f'You said, “{accounts[0]}” '
                "I don't recall whether we settled on it or went.")
    plan = shared_plan_kind(accounts[0])
    if not plan:
        return ""
    first = f'You {plan}. “{accounts[0]}”'
    if len(accounts) == 1:
        return first + " I don't know whether we went through with it."
    last = accounts[1]
    if (not topic <= _roots(last)
            or not re.fullmatch(r"We \w+ed [\w '’-]{2,100}[.!]?", last, re.I)):
        return ""
    return first + f' Later you said, “{last}”'


def personal_account(question, messages, visible, db, session, current_id):
    """Resolve just the factual part. Keep Aiko's own decision in the normal model pass."""
    taste = bool(question and _TASTE.fullmatch(question))
    completion = _DID.fullmatch(question or "")
    former = former_activity(question)
    original_action = _ORIGINAL_ACTION.fullmatch(question or "")
    joint = joint_outcome(question)
    agreement = bool(question and agreement_question(question))
    if (not question or len(question) > 600 or not (
            agreement or joint or completion or taste or former or original_action
            or _RECALL.search(question)
            or question.lower().startswith("who "))
            or _OTHER.search(re.sub("^when exactly ", "when ", question, flags=re.I))
            or question.count("?") > 2
            or ":" not in session or session.startswith(":") or session.endswith(":noremember")
            or not isinstance(current_id, int) or not isinstance(visible, tuple)
            or any(m.get("images") for m in messages)):
        return None
    original = question
    choice = ""
    if _CHOICE.search(question):
        parts = re.split(r",? and (?=(?:what do you|did I|do you remember)\b)",
                         question, flags=re.I)
        if len(parts) != 2 or not _CHOICE.search(parts[0]) or not _REASON.search(parts[1]):
            return None
        choice, question = parts[0] + "?", parts[1]
    elif not any((agreement, joint, taste, completion, former, original_action)) and not re.match(
            r"(?:who|whose|what|(?:can|do) you (?:remember|recall)|did I)\b", question, re.I):
        return None
    records = list(visible)
    for i in range(len(messages) - 1, -1, -1):
        m = messages[i]
        if m.get("role") == "user":
            if m.get("content") != original:
                return None
            break
        if m.get("role") == "tool":
            items = _tool_words(m)
            if items is None:
                return None
            records.extend(items)
    else:
        return None
    if (choice and not records and not messages[i + 1:]
            and not any(m.get("role") == "user" and (
                _roots(question) & _roots(str(m.get("content")))
                or _CAUSE.search(str(m.get("content")))) for m in messages[:i])
            and re.fullmatch(r"(?:did I (?:ever )?(?:say|mention|tell you) why I |"
                             r"what do you (?:actually )?know about my (?:reason|motivation) "
                             r"for )[\w '’-]+\?", question, re.I)
            and not re.search(r"\b(?:and|or|but)\b", question, re.I)):
        return Account("I don't remember your reason.", choice)
    if former:
        accounts = _verified_accounts(question, records, db, session, current_id, messages[:i],
                                      include_pair=True)
        if (len(accounts) != 2 or accounts[0].casefold().rstrip(".!") != former
                or not activity_update(accounts[1])):
            return None
        pair = sorted({(int(mid), key) for mid, key, words in records if words in accounts})
        if len(pair) != 2 or pair[1] != (pair[0][0] + 2, pair[0][1]):
            return None
        update = accounts[1]
        tail = (" I don't recall a further plan." if regular_return(update) else
                " I can't tell if you took it back up regularly.")
        if reply := activity_report(*accounts):
            return Account(reply + tail)
        if regular_return(update) and (earlier := personal_line(accounts[0])):
            return Account(f'{earlier} Later you told me, “{update}”' + tail)
        return Account(f'You said, “{accounts[0]}” Then you told me, “{update}”' + tail)
    trial = shared_trial_question(question)
    if trial or agreement:
        if (len(visible) < 2 or records != list(visible)
                or not all(type(v[0]) is int and isinstance(v[2], str) for v in visible)):
            return None
        subject = (re.split(r"\b(?:suggested|was) ", trial["credit"], maxsplit=1, flags=re.I)[1]
                   if trial else "")
        # An earlier account of a different activity is not a competing trial.
        pair = sorted(v for v in visible if not (
            subject and v[2].startswith("I used to ") and not _roots(subject) & _roots(v[2])))
        if len(pair) != 2 or pair[0][1] != pair[1][1] or pair[1][0] != pair[0][0] + 2:
            return None
        accounts = _verified_accounts(question, pair, db, session, current_id, messages[:i],
                                      include_pair=True)
        if agreement and len(accounts) == 2:
            activity = trial_topic(accounts[0])
            if asks_to_continue(question, activity):
                reply = continuation_report(activity, accounts[1])
            else:
                reply = _request_report(question, *accounts)
        else:
            reply = partial_trial(subject, accounts)
        return Account(reply) if reply else None
    accounts = _verified_accounts(question, records, db, session, current_id, messages[:i])
    if not accounts:
        return None
    if original_action:
        reply = _original_explanation(original_action, accounts)
        return Account(reply) if reply else None
    if report := name_question(question):
        answer = event_identity(report, accounts)
        return Account(answer) if answer else None
    if subject := feeling_subject(question):
        if len(accounts) == 1 and step_report(accounts[0]):
            return Account("I don't remember how you felt about it.")
        prior = [line for line in accounts if personal_background(line)
                 and subject.casefold() in line.casefold()]
        if len(prior) == 1 and all(line in prior or line.startswith("I finally ")
                                   for line in accounts):
            reply = personal_line(prior[0]) or f'You said, “{prior[0]}”'
            reply = re.sub(r"^You(?:'ve| have) been ", "You'd been ", reply)
            if not prior[0].lower().startswith("i felt "):
                reply += " I don't remember how you felt about it."
            return Account(reply)
        return None
    if day := day_question(question):
        event = day["event"].casefold()
        relevant = [line for line in accounts if re.search(
            rf"\b{re.escape(event)}\b", line, re.I)]
        if (1 <= len(relevant) <= 2 and all(
                named_day(line).casefold().partition(" ")[2] == event for line in relevant)
                and all(named_day(line).casefold() == named_day(relevant[0]).casefold()
                        for line in relevant)):
            if reply := occasion(relevant):
                return Account(reply)
            if len(relevant) == 1:
                return Account(f'You said, “{relevant[0]}”')
            return Account(f'You first said, “{relevant[0]}” Later you said, “{relevant[1]}”')
        return None
    if joint:
        answer = _joint_report(joint, accounts)
        return Account(answer) if answer else None
    if completion:
        if (len(accounts) == 1 and completion[3] and re.fullmatch(
                re.escape(completion[2]) + r" (?:is|are|was|were) ready[.!]?", accounts[0], re.I)):
            subject = re.sub(r"^my ", "your ", completion[2], flags=re.I)
            plural = re.search(r" (?:are|were) ready", accounts[0], re.I)
            verb, obj = ("were", "them") if plural else ("was", "it")
            action, space, particle = _past_action(completion[1]).partition(" ")
            return Account(f"I remember {subject} {verb} ready, but I don't know "
                           f"whether you {action} {obj}{space}{particle}.")
        if len(accounts) <= 2 and re.fullmatch(
                r"I (?:plan|am planning|intend) to " +
                re.escape(f"{completion[1]} {completion[2]}") +
                r"(?: on (?:mon|tues|wednes|thurs|fri|satur|sun)day)?[.!]?", accounts[0], re.I):
            if completion[3] and (len(accounts) == 1 or re.fullmatch(
                    re.escape(completion[2]) + r" (?:is|are|was|were) ready[.!]?",
                    accounts[1], re.I)):
                if plan := personal_line(accounts[0]):
                    past = re.sub(r"^You (plan|intend|are planning) to ", lambda m: "You " + {
                        "plan": "planned", "intend": "intended", "are planning": "were planning",
                    }[m[1]] + " to ", plan)
                    return Account(past[:-1] + ", but I don't know whether you did it.")
                return Account(f'You said, “{accounts[0]}” I don\'t know whether you did it.')
            accounts = accounts[1:]
        answer = _past_confirmation(completion, accounts[0]) if len(accounts) == 1 else ""
        return Account(answer) if answer else None
    if taste and len(accounts) == 1:
        answer = _taste_answer(question, accounts[0])
        return Account(answer) if answer else None
    if (len(accounts) == 2 and question.lower().startswith("who ")
            and question.count("?") == 1 and not re.search(
                r"\b(?:and|or|before|after|when|where|why|how|whose)\b", question, re.I)):
        # A previous need or entry is background, not a second attribution.
        old, result = accounts
        start = re.fullmatch(r"((?:My|Our) [\w -]{2,48}) (?:needs?|entered|"
                             r"applied for|is looking for|is seeking) [\w -]{3,110}[.!]?", old)
        topic = _roots(question)
        if (start and len(topic) >= 3 and topic <= _roots(result)
                and _roots(start[1]) <= _roots(result)
                and not who_acted(question, old) and not timephrase.has_relative_deictic(result)
                and (answer := who_acted(question, result))):
            return Account(answer)
    if len(accounts) <= 2 and (subject := frequency_subject(question)):
        words = accounts[-1]
        topic = _roots(subject)
        if topic and all(topic <= _roots(line) for line in accounts):
            if (len(accounts) == 2 and re.fullmatch(
                    r"I meant (?:that|the) same [\w '’-]{2,135}[.!]?", words)
                    and re.fullmatch(r"(?:I|My) [\w '’-]{3,160}[.!]?", accounts[0])):
                return Account(f'You said, “{accounts[0]}” You clarified, “{words}” '
                               "I don't know how typical that is for you.")
            if (stated_pattern(words) or stopped(words)) and not _UNSAFE.search(words):
                return Account(personal_line(words) or f'You said, “{words}”')
            if (len(accounts) == 2 and re.fullmatch(r"(?:I|My) [\w '’-]{3,160}[.!]?", words)
                    and re.sub(" another ", " a ", words) == accounts[0]
                    and " another " in words):
                if reply := repeated_report(*accounts):
                    return Account(reply + " I don't know how typical that is for you.")
                return Account(f'You said, “{accounts[0]}” Then, “{words}” '
                               "I don't know how typical that is for you.")
    if (re.search(r"\b(?:special|mattered|meaningful|felt)\b", question, re.I)
            and all(response_to_moment(line, "Speaker") for line in accounts)):
        # A shared occasion word can retrieve several interactions. Require
        # the requested detail too, even when only one candidate surfaced.
        subject = _roots(question) - {"matter", "meaningful", "felt"}
        matches = [line for line in accounts if subject and subject <= _roots(line)]
        if len(matches) != 1:
            return None
        accounts = matches
    if len(accounts) > 1:
        answer = _revised_answer(question, accounts)
    else:
        words = accounts[0]
        if re.search(r"\b(?:originally|now)\b", question, re.I):
            return None
        # A shared adverb alone is too weak to choose an episode.
        topic = _roots(question)
        if _REASON.search(question) and (len(topic) < 2 or not topic <= _roots(words)):
            return None
        if not _RECALL.search(question):
            topic = _roots(question)
            if (len(topic) < 3 or not topic <= _roots(words) or question.count("?") > 1
                    or re.search(r"\b(and|or|before|after|when|where|why|how)\b", question, re.I)):
                return None
            answer = who_acted(question, words)
        else:
            answer = _answer(question, words)
    return Account(answer, choice) if answer else None


def _request_report(question, request, response):
    """Keep the request distinct from a later suggestion in a user-only account."""
    if (not request.startswith("Please ") or not re.fullmatch(r"[\w '’.,!-]{4,190}", request)
            or not re.fullmatch(r"[\w '’.,!?-]{4,140}", response)):
        return ""

    def normalize(text):
        return _roots(re.sub(r"\bout loud\b", "aloud", text, flags=re.I))

    topic = re.split(r"\b(?:before|about|for) ", question, maxsplit=1, flags=re.I)[-1]
    words = normalize(topic)
    if not words or not words <= normalize(request):
        return ""
    if re.fullmatch(r"(?:Could you|How about) [\w ’'-]{2,80} instead[\w ’'-]*\?", response, re.I):
        return (f'You asked, “{request}” You suggested an alternative, “{response}” '
                "I can't confirm what we settled on.")
    if re.match(r"Yes, ", response, re.I):
        return f'You asked, “{request}” You said, “{response}”'
    return ""
