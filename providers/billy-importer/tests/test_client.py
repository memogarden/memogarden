"""Wire-protocol tests for BillyClient against a local in-test HTTPServer."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from billy_importer.client import BillyApiError, BillyClient


class _BridgeHandler(BaseHTTPRequestHandler):
    def _respond(self, status: int, body: dict | str) -> None:
        if isinstance(body, str):
            raw = body.encode("utf-8")
        else:
            raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            status, body = self.server.health_response
            self._respond(status, body)
        else:
            self._respond(404, {"ok": False, "error": "not found", "code": "NOT_FOUND"})

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", 0))
        payload = json.loads(self.rfile.read(length))
        self.server.requests.append((self.path, payload))
        responder = self.server.responder
        status, body = responder(payload)
        self._respond(status, body)

    def log_message(self, *args) -> None:
        pass


@pytest.fixture
def bridge_server():
    httpd = HTTPServer(("127.0.0.1", 0), _BridgeHandler)
    httpd.requests = []
    httpd.health_response = (200, {"ok": True})
    httpd.responder = lambda _cmd: (
        200,
        {
            "ok": True,
            "result": {
                "transactions": [],
                "nextCursor": None,
                "syncCursor": None,
                "dbEpoch": "epoch-1",
                "hasMore": False,
                "serverTime": "2026-12-09T00:00:00Z",
            },
        },
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()


def client_for(server) -> BillyClient:
    return BillyClient(f"http://127.0.0.1:{server.server_port}", timeout=5.0)


def test_delta_first_page_omits_cursor(bridge_server):
    result = client_for(bridge_server).delta(cursor=None, limit=500)
    assert result["dbEpoch"] == "epoch-1"
    assert result["transactions"] == []
    assert bridge_server.requests == [
        (
            "/cmd",
            {
                "op": "inventory",
                "args": {"limit": 500, "includeDeleted": False},
            },
        )
    ]


def test_delta_with_cursor_and_options(bridge_server):
    result = client_for(bridge_server).delta(
        cursor="2026-12-01T12:00:00Z|tx-1",
        limit=100,
        include_deleted=True,
    )
    assert result["hasMore"] is False
    assert bridge_server.requests == [
        (
            "/cmd",
            {
                "op": "inventory",
                "args": {
                    "cursor": "2026-12-01T12:00:00Z|tx-1",
                    "limit": 100,
                    "includeDeleted": True,
                },
            },
        )
    ]


def test_delta_non_ok_envelope_on_200_raises(bridge_server):
    bridge_server.responder = lambda _cmd: (
        200,
        {"ok": False, "error": "invalid cursor format", "code": "INVALID_CURSOR"},
    )
    with pytest.raises(BillyApiError, match="invalid cursor format") as exc_info:
        client_for(bridge_server).delta(cursor="bad")
    assert exc_info.value.code == "INVALID_CURSOR"


def test_delta_http_error_envelope_preserves_status_and_code(bridge_server):
    bridge_server.responder = lambda _cmd: (
        400,
        {"ok": False, "error": "limit exceeds server max", "code": "INVALID_LIMIT"},
    )
    with pytest.raises(BillyApiError, match="limit exceeds server max") as exc_info:
        client_for(bridge_server).delta(limit=99999)
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "INVALID_LIMIT"


def test_delta_invalid_json_raises(bridge_server):
    bridge_server.responder = lambda _cmd: (200, "not-json{{{")
    with pytest.raises(BillyApiError, match="invalid JSON"):
        client_for(bridge_server).delta()


def test_delta_missing_result_raises(bridge_server):
    bridge_server.responder = lambda _cmd: (200, {"ok": True})
    with pytest.raises(BillyApiError, match="missing result"):
        client_for(bridge_server).delta()


def test_unreachable_server_raises_billy_error():
    client = BillyClient("http://127.0.0.1:1", timeout=1.0)
    with pytest.raises(BillyApiError):
        client.delta()


def test_health_ok_and_error(bridge_server):
    client = client_for(bridge_server)
    assert client.health() == {"ok": True}

    bridge_server.health_response = (503, {"ok": False, "error": "unavailable"})
    with pytest.raises(BillyApiError) as exc_info:
        client.health()
    assert exc_info.value.status_code == 503
