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
    "memory open. You can still answer the imagined part in your own words."
)
CALLBACK_CONTRACT = (
    'Return {"source":"exact earlier words establishing what Aiko did, or null",'
    '"reply":"one sentence recalling only that detail in first person",'
    '"aside":"one imagined consequence about the other character or object, no backstory"}. '
    'Answer the memory question and the hypothetical separately.'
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
                if rest.strip() and _SELF_IN_SCENE.search(rest):
                    return fact + " Picture the scene. " + rest.strip()
                return reply
        # A complete opening joke can stand without an unrelated personal flourish.
        opening, separator, _ = reply.partition(";")
        if separator and not _SELF_IN_SCENE.search(opening) and terms(opening) & topic:
            return opening.rstrip(".!?") + "."
        if re.match(r"(?:imagine|picture|in my version|what if)\b", reply, re.I):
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


def _supported_fact(choice, messages):
    """Keep the original action, never an embellishment licensed by a real quote."""
    quote = choice.get("source")
    quote = quote.strip() if isinstance(quote, str) else ""
    reply = re.sub(r"^yes,\s*", "", str(choice.get("reply") or "").strip(), flags=re.I)
    allusions = set()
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
        words = statement[len(actor):].strip().rstrip(".!")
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
                words = re.sub(r"\b(for|with|in|from|on|at) her (?:own )?", r"\1 the ", words)
            if re.search(r"\b(?:she|her|hers|herself|you|yours|yourself)\b", words, re.I):
                continue
        fact = "I " + words
        cited = len(quote) >= 8 and statement.rstrip(".!") == quote.rstrip(".!")
        echoed = re.match(re.escape(fact) + r"(?:[.,!?;]|$|\s+(?:for|so|and)\b)", reply, re.I)
        if len(words.split()) >= 2 and (echoed or cited):
            return fact + "."
        if actor == "Aiko" and len(terms(words) & terms(reply)) >= 3:
            # A paraphrase can preserve a distinctive detail such as "plum-label ticket".
            # Isolated words shared by several stories are weaker evidence.
            tokens = re.findall(r"[^\W\d_]+", words.casefold())
            reply_words = " " + " ".join(re.findall(r"[^\W\d_]+", reply.casefold())) + " "
            if any(terms(a) and terms(b) and f" {a} {b} " in reply_words
                   for a, b in zip(tokens, tokens[1:], strict=False)):
                allusions.add(fact + ".")
    return allusions.pop() if len(allusions) == 1 else ""


def personal_callback_reply(choice, evidence):
    recall = _supported_fact(choice, evidence) or "I can't place that detail."
    aside = choice.get("aside")
    if not isinstance(aside, str) or not aside.strip():
        return recall
    aside = aside.strip()
    if _PERSONAL_ASIDE.search(aside):
        aside = f'I’d play it as “{aside}”'
    return f"{recall} {aside}"
