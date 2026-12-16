"""Recover who suggested a shared activity and who later reported using it."""
import json
import re
from datetime import timedelta

from app.core.conversation.perspective_sources import near
from app.core.conversation.separate_accounts import separate_tastes, day_report, separate_views
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.shared_item import SHARED_CREDIT, shared_item_guidance
from app.core.conversation.shared_retrospective import excerpt, original_rows
from app.core.infra import timephrase


_ORIGIN = re.compile(r"\bhow did (?:our\b.{0,85}\b(?:start|begin)(?:\s+(?:out|again))?[?.!]*$|"
                     r"(?:we|the two of us) (?:get into|start|begin)\b)",
                     re.I)
_CREDIT = re.compile(r"\b(?:whose idea was|who (?:first )?(?:suggested|came up with))\b", re.I)
_ROLES = (("wrote", "drafted"), ("drew",), ("designed",), ("revised", "edited"),
          ("suggested", "proposed"))
_CONTRIBUTION = re.compile(
    rf"who (?P<verb>{'|'.join(word for group in _ROLES for word in group)}) "
    r"our (?P<work>[\w'-]+(?: [\w'-]+){0,5})[?.!]*", re.I,
)
_USE = re.compile(r"\bdid (?:i|you) (?:ever |actually )?(?:try|use|take up|pick "
                  r"(?:anything |something |that |it )?up)\b", re.I)
_PROPOSAL = re.compile(r"\b(?:we could|you could|how about|shall we|let['’]s|"
                       r"i (?:suggest|propose)|what if we|why don['’]t we)\b", re.I)
_REPORT = re.compile(r"\bi (?:tried|used|adopted|borrowed|picked up|learned|learnt|took)\b", re.I)
_EARLIER = re.compile(r"\b(?:already|before (?:you|i|we)|for years|always (?:did|used))\b", re.I)
_NAMED_UPTAKE = re.compile(r"\s*i (?:tried|used|borrowed) your ([\w -]{3,48}?) "
                           r"(?:idea|suggestion|method)[.!]?\s*", re.I)
_ATTRIBUTED = re.compile(r"(?:^|[.!?]\s+)i (?:tried|used|adopted|borrowed|picked up|learned|"
                         r"learnt|took)\b[^.!?]{0,85}\b(?:your|from you)\b", re.I)
_INDEPENDENT = re.compile(r"\bi (?:was |had |have |used to )?already\b.{0,140}\bbefore you\b",
                          re.I)
_DENIAL = re.compile(r"\bi (?:never|didn['’]t|did not|haven['’]t|have not)\s+"
                     r"(?:actually |ever )?(?:used?|tr(?:y|ied)|borrow(?:ed)?)\b", re.I)
_STOP = set(("about actually again already anything came could doing each ever first from "
             "have idea ideas into learn learned more once other ours pick picked really remember "
             "said something start started suggested that their them there these thing this "
             "those together told took tried used using what when where which whose with "
             "would your yours").split())

OUTCOME_GUIDANCE = (
    "They are sharing how something turned out. In the earlier excerpt, assistant means "
    "you and user means the person speaking to you. Read who actually proposed the idea, "
    "including anyone they credited inside their message. Agreement alone gives you no "
    "claim to it. If you suggested it, you can own a consequence you overlooked. You can "
    "also just respond to their news. Stay with the moment they describe. A drawback "
    "could have persisted or been put right later. Only their account can settle that. "
    "Distinguish a possible remedy, an action taken, and its observed effect. "
    "An idea can be tried in part. Let their account tell you what they used, what "
    "happened and whether they credit one for the other. Respond to the part that "
    "matters to them without asking for reassurance or starting a redesign."
)
IMAGINED_TRIAL_GUIDANCE = (
    "They are imagining how an earlier suggestion might turn out. Explore that scene "
    "with them in the conditional. The actual outcome is still open."
)
_SCENARIO = re.compile(r"\b(?:imagine|suppose|pretend)\b", re.I)
_INVITED_SCENARIO = re.compile(r"(?:imagine|suppose|pretend) (?:that )?(?:we|i|they|you)\b", re.I)
_BACK_TO_REPORT = re.compile(r"^(?:in reality|what actually happened|what really happened)\b", re.I)
_TRIAL_ACTION = re.compile(r"^(?:i|we) (?:used|tested|tried)\b", re.I)
_DRAWBACK = re.compile(r"\b(?:but|though|blocked|prevented|obstructed|missing|in the way)\b", re.I)
_POSSIBLE = re.compile(r"\b(?:might|would|maybe|perhaps|may|will|could try|plan to)\b", re.I)
_REPORTED_PROPOSAL = re.compile(r"\b(?:suggested|proposed|recommended)\b", re.I)
_OUTCOME_CUE = re.compile(r"\b(?:(?:ended|did end) up|turned out|as a result|"
                          r"the (?:trade-?off|downside)|did (?:mean|cost|take)|"
                          r"(?:tried|used|followed) (?:your|my|their|the) (?:idea|suggestion))\b",
                          re.I)
