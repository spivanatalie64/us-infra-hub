from __future__ import annotations

import json
import urllib.request
from typing import Any

from ._version import __version__

USER_AGENT = f"us-infra-hub/{__version__}"
DEFAULT_TIMEOUT = 10.0


def fetch_json(
    url: str,
    timeout: float = DEFAULT_TIMEOUT,
    *,
    headers: dict[str, str] | None = None,
) -> Any:
    base_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        base_headers.update(headers)
    request_obj = urllib.request.Request(url, headers=base_headers)
    with urllib.request.urlopen(request_obj, timeout=timeout) as response:
        raw = response.read()
    text = _decode(raw)
    return json.loads(text)


def fetch_bytes(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    request_obj = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request_obj, timeout=timeout) as response:
        return bytes(response.read())


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")
