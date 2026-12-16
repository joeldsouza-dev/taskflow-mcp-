"""Async SQLite persistence for tasks."""

import asyncio
import sqlite3
from builtins import list as List
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TypeVar

from opentelemetry import trace
from pydantic import BaseModel, ConfigDict

Status = Literal["todo", "doing", "done"]
T = TypeVar("T")


class Task(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    title: str
    description: str
    status: Status
    owner_sub: str
    created_at: str
    updated_at: str


class TaskStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    async def _spanned(self, operation: str, function: Callable[..., T], *args: Any) -> T:
        with trace.get_tracer("taskflow_mcp.store").start_as_current_span(
            f"sqlite {operation}"
        ) as span:
            span.set_attribute("db.system.name", "sqlite")
            span.set_attribute("db.operation.name", operation)
            return await asyncio.to_thread(function, *args)

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _task(row: sqlite3.Row | None) -> Task | None:
        return Task.model_validate(dict(row)) if row is not None else None

    async def init(self) -> None:
        await self._spanned("CREATE", self._init)

    def _init(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','doing','done')),
                    owner_sub TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            connection.execute("CREATE INDEX IF NOT EXISTS ix_tasks_owner ON tasks(owner_sub)")

    async def create(self, title: str, description: str, owner_sub: str) -> Task:
        return await self._spanned("INSERT", self._create, title, description, owner_sub)

    def _create(self, title: str, description: str, owner_sub: str) -> Task:
        now = self._now()
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO tasks (title, description, owner_sub, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (title, description, owner_sub, now, now),
            )
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        task = self._task(row)
        if task is None:
            raise RuntimeError("inserted task could not be read")
        return task

    async def get(self, task_id: int) -> Task | None:
        return await self._spanned("SELECT", self._get, task_id)

    def _get(self, task_id: int) -> Task | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task(row)

    async def list(self, owner_sub: str | None, status: Status | None, limit: int) -> List[Task]:
        return await self._spanned("SELECT", self._list, owner_sub, status, limit)

    def _list(self, owner_sub: str | None, status: Status | None, limit: int) -> List[Task]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks WHERE (? IS NULL OR owner_sub = ?) "
                "AND (? IS NULL OR status = ?) ORDER BY id DESC LIMIT ?",
                (owner_sub, owner_sub, status, status, limit),
            ).fetchall()
        return [Task.model_validate(dict(row)) for row in rows]

    async def update_status(self, task_id: int, status: Status) -> Task | None:
        return await self._spanned("UPDATE", self._update_status, task_id, status)

    def _update_status(self, task_id: int, status: Status) -> Task | None:
        with self._connect() as connection:
            connection.execute(
                "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
                (status, self._now(), task_id),
            )
            row = connection.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task(row)

    async def delete(self, task_id: int) -> bool:
        return await self._spanned("DELETE", self._delete, task_id)

    def _delete(self, task_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0
