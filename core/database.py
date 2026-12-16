"""SQLite persistence layer for Chronovisor.

All interfaces share one database through this module. Queries are
parameterized; schema changes go through the ordered MIGRATIONS list so
existing user data (observations, sessions, events) is preserved across
application updates.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Iterable, Sequence

SCHEMA_VERSION = 1

MIGRATIONS: tuple[str, ...] = (
    # Version 1: initial schema.
    """
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        event_date TEXT NOT NULL,
        event_time TEXT,
        location_name TEXT,
        latitude REAL,
        longitude REAL,
        description TEXT,
        source_name TEXT,
        source_url TEXT,
        verification_status TEXT NOT NULL DEFAULT 'unverified',
        confidence REAL,
        tags TEXT,
        is_sample INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX IF NOT EXISTS idx_events_date ON events(event_date);
    CREATE INDEX IF NOT EXISTS idx_events_title ON events(title);

    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        started_at TEXT NOT NULL DEFAULT (datetime('now')),
        ended_at TEXT,
        status TEXT NOT NULL DEFAULT 'active',
        notes TEXT
    );

    CREATE TABLE IF NOT EXISTS observations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id INTEGER REFERENCES sessions(id),
        target_date TEXT NOT NULL,
        target_time TEXT,
        location_name TEXT,
        latitude REAL,
        longitude REAL,
        event_id INTEGER REFERENCES events(id),
        signal_strength REAL,
        interference_level REAL,
        acquisition_status TEXT,
        signal_simulated INTEGER NOT NULL DEFAULT 1,
        notes TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX IF NOT EXISTS idx_observations_date ON observations(target_date);
    CREATE INDEX IF NOT EXISTS idx_observations_session ON observations(session_id);
    """,
)


class ChronovisorDataError(RuntimeError):
    """Raised when the database is missing, damaged, or cannot be opened."""


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: Iterable[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) or {} for row in rows]


class Database:
    """Thin, thread-safe wrapper around the shared SQLite database."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def connect(self) -> None:
        """Open the database and apply pending migrations.

        Raises ChronovisorDataError (never deletes or overwrites data)
        when the file cannot be opened or appears damaged.
        """
        with self._lock:
            if self._conn is not None:
                return
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self._conn = sqlite3.connect(
                    str(self.path),
                    check_same_thread=False,
                    detect_types=0,
                )
                self._conn.row_factory = sqlite3.Row
                self._conn.execute("PRAGMA foreign_keys = ON")
            except (sqlite3.Error, OSError) as exc:
                raise ChronovisorDataError(
                    f"Cannot open Chronovisor database at {self.path}: {exc}"
                ) from exc
            try:
                self._migrate()
            except sqlite3.DatabaseError as exc:
                raise ChronovisorDataError(
                    f"The database at {self.path} appears damaged and was "
                    f"left untouched: {exc}. Move or restore the file "
                    "manually; Chronovisor will not delete user data."
                ) from exc

    def _migrate(self) -> None:
        assert self._conn is not None
        version = int(self._conn.execute("PRAGMA user_version").fetchone()[0])
        for next_version in range(version, len(MIGRATIONS)):
            self._conn.executescript(MIGRATIONS[next_version])
            self._conn.execute(f"PRAGMA user_version = {next_version + 1}")
        self._conn.commit()

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    def _execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        if self._conn is None:
            raise ChronovisorDataError("Database is not connected; call connect().")
        with self._lock:
            return self._conn.execute(sql, params)

    def _query(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return rows_to_dicts(self._execute(sql, params).fetchall())

    # ------------------------------------------------------------------
    # Events (documented historical evidence)
    # ------------------------------------------------------------------
    def add_event(
        self,
        title: str,
        event_date: str,
        event_time: str | None = None,
        location_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        description: str | None = None,
        source_name: str | None = None,
        source_url: str | None = None,
        verification_status: str = "unverified",
        confidence: float | None = None,
        tags: str | None = None,
        is_sample: bool = False,
    ) -> int:
        if not title.strip():
            raise ValueError("Event title must not be empty.")
        if not event_date.strip():
            raise ValueError("Event date must not be empty.")
        cursor = self._execute(
            """
            INSERT INTO events (
                title, event_date, event_time, location_name, latitude,
                longitude, description, source_name, source_url,
                verification_status, confidence, tags, is_sample
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title.strip(),
                event_date.strip(),
                (event_time or "").strip() or None,
                (location_name or "").strip() or None,
                latitude,
                longitude,
                (description or "").strip() or None,
                (source_name or "").strip() or None,
                (source_url or "").strip() or None,
                verification_status,
                confidence,
                (tags or "").strip() or None,
                1 if is_sample else 0,
            ),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        rows = self._query("SELECT * FROM events WHERE id = ?", (event_id,))
        return rows[0] if rows else None

    def count_events(self) -> int:
        rows = self._query("SELECT COUNT(*) AS n FROM events")
        return int(rows[0]["n"])

    def search_events(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        location: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Search documented events. All filters are ANDed; `query` is a
        case-insensitive substring match over title/description/tags."""
        clauses: list[str] = []
        params: list[Any] = []
        if query.strip():
            like = f"%{query.strip()}%"
            clauses.append(
                "(title LIKE ? OR description LIKE ? OR tags LIKE ? "
                "OR location_name LIKE ?)"
            )
            params.extend([like, like, like, like])
        if date_from:
            clauses.append("event_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("event_date <= ?")
            params.append(date_to)
        if location and location.strip():
            clauses.append("location_name LIKE ?")
            params.append(f"%{location.strip()}%")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        return self._query(
            f"SELECT * FROM events {where} ORDER BY event_date DESC LIMIT ?",
            params,
        )

    # ------------------------------------------------------------------
    # Observation sessions
    # ------------------------------------------------------------------
    def create_session(self, notes: str = "") -> int:
        cursor = self._execute(
            "INSERT INTO sessions (notes) VALUES (?)",
            ((notes or "").strip() or None,),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def end_session(self, session_id: int) -> bool:
        cursor = self._execute(
            "UPDATE sessions SET ended_at = datetime('now'), status = 'closed' "
            "WHERE id = ? AND status = 'active'",
            (session_id,),
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        rows = self._query("SELECT * FROM sessions WHERE id = ?", (session_id,))
        return rows[0] if rows else None

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._query(
            "SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)
        )

    def count_open_sessions(self) -> int:
        rows = self._query(
            "SELECT COUNT(*) AS n FROM sessions WHERE status = 'active'"
        )
        return int(rows[0]["n"])

    # ------------------------------------------------------------------
    # Observations
    # ------------------------------------------------------------------
    def add_observation(
        self,
        target_date: str,
        target_time: str | None = None,
        location_name: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        session_id: int | None = None,
        event_id: int | None = None,
        signal_strength: float | None = None,
        interference_level: float | None = None,
        acquisition_status: str | None = None,
        signal_simulated: bool = True,
        notes: str = "",
    ) -> int:
        if not target_date.strip():
            raise ValueError("Observation target date must not be empty.")
        cursor = self._execute(
            """
            INSERT INTO observations (
                session_id, target_date, target_time, location_name,
                latitude, longitude, event_id, signal_strength,
                interference_level, acquisition_status, signal_simulated,
                notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                target_date.strip(),
                (target_time or "").strip() or None,
                (location_name or "").strip() or None,
                latitude,
                longitude,
                event_id,
                signal_strength,
                interference_level,
                acquisition_status,
                1 if signal_simulated else 0,
                (notes or "").strip(),
            ),
        )
        self._conn.commit()
        return int(cursor.lastrowid)

    def get_observation(self, observation_id: int) -> dict[str, Any] | None:
        rows = self._query(
            "SELECT * FROM observations WHERE id = ?", (observation_id,)
        )
        return rows[0] if rows else None

    def search_observations(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        session_id: int | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if query.strip():
            like = f"%{query.strip()}%"
            clauses.append(
                "(notes LIKE ? OR location_name LIKE ? OR target_date LIKE ?)"
            )
            params.extend([like, like, like])
        if date_from:
            clauses.append("target_date >= ?")
            params.append(date_from)
        if date_to:
            clauses.append("target_date <= ?")
            params.append(date_to)
        if session_id is not None:
            clauses.append("session_id = ?")
            params.append(session_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        return self._query(
            f"SELECT * FROM observations {where} "
            "ORDER BY id DESC LIMIT ?",
            params,
        )

    def count_observations(self) -> int:
        rows = self._query("SELECT COUNT(*) AS n FROM observations")
        return int(rows[0]["n"])
