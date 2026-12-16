"""Simulated temporal signal acquisition.

IMPORTANT: every reading produced here is a simulation. Nothing in this
module receives, measures, or reconstructs any physical signal from the
past. All readings are flagged as simulated and their messages say so.
Simulation output must never be mixed with documented historical
evidence.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

SIMULATION_TAG = "[SIMULATION]"


class AcquisitionStatus(str, Enum):
    IDLE = "idle"
    INITIALIZING = "initializing"
    ACQUIRING = "acquiring"
    LOCKED = "locked"
    DEGRADED = "degraded"
    LOST = "lost"
    COMPLETE = "complete"
    ABORTED = "aborted"


@dataclass(frozen=True)
class SignalProfile:
    """Configurable parameters for one simulation scenario."""

    name: str = "standard"
    description: str = "Balanced default simulation profile."
    total_steps: int = 24
    base_strength: float = 86.0
    noise_amplitude: float = 5.0
    interference_probability: float = 0.15
    interference_severity: float = 30.0
    dropout_probability: float = 0.04
    min_lock_strength: float = 55.0
    seed: Optional[int] = None


DEFAULT_PROFILES: dict[str, SignalProfile] = {
    "standard": SignalProfile(),
    "calibration": SignalProfile(
        name="calibration",
        description="Deterministic strong-signal run for testing.",
        total_steps=10,
        base_strength=95.0,
        noise_amplitude=1.0,
        interference_probability=0.0,
        dropout_probability=0.0,
        seed=42,
    ),
    "deep_field": SignalProfile(
        name="deep_field",
        description="Weak, noisy signal with frequent interference.",
        total_steps=32,
        base_strength=62.0,
        noise_amplitude=9.0,
        interference_probability=0.30,
        interference_severity=38.0,
        dropout_probability=0.10,
        seed=7,
    ),
}


@dataclass
class SignalReading:
    """One step of simulated acquisition output."""

    step: int
    total_steps: int
    progress: float
    signal_strength: float
    interference_level: float
    status: AcquisitionStatus
    message: str
    simulated: bool = True
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def is_simulated(self) -> bool:
        # Always True: this module never produces real measurements.
        return self.simulated

    def summary(self) -> str:
        return (
            f"{SIMULATION_TAG} step {self.step}/{self.total_steps} "
            f"strength {self.signal_strength:5.1f}  interference "
            f"{self.interference_level:5.1f}  {self.status.value}: "
            f"{self.message}"
        )


class SignalSimulator:
    """Step-driven simulation of a temporal signal acquisition run.

    Usage:
        sim = SignalSimulator(profile)
        sim.start("1969-07-20", "20:17", "Mare Tranquillitatis")
        while not sim.finished:
            reading = sim.step()
    """

    def __init__(self, profile: Optional[SignalProfile] = None) -> None:
        self.profile = profile or SignalProfile()
        self._rng = random.Random(self.profile.seed)
        self._target_date: str = ""
        self._target_time: str = ""
        self._location: str = ""
        self._step = 0
        self._started = False
        self._finished = False
        self._readings: List[SignalReading] = []
        self._lost_streak = 0

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    @property
    def started(self) -> bool:
        return self._started

    @property
    def finished(self) -> bool:
        return self._finished

    @property
    def target(self) -> dict[str, str]:
        return {
            "date": self._target_date,
            "time": self._target_time,
            "location": self._location,
        }

    @property
    def readings(self) -> List[SignalReading]:
        return list(self._readings)

    @property
    def latest(self) -> Optional[SignalReading]:
        return self._readings[-1] if self._readings else None

    # ------------------------------------------------------------------
    # Control
    # ------------------------------------------------------------------
    def start(
        self, target_date: str, target_time: str, location_name: str
    ) -> SignalReading:
        if not target_date.strip():
            raise ValueError("Target date must not be empty.")
        self._target_date = target_date.strip()
        self._target_time = (target_time or "").strip()
        self._location = (location_name or "").strip()
        self._step = 0
        self._finished = False
        self._started = True
        self._readings = []
        self._lost_streak = 0
        reading = self._make_reading(
            status=AcquisitionStatus.INITIALIZING,
            strength=0.0,
            interference=0.0,
            message=(
                f"Tuning simulated array toward {self._target_date} "
                f"{self._target_time} @ {self._location or 'unspecified location'}"
            ),
        )
        return reading

    def step(self) -> SignalReading:
        """Advance the simulation by one step and return the reading."""
        if not self._started:
            raise RuntimeError("Call start() before step().")
        if self._finished:
            raise RuntimeError("Simulation already finished; call start() to rerun.")

        self._step += 1
        profile = self.profile
        progress = self._step / profile.total_steps

        strength = profile.base_strength + self._rng.gauss(0.0, profile.noise_amplitude)
        interference = max(0.0, self._rng.gauss(2.0, 1.5))

        if self._rng.random() < profile.interference_probability:
            severity = profile.interference_severity * self._rng.uniform(0.4, 1.0)
            strength -= severity
            interference = max(interference, severity)

        strength = max(0.0, min(100.0, strength))
        interference = max(0.0, min(100.0, interference))

        if self._rng.random() < profile.dropout_probability:
            status = AcquisitionStatus.LOST
            self._lost_streak += 1
            message = "Signal lost in simulated noise burst"
        elif strength >= profile.min_lock_strength:
            status = AcquisitionStatus.LOCKED
            self._lost_streak = 0
            message = "Simulated carrier lock on target window"
        else:
            status = AcquisitionStatus.DEGRADED
            self._lost_streak = 0
            message = "Weak simulated carrier; partial data only"

        if self._step >= profile.total_steps:
            if self._lost_streak >= 3:
                status = AcquisitionStatus.LOST
                message = "Run ended without simulated lock"
            else:
                status = AcquisitionStatus.COMPLETE
                message = "Simulated acquisition sequence complete"
            self._finished = True

        return self._make_reading(status, strength, interference, message)

    def abort(self) -> SignalReading:
        reading = self._make_reading(
            status=AcquisitionStatus.ABORTED,
            strength=0.0,
            interference=0.0,
            message="Simulated acquisition aborted by operator",
        )
        self._finished = True
        return reading

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _make_reading(
        self,
        status: AcquisitionStatus,
        strength: float,
        interference: float,
        message: str,
    ) -> SignalReading:
        reading = SignalReading(
            step=self._step,
            total_steps=self.profile.total_steps,
            progress=0.0 if self.profile.total_steps == 0 else self._step / self.profile.total_steps,
            signal_strength=round(strength, 1),
            interference_level=round(interference, 1),
            status=status,
            message=f"{SIMULATION_TAG} {message}",
        )
        self._readings.append(reading)
        return reading


def get_profile(name: str) -> SignalProfile:
    """Return a named profile, falling back to 'standard'."""
    profile = DEFAULT_PROFILES.get(name.strip().lower())
    if profile is None:
        raise KeyError(
            f"Unknown simulation profile '{name}'. "
            f"Available: {', '.join(sorted(DEFAULT_PROFILES))}"
        )
    return profile
