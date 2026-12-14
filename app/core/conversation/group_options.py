"""Intersect explicitly offered choices for the people included in a group decision."""
from dataclasses import dataclass, field
from itertools import islice
import re

from app.core.conversation.practical_answer import PracticalAnswer


_WEEK = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
_DAYS = {form.lower(): day for day in _WEEK for form in (day, day[:3])}
_GUIDE = (
    "Check each option against every person included in the question. Separate confirmed "
    "availability from an offered change. Pairwise overlap alone does not give the whole "
    "group an option. Name a condition only if that person's answer could change a shared "
    "choice. A change to that condition can change the plan without settling anyone's "
    "availability. Report other confirmed choices independently."
)
COUNTED_GUIDE = (
    "Check the reported availability of each participant for the day in question. "
    "Only count the people mentioned, including the speaker where applicable. A tentative "
    "answer leaves the whole group unconfirmed. Name who still needs to confirm, if anyone. "
    "Answer briefly without including yourself or claiming any arrangements were made."
)
UPDATE_GUIDE = (
    "A condition behind someone's offer has changed. You can react to that news alone, "
    "hope the plan works out, let it rest, or ask about the person if a question would help. "
    "Choose what comes naturally here. Leave the person's answer open even if the obstacle "
    "went away. Avoid repeating a recent question or opening. No new schedule, claims about "
    "other people, or invented alternatives."
)
SEPARATE_NEWS = (
    "The new report names a different subject from the condition on the earlier offer. "
    "React briefly to this news on its own. Leave the unrelated plan and people's "
    "availability out of it."
)
_CONDITION = re.compile(
    r"(?P<option>.+?) (?:only if|if|provided(?: that)?|as long as) (?P<reason>[\w '’-]{3,100})")
_COMPOUND = re.compile(r"\b(?:and|or|but|unless|except|if|otherwise|instead|provided|"
                       r"as long as|then|only)\b", re.I)
_PERSONAL = re.compile(r"\b(?:I|me|my|we|us|our|you|your)\b", re.I)
_NAME = r"[A-Z][a-zA-Z'-]{0,30}"
_LIST = re.compile(rf"({_NAME})(?: (can (?:only )?(?:rehearse|do|meet|come|watch)|is available|"
                   rf"am available)(?: on)? |:\s*)(.+)")
_CHANGE = re.compile(
    rf"({_NAME}) (might (?:be able to )?(?:switch to|do|watch)|can switch to|"
    r"confirmed(?: (?:she|he|they|I) can (?:do|watch|meet))?|can also (?:do|watch)|"
    r"can no longer (?:do|watch)|can't (?:do|watch|make)|(?:am|is) unsure about) (.+)"
)
_MAYBE = re.compile(rf"(.+?) is (?:only |just )?a maybe for ({_NAME}|me)(?: now)?")
_UNSURE = re.compile(rf"(?:(I)(?:'m| am) not|({_NAME}) (?:isn't|is not)) sure about "
                     r"(.+?)(?: anymore| now)?")
_AFTER_ALL = re.compile(rf"({_NAME}) (can|can't) (do|make|watch) (.+) after all")
_PREFERENCE = re.compile(
    rf"(?:Actually, )?(?P<who>{_NAME})(?: now)?"
    r"(?:(?: prefers?|(?: would|'d) prefer|(?: would|'d) rather (?P<activity>do|watch)) "
    r"(?P<option>.+?)|"
    r" (?:has|have) no preference)(?: now| instead| after all)?"
)
_COUNT = re.compile(r"(?:all |the )?(two|three|four|five|six) of (us|them)", re.I)
_ASK = re.compile(
    r"(?:we all overlap with someone, so )?which (nights?|days?|films?|movies?) "
    r"(?:works? for (?:just )?([^?.!]+)|should (?:we|I) (?:book|pick|choose))\?", re.I,
)


@dataclass
class Pending:
    reason: str = ""
    update: str = ""


