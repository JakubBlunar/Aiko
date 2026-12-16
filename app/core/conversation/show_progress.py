"""Conservative, local parsing of a viewer's own episode reports."""
from __future__ import annotations

import re
from dataclasses import dataclass

_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
          "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
_NUM = r"(?:[0-9]{1,5}|" + "|".join(_WORDS) + ")"
_PART = (
    rf"(?:(?:season\s+(?P<season>{_NUM})[ ,]+)?(?:episode|ep\.?)\s*"
    rf"(?P<number>{_NUM})|s(?P<s>\d{{1,3}})e(?P<e>\d{{1,5}}))"
)
_FIRST = re.compile(_PART + r"(?:\s+of\s+(?P<title>.+))?", re.I)
_LAST = re.compile(r"(?P<title>.+?)[ ,]+" + _PART, re.I)
_START = re.compile(
    r"^(?:actually[, ]+|sorry[, ]+)?(?P<who>i|we)(?:(?:'ve| have)? (?:only |just )?"
    r"(?P<done>caught up through|finished through|watched through|finished|completed|watched)"
    r"| (?:just |only )?(?:started|put on)"
    r"|(?:'m|'re| am| are) (?:just |now )?(?P<watch>watching|rewatching|on|starting|"
    r"caught up through|up to)|(?:'m|'re| am| are| (?:only |just )?"
    r"(?:got|stopped|paused|had to stop|made it|was|were)) (?:only |just )?"
    rf"(?:(?P<partial>halfway|partway) (?:through|into)|(?P<middle>in the middle of)|"
    rf"(?P<minutes>{_NUM}) (?:minutes?|mins?) into))\s+", re.I,
)
_BARE = re.compile(r"^(?:episode|ep\.?)\s*" + _NUM + r"(?:[.!]|$| and )", re.I)
_EPISODE = re.compile(rf"\b(?:episode|ep\.?)\s*({_NUM})\b", re.I)
_TITLE_ONLY = re.compile(
    r"^(?:we(?:'re| are)|i(?:'m| am)) watching (?:the anime |the show )?"
    r"([^.!?\n]{2,80})[.!]?$", re.I)
_SPLIT = re.compile(r"(?:[.!](?:\s|$)|,\s+(?:when|as|and|but)\b|\s+and\s+)", re.I)
_JOIN = re.compile(
    r"(?:,?\s+and\s+|[,.]\s+)(?:we're on |i'm on |it's )?(?=(?:episode|ep|season)\b)", re.I)
_REJECT = re.compile(
    r"[\n?!,;]|(?:^|\s)(?:season|special|ova|recap|except|but|maybe|probably|if|"
    r"episode|episodes|tomorrow|later|part|cour|or|instead|through|right|we|"
    r"absolute|preview|trailer|unless|apparently|yet|next|actually|possibly)\b", re.I,
)


def number(value):
    return int(value) if value.isascii() and value.isdigit() else _WORDS.index(value.lower())


def episode_numbers(text):
    return {number(n) for n in _EPISODE.findall(text)}


def normalize_numbers(text):
    return _EPISODE.sub(lambda m: f"episode {number(m[1])}", text)


def different_edition(text, title, season):
    """Do not resolve a new title, special or different season onto the active one."""
    for match in _EPISODE.finditer(text):
        explicit = re.match(r"\s+of\s+([^.!?;\n]+)", text[match.end():], re.I)
        if explicit and explicit[1].strip(' "\'“”').casefold() != title.casefold():
            return True
    requested = re.findall(rf"\bseason\s+({_NUM})\b|\bs(\d{{1,3}})e\d+\b", text, re.I)
    if any(number(a or b) != season for a, b in requested):
        return True
    return bool(re.search(r"\b(?:special|ova|alternate cut|cour|remake|absolute numbering)\b",
                          text, re.I))


def title_only(text):
    match = _TITLE_ONLY.fullmatch(text.strip().replace("’", "'"))
    if not match or _REJECT.search(match[1]) or re.search(
        r"\b(?:it|this|that|something|another|and|with|s\d+e\d+|ep)\b", match[1], re.I
    ):
        return ""
    return match[1].strip(' "\'“”')


@dataclass(frozen=True)
class Report:
    title: str
    season: int | None
    episode: int
    position: str
    minutes: int | None
    plural: bool
    through: bool