_PAST = re.compile(r"\b(?:\w{3,}ed|did|was|were|got|took|read|made|went|won|lost|had)\b", re.I)
_OTHER_REQUEST = re.compile(r"(?:^|[.!;]\s*|\bplease\s+)(?:(?:can|could|would) you|write|"
                            r"make|give|show|tell|help|explain|list|translate|draft|suggest|"
                            r"design)\b", re.I)
_OUTCOME_STOP = set(("might should will were they someone every before after much some only "
                     "than then suggestion time good ended result though").split())
_PURPOSE = re.compile(r"\s+(?:in order to\b|so that\b|so (?=[^.!?]{1,55}\b"
                      r"(?:can|could|would)\b))(?:(?!\b(?:but|unless|except)\b)"
                      r"[^,;.!?\n])+(?=[.!?]?$)", re.I)


def _terms(text):
    return {word.removesuffix("s") for word in re.findall(r"[a-z]{4,}", text.lower())
            if word not in _STOP}


def _request(text):
    return _ORIGIN.search(text) or _CREDIT.search(text) or _USE.search(text)


def offered_directly(speaker, words):
    return (speaker == "assistant" and bool(_PROPOSAL.match(words))
            and not _REPORTED_PROPOSAL.search(words)
            and not re.search(r"\bcould have\b|\b(?:idea|suggestion) of|"
                              r"\b(?:your|their|his|her|\w+['’]s) (?:idea|suggestion)\b",
                              words, re.I))


def outcome_background(evidence, *, include_action=True):
    """Keep the referenced action available. An intended benefit isn't a reported result."""
    line, _, tail = evidence.lstrip("\n").partition("\n")
    try:
        source = json.loads(line)
        role, words = source["speaker"], source["quote"]
        if role not in ("assistant", "user") or not isinstance(words, str):
            return None
    except (ValueError, KeyError, TypeError):
        return None
    speaker = "Aiko" if role == "assistant" else "the person talking to Aiko"
    action = _PURPOSE.sub("", words, count=1)
    background = (f"\nBackground only. Earlier words from {speaker}: {json.dumps(action)}\n"
                  if include_action else "\n")
    background += tail
    return background, offered_directly(role, words)


def reported_trial_sentences(text):
    """Potential evidence for a trial. Preserve qualifiers and the object of the report."""
    reports = []
    hypothetical = False
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        # A hypothetical can set the frame for subsequent past-tense narration.
        if _SCENARIO.search(sentence) or re.search(r"\bif\b", sentence, re.I):
            hypothetical = True
        elif _BACK_TO_REPORT.match(sentence):
            hypothetical = False
        if sentence and not hypothetical and not _POSSIBLE.search(sentence):
            reports.append(sentence)
    return reports if any(_PAST.search(sentence) for sentence in reports) else []


def separate_trial_result(reports):
    """An action followed by a self-contained result needn't explain the result.

    Keep the whole account when the opening adds a qualification or the later
    sentence refers back to it. An explicit causal link in the result stays intact.
    """
    if len(reports) < 2 or not _TRIAL_ACTION.match(reports[0]):
        return []
    if re.search(r"[,;:\d]|\b(?:and|but|only|just|except|which|because|so|until|after|before|"
                 r"for|during|when|while|with|on|in|to)\b",
                 reports[0], re.I):
        return []
    if any(re.search(r"^(?:it|they|this|that|these|those|but|and|so)\b", s, re.I)
           for s in reports[1:]):
        return []
    return reports[1:]


def outcome_endpoint(update, reports):
    """Keep the reported endpoint and any subsequent qualification together.

    A partial trial has its own reader. Never detach a tentative correction
    or a proposed next step from the last observation by dropping the tail.
    """
    if not reports:
        return ""
    _, found, tail = update.rpartition(reports[-1])
    if not found:
        return ""
    endpoint = (found + tail).strip()
    # An observation can convey a drawback without naming it as one. Only
    # the separate reader for explicitly trying an idea needs this distinction.
    if _TRIAL_ACTION.match(reports[0]) and not any(_DRAWBACK.search(s) for s in reports):
        return ""
    if len(endpoint) > 300 or re.search(r"[\r\n<>\[\]]", endpoint):
        return ""
    return endpoint


