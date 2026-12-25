#!/usr/bin/env python3
"""
HTTP + WebSocket reverse proxy for Chrome/Brave remote debugging.

Container listener: 0.0.0.0:9223
Host browser:      host.docker.internal:9222

HTTP Host is rewritten to localhost:9222. WebSocket upgrades are
forwarded as raw TCP after rewriting the request Host header.
DevTools WebSocket URLs in JSON responses are rewritten to this proxy.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import select
import socket
import threading

UPSTREAM_HOST = "host.docker.internal"
UPSTREAM_PORT = 9222
LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 9223
UPSTREAM_AUTHORITY = f"localhost:{UPSTREAM_PORT}"
PUBLIC_WS_AUTHORITY = f"127.0.0.1:{LISTEN_PORT}"

HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[cdp-proxy] {self.address_string()} - {fmt % args}", flush=True)

    def do_GET(self):
        if self.headers.get("Upgrade", "").lower() == "websocket":
            self.websocket_tunnel()
        else:
            self.forward_http()

    def do_POST(self):
        self.forward_http()

    def do_PUT(self):
        self.forward_http()

    def do_DELETE(self):
        self.forward_http()

    def do_OPTIONS(self):
        self.forward_http()

    def do_HEAD(self):
        self.forward_http()

    def forward_http(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length) if length else None

        headers = {
            key: value for key, value in self.headers.items()
            if key.lower() not in HOP_BY_HOP
        }
        headers["Host"] = UPSTREAM_AUTHORITY
        headers["Connection"] = "close"

        conn = http.client.HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=30)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()

            # Chrome returns its browser/page WebSocket URLs in JSON.
            # They must point back through this proxy, not directly to port 9222.
            content_type = response.getheader("Content-Type", "")
            if "json" in content_type.lower() or self.path.startswith(
                ("/json/", "/json")
            ):
                data = data.replace(
                    f"ws://localhost:{UPSTREAM_PORT}".encode(),
                    f"ws://{PUBLIC_WS_AUTHORITY}".encode(),
                )
                data = data.replace(
                    f"ws://127.0.0.1:{UPSTREAM_PORT}".encode(),
                    f"ws://{PUBLIC_WS_AUTHORITY}".encode(),
                )
                data = data.replace(
                    f"ws://[::1]:{UPSTREAM_PORT}".encode(),
                    f"ws://{PUBLIC_WS_AUTHORITY}".encode(),
                )

            self.send_response(response.status, response.reason)
            for key, value in response.getheaders():
                low = key.lower()
                if low not in HOP_BY_HOP and low not in (
                    "content-length",
                    "content-encoding",
                ):
                    self.send_header(key, value)

            # We may have changed the response body; send its actual length.
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
            self.close_connection = True
        except Exception as exc:
            self.send_error(502, f"Upstream request failed: {exc}")
        finally:
            conn.close()

    def websocket_tunnel(self):
        upstream = None
        try:
            upstream = socket.create_connection(
                (UPSTREAM_HOST, UPSTREAM_PORT), timeout=10
            )
            upstream.settimeout(None)

            # Forward the browser's WebSocket handshake, but make Chrome see
            # an allowed Host value (localhost rather than host.docker.internal).
            request_line = (
                f"{self.command} {self.path} {self.request_version}\r\n"
            ).encode("latin-1")
            upstream.sendall(request_line)

            for key, value in self.headers.items():
                if key.lower() == "host":
                    value = UPSTREAM_AUTHORITY
                upstream.sendall(f"{key}: {value}\r\n".encode("latin-1"))
            upstream.sendall(b"\r\n")

            # Relay Chrome's 101 response to the WebSocket client.
            response = bytearray()
            while b"\r\n\r\n" not in response:
                chunk = upstream.recv(4096)
                if not chunk:
                    raise ConnectionError("Upstream closed during WebSocket handshake")
                response.extend(chunk)
                if len(response) > 65536:
                    raise ConnectionError("WebSocket handshake headers too large")

            header_end = response.index(b"\r\n\r\n") + 4
            self.connection.sendall(response[:header_end])

            # Preserve any bytes Chrome sent after the handshake headers.
            remainder = response[header_end:]
            if remainder:
                self.connection.sendall(remainder)

            # Bidirectional, byte-for-byte WebSocket tunnel.
            self.connection.setblocking(False)
            upstream.setblocking(False)
            sockets = [self.connection, upstream]

            while True:
                readable, _, exceptional = select.select(
                    sockets, [], sockets, 60
                )
                if exceptional:
                    break
                if not readable:
                    continue

                for source in readable:
                    target = upstream if source is self.connection else self.connection
                    try:
                        chunk = source.recv(65536)
                    except (BlockingIOError, InterruptedError):
                        continue
                    if not chunk:
                        return
                    target.sendall(chunk)

        except Exception as exc:
            print(f"[cdp-proxy] WebSocket error: {exc}", flush=True)
            # If the handshake has not started, return a useful HTTP error.
            if self.wfile and not self.connection.closed:
                try:
                    self.send_error(502, f"WebSocket upstream failed: {exc}")
                except Exception:
                    pass
        finally:
            if upstream is not None:
                try:
                    upstream.close()
                except Exception:
                    pass


if __name__ == "__main__":
    server = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Proxy)
    server.daemon_threads = True
    print(
        f"[cdp-proxy] listening on {LISTEN_HOST}:{LISTEN_PORT}, "
        f"forwarding to {UPSTREAM_HOST}:{UPSTREAM_PORT}",
        flush=True,
    )
    server.serve_forever()
