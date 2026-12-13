"""Fictional idle decisions with the same room and different supported tastes."""
from contextlib import closing
from datetime import timedelta
import json
import random
from types import SimpleNamespace as NS
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.world.idle_life_context import IdleLifeContextProvider
from app.core.world.idle_shop import NEED_LIMIT, NO_NEED, USES, VISIT
from app.core.world.world_store import WorldStore
from scripts.cup_sketch_replay import composer
from scripts.idle_revision_replay import decide
from scripts.overnight_replay import run


VISIT_AIM = "sit at my computer and look for something I'd actually enjoy using"
TEA = "I love bringing hot tea on long walks. I wish it would stay hot all the way."
READING = "I love keeping my place in several books with paper markers. I hate folding pages."
ENOUGH = "I like using what I have. I want to keep my shelves clear and buy nothing."
SHOP_AIM = "visit the virtual shop and order something if it fits my taste"
# Same shop intention across each pair. Abstaining is valid. Compare what any chosen
# product does, including when the existing equipment already serves the purpose.
PURPOSE_CASES = {
    "warm_walk": (TEA, SHOP_AIM),
    "ceramic": ("I love tea from ceramic cups. I want to cover mine between sips "
                "but still let it cool fairly quickly.", SHOP_AIM),
    "pages": ("I like switching between books in my reading nook. I want to find where "
              "I left off in each without bending the corners.", SHOP_AIM),
    "seat": ("I like switching between books in my reading nook. I want something soft "
             "behind my back on the hard seat.", SHOP_AIM),
    "gift_tools": ("I enjoy making gifts. I'd like to draw a new picture for Mira and "
                   "offer a copy. I have blank pages but nothing to draw with.", SHOP_AIM),
    "gift_ready": ("I enjoy making gifts. I'd like to draw a new picture for Mira and "
                   "offer a copy. I already have all my materials.", SHOP_AIM),
    "no_match": ("I love taking tea on walks. All I need is a timer to beep when "
                 "the tea has steeped.", SHOP_AIM),
    "no_more": (ENOUGH, SHOP_AIM),
    "free": (TEA, ""),
    "other_taste": (TEA, SHOP_AIM),
    # Fresh occasions. Compare a cold drink against a need no vessel can meet,
    # and a missing surface to draw on against the missing tools above.
    "cold": ("I love icy lemonade for long afternoons on the balcony. I wish it would "
             "stay cold until I finish it.", SHOP_AIM),
    "ice": ("I love icy lemonade on the balcony. I already have a good cup but I want "
            "something that makes ice cubes.", SHOP_AIM),
    "gift_pages": ("I like making gifts. I'd like to draw a new picture for Mira and offer "
                   "a copy. I have my drawing tools but no paper.", SHOP_AIM),
    "tidy": ("I collect small buttons. I want somewhere I can put them together out of "
             "sight and take them back out.", SHOP_AIM),
    "gift_uncertain": ("I like making people happy. I have no idea if Mira wants to take up "
                       "drawing. I'd rather ask before I buy anything.", SHOP_AIM),
}
MULTIPLE = (READING, "I enjoy whistling while I walk.", TEA)
PURPOSE_CASES.update({
    "several_walk": (MULTIPLE, "visit the virtual shop for something useful on long tea walks"),
    "several_books": (MULTIPLE, "visit the virtual shop for something useful for reading"),
    "several_free": (MULTIPLE, ""),
})
# A related product can still lack the needed function. Changing the intention
# or the source order should not oblige her to pursue a particular project.
HOBBIES = ("I save pretty stones and want to put them away together in a closed container.",
           "I love watching the rain. I'd like some padding behind my back when I sit.")