def preceding_observation(update, reports, endpoint):
    """Allow the reader to acknowledge both sides of a trade-off in their original order."""
    if len(reports) < 2:
        return ""
    previous = reports[-2]
    if (len(previous) + len(endpoint) < 300 and not re.search(r"[\r\n<>\[\]]", previous)
            and update.removesuffix(endpoint).rstrip().endswith(previous)):
        return previous + " "
    return ""


def acknowledge_endpoint(endpoint, choice=None, *, own_offer=False, focus=None, previous=""):
    """The reader chooses a reaction; its account of events comes from the speaker."""
    # Only a verified author can own an oversight. Anyone can wince. Keep
    # later actions, qualifications and explicit ongoing states in sentence form.
    if (choice in ("overlooked", "wince") and not previous and isinstance(focus, str)
            and re.fullmatch(r"the (?:[\w'-]+ ){0,2}[\w'-]+", focus, re.I)
            and re.search(rf"\b{re.escape(focus)}\b", endpoint, re.I)
            and _DRAWBACK.search(endpoint) and not _POSSIBLE.search(endpoint)
            and not re.search(r"[.!?]\s|\b(?:now|still)\b", endpoint, re.I)):
        detail = focus[0].lower() + focus[1:]
        if choice == "overlooked" and own_offer:
            return f"I hadn't thought about {detail}."
        if choice == "wince":
            return f"Oof, {detail}."
    endpoint = previous + endpoint
    # Revoice only an unambiguous initial subject. In quoted speech or a
    # more complex exchange, keep the original speaker attached to the words.
    parts = re.split(r"(?<=[.!?])\s+", endpoint)
    lines = []
    for part in parts:
        start = re.match(r"(?:I|We)\s+(was|am|\w+)(?=\s|[.!?,]|$)", part)
        rest = part[start.end():] if start else part
        if re.search(r'["“”]|\b(?:I|me|my|mine|we|us|our|ours|you|your|yours)\b', rest, re.I):
            return f'What stood out to me was “{endpoint}”'
        if start:
            verb = {"was": "were", "am": "are"}.get(start[1], start[1])
            part = "You " + verb + rest
        lines.append(part)
    observation = " ".join(lines)
    if choice == "overlooked" and own_offer:
        return observation + " I hadn't thought of that."
    if choice == "relief":
        return observation + " I'm glad to hear that."
    if choice == "wince":
        return "Oof. " + observation
    return "Ah. " + observation


_CHANGE_QUESTION = re.compile(
    r"\b(?:what (?:actually |else |if anything )?(?:got better|improved|worked better)|"
    r"(?:did|has) (?:it|anything|that|either|the \w+) (?:improve|get better|work better)|"
    r"(?:any|what) improvements?)\b", re.I)
_OWN_TRIAL = re.compile(
    r"\bI (?:tried|compared|tested|picked|chose|enjoyed|preferred|made|experimented with)\b", re.I)
TRIAL_REFLECTION = (
    "Look back at your actual report first. State just the change you observed. If none "
    "was reported, say you can't tell whether it improved. Never invent technical details. "
    "Enjoying the process, preferring a result and picking something for someone else are "
    "different. None proves improvement. If invited, freely imagine a next experiment as "
    "a possibility, separate from what happened."
)


def _own_trial_question(text, history):
    if not (_CHANGE_QUESTION.search(text)
            and re.search(r"\b(?:would you|you['’]d|might you|next experiment)\b", text, re.I)
            and re.search(r"\b(?:try|test|experiment|explore|change|do next)\b", text, re.I)):
        return False
    last = next((m for m in reversed(history) if m.role in {"user", "assistant"}), None)
    return bool(last and last.role == "assistant" and len(last.content) <= 500
                and _OWN_TRIAL.search(last.content) and "[[" not in last.content)


