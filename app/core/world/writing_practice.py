"""One optional craft exercise, backed by the endings of saved original works."""
import hashlib
import re
from dataclasses import dataclass

from app.core.conversation.practical_answer import PracticalAnswer
from app.core.world.draft_passage import passage_answer
from app.core.world.draft_update import draft_update


AIM = "end_on_an_image"
_REVIEW = re.compile(r"\b(?:what (?:have you been|are you) (?:getting better at|practi[cs]ing|"
                     r"working on in your writing)|how has your writing changed|"
                     r"have you (?:improved|gotten better) (?:at|in) writing)\b", re.I)
_WRITE = re.compile(r"\b(?:write|tell|compose) (?:me |us )?(?:a |an |another )?"
                    r"(?:little |short |new |fresh |(?:\d{1,2}|one|two|three|four|five|six|"
                    r"seven|eight|nine|ten)[ -](?:line|sentence|paragraph) )*"
                    r"(?:poem|scene|story)\b", re.I)


def verified_revisions(item):
    """Only a complete, intact history can establish an original work of Aiko's."""
    state = getattr(item, "state", None) or {}
    rows = state.get("revisions")
    if state.get("creation_schema") != 1 or not isinstance(rows, list):
        return []
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            return []
        text = row.get("text")
        if not (row.get("author") == "aiko" and row.get("mode") == "creative_fiction"
                and type(row.get("revision")) is int and row["revision"] == number
                and isinstance(text, str) and text and isinstance(row.get("at"), str)
                and isinstance(row.get("title"), str)
                and row.get("text_sha256") == hashlib.sha256(text.encode()).hexdigest()):
            return []
    return rows


def _works(items):
    for item in items:
        for row in verified_revisions(item):
            yield item.id, row


def reference(item_id, row):
    return f"{item_id}/{row['revision']}/{row['text_sha256'][:12]}"


@dataclass(frozen=True)
class CutLine:
    item_id: int
    title: str
    passage: str
    original: str
    removed_in: str

    def offer(self):
        return (f"If you choose to write a new piece, a line you cut from {self.title!r} "
                f"was {self.passage!r} (original revision {self.original}). "
                "You can use it if it fits what you're writing.")


def _words(text):
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def _passages(text):
    return re.split(r"(?<=[.!?])\s+|\n+", text.strip())


def matching_line(passage, text):
    # Keep interior punctuation: "Let's eat, friends" and "Let's eat friends"
    # have different meanings. A poem can change the terminal stop or casing.
    def wording(line):
        return " ".join(line.strip().rstrip(".,;:!?").casefold().split())

    words = wording(passage)
    return next((line for line in _passages(text) if wording(line) == words), None)


def _cut_lines(item, *, through=None):
    works = [row for _, row in _works([item]) if through is None or row["revision"] <= through]
    if len(works) < 2 or len(works) != (through or len(item.state["revisions"])):
        return
    later_texts = []
    for old, new in reversed(list(zip(works[:-1], works[1:], strict=True))):
        later_texts.append(_words(new["text"]))
        for passage in _passages(old["text"]):
            if not 8 <= len(passage) <= 220:
                continue
            words = _words(passage)
            if words.strip() and all(words not in text for text in later_texts):
                yield (new["at"], item.id, new["revision"]), CutLine(
                    item.id, old["title"][:100], passage, reference(item.id, old),
                    reference(item.id, new))


def available_cut_line(items):
    """Offer one cut that still holds in the latest verified version."""
    best = max((entry for item in items for entry in _cut_lines(item)),
               key=lambda entry: entry[0], default=None)
    return best[1] if best else None


def verified_reuse(item, number, get_item):
    """Resolve both sides from saved text, including when inspecting a later revision."""
    works = [row for _, row in _works([item]) if row["revision"] <= number]
    if len(works) != number:
        return None
    first = works[0]
    credit = first.get("reused_line")
    if not isinstance(credit, dict) or type(credit.get("item_id")) is not int:
        return None
    source = get_item(credit["item_id"])
    if source is None or source.id == item.id:
        return None
    for _, removed in _works([source]):
        if reference(source.id, removed) != credit.get("removed_in"):
            continue
        for _, line in _cut_lines(source, through=removed["revision"]):
            if (line.removed_in == credit["removed_in"] and line.original == credit.get("original")
                    and line.passage == credit.get("passage")
                    and all(matching_line(line.passage, row["text"]) for row in works)):
                return {"source_title": line.title, "original": line.original,
                        "removed_in": line.removed_in, "passage": line.passage,
                        "saved_passage": matching_line(line.passage, first["text"]),
                        "reused_in": reference(item.id, first)}
    return None


