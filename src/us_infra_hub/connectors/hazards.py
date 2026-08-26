from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlencode

from ..http import fetch_json
from ..models import Query, SkipSource

NWS_BASE = "https://api.weather.gov"
USGS_QUAKE_BASE = "https://earthquake.usgs.gov/fdsnws/event/1/query"
FEMA_BASE = "https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries"
SWPC_URL = "https://services.swpc.noaa.gov/products/alerts.json"

_UA = {"User-Agent": "us-infra-hub/0.1 (infrastructure aggregator)"}


def nws_point(query: Query, timeout: float) -> dict[str, object]:
    if query.lat is None or query.lon is None:
        raise SkipSource("lat/lon required")
    headers = _UA
    point = fetch_json(f"{NWS_BASE}/points/{query.lat},{query.lon}", timeout, headers=headers)
    props = point.get("properties", {})
    relative = (props.get("relativeLocation") or {}).get("properties") or {}
    alerts = fetch_json(
        f"{NWS_BASE}/alerts/active?point={query.lat},{query.lon}", timeout, headers=headers
    )
    features = alerts.get("features") or []
    active = []
    for feature in features[:10]:
        alert_props = feature.get("properties") or {}
        active.append(
            {
                "event": alert_props.get("event"),
                "severity": alert_props.get("severity"),
                "headline": str(alert_props.get("headline") or "")[:160],
                "area": str(alert_props.get("areaDesc") or "")[:120],
                "onset": alert_props.get("onset"),
                "ends": alert_props.get("ends"),
            }
        )
    return {
        "place": f"{relative.get('city', '')}, {relative.get('state', '')}".strip(", "),
        "state": relative.get("state"),
        "forecast_office": props.get("cwa"),
        "time_zone": props.get("timeZone"),
        "radar_station": props.get("radarStation"),
        "active_alerts": active,
    }


def usgs_quakes(query: Query, timeout: float) -> dict[str, object]:
    if query.lat is None or query.lon is None:
        raise SkipSource("lat/lon required")
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 7 * 86400))
    payload = fetch_json(
        USGS_QUAKE_BASE
        + f"?format=geojson&latitude={query.lat}&longitude={query.lon}"
        + f"&maxradiuskm=250&starttime={since}&orderby=time&limit=10",
        timeout,
    )
    quakes = []
    for feature in (payload.get("features") or [])[:10]:
        props = feature.get("properties") or {}
        quakes.append(
            {
                "mag": props.get("mag"),
                "place": props.get("place"),
                "time": props.get("time"),
                "url": props.get("url"),
            }
        )
    return {"radius_km": 250, "window_days": 7, "quakes": quakes}


def fema_state(query: Query, timeout: float) -> dict[str, object]:
    if not query.state:
        raise SkipSource("state required (resolved via NWS point lookup)")
    params = urlencode(
        {
            "$filter": f"state eq '{query.state}'",
            "$orderby": "declarationDate desc",
            "$top": "10",
        }
    )
    payload = fetch_json(f"{FEMA_BASE}?{params}", timeout)
    disasters = []
    for entry in (payload.get("DisasterDeclarationsSummaries") or [])[:10]:
        disasters.append(
            {
                "disaster_number": entry.get("disasterNumber"),
                "state": entry.get("state"),
                "type": entry.get("incidentType"),
                "title": entry.get("title"),
                "declared": entry.get("declarationDate"),
            }
        )
    return {"state": query.state, "recent_declarations": disasters}


def swpc_alerts(_query: Query, timeout: float) -> dict[str, object]:
    payload: Any = fetch_json(SWPC_URL, timeout)
    alerts = []
    for entry in (payload if isinstance(payload, list) else [])[:10]:
        message = str(entry.get("message") or "")
        first_line = message.strip().splitlines()[0] if message.strip() else ""
        alerts.append(
            {
                "product_id": entry.get("product_id"),
                "issued": entry.get("issue_datetime"),
                "summary": first_line[:160],
            }
        )
    return {"alerts": alerts}
