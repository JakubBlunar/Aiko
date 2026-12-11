"""Identify an event-status update and the context its wording can refer back to."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.perspective_sources import terms


_HANDOFF_WORDS = r"(?:anyway|on another note|speaking of something else|separately)\b[, ]+"
_STATUS = (r"(?:(?:is|are) (?:back |still )?on(?=[.!,;]|$)|(?:got|gets) the go-ahead\b|"
           r"(?:was|were|is|are|has been|have been) (?:approved|confirmed|scheduled)\b)")
NEWS_HANDOFF = re.compile(r"[.!;]\s+" + _HANDOFF_WORDS + r"\S", re.I)
_LATER_CONFIRMATION = re.compile(r"[.!;]\s+[^.!?;]{1,90}?\b" + _STATUS, re.I)
_BARE_STATUS = re.compile(
    rf"(?:{_HANDOFF_WORDS})?(?P<news>(?P<subject>[\w’'-]+(?: [\w’'-]+){{0,6}}) {_STATUS})[.!]*",
    re.I,
)


def adjacent_status(text):
    """Return the literal later update, keeping any qualifications and reported actions."""
    text = text.strip()
    # Mask quoted material at its original width; the boundary indexes the speaker's raw words.
    report = unquoted_text(text, replacement=lambda match: "_" * len(match[0]))
    match = _LATER_CONFIRMATION.search(report)
    if not match or "?" in report:
        return ""
    if re.search(r"\b(?:only if|unless|provided that|on condition that)\b",
                 report[:match.start()], re.I):
        return ""
    return text[match.start() + 1:].lstrip()


def news_background(report, update):
    earlier = report[:-len(update)].strip()
    if not NEWS_HANDOFF.match(earlier[-1:] + " " + update):
        return earlier
    # A handoff can still point back ("we used that sound"). Keep the antecedent in reach.
    refers_back = re.search(r"\b(?:that|those|this|these|it|same|because|which)\b",
                           unquoted_text(update), re.I)
    if refers_back or terms(update) & terms(earlier):
        return earlier
    return ""


def reported_action(update):
    """Offer an addressable statement only when its speaker and qualifications stay intact."""
    sentences = re.split(r"(?<=[.!])\s+", update.strip())
    if len(sentences) != 2 or not bare_status_text(sentences[0]):
        return ""
    action = sentences[1].rstrip(".!")
    if (not re.match(r"^I(?: |['’](?:m|ve|ll|d)\b)", action)
            or re.search(r"""["“”]|(?:^|\s)['‘]|\b(?:you|your|we|us|our)\b""", action, re.I)):
        return ""
    person = {"i'm": "you're", "i": "you", "i am": "you are", "i was": "you were",
              "i've": "you've", "i'll": "you'll", "i'd": "you'd", "me": "you",
              "my": "your", "mine": "yours", "myself": "yourself"}
    return re.sub(r"\b(?:I am|I was|I['’](?:m|ve|ll|d)|I|myself|mine|my|me)\b",
                  lambda word: person[word[0].lower().replace("’", "'")], action)


def bare_status_text(update):
    match = _BARE_STATUS.fullmatch(update.strip())
    if not match or re.search(r"\b(?:if|unless|when|maybe|hope|guess|think|wish|whether|"
                              r"not|never|I|we|you|my|our|your)\b", match["subject"], re.I):
        return ""
    return match["news"]
