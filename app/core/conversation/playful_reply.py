"""Ground a personal callback separately from its imagined consequence."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import terms
from app.core.rag.recall_semantics import SELF_RECALL_HEADER
from app.core.services.history_metadata import strip_history_age_prefix


def asks_for_personal_callback(text):
    """A question about the companion's past paired with an imagined outcome."""
    text = unquoted_text(text)
    return bool(re.search(
        r"\b(?:do you remember (?:\w+ing|when you)|what was (?:that|the) "
        r"[^.!?]{1,60}\byou (?:made|built|drew|wrote|found|won|lost|bought))\b", text, re.I,
    ) and re.search(r"\b(?:would|could|might)\s+(?!you\b)[^.!?]*\?", text, re.I))


CALLBACK_GUIDANCE = (
    "They ask about your own past and invite you to imagine a consequence. "
    "First identify whether a supplied memory or an earlier statement establishes the "
    "specific action as yours. A question can refer to an event without establishing it. "
    "Give only the remembered detail if it is available. If it is missing, leave the "
    "memory open. In the imagined part distinguish an existing feature of your own "
    "object from one the character might add or look for."
)
CALLBACK_CONTRACT = (
    'Return {"source":"full earlier sentence establishing what Aiko did, or null",'
    '"reply":"that action in first person","aside":{"who":"the character or object",'
    '"modal":"would, might or could","action":"one funny move starting with a bare verb"}}. '
    'Who saw the detail, and on whose item? If its presence on yours is open, have the character '
    'look for it or add it in the joke. No tags or backstory.'
)
OFFER_GUIDANCE = (
    "They invite you to choose what you would offer. A hypothetical offer can be one "
    "sentence. Choose the object yourself. In a joke you can invent its properties. "
    "Keep those details inside that same ‘would’. A real personal callback needs "
    "something you remember."
)
OFFER_CONTRACT = (
    'Return {"offer":"the thing you would offer, as a noun phrase with its article and '
    'one fitting detail"}. Choose something that suits their situation. Leave the maker '
    'and backstory open. The phrase completes “I’d offer …”.'
)


def hypothetical_offer(choice):
    phrase = choice.get("offer")
    if not isinstance(phrase, str) or not (phrase := phrase.strip().rstrip(".!")):
        return ""
    if len(phrase) > 250 or re.search(r"\[\[|<\||\n|[.!?]\s|^I\b", phrase, re.I):
        return ""
    phrase = re.split(r"\s+(?:(?:that|which)\s+)?I\s+(?=\w+ed\b|made\b|found\b|got\b)",
                      phrase, maxsplit=1, flags=re.I)[0].rstrip(", ")
    # The offer doesn't require a claim about where Aiko owns or stores the prop.
    phrase = re.split(r"\s+(?:from|inside|out of) my\b", phrase, maxsplit=1, flags=re.I)[0]
    if re.search(r"\b(?:my|mine|our|ours)\b", phrase, re.I):
        return f"I can picture having {phrase} to offer."
    return f"I’d offer {phrase}."


_PERSONAL_ASIDE = re.compile(
    r"\b(?:my|mine|our|ours|me|us|myself|ourselves|Aiko)\b|"
    r"\b(?:I|we)\b(?!['’]d\b|\s+(?:think|wonder|imagine|suspect|suppose|bet|would|"
    r"could|might|can picture)\b)|\byou(?:['’]ve| used to| once)\b", re.I)

_PLAY_FRAME = re.compile(r"\b(?:running joke|jok(?:e|ing)|pretend|imaginary|my sketch|"
                         r"made[- ]up|in (?:my|our|the) (?:cartoon|story|comic))\b", re.I)
_END_PLAY = re.compile(r"\b(?:leave|drop|end|forget|enough of)\b[^.!?]{0,45}\bjoke\b|"
                       r"\bjok(?:es|ing) aside\b", re.I)
_SELF_IN_SCENE = re.compile(r"\b(?:my|mine|me|myself|our|ours|us|Aiko|I['’]ve|"
                            r"I (?:\w+ed|once|lost|made|had|got|saw|remember|was|used to))\b",
                            re.I)