def parse(text: str, *, short_answer=False) -> Report | None:
    text = text.strip().replace("’", "'")
    if len(text) > 1600:
        return None
    # A same-turn correction takes precedence, including an unresolved correction.
    original = text
    text = re.split(r"[.!—,]\s*(?=actually[, ])", text, flags=re.I)[-1]
    lead = _START.match(text)
    if lead:
        body = text[lead.end():]
    elif _BARE.match(text) or (short_answer and re.fullmatch(_NUM + r"[.!]?", text, re.I)):
        body = text if _BARE.match(text) else "episode " + text
    else:
        return None
    body = re.sub(r"^ep\.\s*", "episode ", body, flags=re.I)
    if not _EPISODE.match(body):
        body = _JOIN.sub(" ", body, count=1)
    # Keep a conjunction inside a title when the episode follows it.
    full = body.rstrip(".!")
    body = (full if not _EPISODE.match(full) and _LAST.fullmatch(full)
            else _SPLIT.split(body, 1)[0].strip())
    body = re.sub(r"\s+(?:today|tonight|yesterday|just now|now)$", "", body, flags=re.I)
    matches = _FIRST.fullmatch(body) or _LAST.fullmatch(body)
    if not matches:
        return None
    title = (matches["title"] or "").strip(' "\'“”')
    if title:
        title = re.sub(r"^the (?:anime|show) ", "", title, flags=re.I)
    if title and (not 2 <= len(title) <= 80 or _REJECT.search(title)):
        return None
    ep = number(matches["number"] or matches["e"])
    s = matches["season"] or matches["s"]
    season = number(s) if s else None
    mins = number(lead["minutes"]) if lead and lead["minutes"] else None
    if (not 1 <= ep <= 10000 or (season is not None and not 1 <= season <= 999)
            or (mins is not None and not 1 <= mins <= 999)):
        return None
    through = bool(lead and lead[0].lower().rstrip().endswith("through")
                   and (lead["done"] or lead["watch"]))
    position = "started"
    if lead and (lead["done"] or through):
        position = "finished"
    elif lead and (lead["partial"] or lead["middle"] or mins):
        position = (lead["partial"] or "partway").lower()
    if not title and text != original:
        initial = parse(original[:-len(text)].rstrip(" .!,—"))
        if initial:
            title = initial.title
            season = season or initial.season
    return Report(title, season, ep, position, mins, bool(lead and lead["who"].lower() == "we"),
                  through)


def progress_question(text: str) -> bool:
    return bool(re.search(r"\b(?:which|what) episode (?:are|were) (?:we|you) "
                          r"(?:on|watching)\s*\?", text, re.I))


def discussion(text: str) -> bool:
    return bool(episode_numbers(text) or re.search(
        r"\b(?:this (?:show|scene|episode)|that (?:scene|episode|ending|character|line)|"
        r"your (?:theory|reading|take|interpretation)|what (?:just )?happened|"
        r"what did (?:he|she|they) say|what do you think(?=\?|$)|when (?:we|i) paused|"
        r"recap|the (?:scene|episode|subtitles|character|ending|opening)|"
        r"^(?:she|he|they) (?!and\b)|"
        r"(?:how|what|why) (?:did|do) (?:he|she|they))\b", text, re.I))


class EpisodeContext(str):
    """Keep trusted evidence separate from free text in the media provider contract."""

    def __new__(cls, block, evidence=None, title="", *, reply=""):
        context = super().__new__(cls, block)
        context.evidence = evidence
        context.title = title
        context.reply = reply
        return context


def _literal_answer(block, text):
    """Keep narrow requests for an event or line within the source's actual words."""
    from app.core.infra.episode_quotes import RECAP, SUBTITLES

    if block.reply:
        return block.reply
    source = block.evidence
    if source and not source.dialogue and re.match(
        r"^(?:why|how come|what (?:caused|made)|do you know why)\b", text.strip(), re.I,
    ):
        reason = "" if re.search(r"\b(?:because|in order to)\b", source.content, re.I) else (
            " I don't know why.")
        return RECAP + source.content + reason
    if re.fullmatch(r"(?:please |can you |could you )?(?:what happened (?:in|on)|"
                    r"(?:recap|summarize)) [^?!\n]{1,120}[?.!]*", text.strip(), re.I):
        if source and not source.dialogue:
            return RECAP + source.content
        return "I don't have a confirmed recap for that episode."
    if re.fullmatch(r"what did (?:he|she|they|the subtitles) say\b[^?!\n]{0,100}[?.!]*",
                    text.strip(), re.I):
        if source and source.dialogue:
            return SUBTITLES + source.content + '"'
        return "I don't have the dialogue for that moment."
    if re.fullmatch(r"what (?:happens|happened) (?:at the end|next|after that)"
                    r"[^?!\n]{0,100}[?.!]*", text.strip(), re.I):
        return "I don't have that part confirmed."
    return ""


