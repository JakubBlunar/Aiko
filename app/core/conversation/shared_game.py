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
    rf"^(?:(?:hey|so|well)[, ]+)?(?:(?:(?:(?:do you )?want to|shall we|we could|let's|"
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


def invitation_guidance(opportunity):
    """Offer possibilities without giving the model instructions to carry them out."""
    return (
        f"They're leaving the choice to you. {opportunity} "
        "Pick what appeals to you, including just talking. If you want to do something "
        "together, ask them in one short question. Leave setup and roles for after "
        "they agree. Nothing has been arranged or started by this invitation."
    )


BOARD_OFFER = invitation_guidance("Your shared tic-tac-toe board is one possibility.")
INVITATION_CONTRACT = (
    'Return JSON {"invitation":"a single casual question"}. Choose what YOU feel like '
    'doing together, even simply chatting. Your shared tic-tac-toe board is an option. '
    'Only ask whether they feel like it. No preparations, assigned roles or backstory.'
)


_FREE = re.compile(
    r"(?:we(?:['’]re| are) (?:both )?free|we (?:both )?have (?:some )?time)"
    r"(?: for (?:a (?:little )?while|a few minutes)| (?:now|this evening))?[.!]?", re.I)
FREE_TIME = (
    "There is time together. Consider what you enjoy doing yourself. Playing along "
    "at their request alone says little about your taste. Even a mutual favourite is "
    "only an option. You can offer a new twist, propose something else, or enjoy "
    "a quiet moment. An opening isn't agreement to start."
)
FREE_TIME_CONTRACT = (
    'Return {"quote":"copy words from their last message","reply":"what you feel '
    'like saying or suggesting in a single sentence"}. If you enjoyed something '
    'yourself, you can suggest a variation. A simple acknowledgment is fine. '
    'Leave their choice open. No assignments, promises or tags.'
)


def invitation_reply(result):
    question = result.get("invitation")
    if (isinstance(question, str) and len(question) <= 150
            and re.fullmatch(r"[^?!.[\]<>\n]{3,}\?", question.strip())):
        return question.strip()
    return ""


def shared_game(user_text, prior_assistant, db):
    """Only read the board for a live choice, direct request or accepted invitation."""
    text = unquoted_text(user_text or "").casefold().replace("’", "'").strip()
    if not text:
        return PracticalAnswer()
    if _FREE.fullmatch(text):
        return PracticalAnswer(FREE_TIME)
    last_sentence = re.split(r"(?<=[.!?])\s+", text)[-1]
    open_choice = _CHOICE.fullmatch(last_sentence)
    if open_choice:
        if _NO_GAME.search(text):
            return PracticalAnswer()
        return PracticalAnswer(BOARD_OFFER)
    direct = _NAMED.fullmatch(text)
    if not direct:
        if not _ACCEPT.fullmatch(text):
            return PracticalAnswer()
        # A yes belongs to the last question. An older game suggestion can't claim it.
        if not _offered_game(prior_assistant):
            last = re.split(r"(?<=[.!?])\s+", unquoted_text(prior_assistant or "").strip())[-1]
            parts = last.casefold().split(" or ")
            if (len(parts) > 1 and last.endswith("?")
                    and any(_OFFER.fullmatch(part.rstrip(",") + "?")
                            for part in [parts[0], parts[-1].rstrip("?")])):
                return PracticalAnswer("They agreed without choosing between your offers.",
                                       "Which one sounds good to you?")
            return PracticalAnswer()
    status = current(db).status
    step = {
        "idle": "Choose Play with Aiko, then pick your square for X.",
        "playing": "Our game is already open. Pick an empty square for your next X.",
        "paused": "Our game is paused. Choose Resume to pick up where we left off.",
    }.get(status, "Our last game ended. Choose Play again to start a fresh board.")
    lead = "They've asked about playing. Give them the actual next step."
    guidance = (f"{lead} Your shared tic-tac-toe board is in Settings > Together. {step} "
                "They play X there. Your O follows their move. Chat alone makes no move.")
    # After Aiko offered and they accepted, the remaining task is a factual handoff.
    # A new invitation from either person still leaves her free to choose.
    named_acceptance = (direct and re.match(r"^(?:yes|sure|yeah)\b", text)
                        and re.search(_GAME, unquoted_text(prior_assistant or ""), re.I))
    existing_game = direct and status in {"playing", "paused"} and text.startswith("can we ")
    handoff = (not direct or named_acceptance or existing_game
               or text.startswith(("where ", "how ")))
    reply = f"The board's in Settings > Together. {step}" if handoff else ""
    return PracticalAnswer(guidance, reply)