_OBSERVATION = re.compile(
    r"\w+ (?:once )?(?:noticed|saw|spotted|observed|found|painted|drew|embroidered|"
    r"stitched|stamped|(?P<denial>did not|didn['’]t) (?:notice|see|spot|observe|find|"
    r"paint|draw|embroider|stitch|stamp)) (?P<article>no |the |some |an? )?(?P<detail>.+?)[.!]?",
    re.I,
)
# In a third-person note, "her own" binds safely in a simple feature phrase.
# In "saw Mira draw stars on her own sleeve" the embedded actor can own the sleeve.
_SELF_FEATURE = re.compile(r"[a-z][\w-]* (?:on|in|inside|along|under) her own [\w -]+")


def _spoken_hypothetical(line, evidence=()):
    """A participant in a conditional action needn't introduce the joke as roleplay."""
    line = line.strip()
    if re.search(r"[.!?;]\s+\S", line):
        return False
    if re.match(r"(?:what if|imagine|picture)\b", line, re.I):
        return True
    modal = re.search(r"\b(?:would|might|could)\b", line, re.I)
    if not modal:
        return False
    before = line[:modal.start()].strip()
    if re.match(r"if\b", before, re.I) and "," in before:
        before = before.partition(",")[2].strip()
    if before.lower() not in ("i", "we") and _PERSONAL_ASIDE.search(before):
        return False
    # "would let me in" stays hypothetical. A new "I lost..." or "my missing..."
    # can introduce independent history even when the main clause contains "would".
    remainder = line[modal.end():]
    clauses = re.split(r"\b(?:because|since)\b", remainder, maxsplit=1, flags=re.I)
    if len(clauses) > 1 and _PERSONAL_ASIDE.search(clauses[1]):
        return False
    participants = re.sub(r"\b(?:me|us|myself|ourselves)\b", "", remainder, flags=re.I)
    # A proposed move ("if I whisper a password") does not assert that it happened.
    if not re.search(r"\b(?:again|already|once|used to|last time|yesterday|remember)\b",
                     participants, re.I):
        participants = re.sub(r"\bif (?:I|we) (?=[^,;.!?]+[.!?]?$)", "if ", participants,
                              flags=re.I)
    return not _PERSONAL_ASIDE.search(participants) or _observed_object(remainder, evidence)


def frame_playful_continuation(choice, messages):
    """Make an unsupported autobiographical aside explicitly part of the selected fiction."""
    reply = choice["reply"].strip()
    if not _SELF_IN_SCENE.search(reply):
        return reply
    topic = terms(choice["topic"])
    for msg in reversed(messages):
        if msg["role"] != "user":
            continue
        if _END_PLAY.search(msg["content"]):
            return reply
        premise = _PLAY_FRAME.search(msg["content"])
        if not premise or not topic.intersection(terms(msg["content"][premise.start():])):
            continue
        fact = _supported_fact(choice, messages)
        if fact:
            opening, _, rest = reply.partition(".")
            if opening.rstrip("!").casefold() == fact.rstrip(".").casefold():
                if (rest.strip() and _SELF_IN_SCENE.search(rest)
                        and not _spoken_hypothetical(rest, messages)):
                    return fact + " Picture the scene. " + rest.strip()
                return reply
        # A complete opening joke can stand without an unrelated personal flourish.
        opening, separator, _ = reply.partition(";")
        if separator and not _SELF_IN_SCENE.search(opening) and terms(opening) & topic:
            return opening.rstrip(".!?") + "."
        if (_spoken_hypothetical(reply, messages)
                or re.match(r"(?:imagine|picture|in my version|what if)\b", reply, re.I)):
            return reply
        return "Picture the scene. " + reply
    return reply


def _self_memories(messages):
    """Short factual self bullets from the already rendered recall group."""
    for msg in messages:
        if msg["role"] != "system":
            continue
        in_self_group = False
        for line in msg["content"].splitlines():
            if not line.startswith("- "):
                in_self_group = line == SELF_RECALL_HEADER
            elif in_self_group and line.startswith(("- [subject=aiko; source=observation;",
                                "- [subject=aiko; source=declaration;",
                                "- [subject=aiko; source=virtual_event;")):
                text = line.partition("] ")[2].strip()
                if 8 <= len(text) <= 280:
                    yield text


