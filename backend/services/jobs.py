"""Bounded local worker pool. Each campaign has an independent control channel."""
from threading import Event, RLock, BoundedSemaphore, Thread
from collections import defaultdict
from contextvars import ContextVar
from fastapi import HTTPException

locks = defaultdict(RLock)
_guard = RLock()
_slots = BoundedSemaphore(2)
_jobs = {}
_local = ContextVar("job",default=None)


class Stopped(BaseException):
    """Propagate across provider exception handlers to the workflow checkpoint."""


class Job:
    def __init__(self):
        self.mode = "queued"
        self.cancelled = Event()
        self.gate = Event()
        self.gate.set()

    def checkpoint(self):
        if not self.gate.is_set():
            self.mode = "paused"
            self.gate.wait()
        if self.cancelled.is_set():
            raise Stopped()
        if self.mode=="queued":
            self.mode = "running"


def checkpoint():
    job = _local.get()
    if job:
        job.checkpoint()


def status(cid):
    with _guard:
        return _jobs[cid].mode if cid in _jobs else None


def control(cid, action):
    with _guard:
        job = _jobs.get(cid)
        if not job or job.mode=="cancelling":
            raise HTTPException(409,"Job already stopped.")
        if action=="pause":
            job.mode="pausing"
            job.gate.clear()
        elif action in ("cancel","resume"):
            if action=="cancel":
                job.cancelled.set()
            job.mode="cancelling" if action=="cancel" else "running"
            job.gate.set()
        else:
            raise HTTPException(422,"Unknown job action.")
        return job.mode


def start(cid, fn):
    with _guard:
        if cid in _jobs:
            raise HTTPException(409,"Campaign already running.")
        job = _jobs[cid] = Job()
    def worker():
        token = _local.set(job)
        try:
            with _slots:
                fn()
        finally:
            _local.reset(token)
            with _guard:
                _jobs.pop(cid,None)
    thread = Thread(target=worker,name="Campaign-"+cid,daemon=True)
    thread.start()
    return thread


def active():
    with _guard:
        return bool(_jobs)
