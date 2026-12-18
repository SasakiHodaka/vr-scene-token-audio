"""Standalone independent receiver-side client for scoped detail retrieval."""
import argparse
from http.client import HTTPConnection
import json
from time import perf_counter
from urllib.parse import urlsplit

from scene_token_detail_protocol import apply_detail_response, make_detail_request, wire_bytes


def retrieve(token, query, endpoint, timeout=3.0):
    request = make_detail_request(token, fields=("events",), query=query)
    parsed = urlsplit(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("detail client only permits loopback HTTP endpoints")
    conn = HTTPConnection(parsed.hostname, parsed.port, timeout=timeout)
    started = perf_counter()
    raw = json.dumps(request, ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    try:
        conn.request("POST", "/detail-request", raw, {"Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
        elapsed_ms = (perf_counter() - started) * 1000
        if response.status != 200:
            raise ValueError(f"detail endpoint returned HTTP {response.status}: {body.decode('utf-8', errors='replace')}")
        detail = json.loads(body.decode("utf-8"))
        enriched = apply_detail_response(token, request, detail)
        return {"request": request, "response": detail, "enriched_token": enriched,
                "request_bytes": len(raw), "response_bytes": len(body),
                "round_trip_bytes": len(raw) + len(body), "http_elapsed_ms": elapsed_ms}
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--timeout", type=float, default=3.0)
    args = parser.parse_args()
    payload = json.load(__import__("sys").stdin)
    result = retrieve(payload["token"], payload["query"], args.url, args.timeout)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
