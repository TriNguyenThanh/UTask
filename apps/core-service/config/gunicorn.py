"""Gunicorn server configuration sized from container cgroup memory and CPU limits."""

import os
from pathlib import Path

_CGROUP_MEMORY_PATHS = (
    Path("/sys/fs/cgroup/memory.max"),
    Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
)
_MIB = 1024 * 1024
_BYTES_PER_WORKER = 128 * _MIB
_MAX_WORKERS = 8
_MIN_WORKERS = 2


def _cgroup_memory_limit_bytes() -> int | None:
    for path in _CGROUP_MEMORY_PATHS:
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8").strip()
        if not raw or raw == "max":
            continue
        try:
            value = int(raw)
        except ValueError:
            continue
        # Ignore unconstrained cgroup v1 sentinel values (>= 1 TiB).
        if 0 < value < (1 << 40):
            return value
    return None


def _compute_workers() -> int:
    cpu_cap = max(os.cpu_count() or 4, _MIN_WORKERS)
    limit = _cgroup_memory_limit_bytes()
    mem_cap = (limit // _BYTES_PER_WORKER) if limit is not None else 4
    return max(_MIN_WORKERS, min(mem_cap, cpu_cap, _MAX_WORKERS))


bind = "0.0.0.0:8000"
worker_class = "gthread"
preload_app = True
workers = _compute_workers()
threads = 2 if workers >= 6 else 4
keepalive = 5
accesslog = "-"
errorlog = "-"
access_log_format = "%(t)s %(m)s %(U)s status=%(s)s duration=%(L)s request_id=%({x-request-id}i)s"
