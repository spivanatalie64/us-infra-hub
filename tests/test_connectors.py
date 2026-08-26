from __future__ import annotations

import json

import pytest

from conftest import register
from us_infra_hub.cache import Cache
from us_infra_hub.http import _decode
from us_infra_hub.models import Query, SkipSource
from us_infra_hub.server import aggregate


@pytest.fixture()
def wired(fake_upstream: str) -> str:
    register(
        "/ip/45.48.13.243",
        json.dumps(
            {
                "handle": "NET-45-48-0-0-1",
                "name": "RRWE",
                "type": "DIRECT ALLOCATION",
                "country": "US",
                "entities": [
                    {
                        "roles": ["registrant"],
                        "vcardArray": [
                            "vcard",
                            [["fn", {}, "text", "Charter Communications Inc"]],
                        ],
                    }
                ],
            }
        ),
    )
    register(
        "/stat/network-info/data.json?resource=45.48.13.243",
        '{"data": {"asns": ["7922"], "prefix": "45.48.0.0/16"}}',
    )
    register(
        "/stat/network-info/data.json?resource=7922",
        '{"data": {"asns": ["7922"], "prefix": null}}',
    )
    register(
        "/stat/prefix-overview/data.json?resource=45.48.0.0/16",
        '{"data": {"asns": [{"asn": 7922, "holder": "COMCAST-7922"}]}}',
    )
    register(
        "/stat/as-overview/data.json?resource=AS7922",
        '{"data": {"holder": "COMCAST-7922", "asn": 7922}}',
    )
    register(
        "/pdb/net?asn=7922",
        '{"data": [{"name": "Comcast", "ix_count": 42}]}',
    )
    register(
        "/ioda/outages/alerts",
        '{"data": [{"siteName": "Seattle", "start": 1, "end": 2, "score": 9.5}]}',
    )
    register(
        "/aws.json",
        '{"events": ['
        '{"service": "EC2", "region": "us-east-1", "date": "1772369485",'
        ' "eventDescription": "Elevated errors"},'
        '{"service": "S3", "region": "eu-west-1", "date": "1", "endDate": "2"}]}',
    )
    register(
        "/gcp.json",
        '[{"external_desc": "Cloud DNS latency", "begin": "2026-08-20"}]',
    )
    register(
        "/swpc.json",
        '[{"product_id": "WATA30", "issue_datetime": "2026 Aug 25",'
        ' "message": "WATCH: Geomagnetic Storm Category G2\\nMore text"}]',
    )
    register(
        "/kev.json",
        '{"catalogVersion": "26.0", "vulnerabilities": [{'
        '"cveID": "CVE-2026-0001", "vendorProject": "Acme", "product": "RouterOS",'
        ' "dateAdded": "2026-08-01", "knownRansomwareCampaignUse": "Known"}]}',
    )
    return fake_upstream


def test_ip_endpoint_full_chain(wired: str) -> None:
    result = aggregate("ip", Query(ip="45.48.13.243"), cache=_fresh_cache())
    by_source = {r.source: r for r in result.results}

    rdap = by_source["arin-rdap"]
    assert rdap.ok and isinstance(rdap.data, dict)
    assert rdap.data["org"] == "Charter Communications Inc"

    ripe = by_source["ripestat"]
    assert ripe.ok and isinstance(ripe.data, dict)
    assert ripe.data["holder"] == "COMCAST-7922"

    pdb = by_source["peeringdb"]
    assert pdb.ok and isinstance(pdb.data, dict)
    assert pdb.data["name"] == "Comcast"
    assert pdb.data["ix_count"] == 42


def test_asn_endpoint(wired: str) -> None:
    result = aggregate("asn", Query(asn=7922), cache=_fresh_cache())
    by_source = {r.source: r for r in result.results}
    assert by_source["ripestat"].ok
    assert by_source["peeringdb"].ok


