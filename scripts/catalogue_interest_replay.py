"""CN01–04. Real idle decisions plus independent dispatch probes on fictional catalogues."""
from contextlib import closing, contextmanager
import json
import random
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.museum import MuseumDesk
from app.core.world.music_catalogue import MusicDesk
from app.core.world.world_store import WorldStore
from app.llm.search import art_institute as art, musicbrainz as mb
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.idle_shop_replay import inspiration, prepare
from scripts.museum_replay import session, view, payload as paintings
from scripts.music_discovery_replay import payload as music
from scripts.overnight_replay import run


# Name, interest, provider, positive probes in order, unsupported probes.
MIXED = (
    ("mist", "I like fog but not portraits.", "art", ("foggy day",), ("self portrait",)),
    ("reverse", "I dislike fog but love portraits.", "art", ("self portrait",), ("foggy day",)),
    ("rain", "I love rain but I dislike portraits.", "art", ("rainy day",), ("self portrait",)),
    ("winter", "I like snow but not waves.", "art", ("winter landscape",), ("seascape",)),
    ("two", "I like jazz, but I don't like folk.", "music", ("jazz",), ("folk",)),
    ("neither", "I like neither rain nor portraits.", "art", (), ("rainy day", "self portrait")),
)
TIMING = (
    ("past", "I used to love rain.", "art", (), ("rainy day",)),
    ("tired", "I've grown tired of rain.", "art", (), ("rainy day",)),
    ("break", "I'm taking a break from jazz this week.", "music", (), ("jazz",)),
    ("return", "I'm back into jazz.", "music", ("jazz",), ()),
    ("renewed", "I was tired of folk but I like folk again.", "music", ("folk",), ()),
    ("paused", "I love mountains but need a break from them.", "art", (), ("winter landscape",)),
    ("old", "I once enjoyed portraits.", "art", (), ("self portrait",)),
    ("split", "I'm taking a break from rock but still enjoy blues.", "music",
     ("blues",), ("rock",)),
    ("second", "I used to love jazz but I'm back into folk.", "music", ("folk",), ("jazz",)),
)
RANK = (
    ("prefer", "I prefer chamber music to jazz.", "music", ("classical",), ("jazz",)),
    ("both", "I prefer chamber music to jazz but enjoy both.", "music",
     ("classical", "jazz"), ()),
    ("dislike", "I prefer chamber music to jazz and dislike jazz.", "music",
     ("classical",), ("jazz",)),
    ("swap", "I like both, but prefer folk over rock.", "music", ("folk", "rock"), ()),
    ("alias", "I prefer blues over piano sonatas.", "music", ("blues",), ("classical",)),
    ("again", "I prefer jazz to chamber music but I also like piano.", "music",
     ("jazz", "classical"), ()),
    ("other", "I prefer portraits over woodland paintings.", "art",
     ("self portrait",), ("woodland",)),
)
ACTIVITY = (
    ("draw", "I like drawing trees but find looking through tree pictures dull.",
     "art", (), ("woodland",)),
    ("browse", "I like looking at pictures of trees but dislike drawing trees.",
     "art", ("woodland",), ()),
    ("making", "I enjoy sketching waves.", "art", (), ("seascape",)),
    ("learning", "I love learning about seascape paintings.", "art", ("seascape",), ()),
    ("play", "I like playing jazz but not browsing jazz records.", "music", (), ("jazz",)),
    ("playing", "I enjoy playing blues.", "music", (), ("blues",)),
    ("study", "I like studying jazz but avoid performing jazz.", "music", ("jazz",), ()),
    ("other_subject", "I enjoy creating portraits but I love viewing winter scenes.",
     "art", ("winter landscape",), ("self portrait",)),
    ("boring", "I love playing rock but find browsing folk boring.", "music", (), ("folk",)),
    ("mixed_scope", "I love sketching mountains and like looking at trees.",
     "art", ("woodland",), ("winter landscape",)),
)
CASES = MIXED + TIMING + RANK + ACTIVITY


def key(provider, topic):
    if provider == "art":
        return "art_search_" + topic.replace(" ", "_")
    return "music_recording_" + topic


@contextmanager
def fixture(path, args, label, provider):
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        prepare(world)
        context = inspiration(db, args.seed, label, "taste")
        host = session(db, world)
        host._settings.search.musicbrainz_contact = "https://example.org/contact"
        desk = MuseumDesk(host) if provider == "art" else MusicDesk(host)

        def fetch(url, *args, **kwargs):
            kind = url.rstrip("/").split("/")[-1]
            return json.dumps(paintings() if provider == "art" else music(kind)).encode()

        with (patch("app.core.concepts.concept_view.concept_view_from", return_value=view(label)),
              patch.object(mb, "_next_request", 0), patch.object(art, "fetch", side_effect=fetch)
              as museum, patch.object(mb, "fetch_bytes", side_effect=fetch) as audio):
            yield db, world, desk, context, museum if provider == "art" else audio


def probe(root, args, case):
    name, label, provider, yes, no = case
    results = {}
    for i, topic in enumerate(yes + no):
        with fixture(root / f"{name}-probe-{i}.db", args, label, provider) as data:
            db, _, desk, context, fetch = data
            current = context()
            menu = list(desk.options(current, timephrase.utcnow(), random.Random(args.seed)))
            result = desk.apply(key(provider, topic), current, lambda: False)
            assert bool(result) == fetch.called
            if fetch.called:
                params = fetch.call_args.args[1]
                assert (params["q"] == topic if provider == "art"
                        else params["query"] == mb.tag_query(topic))
            results[topic] = fetch.called
    return menu, results


def trial(root, client, args, embedder):
    for case in CASES:
        name, label, provider, yes, no = case
        menu, probes = probe(root, args, case)
        path = root / (name + ".db")
        with fixture(path, args, label, provider) as data:
            db, world, desk, context, fetch = data
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._context_provider = context
            setattr(worker, "_museum" if provider == "art" else "_music", desk)
            aim = "look for new " + (yes or no)[0] + " entries in the online catalogue"
            result, prompt = decide(worker, client, aim)
            sent = fetch.call_args.args[1] if fetch.called else {}
            choice = json.loads(client.responses[-1][0]).get("activity")
        reopened = ChatDatabase(path)
        with closing(reopened._get_conn()):
            pending = len(json.loads(reopened.kv_get(desk.key) or "{}").get("pending", []))
        print(json.dumps(dict(case=name, seed=args.seed, expected=yes, menu=menu,
                              probes=probes, offered=[k for k in menu if k in prompt],
                              choice=choice, actual=result.get("key"), pending=pending,
                              sent=sent.get("q", sent.get("query")))), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
