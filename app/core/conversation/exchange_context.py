"""What the speakers have actually settled in the current exchange."""
import re

from app.core.relationship.conflict_repair import confirms_repair
from app.core.services.history_metadata import strip_history_age_prefix


def recent_exchange(messages):
    """Use only the immediately adjacent complete exchange, with no tool crossing."""
    if len(messages) < 3 or messages[-1].get("role") != "user":
        return "", ""
    prior, answer = messages[-3:-1]
    if prior.get("role") != "user" or answer.get("role") != "assistant":
        return "", ""
    for row in (prior, answer):
        content = row.get("content")
        if (row.get("tool_calls") or row.get("images") or not isinstance(content, str)
                or len(content) > 400):
            return "", ""
    return tuple(strip_history_age_prefix(row["content"]) for row in (prior, answer))


_REPAIR = re.compile(
    r"(?:^|[.!]\s+)(?:did we (?:work (?:it|that|things) out|make up|resolve (?:it|that)|"
    r"sort (?:it|things) out)|are we (?:okay|good|all right)(?: again| now)?)\?$", re.I)


def relationship_scope(text, prior, answer):
    """Offer one local distinction. No mood estimate or change to relationship state."""
    if not prior or not answer:
        return ""
    if (match := _REPAIR.search(text)) and re.search(
            r"\b(?:I['’]m sorry|I apologize|I was wrong|my mistake)\b", answer, re.I):
        statement = text[:match.start()].strip()
        confirmation = re.sub(r"^I accept your apology(?: and |\. )", "", statement, flags=re.I)
        if confirms_repair(confirmation):
            return ("They explicitly confirmed where you stand. Accept their word briefly. "
                    "No new backstory or promises.")
        return ("You apologized. Has the person actually said things are okay? Without "
                "confirmation, say you don't know yet. A laugh or a new subject cannot "
                "answer that. No backstory, reassurance or pressure.")
    if (re.search(r"(?:^|[.!] )(?:did we (?:actually |really |ever )?(?:agree|see eye to eye|"
                  r"reach agreement)|are we in agreement)\?$", text, re.I)
            and re.search(r"\b(?:debating|debate|arguing|discussion|disagree|I still think)\b",
                          text, re.I)):
        if (re.match(r"(?:after (?:our|that|the) (?:discussion|debate)[, ]+)?"
                     r"I (?:now )?agree with you[.!]", text, re.I)
                and not re.search(r"\b(?:except|but|unless|if|partly|only)\b", text, re.I)):
            return ("They explicitly say they share your opinion. Confirm that briefly. "
                    "No joint plan or action implied.")
        return ("Give a short answer about whether your stated positions match. "
                "Enjoying the discussion does not imply any agreement. "
                "No new interpretation or compromise. One sentence.")
    if complaint := re.fullmatch(
            r"I['’]m (?:annoyed|upset|angry|frustrated|irritated) (?:that )?"
            r"(they|he|she|you) [\w '’-]{2,100}[.!]*", text, re.I):
        if complaint[1].lower() == "you":
            return ("They named you. If this is feedback for you, acknowledge your part "
                    "briefly, without excuses or broad promises.")
        return ("They're talking about someone else. Respond to what happened briefly. "
                "Use only their words. No speculation about voices or motives.")
    return ""


def everyday_scope(text, prior, answer):
    """Distinguish a new invitation, personal news and an enduring preference."""
    if not prior or not answer:
        return ""
    if (re.search(r"\b(?:lost my train of thought|can['’]t find the words|"
                  r"lost (?:my|the) thread|forgot what I was saying)\b", prior, re.I)
            and re.fullmatch(r"(?:could|can|would) you (?:give me (?:a starting sentence|"
                             r"an opener)|help me (?:get started|start))\?", text, re.I)):
        return ("Give a short unfinished sentence they can complete in their own words. "
                "Leave the subject blank unless they supplied it.")
    if re.fullmatch(r"I['’]m (?:really )?(?:glad|grateful|happy) (?:that )?you "
                    r"(?:pushed back|disagreed|challenged me|spoke up|said something) "
                    r"this time[.!]*", text, re.I):
        return ("Just acknowledge that your honesty was welcome on this occasion. "
                "One short sentence about that, no outcomes or plans.")
    if re.fullmatch(r"Please (?:push back|challenge me|speak up|say something) "
                    r"when I [\w '’-]{2,90}[.!]*", text, re.I):
        return ("Acknowledge the specific situation where they invite your opinion. "
                "You can speak up. Don't promise to control their actions.")
    if (re.match(r"I (?:usually|generally|normally|typically) (?:like|prefer|avoid|"
                 r"dislike|enjoy)\b", prior, re.I)
            and not re.search(r"\b(?:if|unless|never|not|but|maybe|suppose|pretend|"
                              r"imagine|might|would|said|told)\b|[?\"“]", text, re.I)):
        if re.search(r"\b(?:my (?:taste|tastes|preferences?) (?:changed|have changed|"
                     r"has changed)|I (?:now prefer|prefer [^.!?]{1,60} now))\b", text, re.I):
            return ("Take their new preference as stated. Leave reasons and duration open. "
                    "No analysis or explanation needed.")
        if re.fullmatch(r"I (?:volunteered|offered|agreed|decided|signed up) to "
                        r"[\w '’-]{3,110}!", text, re.I):
            return ("React in a few words to the event itself. Let their usual tastes "
                    "stand. No labels, plans or assumptions about other people.")
    return ""


def gift_scope(text):
    """News about a gift alone supplies neither sensory access nor the giver's motive."""
    if ("?" in text or not re.fullmatch(
            r"(?:I remembered [^.!?]{2,100},? so )?I(?:['’]ve| have| just)? "
            r"(?:bought|brought|got|made|ordered|picked up|sent) you "
            r"(?:an?|some|this|these|the|your) "
            r"[^.!?]{1,140}[.!]*", text, re.I)
            or re.search(r"\b(?:not|if|unless|instead|pretend|imagine|might|maybe|"
                         r"could|anyway|except|never|but)\b", text, re.I)):
        return ""
    motive = re.search(r"\bI (?:remembered|knew|thought|wanted|hoped)\b|\bbecause\b", text, re.I)
    return ("Speak directly to them in the present. React to the news in one short sentence. "
            "You have a description only. No narration, actions or physical sensations. "
            "If you picture a use, make it clear you're imagining it. "
            + ("You can acknowledge what they said about their thinking." if motive else
               "Speak for yourself only. Leave their thinking and memory open."))
