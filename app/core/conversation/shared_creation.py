"""Offer a fresh contribution to an explicitly named collaborative story."""
import json
import re

from app.core.conversation.perspective_sources import evidence, near, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.story_version import version_answer


_ASK = re.compile(r"\b(?:what (?:would|could) you (?:add|bring)|how would you (?:continue|"
                  r"develop)|(?:write|suggest|pitch|imagine) (?:us |me )?(?:(?:a|the|our) )?"
                  r"(?:new|next) (?:scene|chapter|verse))\b", re.I)
_WORK = re.compile(r"\b(?:story|stories|scene|fiction|tale|chapter|poem|verse|comic|novel)\b", re.I)
_WISH = re.compile(r"\b(?:i(?:['’]d (?:like|love)| (?:like|love|want|prefer|hope|imagine|"
                   r"picture|insist|changed my mind))|let['’]s|must|has to|stays?|"
                   r"should|never|nobody)\b", re.I)
_FILLER = {"add", "bring", "write", "suggest", "pitch", "imagine", "develop", "continue",
           "next", "scene", "chapter", "story", "fiction", "tale", "poem", "verse", "comic",
           "novel", "please", "short", "something", "writing", "project", "make"}
_TITLE = re.compile(r"\b(?:our|the|my) ([\w'-]+(?: [\w'-]+){0,2}?) "
                    r"(?:story|tale|poem|comic|novel)\b", re.I)
_NO_ENTRY = re.compile(r"\b(?:no one|nobody) (?:ever )?(?:enters|goes inside|gets in|"
                       r"can enter|is allowed inside)\b[.!?]?(?:\s*$|[.!?]\s)", re.I)
_INSIDE = re.compile(r"\b(?:must|has to|have to|insist (?:on|that))\b[^.!?]{0,80}"
                     r"\b(?:meet(?:ing)?|gather(?:ing)?)\b[^.!?]{0,24}\binside\b", re.I)
_REVISION = re.compile(r"\b(?:changed my mind|i['’]ve reconsidered|drop my earlier|"
                       r"no longer want|replace my earlier)\b", re.I)
_KEEP_CLOSED = re.compile(r"\b(?:stays?|remains?|kept|keep\b[^.!?]{0,35}) "
                          r"(?:locked|shut|sealed)\b", re.I)
_EMPTY_INSIDE = re.compile(r"\b(?:nobody|no one) is inside(?: yet)?\b|\bempty inside\b", re.I)
_ACCESS = re.compile(r"\b(?:they|both|the [\w-]+s) (?:can |will |could both )?"
                     r"(?:enter|(?:get|climb|slip|crawl|walk|come|squeeze|drop) (?:in|through)|"
                     r"(?:use|take) .{1,40} to (?:enter|get in))\b", re.I)
_CONDITIONAL_ACCESS = re.compile(r"\b(?:if|unless|maybe|perhaps|used to|once|no longer|"
                                 r"blocked|welded|impassable|but|could|might|would|suggest|"
                                 r"propose|imagine|want|hope|what if)\b|\?", re.I)
_ROUTE_CLOSED = re.compile(r"\b(?:blocked|welded shut|sealed off|impassable|collapsed)\b", re.I)


def _available_routes(rows):
    routes = []
    for row in sorted(rows, key=lambda r: (r["created_at"], r["message_id"])):
        for clause in re.split(r"(?<=[.!?])\s+", row["content"]):
            if re.search(r"\b(?:might|maybe|suppose|what if|could|would)\b|\?", clause, re.I):
                continue
            if _ROUTE_CLOSED.search(clause):
                if re.match(r"it\b", clause, re.I):
                    routes = routes[:-1]
                else:
                    # Two routes can share a noun or the title of the work.
                    # Compare the named passage rather than all story words.
                    closed = re.split(_ROUTE_CLOSED, clause)[0]
                    closed = re.sub(r"\s+(?:is|was|has|has been)(?: now)?\s*$", "", closed,
                                    flags=re.I)
                    label = re.split(r"\b(?:the|our|a|an) ", closed, flags=re.I)[-1].strip()
                    routes = [r for r in routes
                              if not re.search(rf"\b{re.escape(label)}\b", r, re.I)]
            elif _ACCESS.search(clause) and not _CONDITIONAL_ACCESS.search(clause):
                routes.append(clause)
    return routes


