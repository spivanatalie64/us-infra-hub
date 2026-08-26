from __future__ import annotations

import json
import threading
import urllib.request
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from us_infra_hub.cli import HubHandler


@pytest.fixture()
def hub_server(hub_cache: Path) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), HubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def get(url: str) -> tuple[int, dict[str, object]]:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode())


def test_health(hub_server: str) -> None:
    status, payload = get(f"{hub_server}/health")
    assert status == 200
    assert payload["status"] == "ok"
    assert "version" in payload


def test_sources_listing(hub_server: str) -> None:
    status, payload = get(f"{hub_server}/v1/sources")
    assert status == 200
    assert payload["count"] >= 25
    assert payload["connectors"] >= 10
    tiers = {entry["tier"] for entry in payload["sources"]}  # type: ignore[index]
    assert tiers == {"us-gov", "global-internet"}


def test_unknown_route(hub_server: str) -> None:
    status, payload = get(f"{hub_server}/v1/nope")
    assert status == 400
    assert "unknown route" in str(payload["error"])


def test_bad_ip_rejected(hub_server: str) -> None:
    status, _payload = get(f"{hub_server}/v1/ip/not-an-ip")
    assert status == 400
