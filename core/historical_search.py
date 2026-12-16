"""Historical record search over the shared database.

Design notes:
- Results come from SearchProvider instances so additional data sources
  can be added later without touching the interfaces or the engine.
- The provider protocol is intentionally minimal: a name and a search()
  returning normalized dictionaries.
- Chronovisor never fabricates history. SAMPLE_EVENTS below contains a
  small set of widely documented events with public references, bundled
  only so a fresh installation has something to search. Users should
  independently verify any citation before relying on it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from core.database import Database


@dataclass(frozen=True)
class SampleEvent:
    """A documented historical event bundled with a fresh database."""

    title: str
    event_date: str
    event_time: str | None
    location_name: str
    latitude: float
    longitude: float
    description: str
    source_name: str
    source_url: str
    verification_status: str
    confidence: float
    tags: str


# Dates and times below are widely documented. Times are UTC ("z") where
# the historical record states one.
SAMPLE_EVENTS: tuple[SampleEvent, ...] = (
    SampleEvent(
        title="Apollo 11 lunar landing",
        event_date="1969-07-20",
        event_time="20:17",
        location_name="Mare Tranquillitatis, the Moon",
        latitude=0.674,
        longitude=23.473,
        description=(
            "Apollo 11 Lunar Module Eagle touched down on the lunar surface. "
            "Neil Armstrong and Buzz Aldrin walked on the Moon about six and "
            "a half hours later while Michael Collins orbited above."
        ),
        source_name="NASA",
        source_url="https://www.nasa.gov/mission/apollo-11/",
        verification_status="verified",
        confidence=1.0,
        tags="space,moon,apollo,nasa,crewed",
    ),
    SampleEvent(
        title="Fall of the Berlin Wall",
        event_date="1989-11-09",
        event_time=None,
        location_name="Berlin, Germany",
        latitude=52.5163,
        longitude=13.3777,
        description=(
            "Border crossings in Berlin were opened and crowds crossed the "
            "Wall freely; the opening began the process that led to German "
            "reunification in 1990."
        ),
        source_name="Encyclopaedia Britannica",
        source_url="https://www.britannica.com/event/Berlin-Wall",
        verification_status="verified",
        confidence=1.0,
        tags="cold-war,berlin,germany,europe",
    ),
    SampleEvent(
        title="Chernobyl disaster begins",
        event_date="1986-04-26",
        event_time="01:23",
        location_name="Chernobyl Nuclear Power Plant, Ukrainian SSR",
        latitude=51.3892,
        longitude=30.0993,
        description=(
            "Reactor 4 was destroyed during a safety test, releasing "
            "radioactive material across Europe in the worst nuclear power "
            "plant accident in history."
        ),
        source_name="Encyclopaedia Britannica",
        source_url="https://www.britannica.com/event/Chernobyl-accident",
        verification_status="verified",
        confidence=1.0,
        tags="nuclear,ussr,disaster,europe",
    ),
    SampleEvent(
        title="Sinking of the Titanic",
        event_date="1912-04-15",
        event_time="02:20",
        location_name="North Atlantic Ocean",
        latitude=41.7325,
        longitude=-49.9469,
        description=(
            "RMS Titanic foundered after striking an iceberg on the night of "
            "14 April 1912; more than 1,500 people died."
        ),
        source_name="Encyclopaedia Britannica",
        source_url="https://www.britannica.com/topic/Titanic",
        verification_status="verified",
        confidence=1.0,
        tags="maritime,disaster,atlantic,ship",
    ),
    SampleEvent(
        title="First powered flight of the Wright Flyer",
        event_date="1903-12-17",
        event_time="10:35",
        location_name="Kill Devil Hills, North Carolina, USA",
        latitude=36.0186,
        longitude=-75.6663,
        description=(
            "Orville Wright piloted the first sustained, controlled, powered "
            "heavier-than-air flight, covering about 37 meters in 12 seconds."
        ),
        source_name="Encyclopaedia Britannica",
        source_url="https://www.britannica.com/topic/Wright-brothers",
        verification_status="verified",
        confidence=1.0,
        tags="aviation,flight,north-carolina,firsts",
    ),
    SampleEvent(
        title="Storming of the Bastille",
        event_date="1789-07-14",
        event_time=None,
        location_name="Paris, France",
        latitude=48.8532,
        longitude=2.3693,
        description=(
            "Parisian revolutionaries stormed the medieval fortress-prison, "
            "a flashpoint of the French Revolution now commemorated as "
            "Bastille Day."
        ),
        source_name="Encyclopaedia Britannica",
        source_url="https://www.britannica.com/event/Storming-of-the-Bastille",
        verification_status="verified",
        confidence=1.0,
        tags="revolution,france,paris,18th-century",
    ),
)


@runtime_checkable
class SearchProvider(Protocol):
    """Minimal protocol so new data sources plug in without rewrites."""

    name: str

    def search(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        location: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        ...


class DatabaseSearchProvider:
    """Search provider backed by the local SQLite database."""

    name = "local-database"

    def __init__(self, database: Database) -> None:
        self._database = database

    def search(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        location: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self._database.search_events(
            query=query,
            date_from=date_from,
            date_to=date_to,
            location=location,
            limit=limit,
        )


def _score_event(event: dict[str, Any], query: str) -> float:
    if not query:
        return 1.0
    lowered = query.lower()
    score = 0.0
    title = (event.get("title") or "").lower()
    description = (event.get("description") or "").lower()
    tags = (event.get("tags") or "").lower()
    location = (event.get("location_name") or "").lower()
    if lowered in title:
        score += 5.0
    if lowered in description:
        score += 2.0
    if lowered in tags:
        score += 2.0
    if lowered in location:
        score += 2.0
    if title.startswith(lowered):
        score += 1.0
    return score


class HistoricalSearch:
    """Facade for searching documented historical evidence."""

    def __init__(self, database: Database) -> None:
        self._database = database
        self._providers: list[SearchProvider] = [
            DatabaseSearchProvider(database)
        ]

    # ------------------------------------------------------------------
    # Provider management
    # ------------------------------------------------------------------
    @property
    def providers(self) -> tuple[str, ...]:
        return tuple(provider.name for provider in self._providers)

    def register_provider(self, provider: SearchProvider) -> None:
        if not isinstance(provider, SearchProvider):
            raise TypeError("Provider must implement name and search().")
        if provider.name not in self.providers:
            self._providers.append(provider)

    # ------------------------------------------------------------------
    # Searching
    # ------------------------------------------------------------------
    def search(
        self,
        query: str = "",
        date_from: str | None = None,
        date_to: str | None = None,
        location: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Search every registered provider and rank merged results.

        Every result carries `provider` and its documented verification
        status; nothing here invents facts.
        """
        merged: list[dict[str, Any]] = []
        for provider in self._providers:
            try:
                results = provider.search(
                    query=query,
                    date_from=date_from,
                    date_to=date_to,
                    location=location,
                    limit=limit,
                )
            except Exception:
                continue
            for result in results:
                row = dict(result)
                row["provider"] = provider.name
                merged.append(row)
        for row in merged:
            row["_score"] = _score_event(row, query) + float(
                row.get("confidence") or 0.0
            )
        merged.sort(key=lambda row: row["_score"], reverse=True)
        for row in merged:
            row.pop("_score", None)
        return merged[:limit]

    def get_event(self, event_id: int) -> dict[str, Any] | None:
        return self._database.get_event(event_id)

    def add_event(self, **kwargs: Any) -> int:
        return self._database.add_event(**kwargs)


def install_sample_events(database: Database) -> int:
    """Seed documented sample events into an empty events table.

    Idempotent: does nothing when events already exist, so user-added
    records are never touched.
    """
    if database.count_events() > 0:
        return 0
    added = 0
    for sample in SAMPLE_EVENTS:
        database.add_event(
            title=sample.title,
            event_date=sample.event_date,
            event_time=sample.event_time,
            location_name=sample.location_name,
            latitude=sample.latitude,
            longitude=sample.longitude,
            description=sample.description,
            source_name=sample.source_name,
            source_url=sample.source_url,
            verification_status=sample.verification_status,
            confidence=sample.confidence,
            tags=sample.tags,
            is_sample=True,
        )
        added += 1
    return added