@dataclass
class Choices:
    name: str
    confirmed: set[str] = field(default_factory=set)
    # A pending option may have a stated condition or just need confirmation.
    possible: dict[str, Pending] = field(default_factory=dict)
    preferred: str = ""


# Match the subject AND the property at issue. A room being open doesn't
# establish availability, and a service being cancelled says nothing about
# whether the person who mentioned it has another way to attend.
_SUBJECT = r"((?:the|my|our|his|her|their|[\w'-]+'s) [\w-]+(?: [\w-]+){0,3})"
_STATE = r"(?:is|are|was|were)(?: not|n't)? "
_CHANGES = tuple(
    (re.compile(_SUBJECT + " " + need, re.I), re.compile(_SUBJECT + " " + report, re.I))
    for need, report in (
        (r"runs?", rf"(?:{_STATE}running|(?:{_STATE}|got |has been |have been )cancell?ed|"
                   r"won't run|didn't run)(?: again| after all)?"),
        (r"works?", rf"(?:{_STATE}working(?: now| again)?|stopped working|doesn't work|"
                    r"don't work|works? again)"),
        (r"(?:is|are) available", rf"{_STATE}(?:no longer )?(?:un)?available(?: again)?"),
        (r"(?:is|are) open", rf"{_STATE}(?:open|closed)(?: again)?"),
    )
)


def _report(statement):
    for need, pattern in _CHANGES:
        if match := pattern.fullmatch(statement):
            return need, match[1].casefold()
    return None


def _apply_report(statement, people):
    report = _report(statement)
    if not report:
        return None
    need, subject = report
    matches = [(person, option) for person in people.values()
               for option, pending in person.possible.items()
               if (match := need.fullmatch(pending.reason)) and match[1].casefold() == subject]
    if len(matches) != 1:
        return None
    person, option = matches[0]
    person.possible[option].update = statement
    return person, option


def _options(raw, films):
    if films and '"' in raw:
        # Delimiters inside a quoted film title belong to the title.
        title = r'"([\w][\w ,:!?&’\'-]{0,79})"'
        if not re.fullmatch(rf"{title}(?:(?:,\s*(?:(?:or|and)\s+)?| (?:or|and) ){title})*", raw):
            return []
        return re.findall(title, raw)
    if films and re.search(r"(?<!,)\s+and\s+", raw, re.I):
        return []
    words = re.split(r",\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+", raw)
    if not films:
        return [_DAYS[w.lower()] for w in words] if all(w.lower() in _DAYS for w in words) else []
    # Bare titles only. A qualifier or another action belongs with the model.
    title = r"[A-Z][\w'-]*(?: (?:[A-Z][\w'-]*|of|the|in|on|at|to)){0,5}"
    if not all(re.fullmatch(title, w) and w.lower() not in _DAYS for w in words):
        return []
    return words


