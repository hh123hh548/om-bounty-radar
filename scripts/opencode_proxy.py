"""Local OpenAI-compatible proxy for the opencode.ai inference endpoint.

The endpoint requires an ``x-opencode-session`` header on every request. This
proxy adds one (a fresh UUID per request unless the caller sent one), injects
the bearer key from ``OPENCODE_GO_KEY``, and relays the response body unchanged.

Run it as ``python scripts/opencode_proxy.py``; OpenMinion then talks to
``http://127.0.0.1:8765/v1`` like any OpenAI-compatible provider.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import error, request

DEFAULT_UPSTREAM = "https://opencode.ai/inference/openai/v1"
DEFAULT_PORT = 8765


class ProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    upstream_base = DEFAULT_UPSTREAM
    api_key = ""

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("proxy: " + (fmt % args) + "\n")

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        self._relay(b"")

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("content-length") or 0)
        self._relay(self.rfile.read(length))

    def _relay(self, body: bytes) -> None:
        if not self.path.startswith("/v1/"):
            self._send(404, b'{"error":"only /v1/* is proxied"}', "application/json")
            return
        session = self.headers.get("x-opencode-session") or str(uuid.uuid4())
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": self.headers.get("content-type") or "application/json",
            "x-opencode-session": session,
            "Accept": self.headers.get("accept") or "application/json",
            # Cloudflare in front of the endpoint rejects urllib's default
            # ``Python-urllib/3.x`` agent with error 1010, so send our own.
            "User-Agent": "bounty-radar-proxy/0.1",
        }
        req = request.Request(
            self.upstream_base + self.path[len("/v1") :],
            data=body if self.command == "POST" else None,
            headers=headers,
            method=self.command,
        )
        try:
            with request.urlopen(req, timeout=300) as upstream:
                payload = upstream.read()
                content_type = upstream.headers.get("content-type")
                self._log_meta(payload, content_type)
                self._send(upstream.status, payload, content_type)
        except error.HTTPError as exc:  # relay upstream errors verbatim
            self._send(exc.code, exc.read(), exc.headers.get("content-type"))
        except Exception as exc:  # noqa: BLE001 - surface as a JSON 502
            self._send(
                502,
                json.dumps({"error": {"type": "ProxyUpstreamError", "message": str(exc)}}).encode(),
                "application/json",
            )

    def _send(self, status: int, payload: bytes, content_type: str | None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type or "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    @staticmethod
    def _log_meta(payload: bytes, content_type: str | None) -> None:
        """Log the model id and token usage the upstream response names."""

        if not (content_type or "").startswith("application/json"):
            return
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            return
        if isinstance(data, dict) and data.get("model"):
            usage = data.get("usage") or {}
            sys.stderr.write(
                f"proxy: upstream model={data['model']} "
                f"usage={json.dumps(usage, sort_keys=True)}\n"
            )


def make_server(upstream_base: str, api_key: str, port: int = 0) -> ThreadingHTTPServer:
    """Build a proxy server bound to 127.0.0.1 (port 0 picks a free port)."""
    handler = type(
        "BoundProxyHandler",
        (ProxyHandler,),
        {"upstream_base": upstream_base.rstrip("/"), "api_key": api_key},
    )
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def main() -> int:
    key = os.environ.get("OPENCODE_GO_KEY", "").strip()
    if not key:
        print("OPENCODE_GO_KEY is not set", file=sys.stderr)
        return 2
    port = int(os.environ.get("OPENCODE_GO_PROXY_PORT", DEFAULT_PORT))
    upstream = os.environ.get("OPENCODE_GO_UPSTREAM", DEFAULT_UPSTREAM)
    server = make_server(upstream, key, port)
    print(f"opencode proxy on http://127.0.0.1:{port}/v1 -> {upstream}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