_LENS = re.compile(r"\b(?:(?:given|with|knowing) what we knew|with the same information)\b",
                   re.I)
_LATER = re.compile(r"\b(?:later|afterwards?|actually|turned out|eventually|since then)\b",
                    re.I)


def period_scene(text):
    """The verb requests fiction. The knowledge qualifier limits its viewpoint."""
    return bool(_LENS.search(text) and _ASK.search(text) and len(_TITLE.findall(text)) == 1
                and text.count("?") <= 1 and not re.search(
                    r"\b(?:hindsight|reasonable|wrong|mistake|should we have|judge|evaluate|"
                    r"translate|instead of|ignore|don't|do not)\b", text, re.I))


def _period_rows(text, rows):
    title = _TITLE.search(text).group().casefold().split(" ", 1)[1]
    matching = [r for r in rows if len(names := list(_TITLE.finditer(r["content"]))) == 1
                and names[0].group().casefold().split(" ", 1)[1] == title]
    choices = [r for r in matching if r["role"] == "user" and re.match(
        r"^(?:we|i) (?:chose|decided|agreed|picked)\b", r["content"], re.I)
        and "?" not in r["content"]]
    if len(choices) == 1:
        matching = matching[:matching.index(choices[0])]
    else:
        # Without a unique decision only the explicitly scoped brief can travel.
        matching = [r for r in matching if re.search(
            r"\b(?:before we (?:chose|decided)|at the time)\b", r["content"], re.I)]
    earlier = [r for r in matching if not _LATER.search(r["content"])]
    known = [r for r in earlier if r["role"] == "user" and re.search(
        r"\b(?:we knew|we learned|we found out|we were told|we believed)\b",
        r["content"], re.I) and "?" not in r["content"]]
    return earlier, known[-2:]


_BLEND = re.compile(
    r"^For ([\w'-]+(?: [\w'-]+){0,4}), (?:please )?(?:write|give me|draft) "
    r"(?:a |one |two |three |four |a few |\d+ )?(?:short )?"
    r"(?:lines?|sentences?|scene|verse|paragraph|passage) "
    r"(?:with|using|combining|blending) (?:both (?:of )?our ideas|our two ideas)\b", re.I)
_RESPONSE_WISH = re.compile(
    r"^I(?:['’]d (?:like|love)| want| imagine| picture) (?:a |an |some |the )?"
    r"(?:[\w-]+ ){0,2}(?:hint|trace|sense|touch|sign|image|glimpse|feeling|detail|"
    r"reminder|suggestion|echo|contrast|symbol|note) (?:of|that|in|to|from|between|about)\b",
    re.I)


# Only foreground an explicit positive request for a clue. Broader
# wishes (including "no hint of ...") must keep their whole wording.
_SIGN = re.compile(
    r"^I(?:['’]d (?:like|love)| want| imagine| picture) (?:a |some )?"
    r"(?:(?:tiny|small|subtle|little|faint) )?(?:hint|trace|sign) (?:of|that) "
    r"([^.!?\n]+[.!]?)$", re.I,
)


JOINT_LINES = (
    "Write only the two requested lines of fiction. The following two dated wishes are "
    "the brief. Give each wish its own concrete image in the requested setting. Make any "
    "specific action or change evident from its physical result. A similar mood alone "
    "isn't enough. Keep both wishes true at once. Begin with a detail of the setting. "
    "Keep the writers and reader offstage. No preamble, explanation or commentary."
)
JOINT_CONTRACT = (
    'Write two lines of fiction. Show both wishes. First evoke the mood in that '
    'place. Then show exactly what changed or is about to happen. For work, name '
    'what was done and what now works. Return {"first":"opening line","second":'
    '"contrasting line"}. Keep writers offstage.'
)