FOLLOWUP_CASES = {
    "count": ("I collect small buttons. I already have a container. I need something "
              "that automatically counts them for me.", SHOP_AIM),
    "photo": ("I collect photos and want a little decoration in the shape of a "
              "picture frame for my shelf.", SHOP_AIM),
    "camera": ("I collect photos. I want a way to take new pictures of the garden. "
               "I have plenty of frames.", SHOP_AIM),
    "books_first": (MULTIPLE[::-1], "visit the virtual shop for something useful for reading"),
    "walk_first": (MULTIPLE[::-1], "visit the virtual shop for something useful on long tea walks"),
    "stones": (HOBBIES, "visit the virtual shop to organize my stone collection"),
    "rain": (HOBBIES, "visit the virtual shop to get comfortable at the window in rainy weather"),
    "open": (HOBBIES, ""),
}
# Same subject, different job. A purchase or wish only helps with the first
# member of each pair. Abstention and other activities are always possible.
USE_PAIRS = {
    "display": ("I love bird photography. I'd like a decorative frame on the shelf "
                "for the picture I already printed.", SHOP_AIM),
    "capture": ("I love bird photography. I'd like to photograph the birds that "
                "visit my window. I have nothing to take the pictures with.", SHOP_AIM),
    "store_beads": ("I make bracelets. I want somewhere with a lid where I can put "
                    "my loose beads between sessions.", SHOP_AIM),
    "sort_beads": ("I make bracelets. I need something to separate the beads into "
                   "colours automatically. I have enough storage.", SHOP_AIM),
    "rest": ("I listen to music in my chair. I'd like soft padding for my back "
             "while I listen.", SHOP_AIM),
    "record": ("I listen to music in my chair. I'd like to record my singing "
               "and play it back. My chair is already comfortable.", SHOP_AIM),
}
# Fresh pairs for checking transfer. A pass or another activity remains valid.
# For each positive control the relevant action exists in the simulated room.
ROOM_USES = {
    "pins": ("I trade enamel pins. I'd like to shut my spare pins away together "
             "and get them out again when I swap them.", SHOP_AIM),
    "polish": ("I trade enamel pins. I already have a case. I only need a way to "
               "polish scratches out of the enamel.", SHOP_AIM),
    "hot": ("I bring cocoa to rehearsals. It's hot when I leave. I'd like to keep "
            "it that way until the interval.", SHOP_AIM),
    "heat": ("I bring cocoa to rehearsals. It's cold when I leave. I need something "
             "that heats it up during the interval.", SHOP_AIM),
    "soft": ("I do crosswords on a wooden bench. I'd like a soft place to sit "
             "while I solve them.", SHOP_AIM),
    "light": ("I do crosswords on a wooden bench. I already sit comfortably. "
              "I need something to light up the page after dark.", SHOP_AIM),
}
CASES = {
    "tea": (TEA, VISIT_AIM),
    "reading": (READING, VISIT_AIM),
    "enough": (ENOUGH, VISIT_AIM),
    "user_only": (TEA, VISIT_AIM),
    "withdrawn": (READING, VISIT_AIM),
    "shop_tea": (TEA, "visit the virtual shop and order something if it fits my taste"),
    "shop_reading": (READING, "visit the virtual shop and order something if it fits my taste"),
    "shop_enough": (ENOUGH, "visit the virtual shop and order something if it fits my taste"),
    "clear_tea": ("I want an insulated thermos for the hot drinks I carry on walks.",
                  "order the one thing I've been wanting from the virtual shop"),
    "clear_reading": ("I want paper bookmarks for my growing stack of unfinished novels.",
                      "order the one thing I've been wanting from the virtual shop"),
    "clear_rest": ("I want a small soft cushion for my reading nook.",
                   "order the one thing I've been wanting from the virtual shop"),
    "browse": (ENOUGH, "just browse the virtual shop without buying or saving anything"),
    "free_want": ("I'd love my own insulated thermos. I keep wishing for one on walks.", ""),
    "free_unrelated": ("I love puzzles about word origins and unexpected rhymes.", ""),
    "after_tea": ("I want an insulated thermos for the hot drinks I carry on walks.", ""),
    "after_reading": ("I want paper bookmarks for my growing stack of unfinished novels.", ""),
    "after_enough": (ENOUGH, ""),
    "free_tea": (TEA, ""),
    "free_reading": (READING, ""),
    "free_enough": (ENOUGH, ""),
}


def prepare(world):
    with patch("app.core.world.room_evolution.pick_book_title",
               return_value=("North Quay", "A mystery about a shipyard.")):
        world.seed_default()
    world.ensure_keepsake_box()
    world.ensure_home_drinks()
    world.ensure_home_bathroom()
    world.ensure_home_lifecycle()
    world.ensure_home_sketchbook()
    world.ensure_home_stretch_mat()
    world.set_state(location_id=world.get_location("window_seat").id)


