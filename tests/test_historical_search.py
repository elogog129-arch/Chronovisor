"""Historical search tests: sample data, ranking, providers, honesty."""

from __future__ import annotations

import pytest

from core.engine import ChronovisorEngine
from core.historical_search import (
    SAMPLE_EVENTS,
    DatabaseSearchProvider,
    HistoricalSearch,
    install_sample_events,
)


def test_install_sample_events_populates_only_empty_db(tmp_path):
    engine = ChronovisorEngine(data_dir=tmp_path / "d1")
    engine.initialize(seed_samples=False)
    try:
        added = install_sample_events(engine.database)
        assert added == len(SAMPLE_EVENTS)
        assert install_sample_events(engine.database) == 0
    finally:
        engine.shutdown()


def test_default_engine_seeds_samples(engine):
    assert engine.database.count_events() == len(SAMPLE_EVENTS)


def test_sample_events_have_sources_and_verification(engine):
    install_sample_events(engine.database)
    rows = engine.database.search_events(limit=100)
    assert rows
    for row in rows:
        assert row["source_name"], f"event {row['title']} lacks a source"
        assert row["verification_status"] in {"verified", "unverified", "disputed"}
        assert row["is_sample"] == 1


def test_query_search_and_ranking(engine):
    install_sample_events(engine.database)
    results = engine.search_history(query="Apollo")
    assert results
    assert "Apollo" in results[0]["title"]
    assert results[0]["provider"] == "local-database"


def test_date_and_location_filters(engine):
    install_sample_events(engine.database)
    assert len(engine.search_history(date_from="1950-01-01")) == 3
    assert len(engine.search_history(location="Berlin")) == 1
    assert len(engine.search_history(query="no-such-thing-xyz")) == 0


def test_register_provider_merges_results(engine):
    install_sample_events(engine.database)

    class ExtraProvider:
        name = "extra-test"

        def search(self, query="", date_from=None, date_to=None,
                   location=None, limit=50):
            return [{
                "id": 9999,
                "title": f"Extra result for {query or 'all'}",
                "event_date": "2001-01-01",
                "verification_status": "unverified",
            }]

    engine.register_provider(ExtraProvider())
    results = engine.search_history(query="apollo")
    providers = {row["provider"] for row in results}
    assert providers == {"local-database", "extra-test"}


def test_bad_provider_rejected(engine):
    with pytest.raises(TypeError):
        engine.search_service.register_provider(object())  # type: ignore[arg-type]


def test_database_provider_passthrough(engine):
    install_sample_events(engine.database)
    provider = DatabaseSearchProvider(engine.database)
    rows = provider.search(query="Titanic")
    assert len(rows) == 1
    assert "Titanic" in rows[0]["title"]
