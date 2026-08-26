from __future__ import annotations

import contextlib
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

from .cache import Cache, make_key
from .connectors import CONNECTORS
from .models import Aggregate, Query, SkipSource, SourceResult

DEFAULT_TIMEOUT = 10.0
CACHE_TTL = 300.0


@dataclass(frozen=True, slots=True)
class PhasePlan:
    name: str
    phases: tuple[tuple[str, ...], ...]


ENDPOINTS: dict[str, PhasePlan] = {
    "ip": PhasePlan("ip", (("arin-rdap", "ripestat"), ("peeringdb", "cloudflare-radar"))),
    "asn": PhasePlan("asn", (("ripestat", "peeringdb", "cloudflare-radar"),)),
    "point": PhasePlan(
        "point", (("nws-api",), ("usgs-earthquakes", "fema-open", "fcc-bdc-public"))
    ),
    "internet": PhasePlan(
        "internet", (("aws-health", "gcp-service-health", "ioda", "noaa-swpc", "cisa-kev"),)
    ),
}


def _run_connector(
    source_id: str,
    query: Query,
    *,
    timeout: float,
    refresh: bool,
    cache: Cache,
) -> SourceResult:
    fn = CONNECTORS[source_id]
    key = make_key([source_id, query.ip, query.asn, query.lat, query.lon, query.state])
    if not refresh:
        cached_value, hit = cache.get(key)
        if hit:
            return SourceResult(source_id, True, 0.0, cached_value, cached=True)

    started = time.perf_counter()
    try:
        data = fn(query, timeout)
    except SkipSource as skip:
        return SourceResult(source_id, False, 0.0, None, error=str(skip), skipped=True)
    except Exception as exc:
        elapsed = (time.perf_counter() - started) * 1000
        return SourceResult(source_id, False, elapsed, None, error=f"{type(exc).__name__}: {exc}")

    elapsed = (time.perf_counter() - started) * 1000
    cache.put(key, data)
    return SourceResult(source_id, True, elapsed, data)


def aggregate(
    endpoint: str,
    query: Query,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    refresh: bool = False,
    only_sources: list[str] | None = None,
    cache: Cache | None = None,
) -> Aggregate:
    plan = ENDPOINTS[endpoint]
    active_cache = cache or Cache()
    wanted = set(only_sources or ())
    results: list[SourceResult] = []
    current_query = query

    for phase in plan.phases:
        source_ids = [sid for sid in phase if not wanted or sid in wanted]
        if not source_ids:
            continue
        with ThreadPoolExecutor(max_workers=len(source_ids)) as pool:
            futures = {
                sid: pool.submit(
                    _run_connector,
                    sid,
                    current_query,
                    timeout=timeout,
                    refresh=refresh,
                    cache=active_cache,
                )
                for sid in source_ids
            }
            phase_results = {sid: futures[sid].result() for sid in source_ids}
        results.extend(phase_results[sid] for sid in source_ids)
        current_query = _enrich(current_query, phase_results)

    return Aggregate(_query_dict(query), results)


def _enrich(query: Query, results: dict[str, SourceResult]) -> Query:
    ripe = results.get("ripestat")
    if ripe is not None and ripe.ok and isinstance(ripe.data, dict):
        asn = ripe.data.get("asn")
        if asn and query.asn is None:
            with contextlib.suppress(ValueError):
                query = replace(query, asn=int(str(asn).removeprefix("AS")))

    nws = results.get("nws-api")
    if nws is not None and nws.ok and isinstance(nws.data, dict):
        state = nws.data.get("state")
        if state and not query.state:
            query = replace(query, state=str(state))

    return query


def _query_dict(query: Query) -> dict[str, object]:
    return {
        "ip": query.ip,
        "asn": query.asn,
        "lat": query.lat,
        "lon": query.lon,
        "state": query.state,
    }