def test_internet_snapshot(wired: str) -> None:
    result = aggregate("internet", Query(), cache=_fresh_cache())
    by_source = {r.source: r for r in result.results}

    aws = by_source["aws-health"]
    assert aws.ok and isinstance(aws.data, dict)
    open_events = aws.data["open_events"]
    assert isinstance(open_events, list)
    assert open_events[0]["service"] == "EC2"
    assert len(open_events) == 1

    gcp = by_source["gcp-service-health"]
    assert gcp.ok and isinstance(gcp.data, dict)
    assert gcp.data["open_incidents"][0]["title"] == "Cloud DNS latency"

    swpc = by_source["noaa-swpc"]
    assert swpc.ok and isinstance(swpc.data, dict)
    assert swpc.data["alerts"][0]["summary"].startswith("WATCH:")

    kev = by_source["cisa-kev"]
    assert kev.ok and isinstance(kev.data, dict)
    assert kev.data["recent"][0]["cve"] == "CVE-2026-0001"
    assert kev.data["recent"][0]["known_ransomware"] is True


def test_cloudflare_radar_skips_without_token(wired: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CF_API_TOKEN", raising=False)
    result = aggregate("asn", Query(asn=7922), cache=_fresh_cache())
    radar = {r.source: r for r in result.results}["cloudflare-radar"]
    assert not radar.ok
    assert radar.skipped


def test_point_endpoint_chains_state_into_fema(wired: str) -> None:
    register(
        "/points/47.6589,-117.425",
        json.dumps(
            {
                "properties": {
                    "cwa": "OTX",
                    "timeZone": "America/Los_Angeles",
                    "radarStation": "OTX",
                    "relativeLocation": {"properties": {"city": "Spokane", "state": "WA"}},
                }
            }
        ),
    )
    register("/alerts/active?point=47.6589,-117.425", '{"features": []}')
    register(
        "/quake", '{"features": [{"properties": {"mag": 2.9, "place": "12 km NE of Spokane"}}]}'
    )
    register(
        "/fema",
        json.dumps(
            {
                "DisasterDeclarationsSummaries": [
                    {
                        "disasterNumber": 4886,
                        "state": "WA",
                        "incidentType": "Fire",
                        "title": "WASHINGTON Wildfires",
                        "declarationDate": "2026-08-20",
                    }
                ]
            }
        ),
    )
    result = aggregate("point", Query(lat=47.6589, lon=-117.425), cache=_fresh_cache())
    by_source = {r.source: r for r in result.results}

    nws = by_source["nws-api"]
    assert nws.ok and isinstance(nws.data, dict)
    assert nws.data["state"] == "WA"

    fema = by_source["fema-open"]
    assert fema.ok and isinstance(fema.data, dict)
    assert fema.data["state"] == "WA"
    assert fema.data["recent_declarations"][0]["title"] == "WASHINGTON Wildfires"

    usgs = by_source["usgs-earthquakes"]
    assert usgs.ok


def test_upstream_error_isolated_per_source(wired: str) -> None:
    register("/ioda/outages/alerts", "", status=500)
    result = aggregate("internet", Query(), cache=_fresh_cache(), refresh=True)
    ioda = {r.source: r for r in result.results}["ioda"]
    assert not ioda.ok
    assert "HTTP" in (ioda.error or "")
    others = [r for r in result.results if r.source != "ioda"]
    assert all(r.ok for r in others)


def test_point_requires_coordinates() -> None:
    from us_infra_hub.connectors.hazards import nws_point

    with pytest.raises(SkipSource):
        nws_point(Query(), 5)


def test_decode_handles_utf16() -> None:
    payload = '[{"a": 1}]'.encode("utf-16")
    assert _decode(payload) == '[{"a": 1}]'


def test_every_connector_is_cataloged() -> None:
    from us_infra_hub.catalog import SOURCE_IDS
    from us_infra_hub.connectors import CONNECTORS

    assert set(CONNECTORS) <= SOURCE_IDS


def _fresh_cache() -> Cache:
    return Cache()
