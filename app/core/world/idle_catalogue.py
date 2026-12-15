"""A small, local choice inside the normal idle decision. No search or acquisition."""
from dataclasses import asdict
from datetime import timedelta
import re

from app.core.conversation.public_works import WORKS
from app.core.infra import timephrase
from app.core.world.idle_activity_plan import ActivityPlan

_INTERESTS = {
    "book": {"books", "reading", "writing", "fiction", "novels", "literature"},
    "film": {"film", "films", "movies", "cinema"},
    "anime": {"animation", "anime", "cinema", "films", "movies"},
    "song": {"songs", "music", "lyrics", "songwriting", "singing"},
    "composition": {"music", "piano", "composing", "ragtime"},
    "painting": {"art", "sketching", "drawing",
                  "painters", "paintings", "painting", "watercolours", "watercolors"},
}

_NEGATIVE = re.compile(
    r"\b(?:dislikes?|hates?|avoids?|never|not|no longer|don['’]t|doesn['’]t|stopped)\b"
)
_GENERIC = {"from", "with", "over", "here", "away", "self", "time", "when", "your", "that"}


def _words(text):
    return set(re.findall(r"\w+", text.casefold()))


def _score(work, text):
    # Rank by the listing alone. A title can resonate across media even
    # when we have no idea what the work itself is about.
    if work.title.casefold() in text or work.credit.casefold() in text:
        return 3
    words = _words(text)
    title = _words(work.title) - _GENERIC
    if any(len(w) >= 4 and (w in words or w + "s" in words) for w in title):
        return 2
    return int(bool(words & (_INTERESTS.get(work.kind, set()) | {work.kind})))


def _suggest(pool, scores, journal, rng):
    seen = {receipt["work"].get("url") for row in journal
            if row.get("key") == "browse_catalogue" and not row.get("interrupted")
            and isinstance(receipt := row.get("catalogue"), dict)
            and isinstance(receipt.get("work"), dict)}
    rng.shuffle(pool)
    anchor = min(pool, key=lambda w: (w.url in seen, -scores[w]))
    others = [w for w in WORKS if w.title != anchor.title]
    picks = [anchor]
    if others:
        rng.shuffle(others)
        picks.append(min(others, key=lambda w: (
            w.url in seen, bool(scores[w]), w.kind == anchor.kind,
        )))
        rng.shuffle(picks)
    return picks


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
    interests = [s.casefold() for s in refs.values() if not _NEGATIVE.search(s.casefold())]
    scores = {w: max((_score(w, s) for s in interests), default=0) for w in WORKS}
    pool = [w for w in WORKS if scores[w]]
    if not pool and not prior:
        return {}
    # Rank locally. Similar interests are suggestions, never new facts about the works.
    if prior:
        related = [w for w in WORKS if w != prior
                   and w.shares_credit(prior)]
        picks = [prior, *(related or [w for w in pool if w != prior])[:1]]
    else:
        picks = _suggest(pool, scores, journal, rng)
    return {w.title: w for w in picks if sum(x.title == w.title for x in WORKS) == 1}


def prompt(catalogue):
    if not catalogue:
        return ""
    return (
        "\nOffline catalogue at the desk (browse_catalogue). Which title, if either, "
        "catches your eye given your interests or what you feel like exploring? "
        "These are titles and credits only. Contents and enjoyment are unknown. "
        "For a catalogue lookup skip the household shop and "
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
