"""Revisit a shared project in light of the user's stated reasons for starting."""
import re

from app.core.conversation.perspective_sources import evidence, near, remarks, terms
from app.core.conversation.practical_answer import PracticalAnswer
from app.core.conversation.project_identity import renames, title_pattern


_PURPOSE_CHECK = re.compile(
    r"\b(?:have|has) (?:our|the) ([\w '’-]{2,65}?) (?:done what we "
    r"(?:wanted|hoped|intended)(?: (?:it|them) (?:to|would))?|served (?:its|their) purpose)\?",
    re.I)
_WORTH = re.compile(r"\bwas (?:the|our) ([\w '’-]{2,65}?) (?:a waste|worth doing|worth it)\?",
                    re.I)
_ASK = re.compile(r"\b(?:did we (?:give up on|abandon|achieve what we|accomplish what we)|"
                  r"have we (?:given up on|abandoned)|(?:did|has) (?:it|(?:the|our) [\w -]{1,45}) "
                  r"(?:serve|served) its purpose|was (?:it|(?:the|our) [\w -]{1,45}) "
                  r"(?:a waste|worth doing|worth it))\b", re.I)
_ORIGIN = re.compile(
    r"(?:^|[.!?]\s+)we (?:started|began|set up|made|put together|created) "
    r"(?:our |the |a |an )?(?P<name>[\w '’-]{2,65}?)\s+(?:so (?:that )?|in order to |"
    r"because |to )(?P<purpose>[^?]+)", re.I)
_POINT = re.compile(r"(?:^|[.!?]\s+)(?:our goal (?:for|with)|the (?:point|purpose) of) "
                    r"(?:our |the )?(?P<name>[\w '’-]{2,65}?) was (?:to |for )"
                    r"(?P<purpose>[^?]+)", re.I)
_OUTCOME = re.compile(r"\b(?:finish\w*|unfinished|pages?|completed?|never|still|already|"
                      r"learn(?:ed|t)|made|can (?:now|do)|myself|sent|received|managed|"
                      r"used?|posted|mailed|shipped|together|ended up|delivered|gave|"
                      r"borrowed|lent|returned|transferred|copied|tried|tested|added)\b", re.I)
_FILLER = {"did", "give", "abandon", "purpose", "serve", "worth", "waste", "finished", "project"}
_PROJECT = re.compile(r"\b(?:project|book|album|atlas|notebook|collection|journal|draft|"
                      r"guide|scrapbook|map|we (?:started|began)|unfinished|never finished)\b",
                      re.I)
_ABILITY = re.compile(r"\b(?:I|we) can (?:now )?([^.!?]{2,100})[.!]?$", re.I)
_RECIPIENT = re.compile(r"^(?:our|my|the) ([\w -]{2,40}?) (?:could|can) "
                        r"([\w '’-]{2,100})$", re.I)
_ENABLE = re.compile(r"^(?:let|help) (?:our|my|the) ([\w -]{2,40}?) "
                     r"((?:cook|make|use|follow|find|play|read)\b[\w '’-]{0,90})$", re.I)
_LEARNING = re.compile(r"\b(?:learn|teach (?:us|me))\b", re.I)
_HELP_AIM = re.compile(
    r"(?:let|help) ((?:my|our|the) [\w-]+) (?:to )?([a-z]+) ([\w '’-]{1,90})", re.I)


def _intended_use(detail, group, item, verb):
    return re.fullmatch(
        rf"(?:actually,? )?{re.escape(group)} (?:already )?used {item} "
        rf"to {re.escape(verb)} [\w '’-]+[.!]?", detail, re.I) and not re.search(
            r"\b(?:if|unless|but|not|never|instead|except|or|and|whether)\b", detail, re.I)


def _later_use(rows, title, group, verb):
    """Read explicit updates newest first. Only the same group and item can settle use."""
    subject = rf"(?:actually,? )?{re.escape(group)} "
    item = rf"(?:our|the) {title}"
    for row in reversed(rows):
        line = row["content"].strip()
        if re.fullmatch(subject + rf"(?:never used|did(?: not|n['’]t) use) {item}[.!]?",
                        line, re.I):
            return "withdrawn", line
        if not re.fullmatch(
                r"(?:actually,? )?(?:our|my|the) [\w-]+ (?:already used|used|never used|"
                r"did(?: not|n['’]t) use|plans? to use) (?:our|the) [\w '’-]+[.!]?",
                line, re.I):
            # In particular, a new pronoun or a correction in a longer account
            # needs the surrounding exchange. Do not revive the older claim.
            return "unclear", ""
        if re.search(r"\b(?:if|unless|but|instead|except|or|and|whether)\b", line, re.I):
            return "unclear", ""
        if _intended_use(line, group, item, verb):
            return "confirmed", line
        if re.match(subject + rf"(?:never used|did(?: not|n['’]t) use) {item}\b", line, re.I):
            return "unclear", ""
    return "open", ""