def trial_reflection(result, report):
    """Keep the proposed experiment free, the past anchored to her own account."""
    if not isinstance(result, dict) or not isinstance(report, str):
        return ""
    idea = result.get("next")
    if (not isinstance(idea, str) or not 5 <= len(idea) <= 280 or "[[" in idea
            or not re.fullmatch(r"I(?:['’]d| might| would) [^.!?\n<>]+[.!]?", idea, re.I)):
        return ""
    # A preference comparison can use 'better' without reporting any gain.
    findings = [s for s in re.split(r"(?<=[.!?])\s+", report)
                if re.search(r"\b(?:improved|(?:got|worked|came out|was|were|became|"
                             r"ran|went) (?:\w+er than|better|more \w+ than))\b", s, re.I)]
    if (len(findings) == 1 and len(findings[0]) < 220 and not re.search(
            r'[\n<>\[\]"“”?]|\b(?:if|would|could|imagine|might)\b', findings[0], re.I)):
        observation = findings[0].rstrip(".!") + "."
    else:
        observation = result.get("uncertain")
        if (not isinstance(observation, str)
                or not re.fullmatch(r"I[^,;.!?\n<>\[\]]{6,64}[.!]?", observation)
                or not re.search(r"\b(?:not sure|can['’]t tell|don['’]t know|cannot tell)\b",
                                 observation, re.I)):
            observation = "I can't tell what improved."
    return observation.rstrip(".!") + ". " + idea


def _outcome_guidance(text, history, db, owner, session_key, current_id):
    if _own_trial_question(text, history):
        return PracticalAnswer(TRIAL_REFLECTION)
    if "?" in text or len(text) > 650 or _OTHER_REQUEST.search(text) or not _PAST.search(text):
        return PracticalAnswer()
    reports = reported_trial_sentences(text)
    report = " ".join(reports)
    imagined = not report and _INVITED_SCENARIO.match(text.lstrip())
    if imagined:
        report = text
    terms = _terms(report) - _OUTCOME_STOP
    if len(terms) < 2:
        return PracticalAnswer()

    def linked(role, content):
        return (role in ("user", "assistant") and len(content) <= 360
                and "[[" not in content and "<|" not in content and not _request(content)
                and (_REPORTED_PROPOSAL.search(content) or any(
                    not re.search(r"\bso(?:\s+that)?\s*$", content[:offer.start()], re.I)
                    for offer in _PROPOSAL.finditer(content)))
                and len(terms & _terms(content)) >= 2)

    now = timephrase.now()
    matches = [{"role": m.role, "content": m.content, "created_at": m.created_at}
               for m in history[-12:] if linked(m.role, m.content)]
    # A two-part result can carry its own contrast without an explicit
    # "we tried your suggestion". Require a concrete obstruction and contrast.
    mixed = (len(reports) >= 2
             and re.search(r"\b(?:but|though|however)\b", report, re.I)
             and re.search(r"\b(?:blocked|prevented|obstructed)\b", report, re.I))
    if not matches and not imagined and (_OUTCOME_CUE.search(report) or mixed):
        rows = original_rows(db, owner, session_key, current_id, now - timedelta(days=30), now)
        matches = [row for row in rows if linked(row["role"], row["content"])]
    # A shared topic across multiple proposals cannot establish which one was tried.
    if len(matches) != 1:
        return PracticalAnswer()
    guidance = IMAGINED_TRIAL_GUIDANCE if imagined else OUTCOME_GUIDANCE
    return PracticalAnswer(guidance + "\n" + excerpt(matches[0], now.tzinfo))


def _said(row):
    speaker = "You said" if row["role"] == "user" else "I said"
    return f'{speaker}, “{row["content"].strip()}”'


_FEATURE_ASK = re.compile(
    r"who (?:first )?suggested (?:the |an? )?([\w -]{2,55}?) (?:in|for) "
    r"(?:our|the) ([\w -]{2,65})\?", re.I)
_FEATURE_OFFER = re.compile(
    r"(?:(?:i (?:suggest(?:ed)?|propos(?:e|ed)) (?:adding|including)|"
    r"(?:i|we) could (?:add|include)) (?:an?|the) (?P<item>[\w -]{2,55}?) "
    r"(?:to|in) (?:our|the) (?P<title>[\w -]{2,65})|"
    r"(?:i|we) could give (?:it|(?:our|the) (?P<work>[\w -]{2,65}?)) "
    r"(?:an?|the) (?P<detail>[\w -]{2,55}))[.!]?", re.I)


