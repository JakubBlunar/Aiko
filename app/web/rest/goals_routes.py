"""Manual access to the goal journal and its evidence-checked progress view."""
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

from app.core.goals.goal_progress_view import progress_view
from app.core.goals.goal_store import GoalStore, is_archived_goal
from app.core.infra import timephrase
from app.core.memory.fact_check_queue import claim_revision


class GoalEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: Annotated[str, StringConstraints(min_length=1)]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4)]


class GoalArchive(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: Annotated[str, StringConstraints(min_length=1)]
    archived: StrictBool


def register(app, session) -> None:
    def store():
        goals = getattr(session, "_goal_store", None)
        if goals is not None:
            return goals
        memory = getattr(session, "_memory_store", None)
        if memory is None:
            raise HTTPException(503, "Long-term goal storage is unavailable.")
        # Reading the journal and changing archive state do not require embeddings.
        return GoalStore(memory, getattr(session, "_embedder", None))

    @app.get("/api/goals")
    def list_goals() -> dict:
        goals = store()
        now = timephrase.utcnow()
        items = []
        for goal in goals.list_all():
            meta = goal.metadata or {}
            notes = progress_view(goals, [goal], now)
            items.append({
                "id": goal.id, "summary": meta.get("summary") or goal.content,
                "archived": is_archived_goal(goal), "revision": claim_revision(goal),
                "created_at": goal.created_at, "source": meta.get("source"),
                "reflection_count": meta.get("reflection_count", 0),
                "progress": [{"label": label, "text": text, "at": stamp.isoformat()}
                             for stamp, label, text in notes.values()],
            })
        return {"goals": items}

    @app.patch("/api/goals/{goal_id}")
    def change_goal(goal_id: int, change: GoalEdit | GoalArchive) -> dict:
        goals = store()
        goal = goals.get_goal(goal_id)
        if goal is None:
            raise HTTPException(404, "Goal no longer exists.")
        if claim_revision(goal) != change.revision:
            raise HTTPException(409, "Goal changed. Refresh before editing it again.")
        if isinstance(change, GoalEdit):
            saved = goals.update_summary(goal_id, summary=change.summary, revision=change.revision)
        else:
            action = goals.archive_goal if change.archived else goals.unarchive_goal
            saved = action(goal_id, revision=change.revision)
        if not saved:
            latest = goals.get_goal(goal_id)
            if latest is None or claim_revision(latest) != change.revision:
                raise HTTPException(409, "Goal changed while saving. Refresh and try again.")
            raise HTTPException(503, "Could not save this goal. Try again.")
        assembler = getattr(session, "_prompt_assembler", None)
        if assembler is not None:
            assembler.reset_slice_cache()
        return {"id": goal_id}