def _record(statement, people, labels, films, *, counted):
    if preference := _PREFERENCE.fullmatch(statement):
        person = people.get(preference["who"].casefold())
        if person is None or (not films and preference["activity"] == "watch"):
            return False
        if preference["option"] is None:
            person.preferred = ""
            return True
        items = _options(preference["option"], films)
        if len(items) != 1:
            return False
        # A wish can't add a date, remove a condition or confirm a tentative offer.
        person.preferred = items[0].casefold()
        return True
    change = _CHANGE.fullmatch(statement)
    row = change or _LIST.fullmatch(statement)
    if not row:
        return _apply_report(statement, people) is not None
    who, verb, raw = row.groups()
    if who.lower() in {"they", "she", "he", "we", "you", "everyone", "someone"}:
        return False
    if verb and verb.startswith("confirmed ") and (who == "I") != verb.startswith("confirmed I "):
        return False
    activity = (verb or "").rpartition(" ")[2]
    if (films and activity in {"come", "meet", "rehearse"}) or (not films and activity == "watch"):
        return False
    exclusive = bool(verb and verb.startswith("can only "))
    if exclusive:
        raw = raw.removesuffix(" now")
    key = who.casefold()
    if verb in {"can come", "can meet", "can rehearse"} and re.match(
            r"(?:only if|if|provided|as long as) ", raw):
        # A dayless follow-up can qualify a single live offer. Never assign
        # the condition to a guessed day or introduce a new attendee.
        if key not in people:
            return False
        live = people[key].confirmed | people[key].possible.keys()
        if len(live) != 1:
            return False
        raw = labels[next(iter(live))] + " " + raw
    condition = _CONDITION.fullmatch(raw)
    if condition:
        # A trailing qualifier on a list may apply only to its final item.
        if (not verb or exclusive or (change and not verb.startswith("can also"))
                or _COMPOUND.search(condition["reason"])):
            return False
        raw = condition["option"]
    items = _options(raw, films)
    if not items or (condition and len(items) != 1):
        return False
    if change and key not in people:
        # A first report can fill a place in a counted group. The final
        # comparison checks the headcount and whether it includes the speaker.
        # A withdrawal or revision still needs a known participant.
        if not counted or verb not in ("might do", "might watch", "confirmed"):
            return False
    if key in people and not (change or exclusive or condition):
        return False
    person = people.setdefault(key, Choices("you" if key == "i" else who))
    options = {i.casefold() for i in items}
    labels.update((i.casefold(), i) for i in items)
    if condition:
        option = items[0].casefold()
        prior = person.possible.get(option)
        if prior and prior.reason and prior.reason != condition["reason"]:
            return False  # It isn't clear whether the new requirement replaces the old one.
        person.confirmed.discard(option)
        if not prior or not prior.reason:
            person.possible[option] = Pending(condition["reason"])
    elif exclusive:
        person.confirmed = options
        person.possible.clear()
        if person.preferred not in options:
            person.preferred = ""
    elif change and verb.startswith(("might", "is unsure", "am unsure", "can switch")):
        # A weaker report about the same choice replaces the old certainty.
        # Offering to switch doesn't revoke an existing commitment.
        if not verb.endswith("switch to"):
            person.confirmed.difference_update(options)
        for option in options - person.confirmed:
            person.possible.setdefault(option, Pending())
    else:
        for option in options:
            person.possible.pop(option, None)
        if change and verb.startswith(("can no longer", "can't")):
            person.confirmed.difference_update(options)
            if person.preferred in options:
                person.preferred = ""
        else:
            person.confirmed.update(options)
    return True


def _and(items):
    if len(items) < 3:
        return " and ".join(items)
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _pending(label, option, group):
    needed = [p for p in group if option in p.possible]
    unknown = [p.name for p in needed if not p.possible[option].reason]
    if len(unknown) == len(needed):
        return f"{label} could work with confirmation from {_and(unknown)}."
    lines = []
    for person in needed:
        pending = person.possible[option]
        reason = pending.reason
        if not reason:
            continue
        if pending.update:
            news = pending.update
            if news.lower().startswith("my "):
                news = "Your " + news[3:]
            elif news.lower().startswith("our "):
                news = f'You said “{news}”'
            lines.append(f"{news}. I'd check whether {label} still works for {person.name}.")
            continue
        if reason.startswith("my ") and not _PERSONAL.search(reason[3:]):
            reason = "your " + reason[3:]
        elif _PERSONAL.search(reason):
            lines.append(f'For {person.name}, {label} is conditional on “{reason}”.')
            continue
        lines.append(f"For {person.name}, {label} depends on whether {reason}.")
    if unknown:
        lines.append(f"We'd also need confirmation from {_and(unknown)}.")
    return " ".join(lines)