def _personal_statements(messages):
    """Eligible self-memory rows and factual candidate sentences in dialogue perspective."""
    statements = [("Aiko", note) for note in _self_memories(messages)]
    for msg in messages:
        if msg["role"] in ("assistant", "user") and isinstance(msg.get("content"), str):
            actor = "I" if msg["role"] == "assistant" else "You"
            for line in re.split(r"(?<=[.!?])\s+", strip_history_age_prefix(msg["content"])):
                # The frame applies to the rest of the message, even across a full stop.
                if _PLAY_FRAME.search(line) or re.search(
                    r"\b(?:picture the scene|imagine|in my version|what if|play it as)\b",
                    line, re.I,
                ):
                    break
                statements.append((actor, line))
    for actor, statement in statements:
        # A question, proposal or a quote in someone else's story is not a self report.
        statement = re.sub(r"\s+\(noted [^()]+\)$", "", statement.strip())
        if (not statement.lower().startswith(actor.lower() + " ") or "?" in statement
                or len(statement) > 280 or re.search(
                    r'\[\[|\]\]|<\||\n|[.!?]\s+|["“”]|\b(?:if|unless|would|could|might|'
                    r'imagine)\b', statement, re.I)):
            continue
        yield actor, statement


def _observed_object(action, messages):
    """Compare the whole detail with something Aiko saw or made on the same object."""
    move = re.fullmatch(r"\s*\w+\s+(?:(?:at|over) )?(?:(?:the|some) )?([^.!?;]+)[.!?]?",
                        action, re.I)
    return bool(move and _remembered_detail(move[1], messages))


def _remembered_detail(detail, messages):
    detail = re.sub(r"^(?:the|some) ", "", detail.strip().casefold())
    parts = re.split(r"\bmy(?: own)?\b", detail)
    if len(parts) != 2 or _PERSONAL_ASIDE.search(" ".join(parts)):
        return False
    observed_before = False
    for actor, statement in _personal_statements(messages):
        observation = _OBSERVATION.fullmatch(statement)
        if not observation:
            continue
        # A note's bare "her" could refer to someone else. A speaker's "my" is their own.
        owner = {"I": r"my(?: own)?", "You": r"your(?: own)?", "Aiko": r"aiko['’]s"}[actor]
        if actor == "Aiko" and _SELF_FEATURE.fullmatch(observation["detail"]):
            owner = "her own"
        expected = re.escape(parts[0]) + rf"\b{owner}\b" + re.escape(parts[1])
        if re.fullmatch(expected, observation["detail"], re.I):
            # Conflicting reports leave the detail open.
            if observation["denial"] or (observation["article"] or "").lower() == "no ":
                return False
            observed_before = True
    return observed_before


def _supported_fact(choice, messages):
    """Keep the original action, never an embellishment licensed by a real quote."""
    quote = choice.get("source")
    quote = quote.strip() if isinstance(quote, str) else ""
    reply = re.sub(r"^yes,\s*", "", str(choice.get("reply") or "").strip(), flags=re.I)
    allusions = set()
    for actor, statement in _personal_statements(messages):
        words = statement[len(actor):].strip().rstrip(".!")
        observation = _OBSERVATION.fullmatch(statement) if actor == "Aiko" else None
        # Only retell completed actions whose verb agrees with "I".
        if not re.match(r"(?:once )?(?:\w+ed|made|lost|got|kept|won|saw|drew|"
                        r"wrote|took|built|found|bought|sang|gave)\b", words, re.I):
            continue
        if actor != "I":
            if actor == "You":
                if re.search(r"\b(?:I|me|my|mine)\b", words, re.I):
                    continue
                words = re.sub(r"\byour\b", "my", words, flags=re.I)
            else:
                # "Her" can still mean someone else. Retain the object and purpose.
                if observation and _SELF_FEATURE.fullmatch(observation["detail"]):
                    words = re.sub(r"\bher own\b", "my own", words, flags=re.I)
                words = re.sub(r"\b(for|with|in|from|on|at) her (?:own )?", r"\1 the ", words)
            if re.search(r"\b(?:she|her|hers|herself|you|yours|yourself)\b", words, re.I):
                continue
        fact = "I " + words
        cited = len(quote) >= 8 and statement.rstrip(".!") == quote.rstrip(".!")
        echoed = re.match(re.escape(fact) + r"(?:[.,!?;]|$|\s+(?:for|so|and)\b)", reply, re.I)
        if len(words.split()) >= 2 and (echoed or cited):
            return fact + "."
        if (observation and not observation["denial"] and observation["article"] != "no "
                and len(terms(quote)) >= 2
                and observation["detail"].casefold() == quote.casefold()):
            allusions.add(fact + ".")
        if actor == "Aiko" and len(terms(words) & terms(reply)) >= 3:
            # A paraphrase can preserve a distinctive detail such as "plum-label ticket".
            # Isolated words shared by several stories are weaker evidence.
            tokens = re.findall(r"[^\W\d_]+", words.casefold())
            reply_words = " " + " ".join(re.findall(r"[^\W\d_]+", reply.casefold())) + " "
            if any(terms(a) and terms(b) and f" {a} {b} " in reply_words
                   for a, b in zip(tokens, tokens[1:], strict=False)):
                allusions.add(fact + ".")
    return allusions.pop() if len(allusions) == 1 else ""


