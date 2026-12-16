"""Engine facade tests: full workflows and data-directory resolution."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from core.engine import ChronovisorEngine, Target, TargetValidationError
from core.signal import AcquisitionStatus


def test_default_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("CHRONOVISOR_DATA_DIR", raising=False)
    engine = ChronovisorEngine(data_dir=tmp_path)
    assert engine.db_path == tmp_path / "chronovisor.db"


def test_env_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("CHRONOVISOR_DATA_DIR", str(tmp_path / "env-data"))
    engine = ChronovisorEngine()
    assert engine.db_path == tmp_path / "env-data" / "chronovisor.db"


def test_initialize_seeds_samples_once(tmp_path):
    engine = ChronovisorEngine(data_dir=tmp_path)
    engine.initialize()
    try:
        first = engine.database.count_events()
        assert first > 0
        engine.initialize()
        assert engine.database.count_events() == first
    finally:
        engine.shutdown()


def test_no_samples_flag(tmp_path):
    engine = ChronovisorEngine(data_dir=tmp_path)
    engine.initialize(seed_samples=False)
    try:
        assert engine.database.count_events() == 0
    finally:
        engine.shutdown()


def test_target_validation():
    assert Target(date="1969-07-20", time="20:17").validate() is None
    with pytest.raises(TargetValidationError):
        Target(date="20-07-1969").validate()
    with pytest.raises(TargetValidationError):
        Target(date="1969-07-20", time="25:99").validate()


def test_full_acquisition_workflow(engine, seeded_target):
    sim = engine.begin_acquisition(seeded_target, "calibration")
    while not sim.finished:
        reading = sim.step()
    session_id = engine.ensure_session()
    observation_id = engine.record_observation(
        seeded_target, reading=reading, session_id=session_id,
        notes="end-to-end",
    )
    stored = engine.database.get_observation(observation_id)
    assert stored["signal_simulated"] == 1
    assert stored["acquisition_status"] == AcquisitionStatus.COMPLETE.value

    log = engine.search_observations(query="end-to-end")
    assert len(log) == 1


def test_ensure_session_reuses_open_session(engine):
    first = engine.ensure_session()
    assert engine.ensure_session() == first


def test_status_summary(engine):
    summary = engine.status_summary()
    assert summary["connected"] is True
    assert summary["events"] > 0
    assert "local-database" in summary["providers"]


def test_damaged_database_surfaces_clear_error(tmp_path):
    db_path = tmp_path / "chronovisor.db"
    db_path.write_bytes(b"garbage" * 100)
    engine = ChronovisorEngine(data_dir=tmp_path)
    with pytest.raises(Exception) as excinfo:
        engine.initialize()
    assert "damaged" in str(excinfo.value).lower()
