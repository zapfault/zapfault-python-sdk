"""Turns log records into breadcrumbs, so an error shows what the app logged
just before it, and into log lines. It wraps Logger.callHandlers rather than
adding a handler: a handler on the root logger would stop Python from printing
warnings in apps that never set up logging."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Callable

from ._protocol import Level, LogLevel

_installed = False
_local = threading.local()
# What every record has; anything else came in through extra={...}.
_STANDARD = frozenset(vars(logging.LogRecord("", 0, "", 0, "", None, None))) | {"message", "asctime"}


def install(on_record: Callable[[logging.LogRecord], None]) -> None:
    """Wraps once per process; on_record must never raise."""
    global _installed
    if _installed:
        return
    _installed = True

    original = logging.Logger.callHandlers

    def call_handlers(self: logging.Logger, record: logging.LogRecord) -> None:
        if not getattr(_local, "busy", False):
            with muted():
                on_record(record)
        original(self, record)

    logging.Logger.callHandlers = call_handlers  # type: ignore[method-assign]


@contextmanager
def muted() -> Iterator[None]:
    """Records logged in the block, by the SDK's own work or a before_send_log,
    are not passed to on_record, so they are never sent and can't loop."""
    previous = getattr(_local, "busy", False)
    _local.busy = True
    try:
        yield
    finally:
        _local.busy = previous


def level(levelno: int) -> Level:
    if levelno >= logging.CRITICAL:
        return "fatal"
    if levelno >= logging.ERROR:
        return "error"
    if levelno >= logging.WARNING:
        return "warning"
    return "info" if levelno >= logging.INFO else "debug"


def log_level(levelno: int) -> LogLevel:
    if levelno >= logging.CRITICAL:
        return "fatal"
    if levelno >= logging.ERROR:
        return "error"
    if levelno >= logging.WARNING:
        return "warn"
    if levelno >= logging.INFO:
        return "info"
    return "debug" if levelno >= logging.DEBUG else "trace"


def extra(record: logging.LogRecord) -> dict[str, Any]:
    return {key: value for key, value in vars(record).items() if key not in _STANDARD}