def _compare(people, labels, scope, films):
    group = list(people.values())
    if scope and re.search(r"\bus\b", scope, re.I) and "i" not in people:
        return "I have the others' options. What works for you?"
    count = _COUNT.fullmatch(scope or "")
    if count:
        size = ("two", "three", "four", "five", "six").index(count[1].lower()) + 2
        if size != len(group) or (count[2].lower() == "us") != ("i" in people):
            return ""
    elif scope and scope.casefold() in {"both of them", "both of us"}:
        if len(group) != 2 or ("us" in scope.casefold()) != ("i" in people):
            return ""
    elif scope and scope.casefold() not in {"everyone", "us all", "all of us", "the whole group"}:
        excepted = re.fullmatch(r"(?:everyone|all of us|the whole group) "
                                r"(?:except|apart from) (.+)", scope, re.I)
        names = re.split(r",\s*(?:and\s+)?|\s+and\s+", excepted[1] if excepted else scope)
        if not all(re.fullmatch(_NAME, n) or n.lower() == "me" for n in names):
            return ""
        keys = ["i" if n.lower() == "me" else n.casefold() for n in names]
        missing = [("you" if k == "i" else n) for k, n in zip(keys, names, strict=True)
                   if k not in people]
        if missing:
            if excepted:
                return (f"I don't see {_and(missing)} in the group you listed. "
                        "Who should I leave out?")
            return f"I'd need the options for {_and(missing)} to answer for that group."
        if excepted:
            group = [p for k, p in people.items() if k not in keys]
            if not group:
                return "That leaves nobody from the group you listed."
        else:
            group = [people[k] for k in dict.fromkeys(keys)]
    confirmed = set.intersection(*(p.confirmed for p in group))
    possible = set.intersection(*(p.confirmed | p.possible.keys() for p in group)) - confirmed
    order = list(labels) if films else [day.lower() for day in _WEEK]
    result = []
    if confirmed:
        choices = [labels[o] for o in order if o in confirmed]
        verb = "works" if len(choices) == 1 else "work"
        result.append(f"{_and(choices)} {verb} for {_and([p.name for p in group])}.")
        if len(confirmed) > 1:
            for person in group:
                if person.preferred in confirmed:
                    voice = "You prefer" if person.name == "you" else f"{person.name} prefers"
                    result.append(f"{voice} {labels[person.preferred]}.")
    else:
        what = "film" if films else "day"
        result.append(f"There's no confirmed {what} in common for {_and([p.name for p in group])}.")
    for o in order:
        if o in possible:
            result.append(_pending(labels[o], o, group))
    return " ".join(result)


def _normalize(statement):
    offer = re.fullmatch(
        rf"({_NAME}) (might manage|just confirmed) (\w+)( but isn't sure)?", statement)
    if offer and offer[3].lower() in _DAYS:
        if offer[2] == "might manage":
            return f"{offer[1]} might do {offer[3]}"
        if not offer[4]:
            return f"{offer[1]} confirmed {offer[3]}"
    if free := re.fullmatch(
            rf"({_NAME}) (might be|is|am) free (?:on )?(\w+)(?: after all)?", statement):
        who, status, day = free.groups()
        if day.lower() in _DAYS and (status == "might be" or (who == "I") == (status == "am")):
            verb = "might do" if status == "might be" else "can also do"
            return f"{who} {verb} {day}"
    if maybe := _MAYBE.fullmatch(statement):
        who = "I" if maybe[2] == "me" else maybe[2]
        return f"{who} {'am' if who == 'I' else 'is'} unsure about {maybe[1]}"
    if unsure := _UNSURE.fullmatch(statement):
        who = "I am" if unsure[1] else f"{unsure[2]} is"
        return f"{who} unsure about {unsure[3]}"
    if update := _AFTER_ALL.fullmatch(statement):
        action = "do" if update[3] == "make" else update[3]
        verb = "can also" if update[2] == "can" else "can't"
        return f"{update[1]} {verb} {action} {update[4]}"
    return re.sub(rf"^({_NAME}) can (do|watch) (.+) too$", r"\1 can also \2 \3", statement)


def _clauses(text):
    return [_normalize(c.strip().rstrip(".!"))
            for c in re.split(r"(?<=[.!?])\s+|[;\n]+", text.strip()) if c.strip()]


