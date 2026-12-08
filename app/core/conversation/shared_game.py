"""Ground an optional shared activity in the board the two people can actually use."""
import re

from app.core.conversation.implicit_need import unquoted_text
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.relationship.table_game import current


_GAME = r"(?:tic[ -]tac[ -]toe|noughts and crosses)"
_NO_GAME = re.compile(
    rf"\b(?:no|except|besides|anything but|don't (?:want to )?play|"
    rf"not (?:in the mood|up) for) (?:any )?(?:games?\b|{_GAME}\b)"
)
_CHOICE = re.compile(
    r"\b(?:what (?:shall|should|could|can) we (?:do together|play(?: together)?)|"
    r"what (?:do|would) you (?:want|like) to (?:do together|play)|"
    r"pick (?:something (?:for us )?to (?:play|do together)|a game for us))"
    r"(?: now| next| for fun)?[?.!]*$"
)
_NAMED = re.compile(
    rf"^(?:(?:hey|okay|sure|yeah|yes)[,! ]+)?(?:(?:let's|shall we|can we|want to|"
    rf"would you like to) (?:play|resume) {_GAME}|"
    rf"(?:where|how) (?:do|can) (?:we|i) (?:play|open|resume|start) {_GAME})"
    rf"(?: together| again| now)?[?.!]*$"
)
_OFFER = re.compile(
    rf"^(?:(?:hey|so|well)[, ]+)?(?:(?:(?:want to|shall we|we could|let's|"
    rf"would you like to|how about we) "
    rf"(?:play|resume)|(?:how about|up for|feel like)(?: playing)?) "
    rf"(?:(?:our (?:shared )?|that |some )|a (?:quick )?(?:round|game) of )?"
    rf"{_GAME}\b[^?!.]*[?!.]|{_GAME}\?)"
)
_PLAY_FOLLOWUP = re.compile(
    r"(?:hey(?: there)?[,! ]+)?(?:ready to (?:play|give it a go|"
    r"(?:pick|choose|take|make|place|mark)\b[^?.!]{0,40}\b(?:moves?|squares?|marks?|grid|x))|"
    r"up for it|are you in|what do you (?:think|say))[? ]*$"
)
_ACCEPT = re.compile(
    r"(?:yes|yeah|yep|sure|okay|ok|absolutely|sounds (?:good|fun)|let's (?:play|do it)|"
    r"i(?:'m in|'d love to))(?:[,! .]+(?:please|let's (?:play|do it)|sounds (?:good|fun)))?"
    r"[!. ]*"
)


def _offered_game(prior_assistant):
    last = unquoted_text(prior_assistant or "").casefold().replace("’", "'")
    sentences = re.split(r"(?<=[.!?])\s+", last.strip())
    if " or " in last:
        return False
    if _OFFER.search(sentences[-1]):
        return True
    if not _PLAY_FOLLOWUP.fullmatch(sentences[-1]):
        return False
    # A follow-up can refer to an earlier proposal in this same message.
    # An intervening question about another subject makes a bare yes ambiguous.
    offered = False
    for sentence in sentences[:-1]:
        if _OFFER.fullmatch(sentence.rsplit(", ", 1)[-1]):
            offered = True
        elif "?" in sentence and not _PLAY_FOLLOWUP.fullmatch(sentence):
            offered = False
    return offered


def shared_game(user_text, prior_assistant, db):
    """Only read the board for a live choice, direct request or accepted invitation."""
    text = unquoted_text(user_text or "").casefold().replace("’", "'").strip()
    if not text:
        return PracticalAnswer()
    last_sentence = re.split(r"(?<=[.!?])\s+", text)[-1]
    open_choice = _CHOICE.fullmatch(last_sentence)
    if open_choice and _NO_GAME.search(text):
        return PracticalAnswer()
    direct = _NAMED.fullmatch(text)
    if not open_choice and not direct:
        if not _ACCEPT.fullmatch(text):
            return PracticalAnswer()
        # A yes belongs to the last question. An older game suggestion can't claim it.
        if not _offered_game(prior_assistant):
            return PracticalAnswer()
    status = current(db).status
    step = {
        "idle": "Choose Play with Aiko, then pick your square for X.",
        "playing": "Our game is already open. Pick an empty square for your next X.",
        "paused": "Our game is paused. Choose Resume to pick up where we left off.",
    }.get(status, "Our last game ended. Choose Play again to start a fresh board.")
    lead = ("They're leaving the choice to you. You could suggest your shared board yourself."
            if open_choice else "They've asked about playing. Give them the actual next step.")
    guidance = (f"{lead} Your shared tic-tac-toe board is in Settings > Together. {step} "
                "They play X there. Your O follows their move. Chat alone makes no move.")
    # After Aiko offered and they accepted, the remaining task is a factual handoff.
    # A new invitation from either person still leaves her free to choose.
    named_acceptance = (direct and re.match(r"^(?:yes|sure|yeah)\b", text)
                        and re.search(_GAME, unquoted_text(prior_assistant or ""), re.I))
    existing_game = direct and status in {"playing", "paused"} and text.startswith("can we ")
    handoff = ((not open_choice and not direct) or named_acceptance or existing_game
               or text.startswith(("where ", "how ")))
    reply = f"The board's in Settings > Together. {step}" if handoff else ""
    return PracticalAnswer(guidance, reply)
