"""Identify explicit invention without turning a work of fiction into a fictional work."""
import re

CREATION = re.compile(
    r"\b(?:I|we) (?:made up|invented|imagined|dreamt up|dreamed up) (?:a |an |the )?"
    r"(?:[\w-]+ )?(?:book|novel|song|track|place|town|band|museum|movie|film|game|story|character|"
    r"product|device|album|company|restaurant|shop|poem|city|island|recipe|name)\b"
    r"|\b(?:let['’]s|can we|could we|please) (?:invent|imagine|make up)\b"
    r"|^(?:imagine|invent|make up)\b|\bin (?:our|my) (?:story|fiction|novel|game)\b"
    r"|\b(?:our fictional|our imaginary|in our retelling)\b", re.I)


def invented_name(text, title):
    """Adding a scene to an existing novel doesn't establish who invented the novel."""
    return bool(re.search(
        r"(?:\b(?:I|we) (?:made up|invented|imagined|dreamt up|dreamed up)"
        r"|(?:^|\b(?:let['’]s|can we|could we|please) )(?:invent|imagine|make up))"
        r" (?:an? |the )?(?:[\w-]+ ){0,2}(?:called |named |titled )[\"“']?"
        + re.escape(title) + r"(?=[\"”'.,!?]| for (?:our|my|a) |$)", text, re.I))


def named_in_reply(rows, title, near):
    """Require both the creative invitation and Aiko naming the new thing in her reply."""
    pattern = re.compile(
        r"^(?:I(?:['’]d|['’]ll)? (?:call|called|named) (?:it|this|that)|"
        r"let['’]s (?:call|name) it|the (?:name|title) I made up is) [\"“'*]*"
        + re.escape(title) + r"(?=[\"”'*.,!?]|$)", re.I)
    return any(user["role"] == "user" and reply["role"] == "assistant"
               and CREATION.search(user["content"])
               and pattern.search(reply["content"]) and near(user, reply)
               and reply["message_id"] == user["message_id"] + 1
               for user, reply in zip(rows, rows[1:], strict=False))


def scoped_note(content):
    return bool(CREATION.search(content) or re.search(
        r"\b(?:made up|invented|imagined|fictional|imaginary|in (?:their|her|his) story)\b",
        content, re.I))


def creative_source(evidence, sources, rows, subject, session_key, *, inline):
    """A cropped quote cannot erase its story frame. Check the generating prompt, too."""
    cited = [sources[e["message_id"]] for e in evidence]
    if inline and not cited:
        cited = list(sources.values())[-1:]
    for row in cited:
        if CREATION.search(row.content):
            if evidence and not CREATION.match(row.content):
                from app.core.memory.promise_evidence import source_clause

                quotes = [e["quote"] for e in evidence if e["message_id"] == row.id]
                if all(not CREATION.search(source_clause(q, row.content) or q) for q in quotes):
                    continue
            return True
        if subject == "assistant":
            prior = next((r for r in reversed(rows) if r.session_id == session_key
                          and r.role == "user" and r.id < row.id), None)
            if prior and CREATION.search(prior.content):
                return True
    return False
