"""SQLite persistence: the latest payload per source, metric history, and your
personal to-dos.

A failed poll keeps the last good payload and records the error next to it,
so the UI can show stale data honestly instead of going blank.

The to-do table is the only thing devhub writes on purpose, and it is local:
nothing in it is ever sent to GitHub.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

# A metric row is written when its value changes, or at least this often so
# the history chart has a point per hour even when nothing moves.
METRIC_HEARTBEAT = timedelta(hours=1)
TITLE_MAX = 300

_REF_SHORT = re.compile(r"^(?:(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+))?#(?P<num>\d{1,7})$")
_REF_URL = re.compile(r"^https://github\.com/(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(?:issues|pull)/(?P<num>\d{1,7})/?(?:[#?].*)?$")


def now() -> datetime:
    return datetime.now(UTC)


class TodoError(ValueError):
    pass


def parse_issue_ref(text: str, default_repo: str | None) -> tuple[str, int] | None:
    """`#12`, `owner/repo#12` or a github.com issue/PR URL -> (repo, number)."""
    text = (text or "").strip()
    if not text:
        return None
    m = _REF_SHORT.match(text) or _REF_URL.match(text)
    if not m:
        raise TodoError("link must look like #12, owner/repo#12, or a github.com issue/PR URL")
    repo = m.group("repo") or default_repo
    if not repo:
        raise TodoError("a bare #12 needs an app; use owner/repo#12 on the global list")
    return repo, int(m.group("num"))


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS snapshots (
                    source     TEXT PRIMARY KEY,
                    payload    TEXT,
                    fetched_at TEXT,
                    error      TEXT,
                    error_at   TEXT
                );
                CREATE TABLE IF NOT EXISTS metrics (
                    name  TEXT NOT NULL,
                    ts    TEXT NOT NULL,
                    value REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS metrics_name_ts ON metrics (name, ts);
                CREATE TABLE IF NOT EXISTS todos (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    scope       TEXT NOT NULL,
                    title       TEXT NOT NULL,
                    done        INTEGER NOT NULL DEFAULT 0,
                    position    INTEGER NOT NULL,
                    link_repo   TEXT,
                    link_number INTEGER,
                    created_at  TEXT NOT NULL,
                    done_at     TEXT
                );
                CREATE INDEX IF NOT EXISTS todos_scope ON todos (scope, position);
                """
            )

    def close(self) -> None:
        with self._lock:
            self._db.close()

    # --- snapshots ---------------------------------------------------------

    def put(self, source: str, payload: Any, at: datetime | None = None) -> None:
        stamp = (at or now()).isoformat()
        with self._lock:
            self._db.execute(
                """
                INSERT INTO snapshots (source, payload, fetched_at, error, error_at)
                VALUES (?, ?, ?, NULL, NULL)
                ON CONFLICT (source) DO UPDATE SET
                    payload = excluded.payload, fetched_at = excluded.fetched_at,
                    error = NULL, error_at = NULL
                """,
                (source, json.dumps(payload), stamp),
            )
            self._db.commit()

    def put_error(self, source: str, error: str) -> None:
        with self._lock:
            self._db.execute(
                """
                INSERT INTO snapshots (source, error, error_at) VALUES (?, ?, ?)
                ON CONFLICT (source) DO UPDATE SET
                    error = excluded.error, error_at = excluded.error_at
                """,
                (source, error, now().isoformat()),
            )
            self._db.commit()

    def get(self, source: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(
                "SELECT payload, fetched_at, error, error_at FROM snapshots WHERE source = ?",
                (source,),
            ).fetchone()
        if row is None:
            return None
        payload, fetched_at, error, error_at = row
        return {
            "data": json.loads(payload) if payload else None,
            "fetched_at": fetched_at,
            "error": error,
            "error_at": error_at,
        }

    # --- metrics -----------------------------------------------------------

    def record_metrics(self, values: dict[str, float], at: datetime | None = None) -> None:
        at = at or now()
        with self._lock:
            for name, value in values.items():
                last = self._db.execute(
                    "SELECT ts, value FROM metrics WHERE name = ? ORDER BY ts DESC LIMIT 1",
                    (name,),
                ).fetchone()
                if last is not None:
                    last_ts, last_value = datetime.fromisoformat(last[0]), last[1]
                    if last_value == value and at - last_ts < METRIC_HEARTBEAT:
                        continue
                self._db.execute(
                    "INSERT INTO metrics (name, ts, value) VALUES (?, ?, ?)",
                    (name, at.isoformat(), value),
                )
            self._db.commit()

    def history(self, name: str, since: datetime) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT ts, value FROM metrics WHERE name = ? AND ts >= ? ORDER BY ts",
                (name, since.isoformat()),
            ).fetchall()
        return [{"ts": ts, "value": value} for ts, value in rows]

    # --- to-dos ------------------------------------------------------------

    _COLS = "id, scope, title, done, position, link_repo, link_number, created_at, done_at"

    @staticmethod
    def _todo(row: tuple) -> dict[str, Any]:
        id_, scope, title, done, position, repo, number, created, done_at = row
        return {
            "id": id_, "scope": scope, "title": title, "done": bool(done), "position": position,
            "link": {"repo": repo, "number": number, "url": f"https://github.com/{repo}/issues/{number}"} if repo else None,
            "created_at": created, "done_at": done_at,
        }

    def todos(self, scope: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if scope is None:
                rows = self._db.execute(f"SELECT {self._COLS} FROM todos ORDER BY scope, position, id").fetchall()
            else:
                rows = self._db.execute(f"SELECT {self._COLS} FROM todos WHERE scope = ? ORDER BY position, id",
                                        (scope,)).fetchall()
        return [self._todo(r) for r in rows]

    def todo(self, todo_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute(f"SELECT {self._COLS} FROM todos WHERE id = ?", (todo_id,)).fetchone()
        return self._todo(row) if row else None

    @staticmethod
    def _clean_title(title: str) -> str:
        title = " ".join((title or "").split())
        if not title:
            raise TodoError("title is required")
        if len(title) > TITLE_MAX:
            raise TodoError(f"title is longer than {TITLE_MAX} characters")
        return title

    def add_todo(self, scope: str, title: str, link: tuple[str, int] | None = None) -> dict[str, Any]:
        title = self._clean_title(title)
        with self._lock:
            (top,) = self._db.execute("SELECT COALESCE(MAX(position), -1) FROM todos WHERE scope = ?", (scope,)).fetchone()
            cur = self._db.execute(
                "INSERT INTO todos (scope, title, position, link_repo, link_number, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (scope, title, top + 1, link[0] if link else None, link[1] if link else None, now().isoformat()),
            )
            self._db.commit()
            new_id = cur.lastrowid
        return self.todo(new_id)  # type: ignore[arg-type,return-value]

    def update_todo(self, todo_id: int, *, title: str | None = None, done: bool | None = None,
                    link: tuple[str, int] | None | bool = False) -> dict[str, Any] | None:
        """`link=False` leaves the link alone; None clears it."""
        sets: list[str] = []
        args: list[Any] = []
        if title is not None:
            sets.append("title = ?")
            args.append(self._clean_title(title))
        if done is not None:
            sets += ["done = ?", "done_at = ?"]
            args += [int(done), now().isoformat() if done else None]
        if link is not False:
            sets += ["link_repo = ?", "link_number = ?"]
            args += [link[0], link[1]] if link else [None, None]  # type: ignore[index]
        if sets:
            with self._lock:
                self._db.execute(f"UPDATE todos SET {', '.join(sets)} WHERE id = ?", (*args, todo_id))
                self._db.commit()
        return self.todo(todo_id)

    def delete_todo(self, todo_id: int) -> bool:
        with self._lock:
            cur = self._db.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
            self._db.commit()
        return cur.rowcount > 0

    def reorder_todos(self, scope: str, ids: list[int]) -> list[dict[str, Any]]:
        """Put `ids` first, in that order; any others in the scope keep their order after them."""
        if len(set(ids)) != len(ids):
            raise TodoError("ids must not repeat")
        with self._lock:
            current = [r[0] for r in self._db.execute("SELECT id FROM todos WHERE scope = ? ORDER BY position, id", (scope,))]
            if unknown := set(ids) - set(current):
                raise TodoError(f"not in {scope}: {sorted(unknown)}")
            listed = set(ids)
            order = ids + [i for i in current if i not in listed]
            self._db.executemany("UPDATE todos SET position = ? WHERE id = ?", [(pos, i) for pos, i in enumerate(order)])
            self._db.commit()
        return self.todos(scope)