def _unconfirmed_inspection(action, question, evidence, recalled):
    """A search question identifies a possible feature; only evidence can confirm it."""
    # "check the item's stitching" presupposes a feature even without the word "my".
    named = re.search(r"\b(?:the|my) ([\w-]+)['’]s ([\w-]+)\b", action, re.I)
    recall_question = question.partition("?")[0]
    target = re.match(r"\w+ (?:at )?(?:the|that|this) ([\w-]+)\b", action, re.I)
    if (not recalled and target
            and re.search(r"\bremember (?:noticing|seeing|spotting|observing)\b",
                          recall_question, re.I)
            and not re.search(rf"\byour {re.escape(target[1])}\b", recall_question, re.I)):
        # A guessed mark may come back as "the stain" or "the smudge" even when
        # the question was the only suggestion that there was anything to see.
        return True
    if named and re.search(rf"\b{re.escape(named[1])}\b", recall_question, re.I):
        item, feature = named.groups()
    else:
        search = re.search(r"\b(?:inspect|check|scan|search|look)\b[^?.!]*?\bfor (?:an? |any )?"
                           r"([\w-]+(?: [\w-]+){0,2})\s*\?", question, re.I)
        if not search:
            return False
        feature = search[1]
        if not re.search(rf"\b(?:the|that|those) {re.escape(feature)}\b", action, re.I):
            return False
        if re.search(rf"\bfor (?:the|that|those) {re.escape(feature)}\b", action, re.I):
            return False
        # Resolve "inspect it" only against an object named in the recall question.
        subject = re.search(r"\b(?:your|the|that) ([\w-]+(?: [\w-]+){0,2})$",
                            recall_question, re.I)
        if not subject:
            return True
        item = subject[1]
    return not any(_remembered_detail(f"{feature} {where} my {item}", evidence)
                   for where in ("on", "in"))


def _spoken_aside(aside, evidence, question, recalled):
    if isinstance(aside, dict):
        who, modal, action = (aside.get(key) for key in ("who", "modal", "action"))
        if not all(isinstance(part, str) and part.strip() for part in (who, modal, action)):
            return ""
        who, modal, action = who.strip(), modal.strip().lower(), action.strip()
        if re.search(r"[.!?;]\s", action):
            # Keep the character's move if only their appended dialogue runs long.
            action = re.split(r"""\s+and (?:say|ask|mutter|shout|whisper)\s*[,:'"“‘]\s*""",
                              action, maxsplit=1, flags=re.I)[0]
        if modal not in {"would", "might", "could"} or re.search(
            r"\[\[|<\||\n|[.!?;]\s", f"{who} {action}"
        ):
            return ""
        line = f"{who} {modal} {action.rstrip('.!')}."
        # A jointly named character is already part of the speaker's premise.
        scoped = (f"They {modal} {action}." if who.casefold().startswith("our ")
                  and re.search(rf"\b{re.escape(who)}\b", question, re.I) else line)
        if (_spoken_hypothetical(scoped, evidence)
                and not _unconfirmed_inspection(action, question, evidence, recalled)):
            return line[:1].upper() + line[1:]
        # Keep a potentially personal detail inside the invented version of events.
        subject = re.sub(r"^(The|A|An|My|Your|Our|He|She|It|They|We)\b",
                         lambda m: m[0].lower(), who)
        return f"In my version, {subject} {modal} {action.rstrip('.!')}."
    # A provider may still return the earlier free-text shape.
    if not isinstance(aside, str) or not aside.strip():
        return ""
    aside = aside.strip()
    if (not _PERSONAL_ASIDE.search(aside) or _spoken_hypothetical(aside, evidence)
            or re.match(r"(?:picture|imagine|what if|in my version)\b", aside, re.I)):
        return aside
    return "Picture the scene. " + aside


def personal_callback_reply(choice, evidence, *, question=""):
    fact = _supported_fact(choice, evidence)
    aside = _spoken_aside(choice.get("aside"), evidence, question, bool(fact))
    recall = fact or "I can't place that detail."
    return f"{recall} {aside}" if aside else recall
