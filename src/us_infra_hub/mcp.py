from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from ._version import __version__
from .models import Query
from .server import DEFAULT_TIMEOUT, aggregate

PROTOCOL_VERSION = "2025-06-18"

_JSONRPC = "2.0"
_PARSE_ERROR = -32700
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS = -32602
_INTERNAL_ERROR = -32603


def _tool_schema(
    name: str,
    description: str,
    properties: dict[str, object],
    required: list[str],
) -> dict[str, object]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
        },
    }


TOOLS: list[dict[str, object]] = [
    _tool_schema(
        "infra_ip",
        "Full infrastructure intelligence for an IPv4/IPv6 address: registry "
        "owner (RDAP), BGP/AS data (RIPEstat), peering footprint (PeeringDB), "
        "and Cloudflare Radar outages when CF_API_TOKEN is set.",
        {"ip": {"type": "string", "description": "IPv4 or IPv6 address"}},
        ["ip"],
    ),
    _tool_schema(
        "infra_asn",
        "Autonomous system intelligence for an AS number: holder, prefix "
        "announcements, IXP and facility counts.",
        {"asn": {"type": "integer", "description": "Autonomous system number"}},
        ["asn"],
    ),
    _tool_schema(
        "infra_point",
        "Location intelligence for coordinates: active NWS weather alerts, "
        "USGS earthquakes within 250 km, recent FEMA disaster declarations, "
        "and FCC-registered broadband providers when credentials are set.",
        {
            "lat": {"type": "number", "description": "Latitude"},
            "lon": {"type": "number", "description": "Longitude"},
        },
        ["lat", "lon"],
    ),
    _tool_schema(
        "infra_internet_health",
        "Global internet health snapshot: open AWS and Google Cloud incidents, "
        "US national outage alerts (IODA), NOAA space weather alerts, and the "
        "newest CISA Known Exploited Vulnerabilities.",
        {},
        [],
    ),
    _tool_schema(
        "infra_sources",
        "List every cataloged US government and global internet infrastructure "
        "source, including auth requirements and connector availability.",
        {},
        [],
    ),
]


def list_sources_payload() -> dict[str, object]:
    from .catalog import SOURCES

    return {
        "count": len(SOURCES),
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "org": s.org,
                "tier": s.tier,
                "auth": s.auth,
                "notes": s.notes,
            }
            for s in SOURCES
        ],
    }


def call_tool(name: str, arguments: dict[str, Any]) -> str:
    timeout = float(arguments.get("timeout", DEFAULT_TIMEOUT))
    if name == "infra_ip":
        agg = aggregate("ip", Query(ip=str(arguments["ip"])), timeout=timeout)
    elif name == "infra_asn":
        agg = aggregate("asn", Query(asn=int(arguments["asn"])), timeout=timeout)
    elif name == "infra_point":
        agg = aggregate(
            "point",
            Query(lat=float(arguments["lat"]), lon=float(arguments["lon"])),
            timeout=timeout,
        )
    elif name == "infra_internet_health":
        agg = aggregate("internet", Query(), timeout=timeout)
    elif name == "infra_sources":
        return json.dumps(list_sources_payload(), sort_keys=True)
    else:
        raise KeyError(f"unknown tool: {name}")
    return json.dumps(agg.to_dict(), sort_keys=True)


def _handle(message: dict[str, Any], cache_dir: str | None) -> dict[str, object] | None:
    method = message.get("method")
    msg_id = message.get("id")

    def result(payload: dict[str, object]) -> dict[str, object]:
        return {"jsonrpc": _JSONRPC, "id": msg_id, "result": payload}

    def error(code: int, text: str) -> dict[str, object]:
        return {"jsonrpc": _JSONRPC, "id": msg_id, "error": {"code": code, "message": text}}

    if method == "initialize":
        requested = str((message.get("params") or {}).get("protocolVersion") or PROTOCOL_VERSION)
        return result(
            {
                "protocolVersion": requested,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "us-infra-hub", "version": __version__},
            }
        )
    if method is None:
        return None
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        params = message.get("params") or {}
        tool_name = str(params.get("name"))
        arguments = params.get("arguments") or {}
        try:
            output = call_tool(tool_name, dict(arguments))
        except KeyError as exc:
            return error(_INVALID_PARAMS, str(exc))
        except (TypeError, ValueError) as exc:
            return error(_INVALID_PARAMS, f"invalid arguments: {exc}")
        except Exception as exc:
            return error(_INTERNAL_ERROR, f"{type(exc).__name__}: {exc}")
        return result({"content": [{"type": "text", "text": output}]})
    if msg_id is not None:
        return error(_METHOD_NOT_FOUND, f"unknown method: {method}")
    return None


def serve_stdio(input_stream: TextIO | None = None, output_stream: TextIO | None = None) -> None:
    source = input_stream if input_stream is not None else sys.stdin
    sink = output_stream if output_stream is not None else sys.stdout
    cache_dir = None
    for raw_line in source:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response: dict[str, object] | None = {
                "jsonrpc": _JSONRPC,
                "id": None,
                "error": {"code": _PARSE_ERROR, "message": "parse error"},
            }
        else:
            assert isinstance(message, dict)
            response = _handle(message, cache_dir)
        if response is not None:
            sink.write(json.dumps(response, sort_keys=True) + "\n")
            sink.flush()
