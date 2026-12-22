"""Memories in one SQLite file. Small enough to compare every one in Python."""

import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, text TEXT NOT NULL, feeling TEXT,
    follow_up TEXT, due TEXT, asked INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL, updated TEXT NOT NULL,
    vector BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class Memory:
    id: int
    kind: str  # "fact" or "event"
    text: str
    feeling: str | None
    follow_up: str | None
    due: str | None  # ISO date from which the follow-up may be asked
    asked: bool
    created: str
    updated: str


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    """Safe to call from threads."""

    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA secure_delete = ON")  # deleted means gone from the file
        self._db.executescript(SCHEMA)
        self._rows: dict[int, tuple[Memory, np.ndarray]] = {}
        columns = "id, kind, text, feeling, follow_up, due, asked, created, updated, vector"
        for row in self._db.execute(f"SELECT {columns} FROM memories ORDER BY id"):
            memory = Memory(*row[:6], bool(row[6]), row[7], row[8])
            self._rows[memory.id] = (memory, np.frombuffer(row[9], np.float32))

    def _put(self, memory_id: int) -> None:
        row = self._db.execute(
            "SELECT id, kind, text, feeling, follow_up, due, asked, created, updated, vector FROM memories WHERE id = ?",
            (memory_id,),
        ).fetchone()
        self._rows[memory_id] = (Memory(*row[:6], bool(row[6]), row[7], row[8]), np.frombuffer(row[9], np.float32))

    def add(self, kind, text, feeling, follow_up, due, vector) -> int:
        with self._lock, self._db:
            cursor = self._db.execute(
                "INSERT INTO memories (kind, text, feeling, follow_up, due, created, updated, vector)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (kind, text, feeling, follow_up, due, _now(), _now(), np.float32(vector).tobytes()),
            )
            self._put(cursor.lastrowid)
            return cursor.lastrowid

    def update(self, memory_id, kind, text, feeling, follow_up, due, vector) -> None:
        with self._lock, self._db:
            if memory_id not in self._rows:
                return
            old = self._rows[memory_id][0]
            asked = old.asked and follow_up == old.follow_up and due == old.due
            self._db.execute(
                "UPDATE memories SET kind=?, text=?, feeling=?, follow_up=?, due=?, asked=?, updated=?, vector=?"
                " WHERE id=?",
                (kind, text, feeling, follow_up, due, asked, _now(), np.float32(vector).tobytes(), memory_id),
            )
            self._put(memory_id)

    def delete(self, memory_id: int) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            self._rows.pop(memory_id, None)

    def delete_all(self) -> None:
        """Forget everything, affinity included."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM memories")
            self._db.execute("DELETE FROM meta")
            self._rows.clear()

    def all(self) -> list[Memory]:
        with self._lock:
            return [memory for memory, _ in self._rows.values()]

    def _scored(self, vector) -> list[tuple[Memory, float]]:
        with self._lock:
            scored = [(memory, float(stored @ vector)) for memory, stored in self._rows.values()]
        return sorted(scored, key=lambda pair: -pair[1])

    def search(self, vector, k: int, threshold: float) -> list[Memory]:
        return [memory for memory, score in self._scored(vector)[:k] if score >= threshold]

    def nearest(self, vector) -> tuple[Memory, float] | None:
        return next(iter(self._scored(vector)), None)

    def due(self, today: date) -> list[Memory]:
        limit = today.isoformat()
        return [m for m in self.all() if m.follow_up and not m.asked and (m.due or "") <= limit]

    def mark_asked(self, ids: list[int]) -> None:
        with self._lock, self._db:
            for memory_id in ids:
                if memory_id in self._rows:
                    self._db.execute("UPDATE memories SET asked = 1 WHERE id = ?", (memory_id,))
                    self._put(memory_id)

    def affinity(self, default: float) -> float:
        with self._lock:
            row = self._db.execute("SELECT value FROM meta WHERE key = 'affinity'").fetchone()
        return float(row[0]) if row else default

    def set_affinity(self, value: float) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO meta VALUES ('affinity', ?)", (str(value),))
