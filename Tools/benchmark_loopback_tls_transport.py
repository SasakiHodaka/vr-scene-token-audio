"""Measure HTTP versus HTTPS TCP payload bytes on a local Scene Token fragment.

The raw TCP proxy counts stream payload bytes, including HTTP headers and TLS
handshakes/records. It cannot observe IP/TCP headers, retransmissions, Wi-Fi,
LAN, Quest, or production certificate behavior.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
import platform
import select
import socket
import socketserver
import ssl
import statistics
import subprocess
import tempfile
from threading import Lock, Thread
from time import perf_counter

from offline_scene_token import encode


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1)]


def timing_summary(values):
    if not values:
        return {"count": 0, "mean_ms": None, "median_ms": None,
                "p95_ms": None, "max_ms": None}
    return {"count": len(values), "mean_ms": round(statistics.mean(values), 3),
            "median_ms": round(statistics.median(values), 3),
            "p95_ms": round(percentile(values, .95), 3), "max_ms": round(max(values), 3)}


def describe_input_artifact(path: Path, raw: bytes, document: dict):
    """Bind a transport run to the exact manifest and replay source it consumed."""
    return {"path": str(path), "sha256": sha256(raw).hexdigest(),
            "schema": document.get("schema"),
            "source_sha256": document.get("source_sha256")}


def generate_ephemeral_certificate(folder: Path):
    """Use the installed .NET SDK to create a short-lived localhost-only cert."""
    project = folder / "certgen"
    project.mkdir()
    (project / "certgen.csproj").write_text(
        "<Project Sdk=\"Microsoft.NET.Sdk\"><PropertyGroup>"
        "<OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework>"
        "<ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable>"
        "</PropertyGroup></Project>\n", encoding="utf-8")
    (project / "Program.cs").write_text(
        "using System.Net;\n"
        "using System.Security.Cryptography;\n"
        "using System.Security.Cryptography.X509Certificates;\n"
        "using var key = RSA.Create(2048);\n"
        "var request = new CertificateRequest(\"CN=localhost\", key, "
        "HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1);\n"
        "var san = new SubjectAlternativeNameBuilder();\n"
        "san.AddDnsName(\"localhost\"); san.AddIpAddress(IPAddress.Loopback);\n"
        "request.CertificateExtensions.Add(san.Build());\n"
        "using var cert = request.CreateSelfSigned(DateTimeOffset.UtcNow.AddMinutes(-1), "
        "DateTimeOffset.UtcNow.AddMinutes(20));\n"
        "File.WriteAllText(args[0], cert.ExportCertificatePem());\n"
        "File.WriteAllText(args[1], key.ExportPkcs8PrivateKeyPem());\n",
        encoding="utf-8")
    cert_path, key_path = folder / "localhost-cert.pem", folder / "localhost-key.pem"
    subprocess.run(["dotnet", "run", "--project", str(project), "--", str(cert_path), str(key_path)],
                   check=True, capture_output=True, text=True, timeout=120)
    return cert_path, key_path


class CountingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, target):
        self.target = target
        self._counter_lock = Lock()
        self.client_to_server_bytes = 0
        self.server_to_client_bytes = 0
        self.accepted_connections = 0
        super().__init__(address, CountingTCPHandler)

    def process_request(self, request, client_address):
        with self._counter_lock:
            self.accepted_connections += 1
        super().process_request(request, client_address)

    def count(self, direction, amount):
        with self._counter_lock:
            name = direction + "_bytes"
            setattr(self, name, getattr(self, name) + amount)

    def snapshot(self):
        with self._counter_lock:
            return self.client_to_server_bytes, self.server_to_client_bytes

    def connection_count(self):
        with self._counter_lock:
            return self.accepted_connections


class CountingTCPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            upstream = socket.create_connection(self.server.target, timeout=5)
        except OSError:
            return
        peers = {self.request: (upstream, "client_to_server"),
                 upstream: (self.request, "server_to_client")}
        closed = set()
        try:
            for sock in peers:
                sock.setblocking(False)
            while len(closed) < 2:
                readable, _, exceptional = select.select(list(peers), [], list(peers), 2)
                if exceptional:
                    break
                for source in readable:
                    destination, direction = peers[source]
                    try:
                        data = source.recv(65536)
                    except (BlockingIOError, ConnectionResetError, OSError):
                        data = b""
                    if not data:
                        if source not in closed:
                            closed.add(source)
                            try:
                                destination.shutdown(socket.SHUT_WR)
                            except OSError:
                                pass
                        continue
                    self.server.count(direction, len(data))
                    destination.sendall(data)
        finally:
            for sock in peers:
                try:
                    sock.close()
                except OSError:
                    pass


def _make_http_server(context=None, keep_alive=False):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if self.path != "/scene-token" or not 0 < size <= 2_000_000:
                self.send_error(400)
                return
            body = self.rfile.read(size)
            try:
                json.loads(body)
            except (UnicodeDecodeError, json.JSONDecodeError):
                self.send_error(400)
                return
            response = json.dumps({"accepted": True, "sha256": sha256(body).hexdigest()},
                                  separators=(",", ":")).encode("ascii")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.send_header("Connection", "keep-alive" if keep_alive else "close")
            self.end_headers()
            self.wfile.write(response)
            self.close_connection = not keep_alive

        def log_message(self, *_args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if context is not None:
        server.socket = context.wrap_socket(server.socket, server_side=True)
    Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
    return server


def _new_connection(proxy, secure, client_context):
    if secure:
        return HTTPSConnection("127.0.0.1", proxy.server_address[1],
                               context=client_context, timeout=10)
    return HTTPConnection("127.0.0.1", proxy.server_address[1], timeout=10)


def _request(connection, body, keep_alive):
    started = perf_counter()
    connection.request("POST", "/scene-token", body=body,
                       headers={"Content-Type": "application/json",
                                "Connection": "keep-alive" if keep_alive else "close"})
    response = connection.getresponse()
    response_body = response.read()
    elapsed_ms = (perf_counter() - started) * 1000
    if response.status != 200:
        raise RuntimeError(f"transport fixture returned HTTP {response.status}")
    expected = sha256(body).hexdigest().encode("ascii")
    if json.loads(response_body).get("sha256", "").encode("ascii") != expected:
        raise RuntimeError("transport fixture response did not match the submitted payload")
    return elapsed_ms, len(response_body)


def run(payload: bytes, output: Path, repeats=20, input_artifact=None):
    if not payload or not 1 <= repeats <= 500:
        raise ValueError("payload must be non-empty and repeats must be from 1 to 500")
    json.loads(payload)
    with tempfile.TemporaryDirectory(prefix="scene-token-loopback-tls-") as temporary:
        folder = Path(temporary)
        cert_path, key_path = generate_ephemeral_certificate(folder)
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(cert_path, key_path)
        client_context = ssl.create_default_context(cafile=str(cert_path))
        client_context.check_hostname = True
        measurements = {}
        try:
            for name, secure, keep_alive in (("http_fresh", False, False),
                                              ("https_fresh", True, False),
                                              ("http_reused", False, True),
                                              ("https_reused", True, True)):
                server_context_for_case = server_context if secure else None
                server = _make_http_server(server_context_for_case, keep_alive)
                context = client_context if secure else None
                proxy = CountingTCPServer(("127.0.0.1", 0), ("127.0.0.1", server.server_port))
                proxy_thread = Thread(target=proxy.serve_forever, daemon=True)
                proxy_thread.start()
                times, response_bytes = [], 0
                connection = None
                before = proxy.snapshot()
                try:
                    for _ in range(repeats):
                        if connection is None:
                            connection = _new_connection(proxy, secure, context)
                        elapsed, response_size = _request(connection, payload, keep_alive)
                        times.append(elapsed)
                        response_bytes = response_size
                        if not keep_alive:
                            connection.close()
                            connection = None
                finally:
                    if connection is not None:
                        connection.close()
                    after = proxy.snapshot()
                    connection_count = proxy.connection_count()
                    proxy.shutdown()
                    proxy.server_close()
                    proxy_thread.join(timeout=2)
                    server.shutdown()
                    server.server_close()
                expected_connections = 1 if keep_alive else repeats
                if connection_count != expected_connections:
                    raise RuntimeError(
                        f"{name} used {connection_count} TCP connections; expected {expected_connections}")
                body_bytes = repeats * (len(payload) + response_bytes)
                stream_bytes = after[0] + after[1] - before[0] - before[1]
                measurements[name] = {
                    "scheme": "https" if secure else "http",
                    "connection_policy": "reused" if keep_alive else "fresh_per_request",
                    "request_count": repeats,
                    "connections": connection_count,
                    "request_body_bytes_each": len(payload),
                    "response_body_bytes_each": response_bytes,
                    "request_response_body_bytes_total": body_bytes,
                    "tcp_stream_payload_bytes_total": stream_bytes,
                    "measured_http_tls_transport_bytes": max(0, stream_bytes - body_bytes),
                    "tcp_stream_payload_bytes_per_request": round(stream_bytes / repeats, 2),
                    "latency_ms": timing_summary(times),
                }
        finally:
            pass
    http_bytes = measurements["http_fresh"]["tcp_stream_payload_bytes_total"]
    tls_bytes = measurements["https_fresh"]["tcp_stream_payload_bytes_total"]
    artifact = {
        "schema": "scene-token-loopback-transport-benchmark/2",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "provenance": "synthetic local HTTP/HTTPS echo transport; no headset or remote peer",
        "payload": {"sha256": sha256(payload).hexdigest(), "bytes": len(payload),
                    "content_type": "application/json"},
        "input_artifact": input_artifact,
        "repeats": repeats,
        "runtime": {"os": platform.platform(), "python": platform.python_version(),
                    "tls_library": ssl.OPENSSL_VERSION},
        "measurements": measurements,
        "https_vs_http_tcp_stream_payload_delta_bytes": tls_bytes - http_bytes,
        "https_vs_http_tcp_stream_payload_delta_percent": round(
            (tls_bytes / http_bytes - 1) * 100, 3) if http_bytes else None,
        "scope": {
            "counts": "TCP byte stream delivered between local proxy and client; includes HTTP headers and TLS handshake/records on new HTTPS connections; reused conditions amortize handshake over the configured requests",
            "does_not_count": ["IP/TCP headers", "link-layer/Wi-Fi headers", "ACKs",
                               "retransmissions", "LAN/router path", "Quest runtime"],
            "not_production_evidence": True,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as handle:
        handle.write(encode(artifact) + b"\n")
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path,
                        help="Purpose-context artifact; the first available selected fragment is measured")
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    raw_artifact = args.artifact.read_bytes()
    document = json.loads(raw_artifact.decode("utf-8-sig"))
    fragment = next((case["fragment"] for case in document.get("cases", [])
                     if case.get("fragment") is not None), document)
    input_artifact = describe_input_artifact(args.artifact, raw_artifact, document)
    result = run(encode(fragment), args.output, args.repeats, input_artifact)
    print(json.dumps({"artifact": str(args.output), "payload_bytes": len(encode(fragment)),
                      "http_fresh_stream_bytes": result["measurements"]["http_fresh"]["tcp_stream_payload_bytes_total"],
                      "https_fresh_stream_bytes": result["measurements"]["https_fresh"]["tcp_stream_payload_bytes_total"],
                      "http_reused_stream_bytes": result["measurements"]["http_reused"]["tcp_stream_payload_bytes_total"],
                      "https_reused_stream_bytes": result["measurements"]["https_reused"]["tcp_stream_payload_bytes_total"],
                      "https_delta_percent": result["https_vs_http_tcp_stream_payload_delta_percent"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
