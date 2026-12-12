"""Owned, quota-bounded tool evidence, independent of its prompt projection."""

from __future__ import annotations

import hashlib
import json

from app.core.infra import timephrase

RESULT_SCHEMA = """
CREATE TABLE IF NOT EXISTS work_result_artifacts (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    view TEXT NOT NULL,
    parent_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    revision TEXT NOT NULL,
    original_characters INTEGER NOT NULL,
    source_partial INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(task_id, view)
);
CREATE INDEX IF NOT EXISTS idx_work_artifacts_parent ON work_result_artifacts(parent_id);
"""


class ResultArtifacts:
    def __init__(self, db, *, per_result_bytes=2_000_000, per_job_bytes=8_000_000):
        self.db = db
        self.per_result_bytes = per_result_bytes
        self.per_job_bytes = per_job_bytes

    def save(self, task_id: int, content: str, *, view="source", partial=False):
        if view not in {"source", "projection"}:
            raise ValueError("Unknown result view")
        conn = self.db._get_conn()
        # Serialize quota admission with the write, across concurrent child tasks.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            owner = conn.execute(
                "SELECT parent_task_id FROM tasks WHERE id=?", (task_id,)
            ).fetchone()
            if not owner or owner[0] is None:
                return None
            parent = int(owner[0])
            used = conn.execute(
                "SELECT COALESCE(SUM(length(CAST(content AS BLOB))),0) "
                "FROM work_result_artifacts WHERE parent_id=? AND NOT(task_id=? AND view=?)",
                (parent, task_id, view),
            ).fetchone()[0]
            allowance = max(0, min(self.per_result_bytes, self.per_job_bytes - used))
            body = content.encode("utf-8")[:allowance].decode("utf-8", errors="ignore")
            if not body and content:
                return {"available": False, "source_partial": True, "reason": "artifact quota"}
            revision = hashlib.sha256(body.encode()).hexdigest()
            partial = bool(partial or len(body) < len(content))
            conn.execute(
                "INSERT INTO work_result_artifacts VALUES (?,?,?,?,?,?,?,?) "
                "ON CONFLICT(task_id,view) DO UPDATE SET content=excluded.content, "
                "revision=excluded.revision, original_characters=excluded.original_characters, "
                "source_partial=excluded.source_partial, created_at=excluded.created_at",
                (
                    task_id,
                    view,
                    parent,
                    body,
                    revision,
                    len(content),
                    int(partial),
                    timephrase.utcnow().isoformat(),
                ),
            )
        return {
            "available": True,
            "view": view,
            "revision": revision,
            "original_characters": len(content),
            "retained_characters": len(body),
            "source_partial": partial,
        }

    def delete_source(self, parent_id: int, task_id: int, user_id: str, revision: str) -> bool:
        conn = self.db._get_conn()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT a.revision,c.result,c.status FROM work_result_artifacts a "
                "JOIN tasks c ON c.id=a.task_id JOIN tasks p ON p.id=a.parent_id "
                "WHERE a.view='source' AND c.id=? AND p.id=? AND c.parent_task_id=p.id "
                "AND c.user_id=? AND p.user_id=c.user_id AND p.parent_task_id IS NULL "
                "AND c.visible_to_user=1 AND p.visible_to_user=1", (task_id, parent_id, user_id),
            ).fetchone()
            if row is None:
                return False
            if row[0] != revision:
                raise ValueError("The saved source changed. Reopen it before deleting.")
            if row[2] not in {"done", "failed", "cancelled", "interrupted"}:
                raise ValueError("The step is still running.")
            result = json.loads(row[1] or "{}")
            result["source_artifact"] = {"available": False, "reason": "deleted"}
            if not (result.get("has_rendered_content") or result.get("planner_context")):
                result.pop("content", None)
                result["summary"] = "Saved source deleted."
            conn.execute("UPDATE tasks SET result=? WHERE id=?", (json.dumps(result), task_id))
            conn.execute("DELETE FROM work_result_artifacts WHERE task_id=? AND view='source'",
                         (task_id,))
            return True

    def has_source(self, parent_id: int, task_id: int) -> bool:
        return self.db._get_conn().execute(
            "SELECT 1 FROM work_result_artifacts WHERE parent_id=? AND task_id=? AND view='source'",
            (parent_id, task_id),
        ).fetchone() is not None

    def read(self, parent_id: int, task_id: int, *, view="source"):
        row = (
            self.db._get_conn()
            .execute(
                "SELECT a.content,a.revision,a.original_characters,a.source_partial,a.created_at "
                "FROM work_result_artifacts a JOIN tasks child ON child.id=a.task_id "
                "JOIN tasks parent ON parent.id=a.parent_id WHERE a.task_id=? AND a.parent_id=? "
                "AND child.parent_task_id=parent.id AND child.user_id=parent.user_id AND a.view=?",
                (task_id, parent_id, view),
            )
            .fetchone()
        )
        if row is None:
            return None
        return dict(
            zip(
                ("content", "revision", "original_characters", "source_partial", "created_at"),
                row,
                strict=True,
            )
        )
