"""Observation manager tests."""

from __future__ import annotations

import pytest

from core.signal import get_profile


def test_record_observation_with_reading(engine, seeded_target):
    session_id = engine.observations.start_session(notes="unit test")
    sim = engine.begin_acquisition(seeded_target, "calibration")
    while not sim.finished:
        reading = sim.step()
    obs_id = engine.observations.record(
        target_date=seeded_target.date,
        target_time=seeded_target.time,
        location_name=seeded_target.location_name,
        session_id=session_id,
        reading=reading,
        notes="calibrated run",
    )
    stored = engine.database.get_observation(obs_id)
    assert stored is not None
    assert stored["signal_simulated"] == 1
    assert stored["signal_strength"] == pytest.approx(reading.signal_strength)
    assert stored["acquisition_status"] == "complete"


def test_refuses_non_simulated_reading(engine, seeded_target):
    class FakeReading:
        is_simulated = False
        signal_strength = 99.0
        interference_level = 0.0
        status = get_profile("standard")  # anything non-simulated

    with pytest.raises(ValueError):
        engine.observations.record(
            target_date=seeded_target.date, reading=FakeReading()
        )


def test_search_observations_by_notes_and_date(engine, seeded_target):
    sim = engine.begin_acquisition(seeded_target, "calibration")
    while not sim.finished:
        sim.step()
    engine.record_observation(
        seeded_target, reading=sim.latest, notes="needle-in-haystack"
    )
    assert len(engine.search_observations(query="needle-in-haystack")) == 1
    assert len(engine.search_observations(query="nothing-matches")) == 0
    assert len(engine.search_observations(date_from="1969-01-01")) == 1
    assert len(engine.search_observations(date_from="1970-01-01")) == 0


def test_session_lifecycle(engine):
    assert engine.observations.resume_open_session() is None
    session_id = engine.observations.start_session(notes="first")
    assert engine.observations.resume_open_session() == session_id
    engine.observations.end_session(session_id)
    assert engine.observations.resume_open_session() is None
