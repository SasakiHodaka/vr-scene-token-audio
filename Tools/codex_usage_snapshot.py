"""Read numeric usage from this Codex thread. Null means unknown or reset."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re

TOKENS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")
WINDOWS = ("primary", "secondary")


def iso(value):
    at = datetime.fromisoformat(value)
    if at.tzinfo is None:
        raise ValueError("Include timezone")
    return at.astimezone(timezone.utc)


def as_dict(value):
    return value if isinstance(value, dict) else {}


def samples(path):
    with path.open("rb") as stream:
        for line in stream:
            if b'"token_count"' not in line:
                continue
            try:
                event = as_dict(json.loads(line))
                payload = as_dict(event.get("payload"))
                if event.get("type") != "event_msg" or payload.get("type") != "token_count":
                    continue
                at = iso(event.get("timestamp"))
            except (TypeError, ValueError, OverflowError):
                continue
            usage = as_dict(as_dict(payload.get("info")).get("total_token_usage"))
            values = {key: usage[key] if type(usage.get(key)) is int and usage[key] >= 0 else None
                      for key in TOKENS}
            rates = as_dict(payload.get("rate_limits"))
            periods = {}
            for key in WINDOWS:
                window = as_dict(rates.get(key))
                pct = window.get("used_percent")
                values[key] = pct if type(pct) in (float, int) and 0 <= pct <= 100 and math.isfinite(pct) else None
                periods[key] = (rates.get("limit_id"), window.get("window_minutes"), window.get("resets_at"))
            yield at, values, periods


def shape(values):
    return dict(total_token_usage={key: values.get(key) for key in TOKENS},
                used_percent={key: values.get(key) for key in WINDOWS})


def snapshot(events, since=None):
    latest = base = None
    invalid = set()
    for event in events:
        at, values, periods = event
        if since is not None and at <= since:
            base = event
            invalid.clear()
        elif base:
            _, previous, windows = latest
            for key, value in values.items():
                if value is None or previous[key] is None or value < previous[key]:
                    invalid.add(key)
                    if key == "total_tokens" and value is not None and previous[key] is not None:
                        invalid.update(TOKENS)
                if key in WINDOWS and periods[key] != windows[key]:
                    invalid.add(key)
        latest = event
    result = dict(timestamp=latest[0].isoformat() if latest else None, **shape(latest[1] if latest else {}))
    if since is not None:
        delta = {}
        if base and latest[0] > since:
            delta = {k: v - base[1][k] for k, v in latest[1].items() if k not in invalid}
        result.update(baseline_timestamp=base[0].isoformat() if base else None, delta=shape(delta))
    return result


def current_events():
    thread = os.environ.get("CODEX_THREAD_ID", "")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", thread):
        return
    root = Path.home() / ".codex" / "sessions"
    matches = list(root.glob(f"????/??/??/rollout-*-{thread}.jsonl"))
    if len(matches) == 1 and matches[0].resolve() == matches[0]:
        yield from samples(matches[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=iso, help="ISO timestamp with timezone, e.g. previous snapshot timestamp")
    args = parser.parse_args()
    try:
        result = snapshot(current_events(), args.since)
    except OSError:
        result = snapshot([], args.since)
    print(json.dumps(result, indent=2))
    return int(result["timestamp"] is None)


if __name__ == "__main__":
    raise SystemExit(main())
