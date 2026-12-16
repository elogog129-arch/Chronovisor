"""Observation session recording and log search.

Observations capture what a simulated acquisition run reported. Every
observation stores `signal_simulated = 1` for simulation data; nothing
in Chronovisor presents simulated readings as real measurements of the
past.
"""

from __future__ import annotations

from typing import Any

from core.database import Database
from core.signal import SignalReading


class ObservationManager:
    """Create sessions, record observations, and search the log."""

    def __init__(self, database: Database) -> None:
        self._database = database

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def start_session(self, notes: str = "") -> int:
        return self._database.create_session(notes=notes)

    def end_session(self, session_id: int) -> bool:
        return self._database.end_session(session_id)

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        return self._database.list_sessions(limit=limit)

    def get_session(self, session_id: int) -> dict[str, Any] | None:
        return self._database.get_session(session_id)

    def resume_open_session(self) -> int | None:
        """Return an existing open session id, if any (never creates)."""
        sessions = self._database.list_sessions(limit=1)
        if sessions and sessions[0].get("status") == "active":
            return int(sessions[0]["id"])
        return None

    # ------------------------------------------------------------------
    # Observations
    # ------------------------------------------------------------------
    def record(
        self,
        target_date: str,
        target_time: str = "",
        location_name: str = "",
        latitude: float | None = None,
        longitude: float | None = None,
        session_id: int | None = None,
        event_id: int | None = None,
        reading: SignalReading | None = None,
        notes: str = "",
    ) -> int:
        """Record one observation. When `reading` is given, its simulated
        metrics are stored and clearly flagged as simulated."""
        strength: float | None = None
        interference: float | None = None
        status: str | None = None
        if reading is not None:
            if not reading.is_simulated:
                raise ValueError(
                    "Refusing to record a reading that is not flagged as "
                    "simulated."
                )
            strength = reading.signal_strength
            interference = reading.interference_level
            status = reading.status.value
        return self._database.add_observation(
            target_date=target_date,
            target_time=target_time,
            location_name=location_name,
            latitude=latitude,
            longitude=longitude,
            session_id=session_id,
            event_id=event_id,
            signal_strength=strength,
            interference_level=interference,
            acquisition_status=status,
            signal_simulated=True,
            notes=notes,
        )

    def search(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        session_id: int | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        return self._database.search_observations(
            query=query,
            date_from=date_from,
            date_to=date_to,
            session_id=session_id,
            limit=limit,
        )

    def count(self) -> int:
        return self._database.count_observations()
