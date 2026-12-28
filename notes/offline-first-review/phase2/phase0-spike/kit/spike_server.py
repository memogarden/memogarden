#!/usr/bin/env python3
"""MEMOSPIKE phase-0 host HTTPS server — protocol §3.3. Stdlib only.

Endpoints:
  GET  /spike/fg-probe   -> 200 JSON {"ok":true,...} + Access-Control-Allow-Origin: *
  GET  /spike/sw-probe   -> 200 JSON {"ok":true,...} + Access-Control-Allow-Origin: *
  POST /spike/results    -> logs body verbatim, replies 204 + CORS
  OPTIONS <any>          -> 204 + full CORS preflight headers (Authorization allowed)
  GET  /                 -> convenience probe (same JSON shape) for §6/§8-style curls

Every request is logged to kit/spike-server.log (default) or --log override.
TLS >= 1.2. Serves from any cwd (log default resolved from this file's dir).
"""

import argparse
import json
import os
import ssl
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEFAULT_LOG = Path(__file__).resolve().parent / "spike-server.log"

PROBE_ENDPOINTS = ("/spike/fg-probe", "/spike/sw-probe", "/")


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Logger:
    """Append-only log file + stdout mirror, shared across handler threads."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.fh = open(self.path, "a", encoding="utf-8")

    def line(self, text):
        stamp = now_iso()
        with self.lock:
            self.fh.write(f"{stamp} {text}\n")
            self.fh.flush()
        print(f"{stamp} {text}", flush=True)


class SpikeHandler(BaseHTTPRequestHandler):
    server_version = "MEMOSPIKE/1.0"
    protocol_version = "HTTP/1.1"
    logger = None  # injected from main()

    def log_message(self, fmt, *args):  # default stderr chatter -> we log ourselves
        pass

    # --- helpers -----------------------------------------------------------

    def _cors_preflight_headers(self):
        return {
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type",
            "Vary": "Origin",
        }

    def _send(self, status, extra_headers=None, body=None):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        if status != 204:
            payload = body if body is not None else b"{}"
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            # 204: RFC 9110 forbids a body and RFC 9110/7230 forbid
            # Content-Length on 204; end headers without either.
            self.end_headers()

    def _log_request(self, status):
        self.logger.line(
            f'{self.client_address[0]} "{self.command} {self.path}" -> {status}'
        )

    # --- methods -----------------------------------------------------------

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in PROBE_ENDPOINTS:
            payload = {"ok": True, "endpoint": path, "ts": now_iso()}
            self._log_request(200)
            self._send(200, body=json.dumps(payload).encode("utf-8"))
        else:
            payload = {"ok": False, "error": "not found", "path": path}
            self._log_request(404)
            self._send(404, body=json.dumps(payload).encode("utf-8"))

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        body_text = raw.decode("utf-8", "replace")
        path = self.path.split("?", 1)[0]
        if path == "/spike/results":
            self.logger.line(f"RESULTS-BODY verbatim: {body_text}")
            self._log_request(204)
            self._send(204)
        else:
            payload = {"ok": False, "error": "not found", "path": path}
            self._log_request(404)
            self._send(404, body=json.dumps(payload).encode("utf-8"))

    def do_OPTIONS(self):
        self._log_request(204)
        self._send(204, extra_headers=self._cors_preflight_headers())


class SpikeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler_cls, logger):
        self.logger = logger
        super().__init__(address, handler_cls)

    def handle_error(self, request, client_address):
        # TLS handshake failures (plain HTTP to the TLS port, aborted
        # handshakes) land here; log one line and keep serving.
        exc = sys.exc_info()[1]
        self.logger.line(f"handler-error client={client_address} exc={exc!r}")


def build_ssl_context(cert_path, key_path, chain_path):
    cert_for_ssl = cert_path
    if chain_path:
        # Serve leaf + CA chain: ssl needs one file containing the chain,
        # written next to the cert (inside kit/out/), overwritten each run.
        combined = Path(cert_path).with_name(Path(cert_path).stem + "-fullchain.pem")
        combined.write_text(
            Path(cert_path).read_text(encoding="utf-8")
            + Path(chain_path).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        cert_for_ssl = str(combined)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=cert_for_ssl, keyfile=key_path)
    return ctx


def main():
    ap = argparse.ArgumentParser(description="MEMOSPIKE phase-0 spike HTTPS server")
    ap.add_argument("--port", type=int, default=7401)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--cert", required=True, help="host leaf PEM")
    ap.add_argument("--key", required=True, help="leaf private key PEM")
    ap.add_argument("--chain", default=None, help="CA cert PEM (chain completeness)")
    ap.add_argument("--log", default=str(DEFAULT_LOG), help="log file (default kit/spike-server.log)")
    args = ap.parse_args()

    logger = Logger(args.log)
    logger.line(
        f"server-start pid={os.getpid()} bind={args.bind} port={args.port} "
        f"cert={args.cert} key={args.key} chain={args.chain or '-'} log={args.log}"
    )

    ctx = build_ssl_context(args.cert, args.key, args.chain)
    SpikeHandler.logger = logger
    httpd = SpikeServer((args.bind, args.port), SpikeHandler, logger)
    # Handshake deferred into each handler thread so a bad client (e.g. plain
    # HTTP probe) cannot stall the accept loop; failures surface in
    # SpikeServer.handle_error and the server keeps running.
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True, do_handshake_on_connect=False)
    logger.line(f"listening https://{args.bind}:{args.port} (TLS >= 1.2)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.line("server-stop keyboard-interrupt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