def _question(question):
    if question.lower().startswith("what works for ") and question.endswith("?"):
        scope = question[len("what works for "):-1]
        if _COUNT.fullmatch(scope):
            return False, scope
    if ask := _ASK.fullmatch(question):
        return ask[1].lower().startswith(("film", "movie")), ask[2]
    if re.fullmatch(r"When can we all (?:meet|rehearse)\?", question, re.I):
        return False, "all of us"
    if re.fullmatch(r"What can we all watch\?", question, re.I):
        return True, "all of us"
    return None


def _roster(offers):
    names = {row[1] for row in offers}
    restricted = all((row[2] or "").startswith("can only ") or _CONDITION.fullmatch(row[3])
                     for row in offers)
    return names, restricted


# Keep the model's expressive wording, but never let a second clause turn a
# change of circumstances into a claim about someone's decision.
_FEELING = re.compile(
    r"(?:(?:ugh|oh(?: no| good)?|oof|ouch|aw+|ah|wow|phew|yay|yikes|finally)[,!. ]+)?"
    r"(?:(?:that(?:'s| is| sounds)|how|what|such) )?"
    r"(?:(?:a|so|really|such a|a real|a huge|pretty|very) )?"
    r"(?:annoying|frustrating|rough|shame|bummer|pain|letdown|disappointing|"
    r"relief|great news|good news|wonderful|lovely|great|nice|fantastic|too bad|"
    r"tough|finally|phew|yay|oh no)[.!]*", re.I)


def _opening(text):
    words = re.findall(r"[\w']+", text.lower().replace("’", "'"))
    return words[:1] if words and words[0] in {"ugh", "oof", "oh", "ah"} else words[:2]


def _recent_openings(recent):
    return [_opening(part) for s in recent for part in re.split(r"(?<=[.!?])\s+", s)]


def feeling_line(result, recent):
    line = result.get("reply")
    if not isinstance(line, str) or len(line) > 64:
        return ""
    line = line.strip().replace("’", "'")
    if not _FEELING.fullmatch(line) or _opening(line) in _recent_openings(recent):
        return ""
    return line[0].upper() + line[1:] + ("" if line.endswith((".", "!")) else ".")


@dataclass(frozen=True)
class PlanUpdate:
    person: str
    option: str

    def respond(self, result, recent):
        """The model chooses the conversational move. Only the offer supplies facts."""
        who, label = self.person, self.option
        reaction = result.get("reaction")
        openings = _recent_openings(recent)
        lead = feeling_line(result, recent)
        if lead and reaction in ("sympathy", "relief"):
            return lead
        ask = (f"Does {label} still work for you?" if who == "you"
               else f"Has {who} said anything about {label} since then?")
        lines = {
            "sympathy": ("Oh, what a pain.", "Ugh, that's frustrating."),
            "relief": ("Oh, good! That's one less snag.", "That's a relief."),
            "hope": (f"I hope {label} still works out for {who}.", f"Fingers crossed for {label}."),
            "ask": (ask,),
            "wait": (f"I'd leave {label} open for now.", f"Let's see how {label} pans out."),
        }
        for move in (reaction, "hope", "wait"):
            if not isinstance(move, str) or move not in lines:
                continue
            if lead and _opening(lines[move][0]) in openings:
                return lead
            if move == "ask" and any("?" in s for s in recent):
                if lead:
                    return lead
                continue
            for line in lines[move]:
                if _opening(line) not in openings:
                    return f"{lead} {line}" if lead else line
        return lines["wait"][-1]


def check_group_options(text, recent_users=()):
    result = read_group(text, recent_users)
    return PracticalAnswer(UPDATE_GUIDE) if isinstance(result, PlanUpdate) else result


