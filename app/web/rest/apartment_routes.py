"""Giver-facing construction and calendar controls. Private drafts stay off the chat tools."""
from fastapi import HTTPException


def register(app, session):
    def store():
        if session.world_store is None:
            raise HTTPException(503, "world unavailable")
        return session.world_store

    @app.get("/api/world/apartment")
    def apartment():
        world = store()
        return {"season": world.apartment_settings(), "packages": world.authored_packages(),
                "surface_choices": world.surface_choices(),
                "boxes": world.rearrangeable_boxes(), "loans": world.drawing_loans("user"),
                "can_offer_personal_set": world.can_offer_personal_pencils()}

    @app.post("/api/world/apartment/surface")
    def arrange_surface(payload: dict):
        world = store()
        try:
            result = world.perform_home_action(payload.get("token"), user_surface=True)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        session._notify_world({"snapshot": world.snapshot()})
        return result

    @app.post("/api/world/apartment/loans")
    def drawing_loan(payload: dict):
        world = store()
        try:
            if payload.get("action") == "offer_personal_set":
                result = {"id": world.offer_personal_pencils()}
            else:
                result = world.act_on_loan("user", payload.get("item_id"), payload.get("version"),
                                           payload.get("action"))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        session._notify_world({"snapshot": world.snapshot()})
        return result

    @app.post("/api/world/apartment/rearrange")
    def rearrange(payload: dict):
        try:
            store().rearrange_boxes(payload.get("source_id"), payload.get("destination_id"),
                                    payload.get("item_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"moved": True}

    @app.post("/api/world/apartment/packages")
    def prepare(payload: dict):
        world = store()
        try:
            result = world.prepare_package(payload)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if result.get("delivered"):
            session.note_gift_received()
        if result.get("room_changed"):
            session._notify_world({"snapshot": world.snapshot()})
        return result

    @app.delete("/api/world/apartment/packages/{box_id}")
    def cancel_delivery(box_id: int):
        try:
            found = store().cancel_package(box_id)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        if not found:
            raise HTTPException(404, "Package not found.")
        return {"cancelled": True}

    @app.put("/api/world/apartment/season")
    def season(payload: dict):
        world = store()
        try:
            changed = world.reconcile_apartment(config=payload)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if changed:
            session._notify_world({"snapshot": world.snapshot()})
        return world.apartment_settings()