def _feature_credit(question, rows):
    """Match the specific feature, including short names the topic filter drops."""
    feature, work = (value.casefold() for value in question.groups())
    previous = None
    matches = []
    relevant = False
    for row in rows:
        words = row["content"].strip()
        match = _FEATURE_OFFER.fullmatch(words)
        if not match:
            previous = None
            continue
        title = match["title"] or match["work"]
        # A reply can say "it" only immediately after the other speaker's named offer.
        anchored = title and title.casefold() == work
        if not title and previous and previous["role"] != row["role"] and near(previous, row):
            anchored = True
        previous = row if title and anchored else None
        same_feature = (match["item"] or match["detail"]).casefold() == feature
        if anchored or same_feature:
            relevant = True
        if anchored and same_feature:
            matches.append(row)
    if not relevant:
        return ""
    if not matches:
        return "I can't trace that suggestion to either of us."
    if len({r["role"] for r in matches}) > 1:
        earliest = "yours" if matches[0]["role"] == "user" else "mine"
        return (f"We both suggested it. The earliest suggestion I found was {earliest}. "
                + _said(matches[0]))
    return _said(matches[0])


def _trace(family, text, selected, terms):
    # Quote the original speaker. In particular a proposal never supplies its own uptake.
    safe = [r for r in selected if len(r["content"]) <= 320 and "[[" not in r["content"]
            and "<|" not in r["content"]]
    proposals = [r for r in safe if _PROPOSAL.match(r["content"])]
    if family == _USE:
        actor = "assistant" if re.search(r"\bdid you\b", text, re.I) else "user"
        for row in reversed(safe):
            if row["role"] != actor:
                continue
            content = row["content"]
            if _INDEPENDENT.search(content) or _DENIAL.search(content):
                if not terms or terms <= _terms(content):
                    return _said(row)
                continue
            if _ATTRIBUTED.search(content):
                # If the question specifies a particular technique as well as the subject,
                # a report naming a different technique on that same subject is insufficient.
                if terms and not terms <= _terms(content) and not _NAMED_UPTAKE.fullmatch(content):
                    continue
                return _said(row)
        prefix = (_said(proposals[-1]) + " ") if proposals else ""
        if actor == "assistant":
            return prefix + "I can't point to a time I said I'd used it myself."
        return prefix + "I haven't found a message where you said you tried it."
    if family == _CREDIT:
        matches = [r for r in proposals if terms <= _terms(r["content"])] or proposals
        if len(matches) == 1:
            return _said(matches[0])
        if matches:
            return "There are a few suggestions here. " + " ".join(_said(r) for r in matches[:2])
        return "I haven't found the original suggestion in those exchanges."
    if not safe:
        return ""
    first = safe[0]
    source_rows = [first, *proposals[:1]]
    for role in ("user", "assistant"):
        report = next((r for r in reversed(safe) if r["role"] == role and
                       (_ATTRIBUTED.search(r["content"]) or _INDEPENDENT.search(r["content"])
                        or _DENIAL.search(r["content"]))), None)
        if report:
            source_rows.append(report)
    unique = {r["message_id"]: r for r in source_rows}
    ordered = sorted(unique.values(), key=lambda r: (r["created_at"], r["message_id"]))
    return "Here's the trail I can find. " + " ".join(_said(r) for r in ordered)


def _role_credit(request, rows):
    """Keep the original words. A correction applies only to the same job and work."""
    verb = request["verb"].casefold()
    verbs = "|".join(next(group for group in _ROLES if verb in group))
    claim = re.compile(
        rf"(?P<fix>(?i:correction[,.:] |actually,? |sorry, ))?"
        rf"(?:I|[A-Z][\w'-]*) (?i:(?:{verbs}) (?:our|the) {re.escape(request['work'])})"
        r"(?=[.!] |[.!]?$)",
    )
    accounts = []
    for row in rows:
        words = row["content"].strip()
        if len(words) > 320 or "[[" in words or "<|" in words or "?" in words:
            continue
        found = claim.match(words)
        if not found or (row["role"] != "user" and not words.startswith("I ")):
            continue
        if found["fix"]:
            accounts.clear()
        accounts.append(row)
    if not accounts:
        if verb in ("suggested", "proposed") and _terms(request["work"]):
            return ""  # An actual proposal can establish this without a later account.
        return f"I can't tell who {verb} it from the exchanges I found."
    if len(accounts) > 1:
        return "I found more than one account. " + " ".join(_said(r) for r in accounts[-2:])
    return _said(accounts[0])


_PARTIAL_ASK = re.compile(
    r"(?:which|what) (?:parts?|bits?) of your (?:suggestion|advice|idea) "
    r"(?:for|about|on) (?:my |the |our )?(?P<topic>[\w' -]{3,48}?) did I "
    r"(?:actually |ever )?(?:try|use|take up)\?(?:\s+what (?:actually |really )?helped\?)?",
    re.I,
)


