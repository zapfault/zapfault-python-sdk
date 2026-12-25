"""The client exists while the SDK is on. It holds the options, the facts about
this process (the resource) and the transport, and turns a capture or a log
line into an item for it."""

from __future__ import annotations

import json
import math
import platform
import random
import socket
import uuid
from collections.abc import Mapping
from typing import Any, Union

from ._debug import debug, warn_once
from ._dsn import Dsn
from ._event import exception_values, truncate
from ._options import Options, git_release
from ._protocol import Envelope, Event, Hint, Level, Log, LogLevel, Resource
from ._scope import MAX_DEPTH, Scope, current, for_error, json_safe
from ._transport import ConsoleTransport, HttpTransport, Transport, utc_now
from ._version import __version__

LEVELS: tuple[Level, ...] = ("fatal", "error", "warning", "info", "debug")
MAX_MESSAGE = 8192
MAX_LOG_MESSAGE = 16384
MAX_ATTRIBUTES = 128
MAX_ATTRIBUTE = 8192
Attribute = Union[str, int, float, bool]


class Client:
    def __init__(self, options: Options, dsn: Dsn | None) -> None:
        self.options = options
        head: Envelope = {
            "protocol": 1,
            "sdk": {"name": "zapfault.python", "version": __version__},
            "resource": _resource(options),
        }
        self.transport: Transport
        if options.transport == "console" or dsn is None:
            self.transport = ConsoleTransport(head)
        else:
            self.transport = HttpTransport(dsn, head, options.max_queue_size)

    def capture_message(self, message: str, level: Level) -> str | None:
        if not self._sampled():
            return None
        if level not in LEVELS:
            debug(f"unknown level {level!r}, using 'info'")
            level = "info"
        item = _item(level)
        item["message"] = truncate(message, MAX_MESSAGE)
        if len(message) > MAX_MESSAGE:
            item["_meta"] = {"message": {"truncated_from": len(message)}}
        return self._send(item, current(), {"original_exception": None})

    def capture_exception(self, error: BaseException, mechanism: str, handled: bool) -> str | None:
        # The same exception object is sent once: capture_exception() then
        # `raise` would otherwise be reported again by the excepthook.
        if getattr(error, "__zapfault_captured__", False):
            debug("exception already captured")
            return None
        try:
            setattr(error, "__zapfault_captured__", True)
        except Exception:
            pass
        if not self._sampled():
            return None
        values = exception_values(error, self.options)
        values[-1]["mechanism"] = {"type": mechanism, "handled": handled}
        item = _item("error")
        item["exception"] = {"values": values}
        return self._send(item, for_error(error), {"original_exception": error})

    def capture_log(
        self,
        level: LogLevel,
        message: str,
        attributes: Mapping[str, Any],
        template: str | None = None,
        logger: str | None = None,
    ) -> None:
        scope = current()
        item: Log = {
            "type": "log",
            "timestamp": utc_now(),
            "level": level,
            "message": truncate(message, MAX_LOG_MESSAGE),
            "trace_id": scope.trace_id,
        }
        if len(message) > MAX_LOG_MESSAGE:
            item["_meta"] = {"message": {"truncated_from": len(message)}}
        if template:
            item["template"] = truncate(template, MAX_LOG_MESSAGE)
        if logger:
            item["logger"] = truncate(logger, 200)
        out: dict[str, Attribute] = {}
        _flatten(attributes, "", out, 0)
        _flatten(scope.log_attributes(), "", out, 0)  # what the line itself says wins
        if out:
            item["attributes"] = out
        before_send_log = self.options.before_send_log
        if before_send_log is not None:
            try:
                kept = before_send_log(item)
            except Exception as e:
                warn_once(f"before_send_log raised, the log line was dropped: {e!r}")
                return
            if kept is None:
                return
            item = kept
        self.transport.send_log(item)

    def _sampled(self) -> bool:
        if random.random() < self.options.sample_rate:
            return True
        debug("event dropped by sample_rate")
        return False

    def _send(self, item: Event, scope: Scope, hint: Hint) -> str | None:
        scope.apply(item)
        before_send = self.options.before_send
        if before_send is not None:
            try:
                kept = before_send(item, hint)
            except Exception as e:
                # Sending it unchanged could leak what before_send meant to remove.
                warn_once(f"before_send raised, the event was dropped: {e!r}")
                return None
            if kept is None:
                debug("event dropped by before_send")
                return None
            item = kept
        self.transport.send(item)
        return item["event_id"]


def _item(level: Level) -> Event:
    return {
        "type": "error",
        "event_id": uuid.uuid4().hex,
        "timestamp": utc_now(),
        "level": level,
        "platform": "python",
    }


def _flatten(values: Mapping[str, Any], prefix: str, out: dict[str, Attribute], depth: int) -> None:
    """Nested dicts become dotted keys (order.id), lists JSON strings; keys
    already in out are kept."""
    for key, value in values.items():
        name = prefix + str(key)
        if isinstance(value, Mapping) and depth < MAX_DEPTH:
            _flatten(value, name + ".", out, depth + 1)
            continue
        if value is None or name in out or len(out) >= MAX_ATTRIBUTES:
            continue
        if isinstance(value, (bool, int)):
            out[name] = value
        elif isinstance(value, float):
            out[name] = value if math.isfinite(value) else str(value)
        elif isinstance(value, str):
            out[name] = truncate(value, MAX_ATTRIBUTE)
        elif isinstance(value, (list, tuple, set, frozenset, Mapping)):
            out[name] = truncate(json.dumps(json_safe(value), default=str), MAX_ATTRIBUTE)
        else:
            try:
                out[name] = truncate(str(value), MAX_ATTRIBUTE)
            except Exception:
                out[name] = "<unrepresentable>"


def _resource(options: Options) -> Resource:
    """What is the same for every event from this process; sent once per envelope."""
    resource: Resource = {
        "environment": options.environment,
        "host": socket.gethostname(),
        "runtime": {"name": platform.python_implementation(), "version": platform.python_version()},
        "os": {"name": platform.system(), "version": platform.release()},
    }
    release = options.release or git_release()
    if release:
        resource["release"] = release
    if options.service:
        resource["service"] = options.service
    return resource
