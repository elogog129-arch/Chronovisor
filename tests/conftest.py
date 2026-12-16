"""Shared pytest fixtures for Chronovisor tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.engine import ChronovisorEngine  # noqa: E402


@pytest.fixture()
def engine(tmp_path) -> ChronovisorEngine:
    """A fully initialized engine over a throwaway data directory."""
    instance = ChronovisorEngine(data_dir=tmp_path / "data")
    instance.initialize()
    yield instance
    instance.shutdown()


@pytest.fixture()
def seeded_target():
    from core.engine import Target

    return Target(date="1969-07-20", time="20:17", location_name="Mare Tranquillitatis")
