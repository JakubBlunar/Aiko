"""Carry a goal invitation through the conversation that actually used it."""
import json
import re

from app.core.conversation import wants_ledger
from app.core.conversation.thread_ownership import _cosine
from app.core.infra import timephrase
from app.core.world.keepsake_box import slip_revision


BOX_OFFER = "Keepsake option for this moment:"
BOX_CONTEXT = "Shared keepsake box on the apartment bookshelf."


def keepsake_direction(summary):
    return bool(re.search(r"\b(?:keepsakes?|shared memories|memories together|"
                          r"(?:save|keep|record|collect|preserve) (?:our|shared) "
                          r"(?:moments|memories)|(?:save|record|write down|preserve|"
                          r"keep a (?:written )?record of) (?:the )?"
                          r"(?:moments|memories|occasions) (?:that )?we(?:'ve)? "
                          r"share(?:d)?)\b", summary, re.I))


def selected_goal_box_context(session, want, *, include_note=False):
    """Resolve the selected goal itself. Progress wording can mention any object."""
    if want.source != "goal":
        return ""
    prefix, _, mid = want.source_ref.partition(":")
    store = getattr(session, "_memory_store", None)
    if prefix != "goal" or not mid.isdecimal() or store is None:
        return ""
    goal = store.get(int(mid))
    if goal is None or goal.kind != "goal":
        return ""
    return box_context(session, goal.content, include_note=include_note)


def curiosity_box_context(session, direction):
    """Ground a question about keeping shared moments without opening anyone's slips."""
    if not re.search(
        r"\b(?:(?:our|the shared) keepsake box|"
        r"(?:keep|save|record|collect|preserve|store) (?:our|shared) (?:moments|memories)|"
        r"(?:shelf|shelves|place|box|home|space) (?:for|of|to (?:keep|save|store)) "
        r"(?:our |shared )?(?:memories|moments))\b", direction, re.I,
    ):
        return ""
    world = getattr(session, "_world_store", None)
    if world is None or world.keepsake_box_item() is None:
        return ""
    return (BOX_CONTEXT + " It already gives you both a place to keep moments. "
            "If that answers your question, you can follow the conversation.")


def selected_want_box_context(session, want, *, include_note=False):
    if want.source == "curiosity_seed":
        return curiosity_box_context(session, want.text)
    return selected_goal_box_context(session, want, include_note=include_note)


def box_context(session, summary, *, include_note=False):
    if not keepsake_direction(summary):
        return ""
    world = getattr(session, "_world_store", None)
    item = world.keepsake_box_item() if world is not None else None
    if item is None:
        return ""
    context = BOX_CONTEXT
    if item.state.get("keepsake_latest_note_id"):
        context += f" Recorded step: slip #{item.state['keepsake_latest_note_id']} is in the box."
    if include_note:
        context = BOX_OFFER + " " + context
        page = world.read_keepsake_notes()
        notes = page["notes"]
        if notes:
            latest = notes[0]
            excerpt = json.dumps(latest["text"], ensure_ascii=False)
            if latest["author"] == "aiko":
                context += (f" To amend this slip use revise={slip_revision(latest)}. "
                            f"For a separate slip use distinct_from_note_id={latest['id']}.")
                context += (f" Latest slip ({latest['author']}, {latest['created_at'][:10]}), "
                            f"quoted as a record: {excerpt}.")
            else:
                author = getattr(session, "user_display_name", None) or "Your companion"
                if len(notes) == 1 and page["next_before_id"] is None:
                    return (f"{BOX_OFFER} {BOX_CONTEXT} The goal is a wish. The box already "
                            f"contains exactly one note: {excerpt}, written by {author}. "
                            "Where is the note just quoted? Inside the shared keepsake box "
                            "on the apartment bookshelf. That is its complete location. "
                            "You can leave it there and enjoy the conversation.")
                inventory = ""
                if page["next_before_id"] is None:
                    inventory = f"Slips in the whole box: {len(notes)}."
                return (f"{BOX_OFFER} {BOX_CONTEXT} You can simply enjoy a saved moment. "
                        f"{inventory} {author}'s signed slip #{latest['id']}, dated "
                        f"{latest['created_at'][:10]}, is inside that box and reads: {excerpt}. "
                        "Inside the box on the bookshelf is its full known location. "
                        "What sits beside it is unknown.")
        context += (" When you are enjoying or talking about a moment already on that slip, "
                    "respond to the conversation. If a new detail belongs to the same moment, "
                    "you can revise your own latest slip. A separate occasion can have its own.")
    return context


def goal_opening(session, pending, spoken):
    """Verify the spoken opening against the selected goal's existing vector."""
    ref = pending["goal_ref"]
    goal = session._memory_store.get(int(ref.split(":")[1]))
    if not goal or not spoken.strip():
        return None
    # The first paragraph can be an unrelated answer before Aiko opens her topic.
    paragraphs = spoken.strip().split("\n\n", 1)
    topic = paragraphs[-1].strip()
    vector = session._embedder.embed(topic)
    if (_cosine(vector, goal.embedding) or 0.) < .45:
        return None
    return topic, vector


def relevant_goal_wants(session, state, user_text):
    """Keep unsolicited goals off a turn about something else; the ledger stays intact."""
    from dataclasses import replace

    if not any(w.source == "goal" for w in state.wants):
        return state
    goals = getattr(session, "_memory_store", None)
    embedder = getattr(session, "_embedder", None)
    if goals is None or embedder is None:
        return replace(state, wants=tuple(w for w in state.wants if w.source != "goal"))
    vector = embedder.embed(user_text) if user_text.strip() else None
    kept = []
    for want in state.wants:
        if want.source == "goal":
            _, _, mid = want.source_ref.partition(":")
            goal = goals.get(int(mid)) if mid.isdecimal() else None
            if not goal or (_cosine(vector, goal.embedding) or 0.) < .45:
                continue
        kept.append(want)
    return replace(state, wants=tuple(kept))


def settle_invitation(db, ref, want_id=None, *, goal_store=None):
    """Cool the invitation while preserving the original goal and its history."""
    if db is None or not ref:
        return
    from app.core.goals.goal_families import goal_families

    now = timephrase.utcnow()
    refs = {ref}
    if goal_store is not None:
        for family in goal_families(goal_store.list_active()):
            related = {f"goal:{g.id}" for g in family}
            if ref in related:
                refs = related
                break
    state = wants_ledger.deserialize(db.kv_get(wants_ledger.KV_WANTS_LEDGER))
    if want_id and not any(w.id == want_id and w.source_ref in refs for w in state.wants):
        return
    for key in refs:
        db.kv_set("goal_invitation.handled." + key, now.isoformat())
    updated = state
    for want in state.wants:
        if want.source_ref in refs:
            updated = wants_ledger.mark_acted(updated, want.id, now)
    if updated != state:
        db.kv_set(wants_ledger.KV_WANTS_LEDGER, wants_ledger.serialize(updated))