def joint_input(latest, after):
    """Move just the dated pair next to the request inside the existing turn budget."""
    first, sep, rest = after.lstrip("\n").partition("\n")
    second, end, tail = rest.partition("\n")
    clues = []
    try:
        for raw, role in ((first, "user"), (second, "assistant")):
            row = json.loads(raw)
            if (not isinstance(row, dict) or set(row) != {"sent", "speaker", "quote"}
                    or row["speaker"] != role or not isinstance(row["quote"], str)):
                return latest, after
            quote = row["quote"].strip()
            if cue := _SIGN.fullmatch(quote):
                clues.append(cue[1].strip())
    except ValueError:
        return latest, after
    request = latest + "\n" + first + sep + second
    if len(clues) == 1 and clues[0]:
        cue = clues[0]
        focus = "The SECOND line must clearly depict "
        if not re.search(r"\b(?:not|never|unless|if|without|or|but)\b|n['’]t\b", cue, re.I):
            if re.search(r"\bjust (?:over|ended|finished)[.!]?$", cue, re.I):
                focus = "Line two: show a fresh trace, seconds after "
            elif re.search(r"\babout to (?:begin|start)[.!]?$", cue, re.I):
                focus = "Line two: show something ready seconds before "
        if (focus.startswith("Line two:") and re.search(
                r"\b(?:no (?:people|characters) appear|nobody is present|"
                r"keep everyone offstage)[.!]?\s*$", latest, re.I)):
            focus = "Still life, objects only. " + focus
        focus = "\n" + focus + json.dumps(cue, ensure_ascii=False)
        if len(focus) + len(JOINT_CONTRACT) + 2 <= len(JOINT_LINES):
            request += focus
    return request, end + tail


def joint_lines(result):
    lines = [result.get(key) for key in ("first", "second")]
    if all(isinstance(s, str) and 1 <= len(s.strip()) <= 280
           and s.strip().casefold() not in ("opening line", "contrasting line")
           and not re.search(r"[\r\n<>]|\[\[|\]\]", s)
           for s in lines) and lines[0].strip() != lines[1].strip():
        return "\n".join(s.strip() for s in lines)
    return ""


def _joint_brief(request, rows):
    """Use a title-bound wish or its direct creative reply, never loose keyword overlap."""
    work = r"(?:story|poem|tale|novel|comic)"
    name = re.escape(request[1])
    anchor = re.compile(
        rf"\b(?:our|the|my) (?:{name} {work}\b|{work} {name}(?=[,.!]|$| (?:to|I|we|should)\b))",
        re.I)
    wishes = {}
    previous = None
    for row in rows:
        line = row["content"].strip()
        named = anchor.search(line)
        response = (previous and previous["role"] != row["role"] and near(previous, row)
                    and row["message_id"] == previous["message_id"] + 1
                    and not _WORK.search(line) and _RESPONSE_WISH.match(line))
        previous = None
        if not (named or response) or "?" in line or _ASK.search(line):
            continue
        if _REVISION.search(line):
            wishes.pop(row["role"], None)
            continue
        if _WISH.search(line):
            wishes[row["role"]] = row
            if named:
                previous = row
    if not wishes:
        missing = "What were the two ideas you wanted to combine?"
    elif "assistant" not in wishes:
        missing = "Which idea of mine did you want to bring in?"
    elif "user" not in wishes:
        missing = "Which idea of yours did you want to bring in?"
    else:
        sources = evidence([wishes["user"], wishes["assistant"]])
        if re.search(r"\b(?:two|2) (?:short )?lines\b", request[0], re.I):
            return PracticalAnswer(JOINT_LINES + "\n" + sources)
        return PracticalAnswer(
            "Write only the requested fiction. The following two dated wishes are the brief.\n"
            + sources + "\nGive each wish its own concrete image in the requested setting. "
            "Follow the requested form and leave the writers offstage.")
    return PracticalAnswer("Ask for the missing part of the creative brief.", missing)