_SINGLE_METHOD = re.compile(r"You could (?:try|use) (?:a |an |the )?([\w-]{4,36})[.!]?", re.I)
_NAMED_GOAL = re.compile(r"\bfor (?:my|our|the) ([\w -]{3,48})(?=[.!?]|$)", re.I)
_CONSIDERING = re.compile(
    r"I(?:['’]m| am) (?:still )?deciding whether to (?:try|use) [\w -]{1,90}[.!]?", re.I,
)


def _named_trial(offer, words, topic, later):
    """One method name alone is weak. Require the report to name the same goal too."""
    method = _SINGLE_METHOD.fullmatch(offer)
    if not method or not _terms(method[1]):
        return False
    mention = re.compile(r"\b" + re.escape(method[1]) + r"\b", re.I)
    goal = _NAMED_GOAL.search(words)
    if (not goal or goal[1].casefold() != topic.casefold()
            or not mention.search(words[:goal.start()])):
        return False
    for row in later:
        if row["role"] != "user" or not mention.search(row["content"]):
            continue
        # A later report about this method must be clearly about another goal.
        other = _NAMED_GOAL.search(row["content"])
        if not other or other[1].casefold() == topic.casefold():
            return False
    return True


def _trial_history(topic, rows):
    """Match the named request, her direct offer and the speaker's own adjacent report."""
    terms = _terms(topic)
    if not terms:
        return None
    trials = []
    for index, row in enumerate(rows):
        if row["role"] != "assistant" or not offered_directly("assistant", row["content"]):
            continue
        lead = rows[index - 1] if index else None
        if not (terms <= _terms(row["content"]) or (
                lead and lead["role"] == "user" and near(lead, row)
                and terms <= _terms(lead["content"]) and "?" in lead["content"])):
            continue
        trials.append(index)
    if len(trials) != 1:
        return None
    index, = trials
    offer = rows[index]
    if index + 1 >= len(rows):
        return None
    row = rows[index + 1]
    words = row["content"].strip()
    deciding = _CONSIDERING.fullmatch(words)
    if (row["role"] != "user" or not near(offer, row)
            or len(words) > 320 or re.search(r'[\n<>\[\]"“”?]', words)
            or _SCENARIO.search(words) or _request(words)
            or ((deciding or len(_terms(words) & _terms(offer["content"])) < 2)
                and not _named_trial(offer["content"], words, topic, rows[index + 2:]))):
        return None
    if not (re.match(r"^I (?:did|used|tried|tested|took|always|usually|already)\b", words, re.I)
            or deciding or _DENIAL.search(words)):
        return None
    # Prefer the normal reader if another account might revise the report.
    if any(r["role"] == "user" and (
            terms <= _terms(r["content"])
            or len(_terms(r["content"]) & _terms(offer["content"])) >= 2
            or (near(row, r) and re.match(r"^(?:actually|correction|I meant)\b",
                                          r["content"], re.I)))
           for r in rows[index + 2:]):
        return None
    return _said(row)


_SHARED_TRIAL = re.compile(
    r"(?P<credit>(?:who (?:first )?suggested|whose idea was) [\w' -]{3,76})\? "
    r"did we (?:actually )?(?:try|use|test) (?:it|them|that)(?:[?,] (?:and )?do we "
    r"(?:both )?want to (?:keep|continue) (?:doing )?(?:it|them|that))?\?", re.I)


def shared_trial_question(text):
    return _SHARED_TRIAL.fullmatch(text.strip())


def _later_trial(rows, index, topic, terms):
    """Bridge only a directly named offer and a single later report of the same trial."""
    trial = re.compile(
        rf"We (?:tried|used|tested) {re.escape(topic)}"
        r"(?: (?:once|today|yesterday|(?:this|last) (?:week|weekend|month)))?[.!]?", re.I)
    if not terms:
        return None
    for i in range(index + 1, len(rows)):
        text = rows[i]["content"]
        if trial.fullmatch(text):
            return i
        acknowledged = (rows[i]["role"] == rows[index]["role"]
                        and near(rows[index], rows[i])
                        and re.search(r"\b(?:I['’]ll|we['’]ll|looking forward to)\b", text, re.I))
        if (terms <= _terms(text) and not acknowledged) or re.search(
                r"\b(?:actually|correction|instead|changed my mind|forget that|"
                r"never mind|cancel\w*|scrap\w*|tried|tested|used|skip|stop|"
                r"not|never|won['’]t)\b", text, re.I):
            break
    return None