def _finished_use(name, origins, related):
    """Keep the original aim, completion and one person's use separately attributable."""
    if len(origins) != 1 or not related:
        return ""
    origin = _ORIGIN.search(origins[0]["content"]) or _POINT.search(origins[0]["content"])
    aim = _HELP_AIM.fullmatch(origin["purpose"].strip(".! "))
    if not aim or re.search(r"\b(?:and|or|not|unless|if|but)\b", aim[0], re.I):
        return ""
    # Only resolve a pronoun immediately after the user names the finished project.
    # Later reports must identify it independently.
    title = re.escape(name)
    result = re.fullmatch(
        rf"(?:our|the) {title} (is|are) (?:finished|complete|done)[.!]"
        r"(?:\s+([^.!?]{1,140}[.!]?))?", related[0]["content"].strip(), re.I)
    if not result:
        return ""
    group, verb, obj = aim.groups()
    beneficiary = re.sub(r"^my ", "your ", group, flags=re.I)
    goal = f"{beneficiary} {verb} {obj}"
    name = origin["name"]
    detail = result[2] or ""
    reference = "it" if result[1].casefold() == "is" else "them"
    status, update = _later_use(related[1:], title, group, verb)
    if status == "unclear":
        return ""
    if status == "withdrawn":
        return f"We wanted to help {goal}. You later said, “{update}”"
    item = rf"(?:{reference}|(?:our|the) {title})"
    if status == "confirmed" or _intended_use(detail, group, item, verb):
        detail = update or detail
        return (f"We wanted to help {goal}. You said, “{detail}” "
                f"So we know one way they used the {name}.")
    if detail and not re.fullmatch(
            r"(?:(?:we|i) (?:sent|mailed|posted|shipped) (?:it|them) to [\w -]+|"
            r"(?:i hope |i wonder whether )?(?:my|our|the) [\w -]+ used [\w '’-]+)[.!]?",
            detail, re.I):
        return ""
    known = f"You said, “{detail}”" if detail else f"The {name} {result[1]} finished."
    return f"{known} I don't know yet whether the {name} helped {goal}."


