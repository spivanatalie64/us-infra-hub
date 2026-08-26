from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from ._version import __version__
from .cache import Cache
from .catalog import SOURCES
from .models import Query
from .server import DEFAULT_TIMEOUT, ENDPOINTS, aggregate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="us-infra-hub",
        description="Unified gateway over US government and global internet infrastructure APIs.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="run the HTTP gateway")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8477)

    sub.add_parser("sources", help="list cataloged sources")

    ip = sub.add_parser("ip", help="aggregate everything known about an IP")
    ip.add_argument("address")

    point = sub.add_parser("point", help="aggregate hazards/broadband at lat,lon")
    point.add_argument("coordinates", help="e.g. 47.6589,-117.4250")

    sub.add_parser("internet", help="global internet health snapshot")

    sub.add_parser("mcp", help="serve the Model Context Protocol over stdio")
    return parser


class HubHandler(BaseHTTPRequestHandler):
    cache: Cache

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        timeout = _float_param(params, "timeout", DEFAULT_TIMEOUT)
        refresh = params.get("refresh", ["0"])[0] in {"1", "true"}
        only = params["sources"][0].split(",") if "sources" in params else None

        path = parsed.path.rstrip("/") or "/"
        try:
            status, payload = self._route(path, only, refresh, timeout)
        except (ValueError, KeyError) as exc:
            status, payload = 400, {"error": str(exc)}

        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(
        self, path: str, only: list[str] | None, refresh: bool, timeout: float
    ) -> tuple[int, dict[str, object]]:
        if path == "/health":
            return 200, {"status": "ok", "version": __version__}

        if path == "/v1/sources":
            entries = []
            for source in SOURCES:
                entries.append(
                    {
                        "id": source.id,
                        "name": source.name,
                        "org": source.org,
                        "tier": source.tier,
                        "auth": source.auth,
                        "has_connector": source.id in CONNECTOR_IDS(),
                        "docs": source.docs_url,
                        "notes": source.notes,
                    }
                )
            return 200, {
                "count": len(entries),
                "connectors": len(CONNECTOR_IDS()),
                "sources": entries,
            }

        parts = [part for part in path.split("/") if part]
        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "ip":
            query = Query(ip=_validate_ip(parts[2]))
            agg = aggregate(
                "ip", query, timeout=timeout, refresh=refresh, only_sources=only, cache=self.cache
            )
            return 200, agg.to_dict()

        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "asn":
            query = Query(asn=int(parts[2].removeprefix("AS")))
            agg = aggregate(
                "asn", query, timeout=timeout, refresh=refresh, only_sources=only, cache=self.cache
            )
            return 200, agg.to_dict()

        if len(parts) == 3 and parts[0] == "v1" and parts[1] == "point":
            raw_lat, _, raw_lon = parts[2].partition(",")
            query = Query(lat=float(raw_lat), lon=float(raw_lon))
            agg = aggregate(
                "point",
                query,
                timeout=timeout,
                refresh=refresh,
                only_sources=only,
                cache=self.cache,
            )
            return 200, agg.to_dict()

        if path == "/v1/internet":
            agg = aggregate(
                "internet",
                Query(),
                timeout=timeout,
                refresh=refresh,
                only_sources=only,
                cache=self.cache,
            )
            return 200, agg.to_dict()

        raise KeyError(f"unknown route: {path}")

    def log_message(self, format: str, *args: object) -> None:
        pass


def CONNECTOR_IDS() -> set[str]:
    from .connectors import CONNECTORS

    return set(CONNECTORS)


def ENDPOINTS_SOURCES() -> set[str]:
    ids: set[str] = set()
    for plan in ENDPOINTS.values():
        for phase in plan.phases:
            ids.update(phase)
    return ids


def _validate_ip(value: str) -> str:
    import ipaddress

    ipaddress.ip_address(value)
    return value


def _float_param(params: dict[str, list[str]], name: str, default: float) -> float:
    try:
        return float(params[name][0])
    except (KeyError, ValueError):
        return default


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 2

    if args.command == "sources":
        for source in SOURCES:
            marker = "+" if source.id in CONNECTOR_IDS() else " "
            print(f"{marker} {source.id:<22} [{source.tier:<15}] {source.auth:<18} {source.name}")
        return 0

    if args.command == "ip":
        result = aggregate("ip", Query(ip=args.address))
    elif args.command == "point":
        lat_text, _, lon_text = args.coordinates.partition(",")
        result = aggregate("point", Query(lat=float(lat_text), lon=float(lon_text)))
    elif args.command == "internet":
        result = aggregate("internet", Query())
    elif args.command == "mcp":
        from .mcp import serve_stdio

        serve_stdio()
        return 0
    elif args.command == "serve":
        HubHandler.cache = Cache()
        server = ThreadingHTTPServer((args.host, args.port), HubHandler)
        print(f"us-infra-hub {__version__} listening on http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    else:
        parser.print_help()
        return 2

    print(json.dumps(result.to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
