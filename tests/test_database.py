"""Database layer tests: schema, migrations, integrity, preservation."""

from __future__ import annotations

import sqlite3

import pytest

from core.database import ChronovisorDataError, Database, SCHEMA_VERSION


def test_initialize_creates_schema(tmp_path):
    db = Database(tmp_path / "data" / "chronovisor.db")
    db.connect()
    try:
        assert db.count_events() == 0
        assert db.count_observations() == 0
        version = int(
            db._query("PRAGMA user_version")[0]["user_version"]
        )
        assert version == SCHEMA_VERSION
    finally:
        db.close()


def test_reinitialize_preserves_data(tmp_path):
    path = tmp_path / "chronovisor.db"
    db = Database(path)
    db.connect()
    event_id = db.add_event(
        title="Test event", event_date="2000-01-01", source_name="Test"
    )
    session = db.create_session(notes="s")
    db.add_observation(target_date="2000-01-01", session_id=session, notes="keep me")
    db.close()

    db2 = Database(path)
    db2.connect()
    try:
        assert db2.get_event(event_id)["title"] == "Test event"
        assert db2.count_observations() == 1
        assert db2.search_observations(query="keep me")
    finally:
        db2.close()


def test_damaged_database_raises_and_is_not_deleted(tmp_path):
    path = tmp_path / "damaged.db"
    path.write_bytes(b"this is not a sqlite database at all")
    db = Database(path)
    with pytest.raises(ChronovisorDataError):
        db.connect()
    assert path.exists(), "Chronovisor must never delete user data"
    assert path.read_bytes() == b"this is not a sqlite database at all"


def test_parameterized_queries_reject_injection(tmp_path):
    db = Database(tmp_path / "chronovisor.db")
    db.connect()
    try:
        db.add_event(title="Apollo 11", event_date="1969-07-20")
        rows = db.search_events(query="'; DROP TABLE events; --")
        assert rows == []
        assert db.count_events() == 1
    finally:
        db.close()


def test_add_event_validation(tmp_path):
    db = Database(tmp_path / "chronovisor.db")
    db.connect()
    try:
        with pytest.raises(ValueError):
            db.add_event(title="  ", event_date="1969-07-20")
        with pytest.raises(ValueError):
            db.add_event(title="x", event_date=" ")
    finally:
        db.close()


def test_search_filters(tmp_path):
    db = Database(tmp_path / "chronovisor.db")
    db.connect()
    try:
        db.add_event(title="Berlin Wall", event_date="1989-11-09",
                     location_name="Berlin", tags="cold-war")
        db.add_event(title="Apollo 11", event_date="1969-07-20",
                     location_name="Moon", tags="space")
        assert len(db.search_events(query="apollo")) == 1
        assert len(db.search_events(date_from="1980-01-01")) == 1
        assert len(db.search_events(location="berlin")) == 1
        assert len(db.search_events()) == 2
    finally:
        db.close()


def test_foreign_key_session_reference(tmp_path):
    db = Database(tmp_path / "chronovisor.db")
    db.connect()
    try:
        session_id = db.create_session(notes="n")
        assert db.get_session(session_id)["status"] == "active"
        assert db.end_session(session_id) is True
        assert db.get_session(session_id)["status"] == "closed"
        assert db.end_session(session_id) is False
    finally:
        db.close()


def test_connection_rejects_after_close(tmp_path):
    db = Database(tmp_path / "chronovisor.db")
    db.connect()
    db.close()
    with pytest.raises(ChronovisorDataError):
        db.search_events()


def test_raw_sqlite_sees_same_file(tmp_path):
    path = tmp_path / "shared.db"
    db = Database(path)
    db.connect()
    db.add_event(title="shared", event_date="1900-01-01")
    db.close()
    conn = sqlite3.connect(str(path))
    count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    conn.close()
    assert count == 1
