"""Record Groq request reservations across local research runs."""

from contextlib import closing
import re
import sqlite3
from time import monotonic, sleep, time


class LocalMinuteLimit(ValueError):
    pass


class LocalRequestSizeLimit(ValueError):
    pass


class GroqQuota:
    def __init__(self, path, *, wait=False):
        self.path = path
        self.blocked = False
        self.remaining_requests = None
        self.remaining_tokens = None
        self.tokens_reset_at = None
        self.wait = wait
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS groq_calls (
                id INTEGER PRIMARY KEY, requested_at REAL NOT NULL, tokens INTEGER NOT NULL)""")

    def reserve(self, estimated_tokens, *, now=None):
        if estimated_tokens > 8000:
            raise LocalRequestSizeLimit("One Groq request exceeds the local minute token budget")
        deadline = monotonic() + 61
        while True:
            try:
                return self._reserve(estimated_tokens, time() if now is None else now)
            except LocalMinuteLimit:
                if not self.wait or now is not None or monotonic() >= deadline:
                    raise
                sleep(0.5)

    def _reserve(self, estimated_tokens, now):
        if self.blocked or self.remaining_requests == 0:
            raise ValueError("Groq provider allowance exhausted for this run")
        if self.remaining_tokens is not None and estimated_tokens > self.remaining_tokens:
            if self.tokens_reset_at is None:
                raise ValueError("Groq provider allowance exhausted for this run")
            if monotonic() < self.tokens_reset_at:
                raise LocalMinuteLimit("Groq provider reported insufficient tokens until its reset")
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            for seconds, calls_limit, tokens_limit in ((60, 30, 8000), (86400, 1000, 200000)):
                calls, tokens = connection.execute(
                    "SELECT COUNT(*), COALESCE(SUM(tokens),0) FROM groq_calls WHERE requested_at > ?",
                    (now - seconds,)).fetchone()
                if calls >= calls_limit or tokens + estimated_tokens > tokens_limit:
                    error = LocalMinuteLimit if seconds == 60 else ValueError
                    raise error(f"Groq local quota window of {seconds} seconds would be exceeded")
            cursor = connection.execute("INSERT INTO groq_calls(requested_at,tokens) VALUES (?,?)",
                                        (now, estimated_tokens))
            return cursor.lastrowid

    def observe(self, headers, status):
        self.blocked |= status in {401, 403, 429}
        self.remaining_requests = header_int(headers, "x-ratelimit-remaining-requests")
        self.remaining_tokens = header_int(headers, "x-ratelimit-remaining-tokens")
        seconds = header_seconds(headers.get("x-ratelimit-reset-tokens", ""))
        self.tokens_reset_at = monotonic() + seconds if seconds is not None else None

    def record_usage(self, reservation, actual_tokens):
        if type(actual_tokens) is int and actual_tokens > 0:
            # Successful responses provide measured usage. Failed and unmetered requests keep their reservation.
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("UPDATE groq_calls SET tokens=? WHERE id=?",
                                   (actual_tokens, reservation))


def header_int(headers, name):
    value = headers.get(name)
    return int(value) if value is not None and value.isdecimal() else None


def header_seconds(value):
    match = re.fullmatch(r"(?:(\d+)m)?(\d+(?:\.\d+)?)(ms|s)", value)
    if match:
        minutes, amount, unit = match.groups()
        return int(minutes or 0) * 60 + float(amount) / (1000 if unit == "ms" else 1)
    return None
