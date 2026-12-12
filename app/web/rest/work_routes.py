"""Owned work detail, discussion and controls for the work drawer."""

from __future__ import annotations

from dataclasses import asdict
import hashlib

from fastapi import HTTPException

from app.core.tasks.search_evidence import returned_hits
from app.core.tasks.task_execution_mixin import task_snapshot
from app.core.tasks.work_evidence import result_text
from app.core.tasks.work_retry import retry_state
from app.core.tasks.work_sources import answer_sources


def _reading_text(row):
    result = row.result or {}
    hits = returned_hits(row)
    if hits is not None:
        return "\n\n".join(
            "\n".join(hit[k] for k in ("title", "snippet") if isinstance(hit.get(k), str))
            for hit in hits if isinstance(hit, dict)
        ) or "No search results saved."
    if row.handler_name == "mcp_tool" and row.parent_task_id is not None:
        # Plugin output can be an unfiltered browser tree. Only display its
        # human-facing representation by default when the handler produced one.
        if ((result.get("source_artifact") or {}).get("reason") == "deleted"
                and not result.get("content")):
            return "Saved source deleted."
        if result.get("has_rendered_content") or result.get("planner_context"):
            return str(result.get("summary") or "Operation completed.")
        return "Operation output saved." if result.get("content") else ""
    return str(result.get("content") or result.get("summary") or "")


def _step_label(child, step):
    if step.get("goal"):
        return step["goal"]
    if not child.title.startswith("workflow "):
        return child.title
    args = child.args or {}
    return args.get("question") or args.get("query") or {
        "mcp_tool": "Run a plugin operation", "vision_describe": "Inspect an image",
    }.get(child.handler_name, "Run a work step")


