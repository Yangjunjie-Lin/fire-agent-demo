"""Bounded spawn-process isolation for local detector inference."""

from __future__ import annotations

import multiprocessing
from collections.abc import Callable, Mapping
from threading import BoundedSemaphore
from typing import Any

from fire_agent_demo.runtime.stages.context.vision.errors import (
    VisionModelError,
    VisionModelUnavailable,
    VisionTimeoutError,
)


MAX_CONCURRENT_VISION_WORKERS = 2
_WORKER_SLOTS = BoundedSemaphore(MAX_CONCURRENT_VISION_WORKERS)


class IsolatedProcessClient:
    """Own one spawn worker and guarantee bounded termination on timeout."""

    def __init__(
        self,
        *,
        target: Callable[[Any, dict[str, Any]], None],
        init_payload: Mapping[str, Any],
    ) -> None:
        self._target = target
        self._init_payload = dict(init_payload)
        self._process: Any = None
        self._connection: Any = None
        self._slot_acquired = False

    @property
    def pid(self) -> int | None:
        return int(self._process.pid) if self._process is not None else None

    @property
    def is_alive(self) -> bool:
        return bool(self._process is not None and self._process.is_alive())

    def _release_slot(self) -> None:
        if self._slot_acquired:
            _WORKER_SLOTS.release()
            self._slot_acquired = False

    def _close_connection(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def terminate(self) -> None:
        process = self._process
        if process is not None:
            if process.is_alive():
                process.terminate()
                process.join(timeout=0.75)
            if process.is_alive():
                process.kill()
                process.join(timeout=0.75)
            if process.is_alive():  # pragma: no cover - operating-system failure
                raise VisionModelError("vision worker could not be terminated")
            process.close()
            self._process = None
        self._close_connection()
        self._release_slot()

    def start(self, timeout_seconds: float) -> dict[str, Any]:
        if self.is_alive:
            return {"type": "ready"}
        if not _WORKER_SLOTS.acquire(timeout=timeout_seconds):
            raise VisionModelUnavailable("vision worker concurrency limit reached")
        self._slot_acquired = True
        context = multiprocessing.get_context("spawn")
        parent_connection, child_connection = context.Pipe(duplex=True)
        process = context.Process(
            target=self._target,
            args=(child_connection, self._init_payload),
            name="fireagent-vision-inference",
            daemon=False,
        )
        self._connection = parent_connection
        self._process = process
        try:
            process.start()
            child_connection.close()
            if not parent_connection.poll(timeout_seconds):
                self.terminate()
                raise VisionTimeoutError("vision worker model load timeout")
            message = parent_connection.recv()
        except (EOFError, OSError) as exc:
            self.terminate()
            raise VisionModelUnavailable("vision worker failed during startup") from exc
        if not isinstance(message, dict) or message.get("type") != "ready":
            detail = (
                str(message.get("detail") or "worker startup failed")
                if isinstance(message, dict)
                else "worker startup returned an invalid message"
            )
            self.terminate()
            raise VisionModelUnavailable(detail)
        return message

    def request(
        self, payload: Mapping[str, Any], *, timeout_seconds: float
    ) -> dict[str, Any]:
        if not self.is_alive or self._connection is None:
            raise VisionModelUnavailable("vision worker is not running")
        try:
            self._connection.send(dict(payload))
            if not self._connection.poll(timeout_seconds):
                self.terminate()
                raise VisionTimeoutError("model inference timeout; worker terminated")
            message = self._connection.recv()
        except VisionTimeoutError:
            raise
        except (EOFError, BrokenPipeError, OSError) as exc:
            self.terminate()
            raise VisionModelError("vision worker exited during inference") from exc
        if not isinstance(message, dict):
            raise VisionModelError("vision worker returned a non-object payload")
        if message.get("type") == "error":
            raise VisionModelError(str(message.get("detail") or "worker inference failed"))
        if message.get("type") != "prediction":
            raise VisionModelError("vision worker returned an unexpected message")
        return message

    def close(self) -> None:
        process = self._process
        if process is None:
            self._close_connection()
            self._release_slot()
            return
        if process.is_alive() and self._connection is not None:
            try:
                self._connection.send({"op": "close"})
                process.join(timeout=0.5)
            except (BrokenPipeError, EOFError, OSError):
                pass
        self.terminate()


__all__ = ["IsolatedProcessClient", "MAX_CONCURRENT_VISION_WORKERS"]
