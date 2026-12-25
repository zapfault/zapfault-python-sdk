"""Structured logs, batched and sent from the background thread:

    zapfault.logger.info("Order paid", order_id=7, cart={"items": 3})

Attributes are searchable; nested dicts become dotted keys (cart.items) and
lists JSON strings. A line logged while a request is handled, or inside a
scope() block, carries the same trace ID as the errors there."""

from __future__ import annotations

from typing import Any

from . import _api


def trace(message: str, /, **attributes: Any) -> None:
    _api.log("trace", message, attributes)


def debug(message: str, /, **attributes: Any) -> None:
    _api.log("debug", message, attributes)


def info(message: str, /, **attributes: Any) -> None:
    _api.log("info", message, attributes)


def warn(message: str, /, **attributes: Any) -> None:
    _api.log("warn", message, attributes)


def error(message: str, /, **attributes: Any) -> None:
    _api.log("error", message, attributes)


def fatal(message: str, /, **attributes: Any) -> None:
    _api.log("fatal", message, attributes)