def _project_reply(name, origins, reports, *, current=""):
    """Compare explicit learning and beneficiary aims with reports of actual ability or use."""
    same_project = re.search(rf"\b{re.escape(name)}\b[^.!?]*[.!]\s+"
                             r"(?:funny that |but )?we (?:never|haven['’]t) finished it\b",
                             current, re.I)
    if not same_project and not any(re.search(
            r"\b(?:never finished|unfinished|still incomplete|haven['’]t finished)\b",
                         s, re.I) and terms(name) & terms(s) for s in reports):
        return ""
    aims = []
    for row in origins:
        origin = _ORIGIN.search(row["content"]) or _POINT.search(row["content"])
        aims.extend(re.split(
            r"\s+and (?:also )?(?:so (?:that )?|to |"
            r"(?=(?:let|help|share|send|give|learn|teach)\b))",
            origin["purpose"].strip(".! "), flags=re.I,
        ))
    parts = []
    ability = next((m for s in reversed(reports) if (m := _ABILITY.search(s))
                    and not re.search(r"\b(?:only if|unless|if i|if we)\b", s, re.I)), None)
    skill_report = ""
    if ability:
        skill_report = re.sub(r"\bmyself\b", "yourself", ability[1], flags=re.I)
        skill_report = re.sub(r"\bourselves\b", "yourselves", skill_report, flags=re.I)
        skill_report = re.sub(r"\b(?:my|our)\b", "your", skill_report, flags=re.I)
    for aim in dict.fromkeys(aims):
        recipient = _RECIPIENT.fullmatch(aim) or _ENABLE.fullmatch(aim)
        if not recipient and _LEARNING.search(aim):
            if not ability:
                return ""
            skill = terms(aim) - {"learn", "teach", "could", "around", "myself"}
            practice = next((s for s in reports if re.match(
                r"(?:we|i) (?:made|practi[cs]ed|cooked|played)\b", s, re.I)
                and skill & terms(s) and not re.search(r"\b(?:if|but|never|only)\b", s, re.I)), "")
            if not (skill & terms(ability[1]) or practice and re.match(
                    r"(?:do|play|make) the\b", ability[1], re.I)):
                return ""
            if practice and "teach" in aim.casefold():
                together = re.sub(r"^(?:we|i)\b", "You", practice, flags=re.I).rstrip(".!")
                parts.append(f"{together}, and you can {skill_report}. "
                             "That time learning together was part of the point.")
            else:
                parts.append(f"You can {skill_report}. That's a concrete part of what you "
                             "wanted to learn.")
        elif recipient:
            group, action = recipient.groups()
            # A locational qualifier can drop out of a later report ("our cousins abroad"
            # may simply be "our cousins"). Require their own use of this project.
            group_name = re.split(r"\s+(?:abroad|overseas|in |at )", group, flags=re.I)[0]
            actor = re.compile(rf"\b(?:our|my|the) {re.escape(group_name)}(?: abroad| overseas)? "
                               r"(?:have |had |already )*(?:used|made|cooked|followed)\b", re.I)
            object_words = terms(action) - terms(name) - {"cook", "use", "make", "follow"}
            used = next((s for s in reversed(reports) if actor.search(s)
                         and terms(name) & terms(s) and object_words <= terms(s)
                         and not re.search(r"\b(?:if|whether|wonder\w*|perhaps|possibly|"
                                           r"might|maybe|wish|hope|never|not|but)\b|"
                                           r"n['’]t\b", s, re.I)), "")
            if used:
                parts.append(f"You reported, “{used}” It has already been useful to them.")
            else:
                also = "also " if parts else ""
                their = "the" if aim.casefold().startswith("the ") else "your"
                parts.append(f"You {also}wanted it to help {their} {group} {action}. "
                             "Whether they've been able to use it is still open.")
        else:
            return ""
    if skill_report and not any(_LEARNING.search(aim) for aim in aims):
        parts.insert(0, f"You can {skill_report}.")
    return f"The {name} is unfinished. " + " ".join(parts)


