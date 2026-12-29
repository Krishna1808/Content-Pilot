"""Ephemeral per-campaign detail; durable checkpoints remain in the planner."""
from threading import Lock
from time import monotonic

_active = {}
_lock = Lock()


def begin(state, index, count):
    with _lock:
        _active[state.get("campaign_id")] = dict(step=index+1, total=count, started=monotonic(), detail="")


def detail(state, message):
    from services.jobs import checkpoint
    checkpoint()
    with _lock:
        item = _active.get(state.get("campaign_id"))
        if item:
            item["detail"] = message


def read(state):
    with _lock:
        item = _active.get(state.get("campaign_id"))
        if item:
            return dict(step=item["step"], total=item["total"], detail=item["detail"],
                        elapsed=int(monotonic()-item["started"]))


def finish(state):
    with _lock:
        _active.pop(state.get("campaign_id"),None)
