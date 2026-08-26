from __future__ import annotations

import os
from typing import Any

from ..http import fetch_json
from ..models import Query, SkipSource

RDAP_BASE = "https://rdap.org"
RIPESTAT_BASE = "https://stat.ripe.net/data"
PEERINGDB_BASE = "https://www.peeringdb.com/api"
IODA_BASE = "https://api.ioda.inetintel.cc.gatech.edu/v2"
AWS_STATUS_URL = "https://status.aws.amazon.com/data.json"
GCP_INCIDENTS_URL = "https://status.cloud.google.com/incidents.json"
CF_RADAR_BASE = "https://api.cloudflare.com/client/v4/radar"


def rdap_ip(query: Query, timeout: float) -> dict[str, object]:
    if not query.ip:
        raise SkipSource("ip required")
    payload = fetch_json(f"{RDAP_BASE}/ip/{query.ip}", timeout)
    return _compact_rdap(payload)


def ripestat_network(query: Query, timeout: float) -> dict[str, object]:
    resource = query.ip or query.asn
    if resource is None:
        raise SkipSource("ip or asn required")

    info = fetch_json(f"{RIPESTAT_BASE}/network-info/data.json?resource={resource}", timeout).get(
        "data", {}
    )

    asns = [str(entry).removeprefix("AS") for entry in (info.get("asns") or [])]
    if not asns and info.get("asn"):
        asns = [str(info["asn"]).removeprefix("AS")]
    if not asns and isinstance(query.asn, int):
        asns = [str(query.asn)]

    asn = int(asns[0]) if asns else None
    holder = info.get("holder")
    prefix = info.get("prefix")

    if holder is None:
        if prefix:
            overview = fetch_json(
                f"{RIPESTAT_BASE}/prefix-overview/data.json?resource={prefix}", timeout
            ).get("data", {})
        elif asn is not None:
            overview = fetch_json(
                f"{RIPESTAT_BASE}/as-overview/data.json?resource=AS{asn}", timeout
            ).get("data", {})
        else:
            overview = {}
        entries = overview.get("asns") or []
        if entries and isinstance(entries[0], dict):
            holder = entries[0].get("holder")
            asn = asn or int(str(entries[0].get("asn")))
        elif overview.get("holder"):
            holder = overview.get("holder")
        prefix = prefix or overview.get("prefix")

    return {
        "asn": asn,
        "asns": asns,
        "holder": holder,
        "type": info.get("type"),
        "block": {
            "prefix": prefix,
            "descendants": (info.get("block") or {}).get("descendants"),
        },
        "resource": info.get("resource"),
    }


def peeringdb_asn(query: Query, timeout: float) -> dict[str, object]:
    if not query.asn:
        raise SkipSource("asn required")
    payload = fetch_json(f"{PEERINGDB_BASE}/net?asn={query.asn}", timeout)
    entries = payload.get("data") or []
    if not entries:
        return {}
    net = entries[0]
    return {
        "name": net.get("name"),
        "aka": net.get("aka"),
        "website": net.get("website"),
        "policy_url": net.get("policy_url"),
        "ix_count": net.get("ix_count"),
        "fac_count": net.get("fac_count"),
        "info_prefixes4": net.get("info_prefixes4"),
        "info_traffic": net.get("info_traffic"),
        "info_scope": net.get("info_scope"),
        "notes": (net.get("notes") or "")[:300],
    }


def ioda_outages(_query: Query, timeout: float) -> dict[str, object]:
    import time as _time

    until = int(_time.time())
    since = until - 24 * 3600
    payload = fetch_json(
        f"{IODA_BASE}/outages/alerts"
        f"?entityType=country&entityCode=US&from={since}&until={until}&limit=25",
        timeout,
    )
    alerts = []
    for entry in (payload.get("data") or [])[:25]:
        alerts.append(
            {
                "site": entry.get("siteName"),
                "start": entry.get("start"),
                "end": entry.get("end"),
                "score_max": entry.get("score"),
                "level": entry.get("level"),
            }
        )
    return {"window_hours": 24, "alerts": alerts}


def aws_status(_query: Query, timeout: float) -> dict[str, object]:
    raw = fetch_json(AWS_STATUS_URL, timeout)
    events = (
        raw if isinstance(raw, list) else raw.get("events", []) if isinstance(raw, dict) else []
    )
    current = []
    for event in events:
        if not isinstance(event, dict):
            continue
        ended = event.get("endDate")
        if ended is not None:
            continue
        current.append(
            {
                "service": event.get("service"),
                "region": event.get("region"),
                "started": event.get("date"),
                "summary": str(event.get("eventDescription") or "")[:200],
                "arn": event.get("arn"),
            }
        )
    return {"open_events": current}


def gcp_incidents(_query: Query, timeout: float) -> dict[str, object]:
    payload = fetch_json(GCP_INCIDENTS_URL, timeout)
    incidents = payload if isinstance(payload, list) else payload.get("incidents", [])
    open_incidents = []
    for incident in incidents:
        if not isinstance(incident, dict):
            continue
        if incident.get("end"):
            continue
        open_incidents.append(
            {
                "title": str(incident.get("external_desc") or "")[:200],
                "started": incident.get("begin"),
                "updated": incident.get("most_recent_update"),
                "severity": incident.get("severity_hint")
                or incident.get("corrective_action_available"),
            }
        )
    return {"open_incidents": open_incidents}


def cloudflare_radar_outages(query: Query, timeout: float) -> dict[str, object]:
    token = os.environ.get("CF_API_TOKEN")
    if not token:
        raise SkipSource("set CF_API_TOKEN")
    if query.asn:
        params = f"?asn={query.asn}&limit=10&format=json"
    elif query.ip:
        params = "?locationCode=US&limit=10&format=json"
    else:
        params = "?limit=10&format=json"
    payload = fetch_json(
        f"{CF_RADAR_BASE}/outages/locations{params}",
        timeout,
        headers={"Authorization": f"Bearer {token}"},
    )
    result = payload.get("result", {})
    outages = result.get("outages", [])
    return {
        "outages": [
            {
                "location": o.get("locationCode"),
                "asns": o.get("asns"),
                "start": o.get("startDate"),
                "end": o.get("endDate"),
            }
            for o in outages
        ]
    }


def _compact_rdap(payload: Any) -> dict[str, object]:
    org = ""
    handle = ""
    network_name = str(payload.get("name") or "")
    for entity in payload.get("entities") or []:
        roles = entity.get("roles") or []
        if "registrant" not in roles and "administrative" not in roles:
            continue
        for item in (entity.get("vcardArray") or [None, []])[1]:
            if item[0] == "fn" and item[3]:
                org = str(item[3])
                break
        if org:
            break
    if not org:
        org = network_name
    handle = str(payload.get("handle") or "")
    return {
        "org": org,
        "network": network_name,
        "handle": handle,
        "type": payload.get("type"),
        "country": payload.get("country"),
        "start_address": payload.get("startAddress"),
        "end_address": payload.get("endAddress"),
    }