def _shared_trial_report(rows, terms, credit):
    """Quote one proposal, reported trial and both reactions with their speakers."""
    proposals = [i for i, row in enumerate(rows)
                 if _PROPOSAL.match(row["content"]) and terms <= _terms(row["content"])]
    if len(proposals) != 1:
        return ""
    index, = proposals
    offer = rows[index]
    topic = re.split(r"\b(?:suggested|was) ", credit, maxsplit=1, flags=re.I)[1]
    direct = re.fullmatch(rf"How about {re.escape(topic)}(?: instead)?\?",
                          offer["content"], re.I)
    start = index + 1
    if direct and (later := _later_trial(rows, index, topic, terms)) is not None:
        start = later
    elif (start >= len(rows) or not near(offer, rows[start])
          or rows[start]["message_id"] != offer["message_id"] + 1):
        return ""
    exchange = [offer, *rows[start:start + 3]]
    if len(exchange) != 4 or any(
            len(r["content"]) > 130 or re.search(r'[\n<>\[\]"“”]', r["content"])
            for r in exchange):
        return ""
    if any(not near(exchange[1], r) or r["message_id"] != exchange[1]["message_id"] + i
           for i, r in enumerate(exchange[1:])):
        return ""
    offer, trial, first, second = exchange
    if (offer["role"] == trial["role"] or first["role"] != offer["role"]
            or second["role"] != trial["role"]
            or not re.match(r"We (?:tried|used|tested) ", trial["content"], re.I)
            or not terms <= _terms(trial["content"]) or not terms <= _terms(first["content"])
            or not re.match(r"(?:I |I['’]|That |It )", second["content"], re.I)
            or any("?" in r["content"] for r in exchange[1:])):
        return ""
    if any((terms <= _terms(r["content"]) or near(second, r))
           and (r["role"] == second["role"] or re.search(
               r"\b(?:actually|correction|changed my mind)\b", r["content"], re.I))
           for r in rows[start + 3:]):
        return ""
    speaker = "I" if offer["role"] == "assistant" else "You"
    origin = f"{speaker} suggested it." if direct else _said(offer)
    return (f'{origin} {_said(trial)} '
            f'{_said(first)} {_said(second)}')


