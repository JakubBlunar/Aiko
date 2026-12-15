"""Trace the activity and the purpose of a shared routine through a change."""
import json
import re

from app.core.conversation.perspective_sources import evidence, near, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer


_QUESTION = re.compile(
    r"\b(?:did we (?:lose|give up|keep)|have we (?:lost|kept)|what (?:became of|happened "
    r"to)|do we still have|what(?:['’]s| is) left of)\s+(?:our|the old)\s+(?P<name>[^?!.]{1,80})",
    re.I)
_ROUTINE = re.compile(r"\b(?:routines?|rituals?|traditions?|things?|habit[s]?|calls?|walks?|"
                      r"game[s]?|weekly|daily|morning[s]?|evening[s]?|weekends?|"
                      r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b", re.I)
_BRIDGE = re.compile(r"\b(?:instead|became|used to|switched|replaced|stopped|"
                     r"now we|we now|these days|still get|reminds? me|same way|anymore)\b", re.I)
_MEANING = re.compile(r"\b(?:miss|meant|about|purpose|why|matter\w*|only|just|still|"
                      r"continu(?:e[ds]?|ing)|stopped|no longer|quit|gave up|"
                      r"rather|actually|guess|different|instead)\b", re.I)
_GENERIC = {"lose", "lost", "routine", "ritual", "tradition", "habit", "because", "each", "used",
            "instead", "stopped", "weekly", "really", "every", "exchange", "started"}

_CONSIDERING = re.compile(r"\b(?:(?:i|we) (?:could|might|am considering|"
                          r"are considering)|(?:i['’]m|we['’]re) (?:considering|thinking of|"
                          r"thinking about)|should (?:i|we))\b", re.I)
_SAVING = re.compile(r"\b(?:sav(?:e|es|ing) (?:me |us )?(?:some |a lot of |an? |\d+ |"
                     r"[a-z]+ )?(?:time|hours?|minutes?|effort|money)|quicker|faster|easier|"
                     r"cheaper)\b", re.I)
_VALUE = re.compile(r"\b(?:only (?:time|chance)|(?:is|are|was) (?:usually |often )?"
                    r"(?:when|how)|gives? (?:me|us) (?:time|a chance)|"
                    r"means? (?:i|we) (?:get to|can)|i (?:love|enjoy|value|treasure) "
                    r"(?:the time|the chance|getting to))\b", re.I)
_DAY = re.compile(r"\b(mon|tues|wednes|thurs|fri|satur|sun)days?\b", re.I)
_CHANGED = re.compile(r"\b(?:instead|no longer|anymore|used to|we (?:now|switched)|"
                      r"we['’]ve started|we have started)\b", re.I)
_INCIDENTAL = {"hour", "minute", "time", "save", "saving", "effort", "money", "might",
               "would", "easier", "faster", "quicker", "cheaper", "considering", "thinking",
               "usually", "week", "next", "just", "chance", "only", "delivered", "online", "home"}
_CHANGE_VIEW = re.compile(
    r"(?:^|(?<=[.!])\s+)(?:what do you (?:think|make) (?:of|about)|how do you feel about) "
    r"(?:the|my|our) (?:new|changed|later|earlier) (?P<subject>[\w -]{1,60})\?\s*$", re.I)
_ARRANGEMENT = re.compile(r"\b(?:timetable|schedule|rota|shift|hour|commute|route|routine|"
                          r"arrangement|job|move|lease|contract|membership)s?\b", re.I)
_RITUAL_STATUS = re.compile(
    r"\b(?:(?:might|may|could|will) (?:not )?)?(?:no more|no longer|end(?:s|ed)?|stopped|"
    r"still|moves? to|moved to|continues?|anymore)\b", re.I)
_PERSONAL_VALUE = re.compile(
    r"(?:^|[.!?]\s+)I(?: (?:really |always |still |used to |no longer |don['’]t )?"
    r"(?:lov(?:e|ed)|lik(?:e|ed)|enjoy(?:ed)?|miss(?:ed)?|look(?:ed)? forward to)|"
    r"(?:['’]m| am| was) looking forward to)\b", re.I)
RITUAL_VIEW_GUIDANCE = (
    "They asked how you feel about a change in their routine. Respond to what it gives "
    "them. Consider the fate of the activity mentioned in their update. If you enjoyed "
    "hearing their accounts, decide whether you want to mention that. An activity that "
    "moved can still be enjoyed. Keep a definite change settled and a possible one open. "
    "Keep the gain at the scope they gave it. An estimate is a possibility. A lower "
    "cost differs from an actual payment back. Count spending only if reported. "
    "An activity ending tells you nothing about available time. "
    "Whether another activity fits and whether "
    "they plan to do it are separate facts the speaker can supply. "
    "Each dated remark belongs to its speaker. Let them tell "
    "you how they feel about the change. Speak briefly in your own voice."
)

SHORTCUT_GUIDANCE = (
    "They are considering a shortcut. Their earlier words describe something they value about "
    "the activity. Would the shortcut affect that part? Whether it continues is unknown. "
    "If you're curious, ask one short question and give them room to answer. You can also "
    "simply acknowledge the saving. Let them decide which part matters to them."
)
SHORTCUT_VIEW = (
    "They asked what you think about a possible shortcut. You may consider the saving alone, "
    "or bring up a competing benefit they personally described if it matters to this decision. "
    "The change is still a proposal. Judge whether the benefit adds anything on this occasion."
)
_TRADEOFF = "Earlier value and proposed saving: "


def _shortcut_view(saving, value="", row=None):
    kind = saving.group().casefold()
    benefit = ("money" if "money" in kind or kind == "cheaper" else
               "effort" if "effort" in kind or kind == "easier" else "time")
    context = json.dumps([value, benefit], ensure_ascii=False)
    if not value:
        return PracticalAnswer(SHORTCUT_VIEW, f"I can see the appeal if it saves you {benefit}.")
    return PracticalAnswer(SHORTCUT_VIEW + "\n" + evidence([row]) + "\n" + _TRADEOFF + context)


def shortcut_view_reply(result, context):
    try:
        (value, saving), _ = json.JSONDecoder().raw_decode(context.split(_TRADEOFF, 1)[1])
    except (ValueError, IndexError, TypeError):
        return ""
    if saving not in ("time", "effort", "money") or not isinstance(value, str):
        return ""
    if result.get("focus") == "tradeoff" and value:
        sentence = value if value.endswith((".", "!", "?")) else value + "."
        return f'You said, “{sentence}” Would the change still leave room for that?'
    return f"I can see the appeal if it saves you {saving}."
ROUTINE_UPDATE_GUIDANCE = (
    "They described a new arrangement. If it preserves what mattered about the old routine, "
    "let the old concern go. Respond to how they spend that time now in your own words. "
    "The earlier activity's schedule belongs to that activity. Leave the new arrangement's "
    "day, frequency, and their decision about the shortcut open unless they supplied them."
)


def _activity_words(text):
    # Bring the errand and its place into the same vocabulary at retrieval time.
    text = re.sub(r"\b(?:groceries|grocery(?: (?:store|shop))?|supermarket|"
                  r"(?:the|our) (?:local )?shop)\b", "groceries", text, flags=re.I)
    return terms(_DAY.sub("", text)) - _INCIDENTAL


_LOSS = re.compile(
    r"(?P<saving>[^.!?]{1,120})[.!] (?P<effect>[^.!?]{1,120})[.!] "
    r"What would I (?:lose|give up) by (?:switching|changing|doing that)\?", re.I)
_FAVORITE = re.compile(
    r"(?:The best part of|My favou?rite (?:part|thing) about) "
    r"(?P<activity>[\w '’-]{2,70}) is (?P<value>[\w '’-]{2,120})[.!]?")
_COMPANION = re.compile(r"\bwith ([A-Z][a-z]+)\b")


def _value_actions(value):
    """Keep the activity with its object, separate from the companion and schedule."""
    before, _, after = _COMPANION.split(value, maxsplit=1)
    actions = [before.strip()]
    if extra := re.match(r"\s+(?:while|when) we (.+)", after, re.I):
        actions.append(extra[1].strip())
    return actions


def _does_action(action, text):
    # Compare contiguous phrases. A shared noun, or the verb with a different
    # object, cannot establish that the valued part will continue.
    verb, _, rest = action.casefold().partition(" ")
    if not verb:
        return False
    variants = {verb}
    if verb.endswith("ing") and len(verb) > 4:
        base = verb[:-3]
        variants.update((base, base + "e"))
        if len(base) >= 3 and base[-1] == base[-2]:
            variants.add(base[:-1])
    tail = " " + rest if rest and rest not in {"it", "it up"} else ""
    return any(re.search(rf"\b{re.escape(form + tail)}\b", text, re.I) for form in variants)


def _possible_loss(saving, effect, rows):
    """Compare the proposed change with the user's own account of what mattered."""
    candidates = {}
    changed = []
    named = set()
    proposal = _activity_words(saving + " " + effect)
    for row in reversed(rows):
        if row["role"] != "user":
            continue
        content = row["content"].strip()
        if _CHANGED.search(content):
            changed.append((content, _activity_words(content)))
            continue
        source = _FAVORITE.fullmatch(content)
        if not source or len(people := _COMPANION.findall(source["value"])) != 1:
            continue
        name = people[0]
        activity = source["activity"]
        routine = _activity_words(activity)
        actions = _value_actions(source["value"])
        if routine and routine <= proposal:
            named.add(content)
        if not (re.search(rf"\b{re.escape(name)}\b", effect) or
                re.search(rf"\b{re.escape(activity)}\b", effect, re.I)):
            continue
        if any((routine and routine <= words) or
               (name in _COMPANION.findall(update) and
                any(_does_action(action, update) or
                    _does_action(action.partition(" ")[0] + " with " + name, update)
                    for action in actions))
               for update, words in changed):
            continue
        candidates[content] = (name, activity, actions)
    if named:
        candidates = {key: value for key, value in candidates.items() if key in named}
    if len(candidates) != 1:
        return "Which part of the old routine would you miss?"
    quote, (name, activity, actions) = candidates.popitem()
    context = f'You said, “{quote}”'
    if re.search(r"\b(?:if|unless|but|maybe|except|might|could|sometimes|not|without|"
                 r"alone|instead|no longer|rather than|different)\b|n['’]t\b", effect, re.I):
        return f"{context} Would that part still fit?"
    partner = re.escape(name)
    if re.fullmatch(rf"I only (?:see|meet) {partner} (?:at|during|on) [\w -]+", effect):
        return f"{context} If the switch means missing that time with {name}, that's the cost."
    if re.fullmatch(rf"I(?:'d|’d| would) stop (?:visiting|going to) {re.escape(activity)}",
                    effect, re.I):
        return f"{context} You'd lose that occasion with {name}."
    preserved = re.fullmatch(
        rf"(?:{partner} and I would|I(?:'d|’d| would)) still (.+)", effect)
    if preserved and re.search(rf"(?:^{partner} and I\b|\bwith {partner}\b)", effect):
        if (re.search(r"\b(?:stop|quit|avoid|miss|skip|give up|and|or)\b", preserved[1], re.I)
                or any(person != name for person in _COMPANION.findall(preserved[1]))):
            return f"{context} Would that part still fit?"
        if all(_does_action(action, preserved[1]) for action in actions):
            return f"{context} Your plan still leaves room for that time with {name}."
        if len(actions) > 1 and _does_action(actions[1], preserved[1]):
            return (f"{context} Your plan still leaves room for some of that time with {name}. "
                    "Would the rest still fit?")
    return f"{context} Would that part still fit?"


def check_shortcut(text, previous, db, owner, key, current_id):
    """Offer a remembered benefit only when the proposed shortcut touches its activity."""
    if (text and (loss := _LOSS.fullmatch(text.strip())) and _SAVING.search(loss["saving"])
            and re.search(r"\b(?:I|we|my|our)\b", loss["effect"], re.I)):
        rows = remarks(db, owner, key, current_id)
        return PracticalAnswer(SHORTCUT_GUIDANCE,
                               _possible_loss(loss["saving"], loss["effect"], rows))
    invites_view = text.count("?") == 1 and re.search(
        r"[.!]\s*(?:what do you think|what['’]s your take|any thoughts)\?\s*$", text, re.I)
    if "?" in text and not (invites_view or re.search(r"\bshould (?:i|we)\b", text, re.I)):
        return PracticalAnswer()
    proposal = _CONSIDERING.search(text)
    if (not proposal and _CONSIDERING.search(previous) and _SAVING.search(previous)
            and _CHANGED.search(text) and re.search(r"\b(?:we|i|my|our)\b", text, re.I)):
        return PracticalAnswer(ROUTINE_UPDATE_GUIDANCE)
    saving = _SAVING.search(text)
    if not proposal or not saving:
        return PracticalAnswer()
    if _CHANGED.search(text) and re.search(r"\b(?:already|started|switched|no longer)\b",
                                           text, re.I):
        return PracticalAnswer()
    # A separate practical question or a decision they've already made takes precedence.
    if re.search(r"\b(?:how (?:do|can)|what time|already (?:did|ordered|decided))\b", text, re.I):
        return PracticalAnswer()
    activity = _activity_words(re.split(r"[.!?;]", text[proposal.end():], maxsplit=1)[0])
    if not activity:
        return PracticalAnswer()
    days = set(_DAY.findall(text.casefold()))
    changed_activities = set()
    rows = remarks(db, owner, key, current_id)
    for i in range(len(rows) - 1, -1, -1):
        row = rows[i]
        if row["role"] != "user":
            continue
        content = row["content"]
        if _CHANGED.search(content):
            change = _activity_words(content)
            # An elliptical replacement can answer a question naming the routine.
            if (i and rows[i - 1]["role"] == "assistant" and near(rows[i - 1], row)
                    and rows[i - 1]["content"].rstrip().endswith("?")):
                change |= _activity_words(rows[i - 1]["content"])
            changed_activities.update(change)
            continue
        for clause in re.split(r"[.!?;](?!\s*(?:that['’]s|it['’]s|that is|it is|"
                               r"i (?:love|enjoy|value|treasure) (?:the time|the chance|"
                               r"getting to))\b)|"
                               r"\bbut\b|,\s*and\s+", content, flags=re.I):
            value = _VALUE.search(clause)
            if not value or not re.search(r"\b(?:i|my|our|we|me|us)\b", clause, re.I):
                continue
            routine = _activity_words(clause[:value.start()])
            if not activity & routine:
                continue
            occasion = set(_DAY.findall(clause.casefold()))
            if days and occasion - days:
                continue
            if changed_activities & routine:
                return PracticalAnswer()
            explicit = next((s.strip() for s in re.split(r"(?<=[.!?])\s+", clause)
                             if _PERSONAL_VALUE.match(s.strip())), "")
            if invites_view and explicit:
                return _shortcut_view(saving, explicit, row)
            return PracticalAnswer(SHORTCUT_GUIDANCE + "\n" + evidence([row]) +
                                   "\nThe earlier words identify who spent that time together. "
                                   "If you mention the benefit, use those participants and "
                                   "their description. Leave their mode of travel open.")
    if (invites_view and len(re.split(r"(?<=[.!?])\s+", text.strip())) == 2
            and not re.search(r"\b(?:but|although|unless|also|except|or|not|despite|"
                              r"instead|without|worried|risk)\b", text, re.I)):
        return _shortcut_view(saving)
    return PracticalAnswer()


def routine_change_report(text, previous):
    """Pair an invited view with the speaker's own update about the named change."""
    ask = _CHANGE_VIEW.search(text)
    if not ask or not _ARRANGEMENT.search(ask["subject"]) or text.count("?") != 1:
        return "", set()
    update = text[:ask.start()].strip()
    subject = terms(ask["subject"])
    if subject and subject <= terms(update):
        return update, subject
    if subject and subject <= terms(previous) and _RITUAL_STATUS.search(previous):
        # They may report the change and then add a detail just before asking
        # for a view. Keep both of their turns in order.
        return "\n".join(filter(None, (previous, update))), subject
    return "", set()


def ritual_status_clauses(update):
    """Keep the speaker's wording about continuing or losing a routine, including qualifiers."""
    return [part for part in re.split(r"(?<=[.!?;])\s+", update.strip())
            if _RITUAL_STATUS.search(part)]


def cites_ritual_status(quote, update):
    if not isinstance(quote, str) or not 3 <= len(quote.strip()) <= 300:
        return False
    # Keep a qualifier attached to the status it modifies. In "might end",
    # citing "end" alone loses the very distinction the speaker supplied.
    return any(cited.start() <= status.start() and status.end() <= cited.end()
               for cited in re.finditer(re.escape(quote.strip()), update)
               for status in _RITUAL_STATUS.finditer(update))


def _change_view(text, previous, db, owner, key, current_id):
    update, subject = routine_change_report(text, previous)
    if not update:
        return PracticalAnswer()
    # Match the activity whose fate was reported. A shared word about the new
    # schedule or its benefits is insufficient evidence of a valued ritual.
    activity = set()
    for clause in re.split(r"[.!?;]|,?\s+but\s+", update, flags=re.I):
        if _RITUAL_STATUS.search(clause):
            activity.update(terms(clause))
    activity -= subject | _INCIDENTAL | {
        "still", "mean", "more", "later", "happen", "before", "continue", "move", "end",
        "longer", "also", "though"}
    if not activity:
        return PracticalAnswer()
    valued = []
    for row in remarks(db, owner, key, current_id):
        own = re.sub(r'“[^”]*”|"[^"]*"', "", row["content"])
        if any(_PERSONAL_VALUE.match(clause.strip()) and activity & terms(clause)
               for clause in re.split(r"[.!?;]", own)):
            valued.append(row)
    if not valued:
        return PracticalAnswer()
    return PracticalAnswer(RITUAL_VIEW_GUIDANCE + "\n" + evidence(valued[-4:]))


_REPLACEMENT = re.compile(
    r"\b(?:now we|we now|switched to|became|replaced [^.!?;]{1,60}? with|"
    r"these days we)\s+([^.!?;]+)|\bwe ([^.!?;]{2,70}?) instead\b", re.I)
_DAY_ACTIVITY = re.compile(
    r"\bour ((?:mon|tues|wednes|thurs|fri|satur|sun)day) ([\w-]+)\b", re.I)


def _replacement_words(content):
    """Only carry forward the replacement, not incidental words about why things changed."""
    words = set()
    for match in _REPLACEMENT.finditer(content):
        words.update(terms(match[1] or match[2]))
    return words - _GENERIC - {"call", "trade", "send", "share", "swap", "start"}


def check_routine(text, previous, db, owner, key, current_id):
    match = _QUESTION.search(text)
    if not match or not _ROUTINE.search(match["name"]):
        return _change_view(text, previous, db, owner, key, current_id)
    names = terms(match["name"])
    anchors = names - _GENERIC or names
    if not anchors:
        anchors = terms(previous)
    rows = remarks(db, owner, key, current_id)
    day_only = len(anchors) == 1 and _DAY.fullmatch(next(iter(anchors)))
    # Require the requested activity as well as its day. The day by itself
    # can refer to several routines, even within a single conversation.
    named = [r for r in rows if anchors and anchors <= terms(r["content"])]
    if day_only:
        activities = {activity.casefold() for row in named
                      for day, activity in _DAY_ACTIVITY.findall(row["content"])
                      if day.casefold() in anchors and _ROUTINE.fullmatch(activity)}
        if len(activities) > 1:
            reply = "Which of our routines do you mean?"
            return PracticalAnswer(reply, reply)
    transitions = [r for r in named if _BRIDGE.search(r["content"])]
    # A replacement can later be discussed by its own name. Only extend the search
    # from a dated remark actually connecting the named routine to a change.
    bridges = {}
    for row in transitions[-3:]:
        words = _replacement_words(row["content"]) - anchors
        for word in words:
            bridges.setdefault(word, row["created_at"])
    selected = {r["message_id"]: r for r in [*named[:2], *transitions[-2:], *named[-3:]]}
    relevant = []
    for i, row in enumerate(rows):
        content = row["content"]
        linked = any(row["created_at"] >= bridges[w] for w in terms(content) & bridges.keys())
        neighbor = (i and rows[i - 1]["message_id"] in selected and near(rows[i - 1], row)
                    and rows[i - 1]["role"] != row["role"] and not _DAY.search(content))
        if (linked or neighbor) and _MEANING.search(content):
            relevant.append(row)
    selected.update((r["message_id"], r) for r in relevant[-4:])
    if not selected:
        reply = "Which part of that routine do you mean? I don't have enough here to trace it."
        return PracticalAnswer(reply, reply)
    ordered = sorted(selected.values(), key=lambda r: (r["created_at"], r["message_id"]))
    if not any(_BRIDGE.search(r["content"]) or re.search(
            r"\b(?:still|ended|continued|no longer|gave up|lost)\b", r["content"], re.I)
               for r in ordered):
        last = ordered[-1]
        speaker = "You" if last["role"] == "user" else "I"
        reply = (f'{speaker} described it this way: “{last["content"]}” '
                 "I don't have a later account of what happened to it.")
        return PracticalAnswer(reply, reply)
    guidance = (
        "Separate the change of activity from what mattered about it. Look for an actual "
        "later report that the meaningful part continued or stopped. If none says, say you "
        "can't tell whether that part survived. Don't guess even tentatively. "
        "Use the speakers' words for the activities and leave dates and feelings out. "
        "Speaker=user is the asker. Speaker=assistant is you. Respect each person's own "
        "account, including a later correction. Speak naturally and briefly.\n"
        + evidence(ordered))
    user = next((r for r in reversed(ordered) if r["role"] == "user"), None)
    aiko = next((r for r in reversed(ordered) if r["role"] == "assistant"), None)
    if (user and aiko and user["content"].lower().startswith("for me")
            and (_MEANING.search(aiko["content"]) or _BRIDGE.search(aiko["content"]))):
        reply = (f'I saw a connection: “{aiko["content"]}” You put it differently: '
                 f'“{user["content"]}”')
        return PracticalAnswer(guidance, reply)
    # A bare change of format does not establish what happened to the
    # activity inside it. Only use this shortcut for a simple report.
    if (user and transitions and user is ordered[-1] and text.count("?") == 1
            and not re.search(r"\b(?:also|explain|write|translate)\b", text, re.I)):
        report = user["content"].strip()
        if user is transitions[-1] and re.fullmatch(
                r"our [\w -]{2,60} (?:stopped|ended)[.!] (?:now we|we now) "
                r"[\w-]+ [\w-]+[.!]?", report, re.I):
            return PracticalAnswer(guidance, f'You said, “{report}” '
                                   "I can't tell from that alone what carried over.")
        if (user in relevant and user not in transitions and re.fullmatch(
                r"we (?:stopped|quit|continued|gave up) [\w ’'-]{2,145}[.!]?", report, re.I)):
            return PracticalAnswer(guidance, f'You told me what happened after the switch: '
                                   f'“{report}”')
    if user and transitions and re.search(r"\bi (?:still|miss)\b", user["content"], re.I):
        return PracticalAnswer(guidance, 'What sticks with me is how you described the change: '
                               f'“{user["content"]}”')
    if (user and transitions
            and re.search(r"\b(?:only|just|purely|solely)\b", user["content"], re.I)
            and re.search(r"\b(?:we stopped|no longer|we quit|gave up)\b", user["content"], re.I)):
        return PracticalAnswer(guidance, 'You explained what the new activity was for: '
                               f'“{user["content"]}”')
    return PracticalAnswer(guidance)