def viewing_prompt(persona, block, text, context_window, response_budget, *, image=""):
    from app.core.session.prompt_support import PromptTelemetry, _MESSAGE_OVERHEAD, _SAFETY_TOKENS
    from app.llm.token_utils import estimate_tokens

    budget = max(0, context_window - response_budget - _SAFETY_TOKENS)
    direction = "Give your immediate reaction to the detail described."
    finished = False
    if re.search(r"\b(?:what (?:did|have) I (?:tell|say|mention|describe|ask)|"
                 r"did I (?:tell|say|mention|describe|ask)|what I (?:told|said|asked))\b",
                 text, re.I):
        direction = ("Recall their words. If they only asked or wondered, explicitly say "
                     "they asked about it and left it open. Only a statement can support "
                     "saying they told you it happened. Leave your own reading out.")
    elif re.search(r"\b(?:guessing|wonder if|bet|suspect|maybe|prediction|predict|"
                 r"my (?:guess|theory|hunch))\b", text, re.I):
        direction = ("They're speculating. Name the clue they gave and offer your own "
                     "tentative impression of that detail. Stick to its stated properties. "
                     "Leave out hypothetical events, unseen objects and confirmation.")
    elif "Aiko previously proposed" in block and re.search(
        r"\b(?:theor\w*|guess|idea|reading|interpretation|hunch|mind|wrong)\b", text, re.I,
    ):
        direction = ("Recall your idea as a hunch. For a simple question about it, "
                     "give the hunch alone, with no defense or retraction. "
                     "Only revise it if they give actual contrary evidence. If so, explain "
                     "which premise fails and leave the alternative open.")
    elif (not image and (report := parse(text))
          and not re.search(r"[.!?]\s+\w|\s+and\s+|,\s+(?:but|when)\b", text, re.I)):
        finished = report.position == "finished"
        moment = ("They finished watching. You can invite their impressions."
                  if finished else "Wish them a good time with it in a few words.")
        direction = ("Only the viewer has the screen. You're here in text chat and "
                     "can't watch along. " + moment + " Speak directly to them as 'you'. "
                     "Skip congratulations, episode numbers and progress commentary.")
    if image:
        direction += (" Your visual evidence is one supplied still. React only to visible "
                      "details. Timing, sound and what happens outside the frame remain open.")
    else:
        direction += (" You're hearing about this secondhand. No claims of seeing it, "
                  "shared viewing history, extra events or earlier episode numbers. "
                      "One brief sentence only.")
        if not finished:
            direction += " No follow-up question."
    reply = _literal_answer(block, text)
    if not reply:
        # A familiar title alone can cue the model to supply later plot facts.
        # Keep names in storage and identity answers, out of scene interpretation.
        if block.title and not re.search(
            r"\b(?:title|called|name of|which (?:show|series|anime)|what (?:show|series|anime))\b",
            text, re.I,
        ):
            name = re.compile(r"(?<!\w)" + re.escape(block.title) + r"(?!\w)", re.I)
            block = name.sub("the show", block)
            text = name.sub("the show", text)
        text += "\n\n[Reply guidance: " + direction + "]"
    user = estimate_tokens(text) + _MESSAGE_OVERHEAD
    scoped = block + ("\n\n" + image if image else "")
    system = persona + "\n\n" + scoped
    if estimate_tokens(system) + user + _MESSAGE_OVERHEAD > budget:
        system = scoped
    if estimate_tokens(system) + user + _MESSAGE_OVERHEAD > budget:
        system = "Ask for a shorter question."
        text = reply = "Could you shorten that a little?"
        user = estimate_tokens(text) + _MESSAGE_OVERHEAD
    tokens = estimate_tokens(system) + _MESSAGE_OVERHEAD
    return ([{"role": "system", "content": system}, {"role": "user", "content": text}],
            PromptTelemetry(context_window=context_window, budget_tokens=budget,
                            system_tokens=tokens, user_tokens=user, system_prompt=system,
                            prompt_tokens_estimate=tokens + user, decision_reply=reply,
                            block_chars={"media_context_block": len(block),
                                         "seen_image_block": len(image)},
                            practical_reply_kind="episode_discussion"))
