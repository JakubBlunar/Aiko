"""Small durable checkpoints for chat watering, keyed by the original user row."""
from contextvars import ContextVar
import hashlib
import json

from app.core.infra import timephrase
from app.core.world.home_actions_mixin import WATERING_KEY, save_receipts


action_message: ContextVar[int | None] = ContextVar("action_message", default=None)


def checkpoint(store, item, target, step, *, arrived=None):
    """Reserve before moving. A replay returns the prior step without repeating work."""
    message = action_message.get()
    if not message:
        return None
    request = hashlib.sha256(target.casefold().encode()).hexdigest()
    slug = hashlib.sha256(item.slug.casefold().encode()).hexdigest()
    conn = store._get_conn()
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value FROM kv_meta WHERE key=?", (WATERING_KEY,)).fetchone()
        receipts = json.loads(row[0]) if row else []
        prior = next((r for r in receipts if r["message"] == message and
                      (r["item"] == item.id or r["request"] == request or r["slug"] == slug)), None)
        if step == "started":
            if prior:
                return prior
            prior = {"message": message, "item": item.id, "request": request, "slug": slug}
            receipts.append(prior)
        elif not prior or prior["item"] != item.id:
            return None
        prior["step"] = step
        if arrived:
            prior.update(location=arrived.location_id, stamp=arrived.updated_at)
        save_receipts(conn, WATERING_KEY, receipts, timephrase.utcnow())
    return None