def read_group(text, recent_users=()) -> PracticalAnswer | PlanUpdate:
    if not text:
        return PracticalAnswer()
    update_only = "?" not in text
    if update_only and not _report(text.strip().rstrip(".!").replace("’", "'")):
        return PracticalAnswer()
    clauses = _clauses(text.replace("’", "'"))
    if not clauses:
        return PracticalAnswer()
    question = "" if update_only else clauses.pop()
    request = (None, None) if update_only else _question(question)
    if request is None:
        # Informal accounts can establish the question without supplying
        # complete option lists. Keep the whole account for the ordinary reply.
        if (re.fullmatch(r"(?:can|could) (?:I|we) count on " + _COUNT.pattern
                         + r" (?:for|on) (?:" + "|".join(_WEEK) + r")\?", question, re.I)
                and re.search(r"\b(?:might|maybe|sure|free|available|confirmed|yes)\b",
                              " ".join(clauses), re.I)):
            return PracticalAnswer(COUNTED_GUIDE)
        return PracticalAnswer()
    films, scope = request
    # Several people can be introduced in one turn and the rest in another.
    # Keep contiguous offers and updates together, including unparsed clauses.
    borrowed = False
    roster, restrictions = _roster([row for c in clauses if (row := _LIST.fullmatch(c))])
    for depth, prior in enumerate(islice(recent_users, 5), 1):
        earlier = _clauses(prior.replace("’", "'"))
        if earlier and (prior_request := _question(earlier[-1])):
            if films is not None and prior_request[0] != films:
                break
            films = prior_request[0]
            earlier.pop()
        if not earlier:
            continue
        if not any(_LIST.fullmatch(c) or _CHANGE.fullmatch(c) or _PREFERENCE.fullmatch(c)
                   or _report(c) for c in earlier):
            break
        offers = [row for c in earlier if (row := _LIST.fullmatch(c))]
        if films is None and offers:
            films = any((row[2] or "").endswith("watch") for row in offers)
        if offers and all(_options(row[3], not films) for row in offers):
            break  # A preceding film choice cannot add members to a rehearsal.
        prior_names, prior_restrictions = _roster(offers)
        if len(prior_names) >= 2:
            if len(roster) >= 2 and not (restrictions and roster <= prior_names):
                return PracticalAnswer("" if update_only else _GUIDE)  # Two competing rosters.
            roster, restrictions = prior_names, prior_restrictions
        borrowed = True
        clauses[:0] = earlier
        if depth == 5 and len(roster) < 2:
            return PracticalAnswer("" if update_only else _GUIDE)
    if not update_only and sum(bool(_LIST.fullmatch(c)) for c in clauses) < 2:
        return PracticalAnswer()
    counted = bool(_COUNT.fullmatch(scope or ""))
    people, labels = {}, {}
    reports = clauses[:-1] if update_only else clauses
    for index, statement in enumerate(reports):
        # A first withdrawal alone cannot add an attendee. A direct confirmation
        # of that same option immediately afterwards can introduce them.
        if counted and index + 1 < len(reports) and (change := _CHANGE.fullmatch(statement)):
            who, verb, option = change.groups()
            if (who.casefold() not in people and verb in {"can't do", "can't make"}
                    and option.lower() in _DAYS
                    and reports[index + 1] == f"{who} confirmed {option}"):
                continue
        if not _record(statement, people, labels, films, counted=counted):
            return PracticalAnswer() if borrowed or update_only else PracticalAnswer(_GUIDE)
    if update_only:
        affected = _apply_report(clauses[-1], people)
        if not affected:
            # A similar change to a different subject (e.g. two different
            # cancellations) isn't evidence that this group's plans changed.
            need, subject = _report(clauses[-1])
            subjects = [match[1].casefold() for person in people.values()
                        for item in person.possible.values()
                        if (match := need.fullmatch(item.reason))]
            if subjects and all(s.split()[-1] != subject.split()[-1] for s in subjects):
                return PracticalAnswer(SEPARATE_NEWS)
            return PracticalAnswer()
        person, option = affected
        return PlanUpdate(person.name, labels[option])
    if len(people) < 2:
        return PracticalAnswer()
    return PracticalAnswer(_GUIDE, _compare(people, labels, scope, films))
