from __future__ import annotations

import json

from us_infra_hub.mcp import serve_stdio


def rpc(*messages: dict[str, object]) -> list[dict[str, object]]:
    import io

    inbox = io.StringIO("".join(json.dumps(m) + "\n" for m in messages))
    outbox = io.StringIO()
    serve_stdio(inbox, outbox)
    return [json.loads(line) for line in outbox.getvalue().splitlines()]


def initialize() -> dict[str, object]:
    return {
        "jsonrpc": "2.0",
        "id": 0,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
    }


def test_initialize_handshake() -> None:
    responses = rpc(initialize())
    assert len(responses) == 1
    result = responses[0]["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["serverInfo"]["name"] == "us-infra-hub"
    assert "tools" in result["capabilities"]


def test_notifications_are_silent() -> None:
    responses = rpc(
        initialize(),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "method": "notifications/exit"},
    )
    assert len(responses) == 1


def test_ping() -> None:
    responses = rpc({"jsonrpc": "2.0", "id": 7, "method": "ping"})
    assert responses[0]["id"] == 7
    assert responses[0]["result"] == {}


def test_tools_listed() -> None:
    responses = rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = responses[0]["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert {
        "infra_ip",
        "infra_asn",
        "infra_point",
        "infra_internet_health",
        "infra_sources",
    } <= names
    ip_tool = next(tool for tool in tools if tool["name"] == "infra_ip")
    assert ip_tool["inputSchema"]["required"] == ["ip"]


def test_tool_call_invalid_params_returns_error() -> None:
    responses = rpc(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "infra_ip", "arguments": {}},
        }
    )
    assert responses[0]["error"]["code"] == -32602


def test_unknown_tool_returns_error() -> None:
    responses = rpc(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        }
    )
    assert responses[0]["error"]["code"] == -32602


def test_unknown_method_returns_error() -> None:
    responses = rpc({"jsonrpc": "2.0", "id": 5, "method": "resources/list"})
    assert responses[0]["error"]["code"] == -32601


def test_malformed_line_gets_parse_error() -> None:
    import io

    inbox = io.StringIO("{not json}\n")
    outbox = io.StringIO()
    serve_stdio(inbox, outbox)
    response = json.loads(outbox.getvalue().splitlines()[0])
    assert response["error"]["code"] == -32700


def test_sources_tool_lists_catalog() -> None:
    responses = rpc(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "infra_sources", "arguments": {}},
        }
    )
    text = responses[0]["result"]["content"][0]["text"]
    payload = json.loads(text)
    assert payload["count"] >= 150
