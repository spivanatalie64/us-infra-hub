from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_ROUTES: dict[str, tuple[int, str]] = {}


def register(route_path: str, body: str, status: int = 200) -> None:
    _ROUTES[route_path] = (status, body)


class FakeUpstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        entry = _ROUTES.get(self.path)
        if entry is None:
            entry = _ROUTES.get(self.path.split("?")[0])
        if entry is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        status, body = entry
        payload = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture()
def fake_upstream(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstream)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    import us_infra_hub.connectors as pkg
    import us_infra_hub.connectors.broadband as broadband
    import us_infra_hub.connectors.hazards as hazards
    import us_infra_hub.connectors.internet as internet

    monkeypatch.setattr(internet, "RDAP_BASE", base)
    monkeypatch.setattr(internet, "RIPESTAT_BASE", f"{base}/stat")
    monkeypatch.setattr(internet, "PEERINGDB_BASE", f"{base}/pdb")
    monkeypatch.setattr(internet, "IODA_BASE", f"{base}/ioda")
    monkeypatch.setattr(internet, "AWS_STATUS_URL", f"{base}/aws.json")
    monkeypatch.setattr(internet, "GCP_INCIDENTS_URL", f"{base}/gcp.json")
    monkeypatch.setattr(hazards, "NWS_BASE", base)
    monkeypatch.setattr(hazards, "USGS_QUAKE_BASE", f"{base}/quake")
    monkeypatch.setattr(hazards, "FEMA_BASE", f"{base}/fema")
    monkeypatch.setattr(hazards, "SWPC_URL", f"{base}/swpc.json")
    monkeypatch.setattr(broadband, "FCC_BASE", base)
    monkeypatch.setattr(pkg, "KEV_URL", f"{base}/kev.json")
    monkeypatch.setenv("US_INFRA_HUB_CACHE", str(tmp_path / "cache"))

    yield base

    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture()
def hub_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    cache_dir = tmp_path / "cache"
    monkeypatch.setenv("US_INFRA_HUB_CACHE", str(cache_dir))
    return cache_dir
