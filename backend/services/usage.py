"""Per-campaign usage counters. Never retain request bodies or credentials."""
from contextvars import ContextVar
from threading import Lock
import time
import os
import json
import math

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
    split = {}
    headers = {}
    if response is not None:
        headers = response.headers
        if status == 200 and name != "Cloudflare images":
            try:
                body = response.json()
                split = body.get("usage") or body.get("usageMetadata") or {}
                tokens = split.get("total_tokens")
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
        if status==200:
            row["successes"] = row.get("successes",0)+1
            prompt = split.get("prompt_tokens",split.get("promptTokenCount")) if isinstance(split,dict) else None
            if isinstance(tokens,int) and isinstance(prompt,int) and 0<=prompt<=tokens:
                row["input_tokens"] = row.get("input_tokens",0)+prompt
                row["output_tokens"] = row.get("output_tokens",0)+tokens-prompt
                row["metered"] = row.get("metered",0)+1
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


def summarize(usage):
    """Estimate successful API calls from operator-supplied INR rates only."""
    try:
        rates = json.loads(os.getenv("PILOT_RATES_INR","{}"))
    except ValueError:
        rates = {}
    estimates = {}
    for name,row in usage.items():
        rate = rates.get(name) if isinstance(rates,dict) else None
        calls = row.get("successes")
        if not calls or not isinstance(rate,dict):
            continue
        if not all(type(n) in (float,int) and math.isfinite(n) and n>=0 for n in rate.values()):
            continue
        amount = rate.get("per_call",0)*calls
        if "input_million" in rate or "output_million" in rate:
            if row.get("metered")!=calls or not {"input_million","output_million"}<=rate.keys():
                continue
            amount += (row["input_tokens"]*rate["input_million"]+row["output_tokens"]*rate["output_million"])/1e6
        elif "per_call" not in rate:
            continue
        estimates[name] = round(amount,6)
    return dict(by_service=estimates, estimate_inr=round(sum(estimates.values()),6) if estimates else None,
                unpriced=sorted(set(usage)-set(estimates)))


def measured(name, fn, *args, retry=False, **kwargs):
    """Count SDK calls and narration without retaining any request content."""
    start = time.monotonic()
    response = None
    try:
        result = fn(*args,**kwargs)
        info = getattr(result,"usage",None)
        class Success:
            headers = {}
            status_code = 200
            @staticmethod
            def json():
                return {"usage":dict(total_tokens=getattr(info,"total_tokens",None),
                                     prompt_tokens=getattr(info,"prompt_tokens",None))}
        response = result if isinstance(result,requests.Response) else Success()
        return result
    finally:
        _record(name,response,start,retry)
