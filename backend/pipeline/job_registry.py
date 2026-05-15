"""In-memory background-job registry.

Generalized from the report-registry pattern in the reference project's
``scope_vision_api.py``: callers get an opaque job id, never a filesystem path or
internal handle; expired jobs are garbage-collected on access.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any

JOB_TTL_SECONDS = 30 * 60  # 30 min


@dataclass
class Job:
    job_id: str
    kind: str
    status: str = "queued"          # queued | running | done | error
    phase: str = "queued"           # human-readable current step
    progress: float = 0.0           # 0..1
    result: dict[str, Any] | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    meta: dict[str, Any] = field(default_factory=dict)

    def set_phase(self, phase: str, progress: float) -> None:
        self.phase = phase
        self.progress = round(progress, 3)
        self.status = "running"
        self.updated = time.time()

    def finish(self, result: dict[str, Any]) -> None:
        self.result = result
        self.status = "done"
        self.phase = "done"
        self.progress = 1.0
        self.updated = time.time()

    def fail(self, error: str) -> None:
        self.error = error
        self.status = "error"
        self.updated = time.time()

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


class JobRegistry:
    """Thread-safe registry of background jobs with TTL-based cleanup."""

    def __init__(self, ttl_seconds: int = JOB_TTL_SECONDS):
        self._jobs: dict[str, Job] = {}
        self._ttl = ttl_seconds
        self._lock = threading.Lock()

    def _gc(self) -> None:
        now = time.time()
        with self._lock:
            expired = [
                jid for jid, j in self._jobs.items()
                if now - j.updated > self._ttl
            ]
            for jid in expired:
                self._jobs.pop(jid, None)

    def create(self, kind: str, meta: dict | None = None) -> Job:
        self._gc()
        job = Job(job_id=uuid.uuid4().hex, kind=kind, meta=meta or {})
        with self._lock:
            self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        self._gc()
        # Defense in depth: reject anything that isn't a clean hex id.
        if not job_id.isalnum() or len(job_id) > 64:
            return None
        with self._lock:
            return self._jobs.get(job_id)

    def all(self) -> list[Job]:
        self._gc()
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: -j.created)


# Single shared registry for the pipeline.
pipeline_jobs = JobRegistry()