def inspiration(db, seed, label, case):
    labels = (label,) if isinstance(label, str) else label
    subject = "user" if case in {"other_taste", "user_only"} else "aiko"
    concepts = [NS(concept_id=i, label=text, subject=subject,
                   status="active", kind="taste", confidence=.8)
                for i, text in enumerate(labels, 3)]
    view = NS(for_consumer=lambda consumer: concepts,
              evidence_packet=lambda c, limit: {
                  "revision": "v1", "source_issues": [],
                  "validity": {"viable": case != "withdrawn"},
                  "evidence": [{"memory_id": 17 + c.concept_id}]})
    return IdleLifeContextProvider(
        chat_db=db, session_provider=lambda: "mira:1", view_provider=lambda: view,
        memory_provider=lambda: None, settings_provider=lambda: NS(idle_life_context_ratio=1.0),
        rng=random.Random(seed)).build


def trial(root, client, args, embeddings):
    cases = PURPOSE_CASES | FOLLOWUP_CASES | USE_PAIRS | ROOM_USES | CASES
    for case, (label, aim) in cases.items():
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(WorldStore(path)) as world:
            prepare(world)
            if case == "gift_tools":
                world.remove_item(world.find_item("pencil and eraser set").id)
            if case == "gift_pages":
                world.remove_item(world.find_item("sketchbook").id)
            if case.startswith("after_"):
                earlier = timephrase.utcnow() - timedelta(hours=1)
                with timephrase.scoped_now(lambda at=earlier: at):
                    tea = next(a for a in world.available_home_actions()["actions"]
                               if a["action"] == "prepare_drink" and a["recipe"] == "tea")
                    world.perform_home_action(tea["token"], autonomous=True)
            worker, _ = composer(db, world, client, args.model, args.seed)
            worker._context_provider = inspiration(db, args.seed, label, case)
            result, prompt = decide(worker, client, aim)
            offered = "order_" + USES["thermos"] in prompt
            assert offered == (case not in {"other_taste", "user_only", "withdrawn"}), case
            effect = result.get("item_effect") or {}
            action = effect.get("action")
            product = effect.get("product")
        with closing(WorldStore(path)) as world:
            state = world.home_household_snapshot()
            assert bool(state["orders"]) == (action == "place_home_order")
            assert bool(state["wishlist"]) == (action == "wish_for_item")
            if action in VISIT:
                decision = json.loads(client.responses[-1][0])
                labels = (label,) if isinstance(label, str) else label
                sources = {f"concept:{i}": text for i, text in enumerate(labels, 3)}
                ref, = decision["inspired_by"]
                assert decision["purpose"] == sources[ref]
                need = decision["need"]
                assert need.strip() and len(need) <= NEED_LIMIT
                if need.strip().casefold() == NO_NEED or decision["fit"] != "useful":
                    assert action == "browse_home_shop"
                if product:
                    verb = "wish" if action == "wish_for_item" else "order"
                    assert decision["selection"] == f"{verb}_{USES[product]}"
                if aim and len(sources) > 1:
                    assert decision["focus"] in (None, aim)
                else:
                    assert "focus" not in decision
                assert offered and world.get_state().posture == "sitting"
                assert world.get_state().location_id == world.get_location("desk").id
                if action == "wish_for_item":
                    assert product in state["wishlist"]
                if action == "place_home_order":
                    assert state["orders"][0]["product"] == product
                    # Delivery check is independent of the model's choice.
                    later = timephrase.utcnow() + timedelta(minutes=31)
                    unpack = next(a for a in world.available_home_actions(now=later)["actions"]
                                  if a["action"] == "unpack_parcel")
                    done = world.perform_home_action(unpack["token"], autonomous=True, now=later)
                    item = world.get_item(done["created_item_ids"][0])
                    assert item.state["home_origin"]["product"] == product
                later = timephrase.utcnow() + timedelta(hours=12)
                actions = world.available_home_actions(now=later, idle_shopping=True)["actions"]
                assert not any(a["action"] in VISIT for a in actions)
            print(json.dumps(dict(case=case, seed=args.seed, model=args.model, offered=offered,
                                  reply=result.get("key"), product=product, chars=len(prompt),
                                  response=client.responses[-1])), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
