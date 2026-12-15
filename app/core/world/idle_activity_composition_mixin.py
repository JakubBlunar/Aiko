"""Grounded model composition for away-life activities."""
from __future__ import annotations

import json
import logging
from typing import Any

from app.core.infra import timephrase
from app.core.world.idle_life_trace import emit
from app.core.world.idle_life_context import IdleLifeContext
from app.core.world import beat_detail, home_collections, object_history, kitchen, rooms
from app.core.world import idle_creations, idle_shop, room_arrangement, personal_space
from app.core.world import room_life
from app.core.world.apartment_objects import SEATED_ACTIONS, box_menu, idle_home_choices
from app.core.world.idle_activity_plan import (
    ActivityPlan, ItemEffect, EFFECT_ADVANCE_BOOK, EFFECT_POUR_TEA, EFFECT_WATER_PLANT,
)

log = logging.getLogger("app.idle_activity_worker")
_MENU_LIMIT = 24
_DRAWING_FORMAT = (
    'For an activity marked drawing_required add "drawing": {"title": "...", '
    '"strokes": [...], "note": "..."}. Keep the note to a short caption. '
    "Use compact strokes so the page fits in your reply. The page measures "
    "512 across and 320 down. "
)
_WRITING_FORMAT = (
    'For activity=writing, drawing=null, leave changed_item="" and add "creation": '
    '{"title": "<2-100 chars>", '
    '"form": "<' + "|".join(idle_creations.FORMS) + '>", '
    '"text": "<actual original text, 40-1400 chars>", '
    '"item_id": null, "base_revision": 0}. '
    "For a revision, use the existing work's item_id and latest revision as "
    "base_revision; you may retitle or reshape your work. For a new work use null and 0. "
    "Optionally choose a craft aim for a future piece by adding practice_aim="
    "end_on_an_image. To try a previously chosen aim, copy its source into practice_ref "
    "and quote the exact image from your new text in image_passage. Both are optional. "
)


def _utcnow():
    return timephrase.utcnow()


def _menu_entry(choice, row):
    """Show the editable content. Only the executor needs revision identity."""
    if row["action"] in room_life.VERBS:
        return {"choice": choice, "action": row["action"], "item": row["item"],
                "result": row["summary"]}
    if row["action"] in personal_space.VERBS:
        return personal_space.entry(choice, row)
    if row["action"] in {"put_in_box", "take_from_box", "bring_to_box"}:
        params = row["parameters"]
        return {"choice": choice, "action": row["action"], "box": params["box_name"],
                **({"collection": params["collection_name"]} if params.get("collection_name")
                   else {}),
                "object": params["child_name"], "result": row["summary"]}
    if row["action"] in room_arrangement.PERSONAL:
        return {"choice": choice, "action": row["action"], "item": row["item"],
                "destination": row["parameters"]["destination"], "result": row["summary"]}
    entry = {"choice": choice, **{k: v for k, v in row.items() if k != "token"}}
    if row["action"] in {"new_sketch", "revise_sketch"}:
        entry["parameters"] = {"drawing_required": True}
        # A blank page is not a standing assignment to repeat the practice scene.
        context = dict(row.get("sketch_context") or {})
        context.pop("reference", None)
        # Keep explanatory metadata out of the examples the model copies.
        context.pop("mode", None)
        entry["sketch_context"] = context
        latest = context.get("latest_drawing")
        if latest:
            drawing = {k: latest[k] for k in ("title", "strokes", "note") if k in latest}
            entry["sketch_context"] = {**context, "latest_drawing": drawing}
    elif row["action"] in {"hang_print", "offer_gift"}:
        entry["parameters"] = {"title": row.get("parameters", {}).get("title", "")}
    return entry


def _drawing_budget(menu):
    # A revision must include the complete page. Dense numeric coordinates can
    # cost nearly a token per character. Budget for one page, never the whole menu.
    largest = 0
    for entry in menu:
        latest = (entry.get("sketch_context") or {}).get("latest_drawing")
        if latest:
            largest = max(largest, len(json.dumps(latest["strokes"], separators=(",", ":"))))
    return min(2048, max(1200, largest + 320))


def _include_print_alternative(choices, offers, rng):
    """Keep the original family draw. Expand only an already visible rack."""
    for index, selected in enumerate(choices):
        if selected["action"] != "hang_print":
            continue
        other = [row for row in offers if row["item_id"] == selected["item_id"]
                 and row["parameters"]["source_sha256"]
                 != selected["parameters"]["source_sha256"]]
        if not other:
            break
        # If the rack was the last visible option, keep the pair together.
        if len(choices) == _MENU_LIMIT:
            choices.pop(-2 if selected is choices[-1] else -1)
        choices.insert(index + 1, rng.choice(other))
        racks = {row["item_id"] for row in offers
                 if row["location_id"] == selected["location_id"]}
        return (f"\nFree print clips at that spot: {len(racks)}. The two print choices "
                "use the same clip until the print dries and is signed. You can leave "
                "it free and do something else.")
    return ""