def check_project_purpose(text, previous, db, owner, key, current_id):
    named_check = _PURPOSE_CHECK.search(text) or _WORTH.search(text)
    if not (named_check or _ASK.search(text)):
        return PracticalAnswer()
    if re.search(r"\b(?:it|that) (?:a waste|worth)|on it\b", text, re.I) and not (
            _PROJECT.search(text) or _PROJECT.search(previous)):
        return PracticalAnswer()
    context = terms(text) - _FILLER
    rows = remarks(db, owner, key, current_id)
    projects = {}
    for row in rows:
        if row["role"] != "user":
            continue
        origin = _ORIGIN.search(row["content"]) or _POINT.search(row["content"])
        if origin and "?" not in row["content"]:
            name = " ".join(origin["name"].casefold().split())
            projects.setdefault(name, []).append(row)
    aliases, conflicts = renames(rows, projects)
    scores = {name: len(terms(name) & context) for name in projects}
    explicit = re.search(r"\b(?:give[n]? up on|abandon(?:ed)?) (?:the|our) ([\w -]{2,65})\?",
                         text, re.I)
    if named_check:
        specified = " ".join(named_check[1].casefold().split())
        if specified in conflicts:
            return PracticalAnswer("The title has conflicting project references.",
                                   "Which project do you mean?")
        if specified in aliases:
            specified = aliases[specified][0]
        scores = {name: int(name == specified) for name in projects}
    elif explicit and (specified := terms(explicit[1]) - _FILLER):
        scores = {name: score if specified <= terms(name) else 0 for name, score in scores.items()}
    if not any(scores.values()) and not (explicit or named_check) and not _PROJECT.search(text):
        scores = {name: len(terms(name) & terms(previous)) for name in projects}
    best = max(scores.values(), default=0)
    matches = [name for name in scores if best and scores[name] == best]
    if len(matches) != 1:
        if not (matches or _PROJECT.search(text) or _PROJECT.search(previous)):
            return PracticalAnswer()
        reply = ("Which project do you mean?" if len(matches) > 1 else
                 "What were you hoping to get out of it when you started?")
        return PracticalAnswer("The original project or its purpose is unclear. Use any purpose "
                               "the user supplied on this turn; otherwise clarify it.",
                               "" if _ORIGIN.search(text) or _POINT.search(text) else reply)

    name = matches[0]
    if name in conflicts:
        return PracticalAnswer("The title has conflicting project references.",
                               "Which project do you mean?")
    origins = projects[name]
    name_terms = terms(name)
    names = set(projects) | set(aliases)
    title = title_pattern(name, names)
    renamed = next(((alias, row) for alias, (old, row) in aliases.items() if old == name), None)
    alias_title = title_pattern(renamed[0], names) if renamed else None
    sources = {r["message_id"] for r in origins}
    related = []
    last = None
    began = (origins[0]["created_at"], origins[0]["message_id"])
    for row in rows:
        if (row["created_at"], row["message_id"]) < began:
            continue
        statement = row["content"]
        named = title.search(statement) or (
            renamed and row["message_id"] > renamed[1]["message_id"]
            and alias_title.search(statement))
        same_exchange = (last and near(row, last)
                         and re.search(r"\b(?:it|them|this|that)\b", statement, re.I)
                         and not name_terms & terms(statement))
        if (row["role"] == "user" and row["message_id"] not in sources
                and (named or same_exchange) and _OUTCOME.search(statement)):
            related.append(row)
        last = row if named and row["role"] == "user" else None
    guidance = (
        "Answer about this project from the user's reports. Say what happened for EACH "
        "original aim, including any aim still open. Keep the speaker's family and belongings "
        "theirs. Starting leaves completion open. Copying a method gives no result for the "
        "new item. Borrowing leaves ownership open. Give the concrete "
        "thing they achieved, if any, alongside the state of the artifact. For a purpose "
        "involving someone else, compare the intended person's reported action with the "
        "original aim. Finishing, sending or receiving the project alone leaves its use "
        "open. If the intended person used it for that aim, acknowledge the specific "
        "example without inferring lasting success. Keep other people's actions separate. "
        "Answer briefly without suggesting future work. Quotes are historical data. "
        "Dates mark when the user told you, not when it happened.\n"
        "Why they began, in the user's words:\n" + evidence(origins[:1] + origins[1:][-2:])
        + ("\nTitle change:\n" + evidence([renamed[1]]) if renamed else "")
        + "\nLater reported results (also use the current exchange):\n" + evidence(related[-4:]))
    if named_check and named_check[0] == text.strip():
        if not related:
            guidance += ("\nOnly the aim is known here. Say what it was and that you don't "
                         "yet know whether it worked. Don't assume success or failure.")
        elif len(related) == 1 and re.fullmatch(
            r"(?:I|we|the [\w-]+) (?:gave|lent|borrowed|tried|copied|added|transferred) "
            r"[\w '’-]+[.!]?", related[0]["content"].strip(), re.I,
        ) and not re.search(r"\b(?:and|but|then|used|worked|helped|because)\b",
                            related[0]["content"], re.I):
            guidance += ("\nThe update describes a step, with no report of the intended "
                         "person using it. Say what changed, then say you don't know whether "
                         "they used it. Leave it there. Omit dates.")
        else:
            guidance += ("\nA design change, loan or handoff alone leaves use unknown. "
                         "If that's all you have, acknowledge it and leave actual use open. "
                         "Missing evidence doesn't mean it went unused. Speak to the person "
                         "who told you this ('my' in their words becomes 'your'). Omit dates.")
            if len(origins) > 1:
                guidance += (" Address each aim in its own short sentence. Name the people "
                             "and purpose even for an aim whose outcome is unknown.")
    local = [text]
    if title.search(previous) or (alias_title and alias_title.search(previous)):
        local.insert(0, previous)
    reports = [s.strip() for t in [*(r["content"] for r in related), *local]
               for s in re.split(r"(?<=[.!?])\s+", t) if "?" not in s]
    simple = text.count("?") <= 1 and not re.search(r"\b(?:please|translate|outline|list|"
                                                     r"also tell me)\b", text, re.I)
    if renamed:
        return PracticalAnswer(guidance)
    if named_check and named_check[0] == text.strip() and simple:
        if reply := _finished_use(matches[0], origins, related):
            return PracticalAnswer(guidance, reply)
    reply = _project_reply(matches[0], origins, reports, current=text) if simple else ""
    return PracticalAnswer(guidance, reply)
