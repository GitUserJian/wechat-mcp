# Copyright (C) 2026 chatvault-mcp contributors
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License, version 3 or later.

"""Coalesced MCP progress notifications and cooperative cancellation for sync tool work."""
from __future__ import annotations

import asyncio
import contextlib
from contextvars import ContextVar
import threading
from typing import Any, Callable, Iterator, TypeVar

from mcp.server.fastmcp import Context

T = TypeVar("T")
ProgressUpdate = tuple[float, float | None, str | None]


class OperationCancelledError(BaseException):
    """Raised cooperatively when an in-flight MCP tool call is cancelled."""


class OperationMonitor:
    """Thread-safe 1-slot latest-wins progress buffer and cooperative cancel signal."""

    def __init__(self, on_update: Callable[[], None] | None = None) -> None:
        self._lock, self._cancelled = threading.Lock(), threading.Event()
        self._pending: ProgressUpdate | None = None
        self._last_wire, self._last_total, self._on_update = -1.0, None, on_update

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    def request_cancel(self) -> None:
        self._cancelled.set()

    def check_cancelled(self) -> None:
        if self._cancelled.is_set():
            raise OperationCancelledError("MCP operation was cancelled")

    def report(self, progress: float, total: float | None = None, message: str | None = None) -> None:
        if self._cancelled.is_set():
            return
        with self._lock:
            self._pending = (float(progress), None if total is None else float(total), message)
            cb = self._on_update
        if cb is not None:
            cb()

    def _normalize(self, progress: float, total: float | None, message: str | None) -> ProgressUpdate:
        wire_p = max(float(progress), max(0.0, self._last_wire))
        wire_total = None if total is None else max(float(total), wire_p)
        if wire_total is not None:
            self._last_total = wire_total
        self._last_wire = wire_p
        return (wire_p, wire_total, message)

    def drain(self) -> ProgressUpdate | None:
        with self._lock:
            pending, self._pending = self._pending, None
        return None if pending is None else self._normalize(*pending)

    def prepare_start(self, message: str) -> ProgressUpdate:
        return self._normalize(0.0, None, message)

    def prepare_done(self, message: str) -> ProgressUpdate:
        if self._last_total is not None:
            return self._normalize(max(self._last_total, self._last_wire), self._last_total, message)
        return self._normalize(self._last_wire + 1.0 if self._last_wire >= 1.0 else 1.0, None, message)


_CURRENT_MONITOR: ContextVar[OperationMonitor | None] = ContextVar("chatvault_mcp_monitor", default=None)


def current_monitor() -> OperationMonitor | None:
    return _CURRENT_MONITOR.get()


@contextlib.contextmanager
def bind_monitor(monitor: OperationMonitor | None) -> Iterator[OperationMonitor | None]:
    token = _CURRENT_MONITOR.set(monitor)
    try:
        yield monitor
    finally:
        _CURRENT_MONITOR.reset(token)


def report_progress(progress: float, total: float | None = None, message: str | None = None) -> None:
    if (monitor := _CURRENT_MONITOR.get()) is not None:
        monitor.report(progress, total=total, message=message)


def check_cancelled() -> None:
    if (monitor := _CURRENT_MONITOR.get()) is not None:
        monitor.check_cancelled()


def _has_progress_sink(ctx: Any) -> bool:
    if ctx is None or not callable(getattr(ctx, "report_progress", None)):
        return False
    if isinstance(ctx, Context) or hasattr(ctx, "_request_context"):
        try:
            req_ctx = ctx.request_context
        except (ValueError, LookupError, AttributeError):
            return False
        return getattr(getattr(req_ctx, "meta", None), "progressToken", None) is not None
    return True


def _swallow_cancel(task: asyncio.Task[Any]) -> None:
    if not task.cancelled():
        with contextlib.suppress(BaseException):
            task.exception()


async def run_sync_with_progress(
    ctx: Context | None, fn: Callable[[], T], *, start_message: str | None = None, done_message: str | None = None
) -> T:
    """Run synchronous work off the event loop with coalesced progress and cancellation."""
    has_sink, loop, wakeup = _has_progress_sink(ctx), asyncio.get_running_loop(), asyncio.Event()

    def _wake() -> None:
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(wakeup.set)

    monitor = OperationMonitor(on_update=_wake if has_sink else None)

    def _worker() -> T:
        with bind_monitor(monitor):
            monitor.check_cancelled()
            return fn()

    async def _emit(update: ProgressUpdate) -> None:
        with contextlib.suppress(Exception):
            await ctx.report_progress(update[0], total=update[1], message=update[2])  # type: ignore[union-attr]

    if has_sink and start_message is not None:
        await _emit(monitor.prepare_start(start_message))
    worker = asyncio.create_task(asyncio.to_thread(_worker))
    if has_sink:
        worker.add_done_callback(lambda _: wakeup.set())
    try:
        if not has_sink:
            return await worker
        while not worker.done():
            await wakeup.wait()
            wakeup.clear()
            if (update := monitor.drain()) is not None:
                await _emit(update)
    except asyncio.CancelledError:
        monitor.request_cancel()
        worker.add_done_callback(_swallow_cancel)
        raise
    if (final_update := monitor.drain()) is not None:
        await _emit(final_update)
    result = worker.result()
    if done_message is not None:
        await _emit(monitor.prepare_done(done_message))
    return result