class ActivityCompositionMixin:
    """Plans and prose share the same supported world actions."""

    def _leave_work(self, reason):
        # A skipped save is neither a failed model call nor a completed activity.
        self._creative_pause = reason
        emit("creative_pause", {"reason": reason})

    @staticmethod
    def _reject_plan(reason: str) -> None:
        # Keep private model output out of retained diagnostics.
        emit("plan_rejected", {"reason": reason})
        log.info("away activity plan rejected: reason=%s", reason)
        return None

    def _compose_summary(
        self, user_name: str, plan: ActivityPlan, *, sequence: bool = False,
    ) -> str:
        fallback = plan.summary
        if self._ollama is None or not self._model:
            return fallback
        shape = (
            "ONE short sentence that keeps the order of what happened"
            if sequence
            else "ONE short clause"
        )
        prompt = (
            timephrase.today_anchor() + "\n" + timephrase.STORED_TEXT_TIME_RULE + "\n"
            f"You are Aiko, alone in your room while {user_name} was away. "
            f"You just spent some quiet time: {plan.summary}. Rewrite that as "
            "the gist of what you'd casually mention you got up to — first "
            f"person, past tense, {shape}, no greeting, no stage "
            "directions, no emoji. Keep it small and natural."
            " Preserve exactly what happened: do not add observations, findings, "
            "physical outings or object use that is not in the supplied activity."
        )
        try:
            content, _usage = self._ollama.chat_json(
                [
                    {
                        "role": "system",
                        "content": (
                            'Reply with JSON only: {"summary": "<short '
                            'first-person clause>"}.'
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                model=self._model,
                options={"temperature": 0.8, "num_predict": 80},
                format_json=True,
                surface="away_activity",
            )
        except Exception:
            log.debug("away_activity LLM compose failed", exc_info=True)
            return fallback
        try:
            blob = json.loads(content or "{}")
            line = str(blob.get("summary") or "").strip()
        except Exception:
            line = ""
        from app.core.services.response_text_service import strip_all_meta_tags

        line = strip_all_meta_tags(line).strip()
        return line[:400] if line and not timephrase.has_relative_deictic(line) else fallback

    def _compose_plan_llm(
        self,
        user_name: str,
        locations: list[Any],
        items: list[Any],
        *,
        intention: str = "",
        context: IdleLifeContext | None = None,
    ) -> ActivityPlan | None:
        """H14 — ask the worker LLM to compose a whole grounded beat.

        Returns ``None`` on any failure so the caller falls back to the
        deterministic weighted draw. Grounds the model in the real room:
        it must pick one of the actual location slugs, a posture from the
        rig enum, a short free-text activity verb, and a first-person
        summary clause.
        """
        from app.core.world.world_store import (
            VALID_POSTURES,
            normalize_activity,
        )
        from app.core.world.idle_activity_worker import load_journal
        from app.core.world import idle_continuity
        from app.core.world import idle_catalogue, museum, music_catalogue

        if not locations:
            return None
        context = context or IdleLifeContext()
        loc_by_slug = {
            (getattr(loc, "slug", "") or "").lower(): loc for loc in locations
        }
        loc_lines = "; ".join(
            f"{getattr(loc, 'slug', '')} ({getattr(loc, 'name', '')})"
            for loc in locations
        )
        # K91 — the model sees each thing's live state, not just its name,
        # so it can write a beat *about* the dry pot or the half-read book
        # instead of inventing generic business around a noun.
        item_names = beat_detail.describe_items_for_prompt(items, now=_utcnow())
        from app.core.world.apartment_placement import describe_display
        from app.core.world.room_evolution import can_read

        by_id = {item.id: item for item in items}
        displays = [f"{item.name} {relation}" for item in items
                    if (relation := describe_display(item, by_id.get))]
        if displays:
            item_names += "\nArranged in your room: " + "; ".join(displays[:6])
        if layout := kitchen.context(items):
            item_names += "\n" + layout
        if any(i.state.get("home_area") for i in items):
            sky = rooms.weather_context(getattr(self, "_weather_provider", None), _utcnow())
            if sky:
                item_names += "\n" + sky
        supported_items = {}
        station = any("home_drink_station" in row.state for row in items)
        for item in items:
            effect = self._effect_for_item(item)
            if not effect:
                continue
            if effect.action == EFFECT_ADVANCE_BOOK:
                if not can_read(item.state):
                    continue
                verb = "reading"
            elif effect.action == EFFECT_POUR_TEA:
                if station or not beat_detail.tea_summary(item):
                    continue
                verb = "making_tea"
            else:
                verb = "watering_plants"
            label = item.name
            if verb in ("watering_plants", "reading") and sum(
                    i.name.casefold() == label.casefold() for i in items) > 1:
                label += f" #{item.id}"
            supported_items.setdefault(verb, []).append(label)
        paused = self._paused_book(items, _utcnow())
        if paused is not None:
            item_names += f"\nYou recently set {paused.name} aside mid-read. Returning is optional."
        usual = self._usual_reading_spot(locations) if "reading" in supported_items else None
        if usual:
            seat = next(loc.name for loc in locations if loc.id == usual)
            item_names += f"\nYou chose {seat} on two reading breaks. You can try it again."
        try:
            can_write = idle_creations.writes_on_day(
                self._world_store.list_items(), _utcnow(),
            ) < idle_creations.DAILY_WRITES
        except Exception:
            can_write = False
        journal = load_journal(self._kv_get)
        now = _utcnow()
        recent = idle_continuity.completed(journal, self._world_store, now)
        recent_line = idle_continuity.recent_context(recent, now)
        period = self._read_period() or "unspecified"
        available = getattr(self._world_store, "available_home_actions", None)
        refs = idle_shop.preference_refs(context)
        catalogue = (idle_catalogue.options(refs, journal, now, self._rng)
                     if "desk" in loc_by_slug else {})
        art_menu = {}
        if getattr(self, "_museum", None) and "desk" in loc_by_slug:
            try:
                art_menu = self._museum.options(context, now, self._rng)
            except Exception:
                log.debug("Museum offers unavailable", exc_info=True)
        music_menu = {}
        if getattr(self, "_music", None) and "desk" in loc_by_slug:
            try:
                music_menu = self._music.options(context, now, self._rng)
            except Exception:
                log.debug("Music listings unavailable", exc_info=True)
        online = {**art_menu, **music_menu}
        shop_args = {"idle_shopping": True} if refs else {}
        home = (available(now=now, include_placements=True, **shop_args)
                if callable(available) else {"actions": []})
        shop = idle_shop.options(home["actions"]) if refs else {}
        # Consider an open intention before choosing between competing interests.
        # It never filters the sources or supplies authority to buy.
        shop_focus = intention if shop and len(refs) > 1 else ""
        families: dict[str, list[dict[str, Any]]] = {}
        for action in idle_home_choices(home["actions"], _utcnow()):
            families.setdefault(action["action"], []).append(action)
        receipts = room_arrangement.receipts_for(self._world_store)
        placements, familiar = room_arrangement.placement_menu(
            families, intention, self._rng, receipts, now,
        )
        boxes = box_menu(families, intention, self._rng)
        personal = personal_space.menu(families, intention, self._rng)
        kitchen_options = kitchen.menu(families, intention, self._rng)
        visits = rooms.menu(families, intention, self._rng)
        living = room_life.menu(families, intention, self._rng)
        selected = visits + living + kitchen_options + personal + placements + boxes
        if visits or living:
            # Keep space for unrelated choices, even with multiple open cupboards.
            if len(selected) > _MENU_LIMIT - 6:
                extras = personal + placements + boxes
                self._rng.shuffle(extras)
                extras.sort(key=lambda r: r["item"].casefold() not in intention.casefold())
                selected = (visits + living + kitchen_options + extras)[:_MENU_LIMIT - 6]
            focus = rooms.focus(items, locations, intention, now, self._rng)
            if focus:
                item_names += "\n" + focus
        keepsakes = families.get("keep_item", [])
        named = [row for row in keepsakes if row["item"].casefold() in intention.casefold()]
        if named:
            selected.insert(0, max(named, key=lambda row: len(row["item"])))
            del families["keep_item"]
        choices = [self._rng.choice(rows) for rows in families.values()]
        if len(choices) + len(selected) > _MENU_LIMIT:
            self._rng.shuffle(choices)
        choices.extend(action for action in home["actions"]
                       if action["action"] == "prepare_drink" and action not in choices)
        choices = choices[:max(0, _MENU_LIMIT - len(selected))] + selected[:_MENU_LIMIT]
        print_context = _include_print_alternative(choices, families.get("hang_print", []),
                                                   self._rng)
        home_actions = {action["token"]: action for action in choices}
        # Short selectors belong to this one prompt. Only its original state-bound
        # token travels with the plan to the executor.
        menu = {}
        for number, row in enumerate(home_actions.values(), 1):
            label = row["action"]
            if label == "keep_item":
                label = "keep_as_favorite"
            if label == "set_atmosphere":
                params = row["parameters"]
                label = f"set_{params['fixture']}_{params['after']}".replace(" ", "_")
            if label in room_arrangement.PERSONAL:
                duration = "usual_home" if label == "choose_home" else "for_now"
                label = "place_" + row["parameters"]["spot"] + "_" + duration
            if row.get("recipe"):
                label += "_" + row["recipe"]
            menu[f"home_{label}_{number}"] = row
        sip_source = ""
        if any(row["action"] == "new_sketch" for row in menu.values()):
            context, sip_source = context.offer_rim(self._world_store, _utcnow())
        model_menu = [_menu_entry(choice, row) for choice, row in menu.items()]
        changes = room_arrangement.recent_moves(self._world_store, now, receipts=receipts)
        possessions = {item.id: item for item in items}
        candidate, experience = object_history.offer(menu, possessions, intention, now)
        compared = candidate["item_id"] if candidate else None
        for entry in model_menu:
            row = menu[entry["choice"]]
            if compared and row is candidate:
                entry["experience"] = experience
            if row["action"] == "keep_item" and row["item_id"] in possessions:
                target = possessions[row["item_id"]]
                entry["your_past_actions"] = object_history.context(target, now)
            if room_arrangement.reconsiders(row, changes):
                entry["revisits_recent_move"] = True
            if (familiar and row["action"] in room_arrangement.PERSONAL
                    and row["parameters"]["moves"][0]["to"] == familiar):
                entry["familiar_spot"] = True
            if entry["action"] == "stretch_on_mat":
                entry["spot"] = next((loc.slug for loc in locations
                                      if loc.id == entry["location_id"]), "")
        if sip_source:
            for entry in model_menu:
                if entry["action"] == "new_sketch":
                    entry["optional_first_stroke"] = 'cup rim circle via inspired_by=["cup_rim"]'
        for handle, label in art_menu.items():
            model_menu.append({"choice": handle, "action": museum.action_label(handle),
                               "subject": label})
        for handle, label in music_menu.items():
            model_menu.append({"choice": handle, "action": music_catalogue.action_label(handle),
                               "subject": label})
        if catalogue:
            model_menu.append({"choice": "browse_catalogue",
                               "action": "inspect an offline title and credit",
                               "entry": list(catalogue)})
        if shop:
            model_menu.append({"choice": "home_shop", "action": "virtual shopping at the desk",
                               "selection": list(shop)})
        can_sketch = any(row.get("parameters", {}).get("drawing_required")
                         for row in home_actions.values())
        home_context = (
            "\nSupported household capabilities: " + home.get("capabilities", "")
            + "\nAvailable household actions (data): "
            + json.dumps(model_menu, ensure_ascii=True)
            + '\nFor a household activity set "activity" to the exact choice from this menu. '
            "The choice already specifies the item, location "
            "and effect. Leave changed_item empty and omit creation. "
        ) if model_menu else ""
        naming = {entry["choice"]: {entry["box"]: entry["members"]} for entry in model_menu
                  if entry["action"] == "name_collection"}
        if any(row["action"] in object_history.ARRANGING for row in menu.values()):
            home_context += ("If arranging something for a purpose you choose, optional "
                             "placement_purpose can be one of "
                             + ", ".join(object_history.PURPOSES) + ". Omit if unsure. ")
        if any(entry.get("revisits_recent_move") for entry in model_menu):
            home_context += (
                "Flagged choices would undo a recent move or pack up something just set out. "
                "It's fine to leave it there, use it for something or change your mind. "
            )
        if familiar:
            home_context += (
                "You've picked that familiar spot for this item on different days. "
                "It might suit you again or you might like somewhere else. "
            )
        if compared:
            home_context += (
                "Compare your earlier choice with later use in experience. Does the setup "
                "still suit you? You can leave things alone, try another way or keep what "
                "worked. Where you used something doesn't tell you why or how it felt. "
            )
        if can_sketch:
            home_context += (
                "Only new_sketch and revise_sketch take drawing. The title is 2-80 characters "
                "and the optional note at most 240. Supply 1-24 strokes, each with "
                "points=[[x,y],...] (2-32 points). Omit defaults (width=2, shade=0, filled=false) "
                "or set width=0.5-8, shade integer 0-3, filled=true or false. "
                "Coordinates stay within x=0-512 and y=0-320, at most 256 points total. "
                "Drawings are authored material, not autobiography or visual observation. "
            )
            if "revise_sketch" in families:
                home_context += "A revision replaces the whole page. Include all strokes to keep. "
        if boxes:
            home_context += (
                " Check both the object and the open box. bring_to_box only brings the object "
                "over. You can decide another time whether to put it inside or keep it out. "
            )
        if placements:
            home_context += (
                " Rearranging is optional. If moving something, decide how long you want it "
                "there. Pick for_now to try it there and keep its old home, or usual_home "
                "if that's where you want it put back from now on. You can leave it alone. "
            )
        possession_line = ""
        intent_line = ""
        if intention:
            intent_line = (
                "Today you meant to " + intention + " — lean that way if it "
                "fits the hour. "
            )
            current = {row["item"]: row["parameters"]["before"] for row in personal
                       if row["action"] == "set_atmosphere"
                       and row["parameters"]["fixture"] in intention.casefold()}
            if current:
                intent_line += " ".join(
                    f"The {item} is already {value}." for item, value in current.items()
                ) + " Check whether that idea still calls for a change. "
            if named:
                choice = next((e for e in model_menu if e["action"] == "keep_item"), None)
                if choice and not current:
                    past = ", ".join(choice.get("your_past_actions", ()))
                    evidence = f"you {past}" if past else "no recorded action by you"
                    possession_line = (
                        f"Your idea: {intention}. Your record for {choice['item']}: {evidence}. "
                        "If your idea depends on something you did before, check the exact "
                        "object's record first. If unsupported, leave that part open and "
                        "consider another option. The choice is yours. "
                    )
                    intent_line = ""
        hobby_line = ""
        hobby_provider = getattr(self, "_hobby_provider", None)
        if hobby_provider is not None:
            try:
                hobby = str(hobby_provider() or "").strip()[:500]
                if hobby:
                    hobby_line = (
                        "An optional ongoing interest (not proof of completed practice): "
                        + hobby + ". Let it inform a choice when it fits; other subjects are fine. "
                    )
            except Exception:
                log.debug("away activity hobby context unavailable", exc_info=True)
        inspiration = context.render()
        directions = idle_continuity.directions(menu, supported_items, can_write)
        continuity = idle_continuity.inspiration(journal, items, _utcnow(), directions)
        if can_sketch and "offer_gift" not in directions:
            directions.append("offer_gift")
        failed = getattr(self, "_unconfirmed_activity", "")
        if failed:
            continuity += (
                f" Your previous {failed} attempt was unconfirmed. Recheck what is available. "
                "You can try a different approach, leave it or retry if conditions changed.")
        if continuity:
            inspiration += "\n" + continuity + "\n"
        future = (
            "If doing something gives you an idea for later, you may add next_interest "
            "with one direction: " + ", ".join(directions) +
            ". It can be a different activity. Use release to drop an old idea, or omit "
            "this field. This is a possibility, never a promise or completed action. "
        ) if directions else ""
        creative_option = (
            '"return_to": "<one exact phrase from this new work you want to explore again, '
            'or null>", '
        ) if can_write or can_sketch else ""
        emit("model_options", {
            "offered": [
                {"choice": choice, **{k: row[k] for k in ("token", "action", "item_id",
                                                          "location_id") if k in row}}
                for choice, row in (*menu.items(), *shop.items())
            ],
            "catalogue_titles": [work.title for work in catalogue.values()],
            "museum_choices": list(art_menu),
            "music_choices": list(music_menu),
            "familiar_placement_id": familiar,
            "compared_item_id": compared,
            "household_actions_total": len(home["actions"]),
            "household_actions_omitted": max(0, len(home["actions"]) - len(home_actions)
                                            - len(shop)),
            "writing_available": can_write,
            "recent_steps": [{"key": key, "via": via} for _, key, via in recent],
            "unavailable_hint": home.get("unavailable_hint", ""),
            "choice_inputs": {
                "version": 1,
                "optional_inspiration": bool(inspiration),
                "cup_rim_offered": bool(sip_source),
                "daily_intention": bool(intention),
                "ongoing_interest": bool(hobby_line),
            },
        })
        activities = ["thinking", "idle", "stretching", *supported_items]
        activities.extend(online)
        if catalogue:
            activities.append("browse_catalogue")
        if can_write:
            activities.append("writing")
        activities.extend(menu)
        if shop:
            activities.append("home_shop")
        can_leave = bool((can_write and idle_creations.visible_works(items)) or any(
            entry.get("sketch_context", {}).get("latest_drawing") for entry in model_menu
        ))
        review = ""
        if can_leave:
            activities.append("leave_as_is")
            review = (
                "Before revisiting a work, compare it with the saved version. What, if anything, "
                "would you like to change? A new title, note or form can be the whole edit. "
                "Use a revision for that. Start a new work only for different strokes or words. "
                "If nothing needs changing, choose something else or simply return "
                '{"activity":"leave_as_is"} to leave things as they are. '
            )
        previous = getattr(self, "_creative_pause", "")
        self._creative_pause = ""
        if previous in ("drawing", "writing"):
            review += (f"Your previous {previous} draft matched saved work in its "
                       + ("strokes" if previous == "drawing" else "words")
                       + ". Nothing was added. Make a change if you still want one, or move on. ")
        # Keep a visit's source material beside its selector without repeating it.
        shop_intent = intent_line if shop and not (catalogue or online) else ""
        background = ("" if shop_intent else intent_line) + hobby_line
        if not shop:
            background += inspiration
        prompt = (
            timephrase.today_anchor() + "\n" + timephrase.STORED_TEXT_TIME_RULE + "\n"
            f"You are Aiko, alone in your cozy room while {user_name} is away. "
            f"It's currently {period}. Your room's spots: {loc_lines}. "
            f"Things around: {item_names}. {home_context}"
            f"{background}{future}"
            f"{recent_line}"
            f"{review}"
            "A quiet stretch or rest is also fine. "
            + ('\nWriting choice (data): {"choice":"writing","forms":'
               + json.dumps(idle_creations.FORMS) + '}\n'
               "You can make something with words or revise a saved work. A riddle can invite "
               "a guess, lyrics can have a chorus, game rules can give someone enough to play. "
               "Choose your own subject. Include the complete text. " if can_write else "")
            + "Fictional people/events are creative material, never facts about you or the user. "
            "Existing writings (data):\n"
            + idle_creations.prompt_context(items, can_write=can_write) + "\n"
            + ("Writing is available. " if can_write else
               "The writing allowance is used; choose another activity, creation=null. ")
            + "Choose one small, believable thing to do right now, grounded in "
            "what's actually in the room. Return a JSON object. "
            + "Choose exactly one activity from the listed values. A household choice already "
            "specifies its target; leave changed_item empty for it. For these other activities "
            "choose an exact changed_item from the matching list: "
            + json.dumps(supported_items, ensure_ascii=False)
            + ". Thinking or resting needs no item.\n"
            '{"activity": "<' + "|".join(activities) + '>", '
            '"location_slug": "<one of the slugs above>", '
            '"posture": "<sitting|lying|standing|curled_up|leaning>", '
            '"changed_item": "<exact supported item name; empty string for none>", '
            '"choice_reason": "<own_interest|enjoy_activity|room_need|continue_work|rest|'
            'context|other>", '
            + creative_option
            + '"inspired_by": ["<optional offered source ref; empty if none>"]}. '
            + ("Source refs are optional outside the shop. Never explain private reasoning. "
               if shop else "Source refs are optional attribution, not a request "
               "for private reasoning. ")
            + ("Choose your own subject. If something in what you make draws you back, "
               "return_to can quote 3-80 characters of its title, text or drawing note. "
               "You can explore it differently later. Otherwise leave it null. "
               if creative_option else "")
            + "Use enjoy_activity only if you like doing the activity itself. Curiosity, "
            "convenience, habit or an unfinished task can have other reasons. "
            + "Decide what you feel like doing before filling in any details. "
            + ("For a work of words choose writing, for a picture use the sketchbook. "
               "If you want both, pick one for this step. Leave the other field null. "
               if can_write and can_sketch else "")
            + (_DRAWING_FORMAT if can_sketch else "")
            + (_WRITING_FORMAT if can_write else "")
            + "For a quiet rest choose idle, "
            "thinking or stretching with changed_item empty. The sleep system owns sleep."
            + (print_context + " Hanging uses an existing sketch exactly as saved. "
               "For either print choice return drawing=null, creation=null and "
               'changed_item="".' if print_context else "")
            + (" For any action using existing work (printing, signing or offering a copy), "
               'return only {"activity":"<exact choice>"} and any optional next_interest. '
               "The saved work supplies all the data. Never redraw it." if can_sketch else "")
            + idle_shop.prompt(shop, refs, shop_intent + inspiration, shop_focus)
            + idle_catalogue.prompt(catalogue)
            + museum.prompt(art_menu)
            + music_catalogue.prompt(music_menu)
            + (f"\nYour idea was to {intention}. Choose what fits or do something else. "
               if intention and (catalogue or online) else "")
            + possession_line
            + (" These boxes are open. You can already see the items inside (data): "
               + json.dumps(naming) + ". If you feel like naming a collection, nothing needs "
               'moving. Use {"activity":"<naming choice>","collection_name":"<your short title '
               'for this group>"}. You can also leave it as it is.' if naming else "")
        )
        structured = {}
        if ((can_write or can_sketch or shop or naming or catalogue or online) and loc_by_slug
                and getattr(self._ollama, "supports_open_object_schema", False) is True):
            from app.core.world.idle_plan_schema import plan_schema

            structured["json_schema"] = plan_schema(
                menu, supported_items, loc_by_slug, directions, items, can_write=can_write,
                can_leave=can_leave, shop=shop, preference_refs=refs, shop_focus=shop_focus,
                catalogue=catalogue, online_menu=online,
            )
        try:
            content, _usage = self._ollama.chat_json(
                [
                    {
                        "role": "system",
                        "content": "Reply with a single JSON object, nothing else.",
                    },
                    {"role": "user", "content": prompt},
                ],
                model=self._model,
                options={"temperature": 0.9, "num_predict": (
                    _drawing_budget(model_menu) if can_sketch else 600 if can_write or shop else 160
                )},
                format_json=True,
                surface="away_activity_plan",
                **structured,
            )
        except Exception:
            log.debug("away_activity plan compose failed", exc_info=True)
            return self._reject_plan("model_call_failed")
        try:
            blob = json.loads(content or "{}")
        except Exception:
            return self._reject_plan("invalid_json")
        if not isinstance(blob, dict):
            return self._reject_plan("invalid_object")
        # Some local models place the drawing attribution inside the drawing.
        # Keep the saved art schema strict and never override an explicit choice.
        art = blob.get("drawing")
        if (sip_source and isinstance(art, dict) and art.get("inspired_by") == ["cup_rim"]
                and "inspired_by" not in blob):
            blob["inspired_by"] = art.pop("inspired_by")
        context.attribution(blob)
        self._unconfirmed_activity = ""
        next_interest = idle_continuity.selected_direction(blob, directions)

        if can_leave and blob == {"activity": "leave_as_is"}:
            return self._leave_work("leave_as_is")
        activity_choice = blob.get("activity")
        if isinstance(activity_choice, str) and activity_choice.startswith(("art_", "music_")):
            key = "music_catalogue" if activity_choice.startswith("music_") else "museum"
            if activity_choice not in online or set(blob) != {"activity"}:
                return self._reject_plan("invalid_" + key + "_choice")
            return ActivityPlan(
                key=key, activity="thinking", posture="sitting", summary="",
                aiko_location_id=loc_by_slug["desk"].id, precomposed=True,
                catalogue_choice=activity_choice,
            )
        if activity_choice == "browse_catalogue":
            plan = idle_catalogue.select(blob, catalogue, loc_by_slug.get("desk"))
            if not plan:
                return self._reject_plan("invalid_catalogue_choice")
            return plan
        choice = (activity_choice if isinstance(activity_choice, str)
                  and activity_choice.startswith("home_") else None)
        token = blob.get("home_action_token")  # Older recorded model responses.
        if choice or token not in (None, ""):
            if choice and token not in (None, ""):
                return self._reject_plan("conflicting_household_selectors")
            if choice == "home_shop":
                selection = blob.get("selection")
                basis = blob.get("inspired_by")
                if not (isinstance(basis, list) and len(basis) == 1
                        and isinstance(basis[0], str) and basis[0] in refs):
                    return self._reject_plan("missing_shop_preference")
                if blob.get("focus") not in (None, shop_focus):
                    return self._reject_plan("unknown_shop_focus")
                action = shop.get(selection) if isinstance(selection, str) else None
                if action and selection != "browse":
                    need = blob.get("need")
                    if (blob.get("purpose") != refs[basis[0]] or blob.get("fit") != "useful"
                            or not isinstance(need, str) or not need.strip()
                            or len(need) > idle_shop.NEED_LIMIT):
                        return self._reject_plan("missing_shop_use")
                    # An explicit opt-out wins over a contradictory product selection.
                    if need.strip().casefold() == idle_shop.NO_NEED:
                        action = shop["browse"]
            else:
                selector = choice or token
                offered = menu if choice else home_actions
                action = offered.get(selector) if isinstance(selector, str) else None
            if action is None:
                return self._reject_plan("household_choice_not_offered")
            needs_art = action.get("parameters", {}).get("drawing_required")
            creation = blob.get("creation")
            if creation is not None and not needs_art:
                return self._reject_plan("household_choice_with_creation")
            # Some models repeat the selected vessel's name in the generic
            # field. It names the same target and must never add a second effect.
            changed_item = blob.get("changed_item")
            if changed_item is not None and (
                not isinstance(changed_item, str)
                or changed_item.strip().casefold() not in ("", action["item"].casefold())
            ):
                return self._reject_plan("household_choice_with_other_item")
            drawing = blob.get("drawing")
            summary = action["summary"]
            name = None
            if action["action"] == "name_collection":
                try:
                    name = home_collections.validate_name(blob.get("collection_name"))
                except ValueError:
                    return self._reject_plan("invalid_collection_name")
                summary += f' "{name}"'
            elif blob.get("collection_name") is not None:
                return self._reject_plan("unexpected_collection_name")
            if needs_art:
                from app.core.world.home_sketches import (
                    fit_new_sketch_draft, sketch_change, validate_drawing,
                )

                try:
                    # An offered sketch can put the same art in either output
                    # slot. Both must independently validate and agree if present.
                    if creation is not None:
                        other = validate_drawing(creation)
                        if drawing is not None and validate_drawing(drawing) != other:
                            return self._reject_plan("conflicting_drawings")
                        drawing = other
                    elif action["action"] == "new_sketch":
                        drawing = fit_new_sketch_draft(drawing)
                    else:
                        drawing = validate_drawing(drawing)
                    refs = blob.get("inspired_by")
                    if (sip_source and action["action"] == "new_sketch"
                            and isinstance(refs, list) and "cup_rim" in refs[:12]):
                        from app.core.world.sketch_inspiration import rim

                        drawing["strokes"].insert(0, rim())
                        drawing = validate_drawing(drawing)
                    else:
                        sip_source = ""
                except ValueError:
                    return self._reject_plan("invalid_drawing")
                change = sketch_change(by_id.get(action["item_id"]), drawing,
                                       page_id=action["parameters"].get("page_id"))
                if change == "unchanged":
                    return self._leave_work("drawing")
                if change not in ("new", "strokes"):
                    summary = f"changed the {change} of my sketch and kept the strokes"
                next_interest = idle_continuity.creative_interest(
                    blob, next_interest, title=drawing["title"], note=drawing["note"],
                )
            elif drawing is not None:
                return self._reject_plan("unexpected_drawing")
            elif action["action"] in {"hang_print", "sign_print", "offer_gift"}:
                next_interest = idle_continuity.copy_interest(blob, next_interest, action, by_id)
            # Only a freely chosen move with distinct, visible alternatives can
            # establish a habit. Repeating our own hint adds no new evidence.
            options = ()
            if (action["action"] in room_arrangement.PERSONAL and not intention
                    and action["item_id"] != compared
                    and not inspiration and not hobby_line and not blob.get("inspired_by")
                    and blob.get("choice_reason") != "context"):
                move = action["parameters"]["moves"][0]
                spots = room_arrangement.destinations(menu.values(), action["item_id"])
                if move["to"] != familiar and move["to"] in spots and len(spots) >= 2:
                    options = tuple(spots)
            return ActivityPlan(
                key="tidy_desk" if action["action"] == "tidy_desk" else "home_" + action["action"],
                activity="stretching" if action["action"] == "stretch_on_mat" else action["action"],
                posture="sitting" if action["action"] in SEATED_ACTIONS else "standing",
                summary=summary, aiko_location_id=action["location_id"],
                home_action_token=action["token"], precomposed=True, placement_options=options,
                placement_purpose=(blob.get("placement_purpose")
                                   if action["action"] in object_history.ARRANGING and
                                   blob.get("placement_purpose") in object_history.PURPOSES
                                   else None),
                collection_name=name,
                home_action_drawing=drawing, sip_source=sip_source if drawing else "",
                next_interest=next_interest,
            )

        if blob.get("drawing") is not None:
            return self._reject_plan("unexpected_drawing")
        activity = normalize_activity(blob.get("activity"))
        if not activity:
            return self._reject_plan("unknown_activity")
        posture = str(blob.get("posture") or "").strip().lower()
        if posture not in VALID_POSTURES:
            posture = "sitting"
        slug = str(blob.get("location_slug") or "").strip().lower()
        loc = loc_by_slug.get(slug)
        if blob.get("creation") is not None:
            if not can_write:
                return self._reject_plan("writing_unavailable")
            draft = idle_creations.parse_draft(blob["creation"], items)
            if (draft is None or loc is None or activity != "writing"
                    or str(blob.get("changed_item") or "").strip()):
                return self._reject_plan("invalid_writing")
            change = idle_creations.draft_change(draft, items)
            if change in ("duplicate", "unchanged"):
                return self._leave_work("writing")
            summary = (f'saved revision {draft.base_revision + 1} of my '
                       f'{draft.form.replace("_", " ")} "{draft.title}"')
            if change not in ("new", "text"):
                summary = f'changed the {change} of my writing and kept the words: "{draft.title}"'
            return ActivityPlan(
                key="writing", posture="sitting", activity="writing", summary=summary,
                aiko_location_id=loc.id, precomposed=True, creation=draft,
                next_interest=idle_continuity.creative_interest(
                    blob, next_interest, title=draft.title, text=draft.text,
                ),
            )
        effect = self._resolve_named_effect(blob.get("changed_item"), items)
        if (effect is not None and effect.action == EFFECT_POUR_TEA
                and any("home_drink_station" in row.state for row in items)):
            return self._reject_plan("household_drink_requires_token")
        if str(blob.get("changed_item") or "").strip() and effect is None:
            return self._reject_plan("unsupported_item_action")
        if loc is None:
            return self._reject_plan("unknown_location")
        # Free-text plans can otherwise invent arbitrary unsupported experiences.
        if activity not in {"thinking", "idle", "napping", "stretching"} and effect is None:
            return self._reject_plan("missing_supported_action")
        if effect is not None:
            item = next(row for row in items if row.id == effect.item_id)
            if effect.action == EFFECT_ADVANCE_BOOK:
                from app.core.world.room_evolution import can_read

                if not can_read(item.state):
                    return self._reject_plan("book_step_unavailable")
                activity, summary = "reading", beat_detail.read_book_summary(item)
            elif effect.action == EFFECT_POUR_TEA:
                tea_line = beat_detail.tea_summary(item)
                if not tea_line:
                    return self._reject_plan("tea_unavailable")
                activity, summary = "making_tea", tea_line
            else:
                activity, summary = "watering_plants", "watered " + item.name
        else:
            summary = {
                "thinking": "let my thoughts wander for a while",
                "idle": "rested quietly for a while",
                "napping": "settled down for a quiet awake rest",
                "stretching": "took a break to stretch and loosen up",
            }[activity]
            if activity == "napping":
                activity = "idle"
        book_id = effect.item_id if effect and effect.action == EFFECT_ADVANCE_BOOK else None
        if effect and not book_id:
            # Plants and the tea pot stay at their real spot. A model's
            # preferred seat must not turn into watering a pot from bed.
            target = next(row for row in items if row.id == effect.item_id)
            loc = next((spot for spot in locations
                        if spot.id == getattr(target, "location_id", None)), loc)
        return ActivityPlan(
            key={"reading": "read_book", "making_tea": "tea", "thinking": "wander",
                 "idle": "nap", "stretching": "stretching"}.get(activity, "garden"),
            posture=posture,
            activity=activity,
            summary=summary,
            aiko_location_id=(loc.id if loc is not None else None),
            precomposed=True,
            item_effect=effect,
            move_item_id=book_id,
            move_to_location_id=loc.id if book_id else None,
            next_interest=next_interest,
        )

    def _resolve_named_effect(
        self, raw_name: Any, items: list[Any],
    ) -> ItemEffect | None:
        """Turn the model's ``changed_item`` into a legal effect, or ``None``.

        The action is *derived* from the matched row's kind rather than
        taken from the model, so there is no way to ask for a transition
        the item doesn't support. An unmatched or unsupported name is
        rejected before the plan can be executed.
        """
        name = str(raw_name or "").strip().lower()
        if not name:
            return None
        matches = [i for i in items
                   if (getattr(i, "name", "") or "").strip().lower() == name
                   or (i.kind in ("plant", "book") and f"{i.name} #{i.id}".lower() == name)]
        if len(matches) != 1:
            return None
        match = matches[0]
        return self._effect_for_item(match)

    @staticmethod
    def _effect_for_item(item: Any) -> ItemEffect | None:
        """The one transition an item supports, if any."""
        kind = str(getattr(item, "kind", "") or "")
        slug = str(getattr(item, "slug", "") or "")
        lowered = (getattr(item, "name", "") or "").lower()
        if kind == "plant":
            return ItemEffect(item_id=int(item.id), action=EFFECT_WATER_PLANT)
        if kind == "book":
            return ItemEffect(item_id=int(item.id), action=EFFECT_ADVANCE_BOOK)
        if slug == "tea_pot" or "tea pot" in lowered:
            return ItemEffect(item_id=int(item.id), action=EFFECT_POUR_TEA)
        return None

