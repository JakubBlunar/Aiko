"""A small, local choice inside the normal idle decision. No search or acquisition."""
from dataclasses import asdict
from datetime import timedelta
import re

from app.core.conversation.public_works import WORKS
from app.core.infra import timephrase
from app.core.world.idle_activity_plan import ActivityPlan

_INTERESTS = {
    "book": {"books", "reading", "fiction", "novels", "literature"},
    "film": {"film", "films", "movies", "cinema"},
    "anime": {"animation", "anime", "cinema", "films", "movies"},
    "song": {"songs", "music", "lyrics", "songwriting", "singing"},
    "composition": {"music", "piano", "composing", "ragtime"},
    "painting": {"art", "painters", "paintings", "painting", "watercolours", "watercolors"},
}


def _matches(work, text):
    words = set(re.findall(r"\w+", text))
    return (work.title.casefold() in text or work.credit.casefold() in text
            or bool(words & (_INTERESTS.get(work.kind, set()) | {work.kind})))


def options(refs, journal, now, rng):
    """One optional return on the next step. A different choice lets the thread end."""
    last = journal[-1] if journal else {}
    receipt = last.get("catalogue")
    prior = None
    if isinstance(receipt, dict) and last.get("key") == "browse_catalogue":
        stamp = timephrase.parse_iso(last.get("at"))
        if stamp and timedelta() <= now - stamp <= timedelta(days=1):
            if last.get("interrupted") or receipt.get("revisit") is not True:
                return {}
            prior = next((w for w in WORKS if asdict(w) == receipt.get("work")), None)
    interests = " ".join(refs.values()).casefold()
    pool = [w for w in WORKS if _matches(w, interests)]
    if not pool and not prior:
        return {}
    # Rank locally. Similar interests are suggestions, never new facts about the works.
    if prior:
        related = [w for w in WORKS if w != prior
                   and w.shares_credit(prior)]
        picks = [prior, *(related or [w for w in pool if w != prior])[:1]]
    else:
        rng.shuffle(pool)
        pool.sort(key=lambda w: w.credit.casefold() not in interests
                  and w.title.casefold() not in interests)
        picks = pool[:2]
    return {w.title: w for w in picks if sum(x.title == w.title for x in WORKS) == 1}


def prompt(catalogue):
    if not catalogue:
        return ""
    return (
        "\nFor titles and credits use browse_catalogue. The shop only has household goods. "
        "A title might spark an idea. "
        "These listings provide credits only. You can ignore them. To inspect one, "
        'return only {"activity":"browse_catalogue","entry":"<exact title>",'
        '"revisit":false}. Set revisit true if you want another look next time. '
        "No listening, reading the work, viewing, purchase or web request.\n"
        + "\n".join(w.description() for w in catalogue.values())
    )


def select(blob, catalogue, desk):
    title = blob.get("entry")
    if (not desk or not isinstance(title, str) or title not in catalogue
            or set(blob) != {"activity", "entry", "revisit"}
            or blob["activity"] != "browse_catalogue" or type(blob["revisit"]) is not bool):
        return None
    work = catalogue[title]
    return ActivityPlan(
        key="browse_catalogue", activity="thinking", posture="sitting",
        summary=f'looked up the {work.kind} "{work.title}" in my offline catalogue '
                f'({work.role} credit only, {work.credit}, via {work.source})',
        aiko_location_id=desk.id, precomposed=True,
        next_interest={"catalogue": {"work": asdict(work), "revisit": blob["revisit"]}},
    )
