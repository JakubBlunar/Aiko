"""A change in one cost and a comparison of final totals answer different questions."""
import re
from decimal import Decimal

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer


_PRICE_SIGNAL = re.compile(
    r"\b(?:discount\w*|\d+% off|coupons?|rebates?|promo(?:tion)?s?|on sale|cashback|"
    r"free (?:delivery|shipping)|ships? free|fees?|surcharges?|delivery charge|"
    r"final (?:price|total)s?|cheaper|cheapest|costs? less|lowest (?:price|total))\b", re.I)
_PRICE_CHOICE = re.compile(
    r"\b(?:which|what) (?:(?:[\w-]+ ){0,3}(?:should (?:i|we)|would you) "
    r"(?:buy|order|get|book|choose|pick|take|recommend|go for)|"
    r"(?:[\w-]+ ){0,3}(?:is|costs?|comes out) (?:cheaper|less|the better deal))\b", re.I)
PRICE_GUIDANCE = (
    "Compare the actual amounts the user would pay for the options. A reduction applies "
    "to one starting price. Even a free component leaves the total open. If comparable "
    "final totals are given here or in the user's previous message, use them directly, "
    "including a tie. Never subtract an offer again. If totals are missing, leave price "
    "and value rankings open. Ask for the two final totals only if price decides the "
    "choice. You can still recommend on a different stated criterion. Answer briefly "
    "without guessing amounts or quantities."
)
_BY_PRICE = re.compile(r"\b(?:cheaper|cheapest|costs? less|lowest (?:price|total)|"
                       r"spend less|save money|better deal|by price)\b", re.I)
_MONEY = r"([$€£¥])(\d{1,8}(?:\.\d{1,2})?)"
_NAME = r"(?:the )?([a-z][\w-]*(?: [\w-]+){0,3}?)"
_FINAL = r"(?:after (?:the )?(?:discount|coupon|fees)|at checkout|including (?:fees|shipping))"
_PRICES = re.compile(
    rf"{_FINAL},? {_NAME} (?:is|costs|comes to) {_MONEY} and "
    rf"{_NAME} (?:is|costs|comes to) {_MONEY}", re.I)
_TOTALS = re.compile(
    rf"(?:the )?final (?:prices|totals)(?: including (?:fees|shipping))? are "
    rf"{_MONEY} for {_NAME} and {_MONEY} for {_NAME}", re.I)
_EQUAL = re.compile(rf"(?:they )?both (?:come to|total) {_MONEY}", re.I)
_OFFER = re.compile(
    rf"(?:only )?{_NAME} (?:(?:has|had|have) (?:a )?(?:discount|coupon|rebate|delivery charge)"
    r"|(?:is )?\d{1,2}% off|ships? free|(?:is|are) on sale|doesn['’]t|don['’]t)", re.I)
_QUESTION = re.compile(r"(?:which|what) (?:(?:one |option )?should (?:i|we) "
                       r"(?:buy|order|get|book|choose|pick|take)(?: to spend less)?|"
                       r"(?:one )?(?:is cheaper|costs less)(?: overall)?)\?", re.I)


def _totals(part):
    if match := _PRICES.fullmatch(part):
        a, c1, x, b, c2, y = match.groups()
    elif match := _TOTALS.fullmatch(part):
        c1, x, a, c2, y, b = match.groups()
    else:
        return None
    if a.casefold() == b.casefold():
        return None
    return (a, c1 + x, Decimal(x)), (b, c2 + y, Decimal(y))


def check_price_choice(text, previous):
    """Use a checked answer only for one simple cost decision with comparable evidence."""
    if not text or len(text) > 500 or text.count("?") != 1 or not _PRICE_SIGNAL.search(text):
        return PracticalAnswer()
    if not _PRICE_CHOICE.search(unquoted_text(text)):
        return PracticalAnswer()
    parts = re.split(r"(?<=[.!])\s+", text.strip())
    question = parts.pop()
    by_price = _BY_PRICE.search(text)
    offers, totals = [], []
    for part in parts:
        clause = part.rstrip(".!")
        if offer := _OFFER.fullmatch(clause):
            offers.append(offer[1].casefold())
        elif pair := _totals(clause):
            totals.append(pair)
        elif equal := _EQUAL.fullmatch(clause):
            totals.append(equal)
        elif not re.fullmatch(r"I only care about (?:the )?(?:lowest (?:price|total)|price)",
                              clause, re.I):
            return PracticalAnswer(PRICE_GUIDANCE) if by_price else PracticalAnswer()
    if not _QUESTION.fullmatch(question) or (not offers and not totals):
        return PracticalAnswer(PRICE_GUIDANCE) if by_price else PracticalAnswer()
    # A previous pair must refer to the current choice. Ignore unrelated amounts.
    if not totals and previous:
        prior = _totals(previous.strip().rstrip(".!"))
        if prior and any(name.casefold() in offers for name, _, _ in prior):
            totals.append(prior)
        elif re.search(r"\d|[$€£¥]|\b(?:cheaper|more expensive|costs?|price)\b", previous, re.I):
            return PracticalAnswer(PRICE_GUIDANCE)
    if not totals:
        return PracticalAnswer(PRICE_GUIDANCE, "What are the final prices for the two options?")
    if not by_price or len(totals) != 1:
        return PracticalAnswer(PRICE_GUIDANCE)
    pair = totals[0]
    if isinstance(pair, re.Match):
        return PracticalAnswer(PRICE_GUIDANCE, f"They tie at {pair[1]}{pair[2]} each.")
    if not set(offers) <= {name.casefold() for name, _, _ in pair}:
        return PracticalAnswer(PRICE_GUIDANCE)
    if pair[0][1][0] != pair[1][1][0]:
        return PracticalAnswer(PRICE_GUIDANCE, "I'd need both totals in the same currency "
                               "to compare them.")
    low, high = sorted(pair, key=lambda row: row[2])
    if low[2] == high[2]:
        return PracticalAnswer(PRICE_GUIDANCE, f"They tie at {low[1]} each.")
    return PracticalAnswer(PRICE_GUIDANCE, f"The {low[0]} costs less at {low[1]}, "
                           f"compared with {high[1]} for the {high[0]}.")
