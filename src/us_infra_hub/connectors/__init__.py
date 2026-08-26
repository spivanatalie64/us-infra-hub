from __future__ import annotations

from collections.abc import Callable

from ..http import fetch_json
from ..models import Query
from . import broadband, hazards, internet

ConnectorFn = Callable[[Query, float], object]

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def kev_recent(_query: Query, timeout: float) -> dict[str, object]:
    payload = fetch_json(KEV_URL, timeout)
    vulnerabilities = payload.get("vulnerabilities", [])
    recent = []
    for entry in vulnerabilities[:10]:
        recent.append(
            {
                "cve": entry.get("cveID"),
                "vendor": entry.get("vendorProject"),
                "product": entry.get("product"),
                "added": entry.get("dateAdded"),
                "known_ransomware": entry.get("knownRansomwareCampaignUse") == "Known",
            }
        )
    return {"catalog_version": payload.get("catalogVersion"), "recent": recent}


CONNECTORS: dict[str, ConnectorFn] = {
    "arin-rdap": internet.rdap_ip,
    "ripestat": internet.ripestat_network,
    "peeringdb": internet.peeringdb_asn,
    "ioda": internet.ioda_outages,
    "aws-health": internet.aws_status,
    "gcp-service-health": internet.gcp_incidents,
    "cloudflare-radar": internet.cloudflare_radar_outages,
    "nws-api": hazards.nws_point,
    "usgs-earthquakes": hazards.usgs_quakes,
    "fema-open": hazards.fema_state,
    "noaa-swpc": hazards.swpc_alerts,
    "cisa-kev": kev_recent,
    "fcc-bdc-public": broadband.fcc_providers,
}
