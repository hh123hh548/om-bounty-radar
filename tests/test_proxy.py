"""The local proxy adds exactly one session header and relays the body."""

from __future__ import annotations

import json
import threading
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts.opencode_proxy import make_server


class FakeUpstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    calls: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        type(self).calls.append(
            {
                "path": self.path,
                "headers": dict(self.headers),
                "sessions": self.headers.get_all("x-opencode-session") or [],
                "body": body,
            }
        )
        payload = json.dumps({"relayed": True, "model": "fake-model"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt: str, *args: object) -> None:
        pass


@pytest.fixture
def servers():
    FakeUpstream.calls = []
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstream)
    proxy = make_server(f"http://127.0.0.1:{upstream.server_port}", "test-key")
    for server in (upstream, proxy):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{proxy.server_port}"
    finally:
        proxy.shutdown()
        upstream.shutdown()
        proxy.server_close()
        upstream.server_close()


def _post(base: str, body: bytes, session: str | None = None) -> bytes:
    headers = {"Content-Type": "application/json"}
    if session:
        headers["x-opencode-session"] = session
    req = urllib.request.Request(
        base + "/v1/chat/completions", data=body, headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        return response.read()


def test_proxy_adds_one_session_header_and_relays_body(servers):
    proxy_base = servers
    body = b'{"model":"m","messages":[{"role":"user","content":"hi"}],"max_tokens":8}'
    assert _post(proxy_base, body) == b'{"relayed": true, "model": "fake-model"}'

    call = FakeUpstream.calls[-1]
    assert call["body"] == body  # bytes relayed unchanged
    assert call["path"] == "/chat/completions"
    assert len(call["sessions"]) == 1  # exactly once
    uuid.UUID(call["sessions"][0])  # a fresh UUID, not a placeholder
    assert call["headers"]["Authorization"] == "Bearer test-key"


def test_proxy_keeps_a_caller_supplied_session(servers):
    proxy_base = servers
    _post(proxy_base, b'{"model":"m"}', session="caller-session-123")
    call = FakeUpstream.calls[-1]
    assert call["sessions"] == ["caller-session-123"]
