"""Bounded local parallel compute fabric; not a cloud supercomputer."""
from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor
from typing import Callable, Iterable, TypeVar

T = TypeVar("T")
R = TypeVar("R")
HARD_MAX_WORKERS = 16
DEFAULT_MAX_WORKERS = 4
MAX_BATCH_SIZE = 100


def resolve_worker_count(requested: int | None = None, cpu_count: int | None = None) -> int:
    available = max(1, int(cpu_count or os.cpu_count() or 1))
    configured = requested if requested is not None else int(os.getenv("IMI_COMPUTE_WORKERS", DEFAULT_MAX_WORKERS))
    if isinstance(configured, bool) or not isinstance(configured, int) or configured < 1:
        raise ValueError("worker count must be a positive integer")
    return min(configured, available, HARD_MAX_WORKERS)


def run_cpu_batch(worker: Callable[[T], R], payloads: Iterable[T], workers: int | None = None) -> list[R]:
    """Run trusted, importable research functions in a bounded local process pool."""
    items = list(payloads)
    if len(items) > MAX_BATCH_SIZE:
        raise ValueError(f"batch exceeds {MAX_BATCH_SIZE} tasks")
    if not items:
        return []
    count = resolve_worker_count(workers)
    if count == 1:
        return [worker(item) for item in items]
    with ProcessPoolExecutor(max_workers=count) as pool:
        return list(pool.map(worker, items, chunksize=1))
