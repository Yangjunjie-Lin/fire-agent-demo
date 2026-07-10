"""Sharding and order-preserving concurrency for resource experiments."""

from __future__ import annotations

import hashlib
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from typing import Any, Callable, Sequence, TypeVar

T = TypeVar("T")
R = TypeVar("R")


def case_shard_index(case_id: str, shard_count: int) -> int:
    if shard_count < 1:
        raise ValueError("shard_count must be >= 1")
    digest = hashlib.sha256(str(case_id).encode("utf-8")).hexdigest()
    return int(digest, 16) % shard_count


def select_shard(
    cases: Sequence[dict[str, Any]],
    *,
    shard_count: int,
    shard_index: int,
) -> list[dict[str, Any]]:
    if shard_count < 1:
        raise ValueError("shard_count must be >= 1")
    if shard_index < 0 or shard_index >= shard_count:
        raise ValueError(f"shard_index must be in [0, {shard_count})")
    if shard_count == 1:
        return list(cases)
    selected: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case.get("case_id") or "")
        if case_shard_index(case_id, shard_count) == shard_index:
            selected.append(case)
    return selected


def run_indexed(
    items: Sequence[T],
    fn: Callable[[int, T], R],
    *,
    workers: int = 1,
    preserve_order: bool = True,
) -> list[R]:
    """Run ``fn(index, item)`` with bounded concurrency.

    When ``preserve_order`` is true (default), results are collected by index so
    output order matches the input order even if workers finish out of order.
    """
    if workers < 1:
        raise ValueError("workers must be >= 1")
    if not items:
        return []
    if workers == 1:
        return [fn(index, item) for index, item in enumerate(items)]

    if preserve_order:
        results: list[R | None] = [None] * len(items)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_map: dict[Future[R], int] = {
                pool.submit(fn, index, item): index
                for index, item in enumerate(items)
            }
            for future in as_completed(future_map):
                index = future_map[future]
                results[index] = future.result()
        return list(results)  # type: ignore[arg-type]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fn, index, item) for index, item in enumerate(items)]
        return [future.result() for future in as_completed(futures)]