def recent_revision_contrast(items):
    """Offer a short changed passage from consecutive verified drafts of one work."""
    latest = None
    prior = None
    for item_id, row in _works(items):
        if prior and prior[0] == item_id and row["revision"] == prior[1]["revision"] + 1:
            old = prior[1]
            if row["text"] != old["text"] and (latest is None or row["at"] > latest[1]["at"]):
                latest = (old, row, item_id)
        prior = (item_id, row)
    if not latest:
        return None
    old, new, item_id = latest
    passages = []
    for version, other in ((old, new), (new, old)):
        # Compare normalized spacing, but keep the exact saved words for citations.
        comparison = " ".join(other["text"].split())
        passage = next((s for s in _passages(version["text"])
                        if 8 <= len(s) <= 220 and " ".join(s.split()) not in comparison), "")
        if not passage:
            return None
        passages.append({"ref": reference(item_id, version), "at": version["at"],
                         "passage": passage})
    return {"title": new["title"][:100], "before": passages[0], "after": passages[1]}


def latest_aim(items):
    return max(((item_id, row) for item_id, row in _works(items)
                if row.get("practice_aim") == AIM), key=lambda pair: pair[1]["at"], default=None)


def available_aim(items):
    aim = latest_aim(items)
    if not aim:
        return ""
    item_id, row = aim
    return (f"An earlier aim you chose was to end on an image. Source "
            f"{reference(item_id, row)} from {row['title']!r}. You may use it or set it aside.")


def _ending(row):
    text = row["text"].strip()
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    return sentences[-1][-150:]


def _review(works, aim):
    item_id, original = aim
    ref = reference(item_id, original)
    parts = [f"In {original['title']} I chose to practise letting the last image carry the "
             f"ending. That version ended “{_ending(original)}”"]
    attempts = [(i, r) for i, r in works if r.get("practice_ref") == ref
                and r["at"] >= original["at"] and isinstance(r.get("image_passage"), str)
                and r["image_passage"] and r["image_passage"] in r["text"]]
    revisions = [r for i, r in attempts if i == item_id and r["revision"] > original["revision"]]
    revision = max(revisions, key=lambda r: r["revision"], default=None)
    if revision:
        parts.append(f"My revision ended “{_ending(revision)}”")
    later = max((r for i, r in attempts if i != item_id and r["revision"] == 1
                 and r["at"] > (revision or original)["at"]), key=lambda r: r["at"], default=None)
    if later:
        if later["text"].rstrip().endswith(later["image_passage"]):
            parts.append(f"I tried it again in {later['title']} and left the image I chose as "
                         f"the last line: “{later['image_passage']}”")
        else:
            parts.append(f"In {later['title']} I kept writing after “{later['image_passage']}” "
                         f"and ended “{_ending(later)}” instead.")
    else:
        parts.append("I don't have a separate later piece showing that I used it again.")
    return " ".join(parts)


def practice_answer(text, provider, *, history=(), archive=None):
    if not provider:
        return PracticalAnswer()
    passage = passage_answer(text, lambda: (verified_revisions(item) for item in provider()))
    if passage.guidance:
        return passage
    update = draft_update(text, lambda: (verified_revisions(item) for item in provider()),
                          history, archive)
    if update.guidance:
        return update
    review = _REVIEW.search(text)
    if not (review or _WRITE.search(text)):
        return PracticalAnswer()
    items = provider()
    aim = latest_aim(items)
    if review:
        reply = (_review(list(_works(items)), aim) if aim else
                 "I don't have a saved writing exercise I can point to yet.")
        return PracticalAnswer("Answer from saved writing practice:\n" + reply, reply)
    if not aim or re.search(
            r"\b(?:explain\w*|explicit\w*|direct(?:ly)?|moral|spell out|"
            r"(?:finish|end|close) (?:it )?(?:by|with|on)\b|(?:last|final) (?:sentence|line))\b",
            text, re.I):
        return PracticalAnswer()
    return PracticalAnswer("For this new writing, you previously chose to practise ending on "
                           "a concrete image. Try it if it suits this piece. The user's "
                           "requested style and ending take priority. Give the writing itself.")