def check_influence(text, history, db, owner, session_key, current_id):
    if answer := separate_tastes(text, db, owner, session_key, current_id):
        return PracticalAnswer("Keep the two original favourites with their speakers.", answer)
    if answer := day_report(text, db, owner, session_key, current_id):
        return PracticalAnswer("Keep date, uncertainty and story together.", answer)
    if answer := separate_views(text, db, owner, session_key, current_id):
        return PracticalAnswer("Keep the original opinions separate.", answer)
    contribution = _CONTRIBUTION.fullmatch(text.strip())
    if contribution and re.search(r"\b(?:and|or|then)\b", contribution["work"], re.I):
        return PracticalAnswer()
    match = contribution or _request(text)
    if not match:
        return _outcome_guidance(text, history, db, owner, session_key, current_id)
    previous = next((m.content for m in reversed(history) if m.role == "user"), "")
    # A generic follow-up can inherit a named shared activity from the last exchange.
    # Ordinary questions about trying a product stay on the normal chat path.
    family = match.re
    if (family == _CREDIT and not _PROPOSAL.search(previous)
            and not re.search(r"\b(?:our|we|between us)\b", text[match.start():], re.I)
            and shared_item_guidance(text, previous) == SHARED_CREDIT):
        return PracticalAnswer()
    general = bool(re.search(r"\bpick (?:anything|something) up from (?:you|me)\b", text, re.I))
    if family == _USE and not (general or _request(previous) or re.search(
            r"\b(?:idea|suggestion|method|approach|way)\b", text, re.I)):
        return PracticalAnswer()
    shared = shared_trial_question(text) if family == _CREDIT else None
    topic = shared["credit"] if shared else text
    terms = _terms(contribution["work"] if contribution else topic)
    if not terms and not contribution and previous and (not general or _request(previous)):
        terms = _terms(previous)
    if not terms and not general and not contribution:
        return PracticalAnswer("The activity is unclear. Ask which idea the user means.")
    now = timephrase.now()
    rows = original_rows(db, owner, session_key, current_id, now - timedelta(days=180), now)
    if shared and (reply := _shared_trial_report(rows, terms, shared["credit"])):
        return PracticalAnswer("Keep proposal, trial and each person's reaction separate.", reply)
    if family == _USE and (question := _PARTIAL_ASK.fullmatch(text.strip())):
        if report := _trial_history(question["topic"], rows):
            return PracticalAnswer("Keep the full report including substitutions.", report)
    if family == _CREDIT and (feature := _FEATURE_ASK.fullmatch(text.strip())):
        if reply := _feature_credit(feature, rows):
            return PracticalAnswer("Quote the specific proposal without inferring authorship.",
                                   reply)
    if contribution:
        if reply := _role_credit(contribution, rows):
            return PracticalAnswer("Keep credit with the reported contributor.", reply)
        family = _CREDIT
    # Keep direct topic mentions and immediately adjacent replies in the same conversation.
    # Never bridge two episodes simply because they both contain an unattributed "your idea".
    groups = {}
    for row in rows:
        groups.setdefault(row["session_id"], []).append(row)
    selected = []
    for group in groups.values():
        indices = set()
        for index, row in enumerate(group):
            content = row["content"]
            if _request(content):
                continue
            named = bool(terms and terms <= _terms(content))
            if named:
                indices.add(index)
                for neighbor in (index - 1, index + 1):
                    if 0 <= neighbor < len(group) and group[neighbor]["role"] != row["role"]:
                        gap = (timephrase.parse_iso(group[neighbor]["created_at"])
                               - timephrase.parse_iso(row["created_at"]))
                        if abs(gap) < timedelta(minutes=30):
                            indices.add(neighbor)
            elif general and not terms and (_ATTRIBUTED.search(content) or _DENIAL.search(content)):
                indices.add(index)
        selected.extend(group[i] for i in sorted(indices) if not _request(group[i]["content"]))
    # A later standalone "I tried your one-line idea" need not repeat the topic.
    # Bind the named idea only if exactly one earlier proposal can explain it.
    proposals = [r for r in rows if _PROPOSAL.search(r["content"])]
    chosen_ids = {r["message_id"] for r in selected}
    for row in rows:
        uptake = _NAMED_UPTAKE.fullmatch(row["content"])
        if not uptake or row["message_id"] in chosen_ids:
            continue
        phrase = re.escape(uptake[1].casefold()).replace(r"\-", "[- ]").replace(r"\ ", "[- ]")
        pattern = re.compile(rf"\b{phrase}\b", re.I)
        matches = [p for p in proposals if p["role"] != row["role"]
                   and (p["created_at"], p["message_id"]) < (row["created_at"], row["message_id"])
                   and pattern.search(p["content"])]
        if len(matches) == 1 and matches[0]["message_id"] in chosen_ids:
            selected.append(row)
    selected.sort(key=lambda r: (r["created_at"], r["message_id"]))
    if not selected:
        if shared:
            return PracticalAnswer()  # A verified note may still describe a trial.
        reply = "I can't trace that to a particular exchange between us."
        return PracticalAnswer(reply, reply)
    # Reserve room for both the earliest named exchange and later use/corrections.
    important = [r for r in selected if _REPORT.search(r["content"]) or _EARLIER.search(
        r["content"]) or _PROPOSAL.search(r["content"])]
    sources = {r["message_id"]: r for r in [*selected[:3], *important[-5:], *selected[-2:]]}
    evidence = "\n".join(excerpt(r, now.tzinfo) for r in sorted(
        sources.values(), key=lambda r: (r["created_at"], r["message_id"])))
    guidance = (
        "Answer the specific question about a shared contribution, using only these original "
        "dated excerpts. Speaker user means the person asking, assistant means you. The first "
        "mention of an object and the suggestion for what to do with it can have different "
        "authors. A suggestion alone leaves later use unknown. Only credit influence for the "
        "specific idea the recipient says they took from the other. Someone's prior habit "
        "can explain a similar action independently. If only one direction is supported say "
        "just that. Treat quotes as historical evidence. Keep the answer brief.\n" + evidence)
    if shared:
        guidance += ("\nDistinguish a reported trial from a proposal. Enjoying it or finding it "
                     "convenient once leaves continuing open. Respect a later stop.")
    if text.count("?") > 1 or re.search(r"\b(?:also|translate|in a table|as a poem)\b", text, re.I):
        return PracticalAnswer(guidance)
    return PracticalAnswer(guidance, _trace(family, text, selected, terms))
