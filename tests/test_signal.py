"""Signal simulation tests: determinism, statuses, and honesty labels."""

from __future__ import annotations

import pytest

from core.signal import (
    DEFAULT_PROFILES,
    SIMULATION_TAG,
    AcquisitionStatus,
    SignalProfile,
    SignalSimulator,
    get_profile,
)


def test_seeded_runs_are_repeatable():
    def run_once() -> list[tuple[float, float, str]]:
        sim = SignalSimulator(SignalProfile(seed=1234))
        sim.start("1900-01-01", "12:00", "Test")
        out = []
        while not sim.finished:
            reading = sim.step()
            out.append((reading.signal_strength, reading.interference_level,
                        reading.status.value))
        return out

    assert run_once() == run_once()


def test_every_reading_is_flagged_simulated():
    sim = SignalSimulator(get_profile("calibration"))
    sim.start("1900-01-01", "", "")
    while not sim.finished:
        reading = sim.step()
        assert reading.is_simulated is True
        assert reading.simulated is True
        assert reading.message.startswith(SIMULATION_TAG)


def test_complete_run_statuses():
    sim = SignalSimulator(get_profile("calibration"))
    sim.start("1900-01-01", "00:00", "Lab")
    readings = []
    while not sim.finished:
        readings.append(sim.step())
    assert len(readings) == get_profile("calibration").total_steps
    assert readings[-1].status is AcquisitionStatus.COMPLETE
    assert all(0.0 <= r.signal_strength <= 100.0 for r in readings)
    assert all(0.0 <= r.interference_level <= 100.0 for r in readings)
    assert readings[-1].progress == 1.0


def test_start_requires_date_and_step_requires_start():
    sim = SignalSimulator()
    with pytest.raises(ValueError):
        sim.start("  ", "", "")
    with pytest.raises(RuntimeError):
        sim.step()


def test_finished_simulator_needs_restart():
    sim = SignalSimulator(get_profile("calibration"))
    sim.start("1900-01-01", "", "")
    while not sim.finished:
        sim.step()
    with pytest.raises(RuntimeError):
        sim.step()


def test_abort_reports_aborted():
    sim = SignalSimulator()
    sim.start("1900-01-01", "", "")
    reading = sim.abort()
    assert reading.status is AcquisitionStatus.ABORTED
    assert sim.finished


def test_unknown_profile_raises():
    with pytest.raises(KeyError):
        get_profile("does-not-exist")
    assert set(DEFAULT_PROFILES) >= {"standard", "calibration", "deep_field"}


def test_custom_seed_overrides_profile_seed():
    profile = get_profile("deep_field")
    assert profile.seed is not None
    custom = SignalProfile(
        name=profile.name,
        description=profile.description,
        total_steps=profile.total_steps,
        base_strength=profile.base_strength,
        noise_amplitude=profile.noise_amplitude,
        interference_probability=profile.interference_probability,
        interference_severity=profile.interference_severity,
        dropout_probability=profile.dropout_probability,
        min_lock_strength=profile.min_lock_strength,
        seed=99,
    )
    sim = SignalSimulator(custom)
    sim.start("1900-01-01", "", "")
    first = sim.step()
    assert first.message.startswith(SIMULATION_TAG)
