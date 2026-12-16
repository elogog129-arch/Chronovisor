"""ChronovisorEngine: the single facade every interface talks to.

The engine owns the database connection, the historical search service,
the observation manager, and the signal simulator factory. Interfaces
(Textual, Tkinter, future ones) call only these methods, so the core
stays independent of any UI toolkit.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from core.database import ChronovisorDataError, Database
from core.historical_search import (
    HistoricalSearch,
    SearchProvider,
    install_sample_events,
)
from core.observation import ObservationManager
from core.signal import (
    DEFAULT_PROFILES,
    AcquisitionStatus,
    SignalProfile,
    SignalReading,
    SignalSimulator,
    get_profile,
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class TargetValidationError(ValueError):
    """Raised when a requested observation target is not valid."""


@dataclass(frozen=True)
class Target:
    """A requested point in (simulated) space-time."""

    date: str
    time: str = ""
    location_name: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    def validate(self) -> None:
        if not _DATE_RE.match(self.date):
            raise TargetValidationError(
                f"Date '{self.date}' must be in YYYY-MM-DD form."
            )
        if self.time and not _TIME_RE.match(self.time):
            raise TargetValidationError(
                f"Time '{self.time}' must be in 24-hour HH:MM form."
            )


class ChronovisorEngine:
    """Shared core facade. One instance per process is typical."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        self.data_dir = Path(
            data_dir
            or os.environ.get("CHRONOVISOR_DATA_DIR")
            or Path(__file__).resolve().parent.parent / "data"
        )
        self.db_path = self.data_dir / "chronovisor.db"
        self.database = Database(self.db_path)
        self.search_service = HistoricalSearch(self.database)
        self.observations = ObservationManager(self.database)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def initialize(self, seed_samples: bool = True) -> None:
        """Open the database and prepare services.

        Raises ChronovisorDataError when the database file is damaged;
        user data is never deleted or overwritten in that case.
        """
        self.database.connect()
        if seed_samples:
            install_sample_events(self.database)

    def shutdown(self) -> None:
        self.database.close()

    # ------------------------------------------------------------------
    # Targets
    # ------------------------------------------------------------------
    @staticmethod
    def make_target(
        date: str,
        time: str = "",
        location_name: str = "",
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> Target:
        target = Target(
            date=date,
            time=time,
            location_name=location_name,
            latitude=latitude,
            longitude=longitude,
        )
        target.validate()
        return target

    # ------------------------------------------------------------------
    # Signal simulation
    # ------------------------------------------------------------------
    @property
    def simulation_profiles(self) -> tuple[str, ...]:
        return tuple(sorted(DEFAULT_PROFILES))

    def begin_acquisition(
        self,
        target: Target,
        profile_name: str = "standard",
        seed: int | None = None,
    ) -> SignalSimulator:
        """Create and start a new simulated acquisition run.

        The returned simulator is stepped by the caller (interface timer
        or test loop); nothing here touches real hardware or history.
        """
        target.validate()
        profile: SignalProfile = get_profile(profile_name)
        if seed is not None:
            profile = SignalProfile(
                name=profile.name,
                description=profile.description,
                total_steps=profile.total_steps,
                base_strength=profile.base_strength,
                noise_amplitude=profile.noise_amplitude,
                interference_probability=profile.interference_probability,
                interference_severity=profile.interference_severity,
                dropout_probability=profile.dropout_probability,
                min_lock_strength=profile.min_lock_strength,
                seed=seed,
            )
        simulator = SignalSimulator(profile)
        simulator.start(target.date, target.time, target.location_name)
        return simulator

    # ------------------------------------------------------------------
    # Historical evidence
    # ------------------------------------------------------------------
    def search_history(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        location: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self.search_service.search(
            query=query,
            date_from=date_from,
            date_to=date_to,
            location=location,
            limit=limit,
        )

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        return self.search_service.get_event(event_id)

    def add_event(self, **kwargs: Any) -> int:
        return self.search_service.add_event(**kwargs)

    def register_provider(self, provider: SearchProvider) -> None:
        self.search_service.register_provider(provider)

    # ------------------------------------------------------------------
    # Observation sessions and logs
    # ------------------------------------------------------------------
    def ensure_session(self, notes: str = "") -> int:
        """Return the open session, creating one only when none exists."""
        open_id = self.observations.resume_open_session()
        if open_id is not None:
            return open_id
        return self.observations.start_session(notes=notes)

    def record_observation(
        self,
        target: Target,
        reading: Optional[SignalReading] = None,
        event_id: int | None = None,
        session_id: int | None = None,
        notes: str = "",
    ) -> int:
        target.validate()
        return self.observations.record(
            target_date=target.date,
            target_time=target.time,
            location_name=target.location_name,
            latitude=target.latitude,
            longitude=target.longitude,
            session_id=session_id,
            event_id=event_id,
            reading=reading,
            notes=notes,
        )

    def search_observations(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        session_id: int | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        return self.observations.search(
            query=query,
            date_from=date_from,
            date_to=date_to,
            session_id=session_id,
            limit=limit,
        )

    def end_session(self, session_id: int) -> bool:
        return self.observations.end_session(session_id)

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def status_summary(self) -> dict[str, Any]:
        connected = self.database.is_connected
        return {
            "database": str(self.db_path),
            "connected": connected,
            "events": self.database.count_events() if connected else 0,
            "observations": self.database.count_observations() if connected else 0,
            "open_sessions": self.database.count_open_sessions() if connected else 0,
            "providers": list(self.search_service.providers),
        }


__all__ = [
    "AcquisitionStatus",
    "ChronovisorDataError",
    "ChronovisorEngine",
    "SignalReading",
    "SignalSimulator",
    "Target",
    "TargetValidationError",
]
