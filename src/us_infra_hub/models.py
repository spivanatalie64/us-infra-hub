from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class Query:
    ip: str | None = None
    asn: int | None = None
    lat: float | None = None
    lon: float | None = None
    state: str | None = None


@dataclass(slots=True)
class SourceResult:
    source: str
    ok: bool
    latency_ms: float
    data: Any = None
    error: str | None = None
    cached: bool = False
    skipped: bool = False


class SkipSource(Exception):
    pass


@dataclass(slots=True)
class Aggregate:
    query: dict[str, object]
    results: list[SourceResult]
    generated_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )

    def to_dict(self) -> dict[str, object]:
        return {
            "query": self.query,
            "generated_at": self.generated_at,
            "results": [
                {
                    "source": r.source,
                    "ok": r.ok,
                    "cached": r.cached,
                    "skipped": r.skipped,
                    "latency_ms": round(r.latency_ms, 2),
                    "error": r.error,
                    "data": r.data,
                }
                for r in self.results
            ],
        }
