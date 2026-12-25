"""Zapfault error tracking and logs. Call zapfault.init(dsn=...) once when the app starts."""

from . import logger
from ._api import (
    add_breadcrumb,
    capture_exception,
    capture_message,
    close,
    flush,
    init,
    is_enabled,
    scope,
    set_context,
    set_tag,
    set_tags,
    set_user,
)
from ._protocol import Breadcrumb, BreadcrumbType, Event, Hint, Integration, Level, Log, LogLevel, Request, User
from ._version import __version__

__all__ = [
    "Breadcrumb",
    "BreadcrumbType",
    "Event",
    "Hint",
    "Integration",
    "Level",
    "Log",
    "LogLevel",
    "Request",
    "User",
    "__version__",
    "add_breadcrumb",
    "capture_exception",
    "capture_message",
    "close",
    "flush",
    "init",
    "is_enabled",
    "logger",
    "scope",
    "set_context",
    "set_tag",
    "set_tags",
    "set_user",
]