def register_work_routes(app, session) -> None:
    def owned(task_id: int, *, root: bool = False):
        store = session.tasks.store
        if store is None:
            raise HTTPException(503, "Work is unavailable")
        row = store.get(task_id)
        if (
            row is None
            or not row.visible_to_user
            or row.user_id != session.user_id
            or (root and row.parent_task_id is not None)
        ):
            raise HTTPException(404, "Work not found")
        return row

    @app.get("/api/work/settings")
    def work_settings():
        return {"enabled": session.settings.agent.tasks_enabled,
                "running": session.tasks.orchestrator is not None}

    @app.patch("/api/work/settings")
    def set_work_settings(payload: dict):
        if type(payload.get("enabled")) is not bool:
            raise HTTPException(400, "Provide a boolean for enabled")
        session.set_background_work_enabled(payload["enabled"])
        return work_settings()

    @app.get("/api/work/approval-grants")
    def work_grants():
        return {"grants": session.approvals_state()["session_approved"]}

    @app.post("/api/work/approval-grants/revoke")
    def revoke_grant(payload: dict):
        grant = payload.get("grant")
        if not isinstance(grant, str) or not grant:
            raise HTTPException(400, "Choose a session grant")
        session.revoke_session_grant(grant)
        return work_grants()

    @app.get("/api/work")
    def work_index(offset: int = 0):
        store = session.tasks.store
        if store is None:
            return {"tasks": [], "has_more": False}
        if offset < 0:
            raise HTTPException(400, "Offset must be non-negative")
        # Active roots are included independently of history pagination so a
        # multi-day job cannot disappear behind newer, completed jobs.
        active = [
            row
            for row in store.list_non_terminal()
            if row.user_id == session.user_id and row.visible_to_user and row.parent_task_id is None
        ]
        recent = store.list_for_user(session.user_id, roots_only=True, limit=31, offset=offset)
        rows = {row.id: row for row in (active if offset == 0 else []) + recent[:30]}
        return {
            "tasks": [task_snapshot(row) for row in rows.values()],
            "has_more": len(recent) > 30,
        }

    @app.get("/api/tasks/{task_id}/work")
    def work_detail(task_id: int, before: int | None = None):
        row = owned(task_id, root=True)
        store, events = session.tasks.store, session.tasks.event_store
        messages = events.latest_work_messages(task_id, before=before, limit=100) if events else []
        orchestrator = session.tasks.orchestrator

        def detail_snapshot(record):
            snapshot = task_snapshot(record)
            if orchestrator is not None:
                snapshot["progress_stalled"] = orchestrator.heartbeat.progress_stalled(record)
                snapshot["missing_capability"] = orchestrator.missing_work_capability(record)
            return snapshot

        steps = {step.get("child_id"): step for step in [
            *(row.state.get("steps") or []), row.state.get("pending") or {},
        ] if isinstance(step, dict)}
        children = []
        child_records = store.list_children(task_id)
        for child in child_records:
            if child.user_id != row.user_id or not child.visible_to_user:
                continue
            brief = detail_snapshot(child)
            step = steps.get(child.id, {})
            brief["step_goal"] = _step_label(child, step)
            brief["operation_name"] = step.get("skill") or (child.args or {}).get("tool_name") or (
                child.handler_name
            )
            brief["args"] = {}
            brief["result"] = (
                {"summary": str((child.result or {}).get("summary") or "")[:500]}
                if child.result
                else None
            )
            children.append(brief)
        return {
            "task": {**detail_snapshot(row), "retry_state": retry_state(row, child_records)},
            "children": children,
            "messages": [asdict(event) for event in messages],
            "oldest_event_id": messages[0].id if messages else None,
            "has_older": bool(
                messages
                and events.latest_work_messages(
                    task_id,
                    before=messages[0].id,
                    limit=1,
                )
            ),
        }

    @app.get("/api/tasks/{task_id}/result")
    def work_result(
        task_id: int, offset: int = 0, revision: str | None = None, view: str = "rendered",
        reading: bool = False,
    ):
        row = owned(task_id)
        if row.parent_task_id is not None:
            owned(row.parent_task_id, root=True)
        if view not in {"rendered", "source", "projection"}:
            raise HTTPException(400, "Unknown result view")
        artifacts = getattr(getattr(session.tasks, "orchestrator", None), "result_artifacts", None)
        artifact = (
            artifacts.read(row.parent_task_id, task_id, view=view)
            if artifacts and row.parent_task_id is not None and view != "rendered"
            else None
        )
        if reading and view != "rendered" and artifact is None:
            raise HTTPException(404, "This result view is unavailable")
        if artifact:
            text = artifact["content"]
        else:
            text = _reading_text(row) if reading else result_text(row)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if revision is not None and revision != digest:
            raise HTTPException(409, "The result changed; reopen it to read the current version")
        if not 0 <= offset <= len(text):
            raise HTTPException(400, "Result offset is out of range")
        end = min(len(text), offset + 12000)
        has_source = bool(artifacts and row.parent_task_id is not None
                          and artifacts.has_source(row.parent_task_id, row.id))
        citations = []
        if (reading and offset == 0 and row.parent_task_id is None
                and (row.result or {}).get("verification")):
            orchestrator = session.tasks.orchestrator
            if orchestrator is not None:
                for source in answer_sources(orchestrator, row)["sources"]:
                    child = orchestrator.get(source["task_id"])
                    if child and child.visible_to_user:
                        citations.append({"task_id": child.id, "quote": source["quote"]})
        return {
            "task_id": row.id,
            "content": text[offset:end],
            "offset": offset,
            "revision": digest,
            "next_offset": end if end < len(text) else None,
            "total_characters": len(text),
            "truncated": bool(
                artifact["source_partial"] if artifact else (row.result or {}).get("truncated")
            ),
            "view": view if artifact else "rendered",
            "source_artifact": (row.result or {}).get("source_artifact"),
            "has_source": has_source,
            "has_saved_output": (not has_source and row.parent_task_id is not None
                                 and bool((row.result or {}).get("content"))
                                 and row.handler_name == "mcp_tool"
                                 and ((row.result or {}).get("source_artifact") or {}).get("reason")
                                 != "deleted"),
            "citations": citations,
            "receipt": (row.result or {}).get("receipt"),
            "error": row.error,
        }

    @app.delete("/api/tasks/{task_id}/result/source")
    def delete_result_source(task_id: int, revision: str):
        row = owned(task_id)
        if row.parent_task_id is None:
            raise HTTPException(404, "Source not found")
        owned(row.parent_task_id, root=True)
        orchestrator = session.tasks.orchestrator
        if orchestrator is None:
            raise HTTPException(503, "Work is unavailable")
        try:
            removed = orchestrator.result_artifacts.delete_source(
                row.parent_task_id, task_id, row.user_id, revision,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"deleted": removed}

    @app.post("/api/tasks/{task_id}/work/messages")
    def work_message(task_id: int, payload: dict):
        row = owned(task_id, root=True)
        content, mode, client_id = (
            payload.get("content"),
            payload.get("mode", "discussion"),
            payload.get("client_id"),
        )
        if (
            not isinstance(content, str)
            or not 1 <= len(content.strip()) <= 8000
            or mode not in {"discussion", "guidance"}
            or not isinstance(client_id, str)
            or not 1 <= len(client_id) <= 128
        ):
            raise HTTPException(400, "Provide a message, mode and client message ID")
        orchestrator = session.tasks.orchestrator
        if orchestrator is None or row.handler_name != "goal_workflow":
            raise HTTPException(409, "This task does not support a work conversation")
        try:
            message_id, created = orchestrator.post_work_message(
                task_id,
                content.strip(),
                mode=mode,
                client_id=client_id,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"message_id": message_id, "created": created}

    @app.post("/api/tasks/{task_id}/work/retry")
    def work_retry(task_id: int):
        row = owned(task_id, root=True)
        orchestrator = session.tasks.orchestrator
        if orchestrator is None:
            raise HTTPException(503, "Work is unavailable")
        fresh = orchestrator.retry_work(row.id, row.user_id)
        if fresh is None:
            raise HTTPException(409, "A fresh job cannot start from this result")
        return {"task_id": fresh}

    @app.post("/api/tasks/{task_id}/work/control")
    def work_control(task_id: int, payload: dict):
        owned(task_id, root=True)
        action = payload.get("action")
        orchestrator = session.tasks.orchestrator
        if orchestrator is None:
            raise HTTPException(503, "Work is unavailable")
        if action == "pause":
            changed = orchestrator.pause_work(task_id)
        elif action in {"resume", "close_expired"}:
            changed = orchestrator.resume_work(task_id, confirm_expiry=action == "close_expired")
        else:
            raise HTTPException(400, "Choose pause, resume, or close_expired")
        if not changed:
            raise HTTPException(409, "Work cannot make that transition; refresh its current state")
        return {"task": task_snapshot(orchestrator.get(task_id))}
