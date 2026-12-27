"""Wheat3D SQLite task persistence utilities.

The database stores each task as a JSON document while keeping several
frequently used fields in separate columns for sorting and future filtering.
A new SQLite connection is opened for every operation, which is safe for the
threaded request handling used by FastAPI during local development.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "wheat3d.db"


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def init_database() -> None:
    """Create the task table and indexes when they do not exist."""
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                task_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT NOT NULL,
                variety TEXT DEFAULT '',
                plot TEXT DEFAULT '',
                stage TEXT DEFAULT '',
                file_format TEXT DEFAULT ''
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_stage ON tasks(stage)"
        )


def save_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """Insert a new task or update an existing task atomically."""
    task_id = str(task.get("taskId") or "").strip()
    if not task_id:
        raise ValueError("任务缺少 taskId，无法写入数据库")

    created_at = str(task.get("createdAt") or _now_text())
    updated_at = _now_text()

    stored_task = dict(task)
    stored_task["taskId"] = task_id
    stored_task["createdAt"] = created_at
    stored_task["updatedAt"] = updated_at

    payload = json.dumps(stored_task, ensure_ascii=False, separators=(",", ":"))

    with _connect() as connection:
        connection.execute(
            """
            INSERT INTO tasks (
                task_id, task_json, created_at, updated_at, status,
                variety, plot, stage, file_format
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id) DO UPDATE SET
                task_json = excluded.task_json,
                updated_at = excluded.updated_at,
                status = excluded.status,
                variety = excluded.variety,
                plot = excluded.plot,
                stage = excluded.stage,
                file_format = excluded.file_format
            """,
            (
                task_id,
                payload,
                created_at,
                updated_at,
                str(stored_task.get("status") or "unknown"),
                str(stored_task.get("variety") or ""),
                str(stored_task.get("plot") or ""),
                str(stored_task.get("stage") or ""),
                str(stored_task.get("fileFormat") or ""),
            ),
        )

    return stored_task


def _decode_task(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        task = json.loads(row["task_json"])
    except (TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"数据库中的任务 JSON 损坏：{row['task_id']}") from exc

    # These columns are authoritative for audit fields.
    task["taskId"] = row["task_id"]
    task["createdAt"] = row["created_at"]
    task["updatedAt"] = row["updated_at"]
    task["status"] = row["status"]
    return task


def get_task(task_id: str) -> Optional[Dict[str, Any]]:
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
    return _decode_task(row) if row else None


def list_tasks() -> List[Dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            "SELECT * FROM tasks ORDER BY created_at DESC, updated_at DESC"
        ).fetchall()
    return [_decode_task(row) for row in rows]


def delete_task(task_id: str) -> bool:
    with _connect() as connection:
        cursor = connection.execute(
            "DELETE FROM tasks WHERE task_id = ?", (task_id,)
        )
    return cursor.rowcount > 0


def count_tasks() -> int:
    with _connect() as connection:
        row = connection.execute("SELECT COUNT(*) AS total FROM tasks").fetchone()
    return int(row["total"] if row else 0)


def database_status() -> Dict[str, Any]:
    """Return a lightweight health summary used by /api/health."""
    init_database()
    return {
        "status": "ok",
        "path": str(DB_PATH),
        "taskCount": count_tasks(),
    }