def check_shared_creation(text, previous, db, owner, key, current_id):
    rows = None
    known = []
    period = period_scene(text)
    if period:
        rows, known = _period_rows(text, remarks(db, owner, key, current_id))
    version = version_answer(text, db, owner, key, current_id, rows=rows)
    if version.guidance:
        return version
    if blend := _BLEND.match(text):
        return _joint_brief(blend, remarks(db, owner, key, current_id))
    if not _ASK.search(text):
        return PracticalAnswer()
    if not (_WORK.search(text) or _WORK.search(previous) and re.search(
            r"\b(?:it|that|next|this)\b", text, re.I)):
        return PracticalAnswer()
    name = _TITLE.search(text)
    subject = terms(name[1] if name else text) - _FILLER
    if not subject:
        subject = terms(previous) - _FILLER
    if not subject:
        return PracticalAnswer()
    if rows is None:
        rows = remarks(db, owner, key, current_id)
    wishes = {}
    access = []
    previous_rows = {}
    for row in rows:
        prior = previous_rows.get(row["session_id"])
        previous_rows[row["session_id"]] = row
        content = row["content"]
        other_name = _TITLE.search(content)
        if name and other_name and not (subject & terms(other_name[1])):
            continue
        if (name and other_name and terms(name[1]) == terms(other_name[1])
                and (_ACCESS.search(content) or _ROUTE_CLOSED.search(content))
                and not _WISH.search(content) and "?" not in content):
            access.append(row)
        if not (_WISH.search(content) or _REVISION.search(content)) or _ASK.search(content):
            continue
        named = subject & terms(content)
        brief = (prior and near(prior, row) and _WORK.search(prior["content"])
                 and subject & terms(prior["content"]))
        referent = re.search(r"\b(?:there|its|that place|the doors|that character|it)\b",
                             content, re.I)
        if (named and _WORK.search(content)) or (brief and (named or referent)):
            speaker_wishes = wishes.setdefault(row["role"], [])
            if _REVISION.search(content):
                speaker_wishes.clear()
            speaker_wishes.append(row)
    if not wishes and not period:
        return PracticalAnswer()
    selected = [r for speaker_wishes in wishes.values() for r in speaker_wishes[-3:]]
    guidance = (
        "Write a single proposed scene in the requested form. These dated remarks are source "
        "material for the fiction. Preserve the user's conditions. Your own earlier interest "
        "supplies the event to stage. A current revision takes priority. If conditions conflict "
        "ask which to use.\nThe user's side of the creative brief:\n"
        + evidence(wishes.get("user", [])[-3:]) + "\nYour side of the brief (you are Aiko):\n"
        + evidence(wishes.get("assistant", [])[-3:]))
    closed = (any(_NO_ENTRY.search(r["content"]) for r in selected) and not re.search(
        r"\b(?:actually|instead|unlock\w*|opens?|enters?|entry|changed my mind)\b", text, re.I))
    if closed:
        guidance += ("\nStage the scene outside. Keep the viewpoint there so the characters "
                     "can see or hear everything that happens without entering.")
    if wishes.get("assistant"):
        interest = wishes["assistant"][-1]["content"]
        guidance += ("\nBuild the action around the interest in your most recent source above. "
                     "Show it happening through a concrete action or object.")
        if re.search(r"\bstrangers?\b[^.!?]{0,50}\bmeet\b", interest, re.I):
            guidance += " Bring two strangers together and show their first exchange."
    opening = ("Give the requested creative text directly." if re.search(
        r"\bwrite (?:us |me )?(?:(?:a|the|our) )?(?:new|next)\b", text, re.I)
        else "Start with 'What if' and give the proposed scene itself in two or three sentences.")
    if period:
        guidance += ("\nThe following is fixed story context, as known at the choice:\n"
                     + evidence(known)
                     + "\nWrite two sentences of third-person fiction. Open with the group or "
                     "character named in the brief, using that role as the subject. "
                     "State the known meaning of the clue in the scene and show the response. "
                     "If no clue is recorded, use the creative brief alone. "
                     "Stay with those characters. No names, narrators or explanation.")
    else:
        guidance += ("\n" + opening
                     + " Leave out commentary, attribution and alternative suggestions.")
    # Give the writer a playable exterior scene. Restating a forbidden door action
    # repeatedly made it the main action of the generated story.
    if closed:
        place = name[1] if name else "place"
        interest = wishes.get("assistant", [])
        last = interest[-1]["content"] if interest else ""
        if re.search(r"\bstrangers?\b[^.!?]{0,50}\bmeet\b", last, re.I):
            guidance += (f"\nYour scene begins with two strangers waiting outside the {place}. "
                         "Keep the camera on their faces. Write the first exchange between them: "
                         "one offers something small and the other answers. End there.")
        elif not last or re.search(r"\b(?:traces|left behind|long gone)\b", last, re.I):
            guidance += (f"\nSet the entire moment on the pavement outside the {place}. "
                         "Invent a small object on that pavement. Show what a passerby can tell "
                         "about whoever left it there, and end on that detail.")
    if len(wishes) == 2 and not (_WISH.search(text) or _REVISION.search(text)
                                 or re.search(r"[.!;]\s+\S", text)):
        barred = {r["role"] for r in selected if _NO_ENTRY.search(r["content"])
                  and re.search(r"\b(?:never open|permanently locked|always locked)\b",
                                r["content"], re.I)}
        inside = {r["role"] for r in selected if _INSIDE.search(r["content"])}
        if any(speaker != other for speaker in barred for other in inside):
            reply = ("One of our ideas keeps everyone outside, and the other needs the meeting "
                     "to happen inside. Which would you like to keep for this scene?")
            return PracticalAnswer(guidance, reply)
        latest = max((r for r in selected if _INSIDE.search(r["content"])),
                     key=lambda r: (r["created_at"], r["message_id"]), default=None)
        if (inside and any(_KEEP_CLOSED.search(r["content"]) for r in selected)
                and _EMPTY_INSIDE.search(latest["content"])):
            first = min(r["message_id"] for r in selected)
            routes = _available_routes(selected + [r for r in access if r["message_id"] > first])
            if not routes:
                return PracticalAnswer(guidance, "How would you like them to get inside "
                                       "while the entrance stays closed?")
            cast = re.search(r"\b(the (?:two |three |both )?[\w-]+s) (?:must|have to) "
                             r"(?:meet|gather)\b", latest["content"], re.I)
            actors = cast[1] if cast else "the characters from the brief"
            return PracticalAnswer(
                f"The route already exists in this fiction. The only cast is {actors}. "
                "Tell their story from outside. Both writers are offstage. "
                "Keep these established conditions:\n"
                + evidence(selected)
                + "\n"
                f"The established way in is: {routes[-1]} "
                "Begin inside the action, with the characters already passing through "
                "that route. Skip planning, explanation and commentary on the brief. "
                f"Begin with these words: {actors.capitalize()}. "
                "Write just two sentences in the third person. "
                "Show their arrival by that route, then a small exchange between them. "
                "End with what one of them does. Give only the story.")
        if (wishes.get("assistant") and any(_KEEP_CLOSED.search(r["content"]) for r in selected)
                and re.search(r"\bmeet\b", wishes["assistant"][-1]["content"], re.I)):
            guidance += ("\nKeep the location as specified throughout the scene. Write the "
                         "encounter itself: one character speaks or offers something, and the "
                         "other responds. End on their exchange. The entrance needs no mention "
                         "and no future action.")
    return PracticalAnswer(guidance)
