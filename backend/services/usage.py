"""Per-campaign usage counters. Never retain request bodies or credentials."""
from contextvars import ContextVar
from threading import Lock
import time

import requests

_usage = ContextVar("campaign_usage", default=None)
_lock = Lock()


def tracked(state, operation, *args, **kwargs):
    token = _usage.set(state.setdefault("api_usage", {}))
    try:
        return operation(*args, **kwargs)
    finally:
        _usage.reset(token)


def _record(name, response, start, retry):
    usage = _usage.get()
    if usage is None:
        return
    status = response.status_code if response is not None else 0
    tokens = None
    headers = {}
    if response is not None:
        headers = response.headers
        if status == 200 and name != "Cloudflare images":
            try:
                body = response.json()
                tokens = (body.get("usage") or {}).get("total_tokens")
                if tokens is None:
                    tokens = (body.get("usageMetadata") or {}).get("totalTokenCount")
            except (AttributeError, ValueError, TypeError):
                pass
    with _lock:
        row = usage.setdefault(name, dict(requests=0, retries=0, errors=0, elapsed_ms=0))
        row["requests"] += 1
        row["retries"] += int(retry)
        row["errors"] += int(status != 200)
        row["elapsed_ms"] += round(1000 * (time.monotonic() - start))
        row["last_status"] = status
        if isinstance(tokens, int):
            row["tokens"] = row.get("tokens", 0) + tokens
        for kind in ("requests", "tokens"):
            value = headers.get("x-ratelimit-remaining-" + kind)
            if isinstance(value, str) and value.isdigit():
                row["remaining_" + kind] = int(value)


def post(name, *args, retry=False, **kwargs):
    start = time.monotonic()
    response = None
    try:
        response = requests.post(*args, **kwargs)
        return response
    finally:
        _record(name, response, start, retry)


def vision_post(name, *args, **kwargs):
    """One bounded retry per provider batch. Never sleep past a long rate limit."""
    for attempt in range(2):
        delay = 1
        try:
            result = post(name, *args, retry=bool(attempt), **kwargs)
        except (requests.ConnectionError, requests.Timeout):
            if attempt:
                raise
        else:
            if attempt or result.status_code not in (429, 500, 502, 503, 504):
                return result
            hint = result.headers.get("Retry-After")
            if isinstance(hint, str):
                try:
                    delay = max(1, float(hint))
                except ValueError:
                    return result
                if delay > 10:
                    return result
            elif result.status_code == 429:
                delay = 2
        time.sleep(delay)
