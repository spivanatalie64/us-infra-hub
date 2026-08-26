# us-infra-hub

A unified, dependency-free gateway over **US government infrastructure APIs** and
**global internet-infrastructure observatories**. There is no central API for the
systems the internet runs on — registration data lives in RIRs, broadband
availability at the FCC, hazards at NOAA/USGS/FEMA, vulnerabilities at CISA, and
global network telemetry scattered across Cloudflare, PeeringDB, RIPE and the
cloud providers. This hub federates them behind one JSON interface.

```
GET /v1/ip/45.48.13.243     → registry owner + BGP/AS intelligence + peering footprint
GET /v1/point/47.65,-117.42 → active weather alerts, quakes, FEMA declarations, FCC-registered ISPs
GET /v1/internet            → AWS/GCP incidents, US outage alerts, space weather, exploited CVEs
GET /v1/sources             → the full catalog with auth requirements and connector status
```

## Quick start

```sh
pipx install .
us-infra-hub serve --port 8477
curl -s localhost:8477/v1/ip/8.8.8.8 | jq '.results[] | {source, ok}'
```

One-shot CLI without the server:

```sh
us-infra-hub ip 8.8.8.8
us-infra-hub point 47.6589,-117.4250
us-infra-hub internet
us-infra-hub sources
```

## MCP server

The hub speaks the Model Context Protocol over stdio, so coding agents can
query it as a tool source:

```json
{
  "mcp": {
    "us-infra-hub": {
      "type": "local",
      "command": ["us-infra-hub", "mcp"],
      "enabled": true
    }
  }
}
```

Exposed tools: `infra_ip`, `infra_asn`, `infra_point`,
`infra_internet_health`, `infra_sources`.


Every aggregate endpoint accepts `?sources=a,b` to restrict sources,
`?refresh=1` to bypass cache, and `?timeout=N`.

## Source tiers

### us-gov

| id | source | auth |
|---|---|---|
| `arin-rdap` | RIR registration data via RDAP bootstrap | none |
| `fcc-bdc-public` | FCC Broadband Data Collection | account token |
| `nws-api` | National Weather Service alerts/points | none |
| `usgs-earthquakes` | USGS FDSN event feed | none |
| `fema-open` | FEMA disaster declarations | none |
| `cisa-kev` | Known Exploited Vulnerabilities | none |
| `noaa-swpc` | Space weather alerts | none |
| `usgs-water`, `noaa-tides`, `epa-aqs`, `nist-nvd`, `gsa-dotgov`, `faa-airport-status`, `bts-transstats`, `phmsa-pipelines` | water/hazards/environment/vuln/domain/aviation/transport/pipeline | varies |
| `nrel-api`, `eia-v2`, `census-api`, `fmcsa-safety` | energy/energy/demographics/carrier safety | api key |

### global-internet

| id | source | auth |
|---|---|---|
| `ripestat` | RIPEstat BGP/AS data | none |
| `peeringdb` | IXP/facility/AS interconnection | none (rate-limited) |
| `ioda` | Internet outage detection (CAIDA/GT) | none |
| `aws-health` / `gcp-service-health` / `azure-status` | cloud platform events | none |
| `cloudflare-radar` | Outage & traffic telemetry | CF_API_TOKEN |
| `celestrak-gp` | Satellite elements (orbital broadband) | none |
| `gidb-subsea`, `telegeography-submarine`, `bgptools-api` | subsea cables, routing intel | watch-list / key |

The catalog ships **154 sources** — 60 US government, 94 global internet
infrastructure — spanning registry data, broadband availability, grid
operators (CAISO/ERCOT/PJM/ISO-NE/NYISO/MISO), hazards and space weather,
vulnerability intelligence (CISA KEV, NVD, OSV, MITRE CVE), threat feeds,
internet measurement networks (RIPE Atlas, M-Lab, OONI, Globalping), cloud
provider address ranges and the status pages of three dozen major platforms.
Growth beyond that is governed by acceptance rules: publicly documented
endpoint, stable URL, and terms permitting programmatic read access.

Thirteen connectors are implemented today; sources sharing a platform (e.g.
the Atlassian Statuspage family) need only one shared connector to activate
in bulk.

## Architecture

- **Zero dependencies** — Python 3.12+ standard library only.
- **Threaded fan-out** — each endpoint queries its sources concurrently with a
  per-source socket timeout; one source failing never fails the response.
- **Dependency phases** — `/v1/ip` resolves ASN from RIPEstat/RDAP *before*
  querying PeeringDB; `/v1/point` resolves state from NWS *before* FEMA.
- **SQLite TTL cache** (`~/.cache/us-infra-hub`) — 5 minute default.
- **Graceful degradation** — credentialed sources report `skipped` when keys
  are absent instead of erroring.

Optional credentials:

```sh
export CF_API_TOKEN=...                    # Cloudflare Radar
export SPEEDTEST_FCC_USERNAME=...          # FCC BDC provider lookups
export SPEEDTEST_FCC_API_KEY=...
```

## Development

```sh
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
ruff format && ruff check && mypy && pytest    # offline suite
pytest -m network                              # opt-in live-source tests
us-infra-hub serve                             # try it
```

## License

Apache-2.0. See `REUSE.toml` and `LICENSES/`.
