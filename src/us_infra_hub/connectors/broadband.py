from __future__ import annotations

import contextlib
import os
from typing import Any
from urllib.parse import urlencode

from ..http import fetch_json
from ..models import Query, SkipSource

FCC_BASE = "https://broadbandmap.fcc.gov/api/public/map"


def fcc_providers(query: Query, timeout: float) -> dict[str, object]:
    if query.lat is None or query.lon is None:
        raise SkipSource("lat/lon required")
    username = os.environ.get("SPEEDTEST_FCC_USERNAME")
    api_key = os.environ.get("SPEEDTEST_FCC_API_KEY")
    if not username or not api_key:
        raise SkipSource("set SPEEDTEST_FCC_USERNAME and SPEEDTEST_FCC_API_KEY")

    headers = {
        "username": username,
        "hash_value": api_key,
        "Accept": "application/json",
    }

    dates = fetch_json(f"{FCC_BASE}/listAsOfDates", timeout, headers=headers)
    as_of = _first_availability_date(dates)
    if as_of is None:
        return {"providers": [], "as_of": None}

    location_ids: list[str] = []
    bsl_query = urlencode({"latitude": query.lat, "longitude": query.lon, "asof": as_of})
    with contextlib.suppress(Exception):
        bsl = fetch_json(f"{FCC_BASE}/findBSLByCoordinates?{bsl_query}", timeout, headers=headers)
        for entry in _entries(bsl):
            value = entry.get("location_id")
            if isinstance(value, dict):
                value = value.get("location_id") or value.get("frn_id")
            if value:
                location_ids.append(str(value))
            if len(location_ids) >= 5:
                break

    providers: set[str] = set()
    for location_id in location_ids:
        with contextlib.suppress(Exception):
            avail = fetch_json(
                f"{FCC_BASE}/availability/{location_id}?asof={as_of}",
                timeout,
                headers=headers,
            )
            for entry in _entries(avail):
                brand = str(entry.get("brand_name") or "").strip()
                if brand:
                    providers.add(brand)

    return {"providers": sorted(providers), "as_of": as_of}


def _first_availability_date(payload: Any) -> str | None:
    for entry in _entries(payload):
        if entry.get("data_type") == "availability":
            raw = str(entry.get("as_of_date") or "")
            if len(raw) >= 10:
                return raw[:10]
    return None


def _entries(payload: Any) -> list[dict[str, Any]]:
    data: Any = payload.get("data", payload) if isinstance(payload, dict) else payload
    if isinstance(data, dict):
        data = data.get("data", [])
    if not isinstance(data, list):
        return []
    return [entry for entry in data if isinstance(entry, dict)]
