# zapfault

[![PyPI](https://img.shields.io/pypi/v/zapfault)](https://pypi.org/project/zapfault/)

Error tracking and logs for Python apps. Sends events to [Zapfault](https://zapfault.malevolent.in).
Python 3.9+, no dependencies.

[Docs](https://zapfault.malevolent.in/docs/python) ·
[Host Zapfault yourself](https://zapfault.malevolent.in/docs/self-hosting) ·
[Issues](https://github.com/zapfault/zapfault-python-sdk/issues)

```sh
pip install zapfault
```

## Usage

Call `init` once, as early as possible when your app starts. The DSN is on your
project's setup page in Zapfault.

```python
import zapfault

zapfault.init(dsn="https://<public_key>@your-server.com/<project_id>")
```

From then on, an exception nobody catches is reported, in the main thread or
any other thread. Python still prints the traceback and exits as before.

To report an error you handle yourself, or just a message:

```python
try:
    charge(order)
except PaymentError:
    zapfault.capture_exception()

zapfault.capture_message("Payment provider is slow", level="warning")
```

Each error comes with its stack trace: the source lines around each call and
the local variables of your own code. A variable whose name looks secret
(`password`, `token`, `api_key`, …) is sent as `[Filtered]`, and so is a key
of a dict or a field of a dataclass with such a name, like `password` in
`{"email": ..., "password": ...}`.

Events are sent from a background thread, so capturing never waits on the
network. The first error opens a connection, and errors that follow within
30 seconds reuse it, so HTTPS sets up once rather than per error; after 30
quiet seconds it is closed, and none is open again until the next error. A
failed send is tried again twice; when the server asks the SDK to wait, it
drops events until then. Whatever is still queued is sent when the program
exits (for up to `shutdown_timeout` seconds). A proxy set in `HTTPS_PROXY` or
`HTTP_PROXY` (and skipped for hosts in `NO_PROXY`) is used.

The SDK never raises and never stops your app. With no DSN or `enabled=False`
it does nothing, and with an invalid DSN it prints one warning and does
nothing. The one exception is a misspelled option: `init(sample_rat=0.5)`
raises Python's own `TypeError` at startup, so the mistake can't go unnoticed.

## Adding context

Tell Zapfault who was affected and what was going on. Whatever you set is sent
with every error that follows:

```python
zapfault.set_user({"id": "4821", "email": "asha@example.com", "attributes": {"plan": "pro"}})  # None clears it
zapfault.set_tag("plan", "pro")                                   # searchable; None removes it
zapfault.set_tags({"tenant": "acme", "feature": "checkout"})
zapfault.set_context("cart", {"items": 3, "total": 49.99})        # shown on the event, not searchable
zapfault.add_breadcrumb(message="applied coupon", category="cart", data={"code": "SAVE10"})
```

Set the values where your code knows them, so they can differ per user or per
request. Tags that are the same for the whole process go in `init`:
`zapfault.init(tags={"region": "eu"})`.

Tag keys are 1 to 32 letters, digits, `_`, `.`, `:` or `-`; values are cut at
200 characters, and at most 50 tags are kept.

**Breadcrumbs** are the steps that led up to an error: the last 100 are sent
with it. Besides your own, every log record at `INFO` or above becomes one, as
far as your logging level lets it through (the default level is `WARNING`).

**Data for one block only:** inside `zapfault.scope()`, changes stay in the
block. An error raised in the block keeps its data even when it is caught (or
crashes the program) after the block.

```python
with zapfault.scope():
    zapfault.set_tag("job", "nightly-sync")
    run_sync()  # its errors have job=nightly-sync; nothing leaks out
```

Each thread and each asyncio task sees its own data inside a `scope()` block,
so concurrent work never mixes. In a web app, every request needs its own
block: the framework integrations below open one per request for you.

## Logs

Logs are off by default. Turn them on in `init`:

```python
zapfault.init(enable_logs=True)
```

Send log lines with searchable fields. Nested dicts become dotted keys
(`cart.items`) and lists are sent as JSON text:

```python
zapfault.logger.info("Order paid", order_id=7, cart={"items": 3})
zapfault.logger.warn("Payment provider is slow", provider="stripe")
```

The levels are `trace`, `debug`, `info`, `warn`, `error` and `fatal`. Each line
also carries your tags and the user's `id`, `email` and `username`.

Records from Python's `logging` are sent as logs too, from `INFO` up (set
`logging_level` to change it), as far as your logging level lets them through.
Fields passed with `extra={...}` become searchable fields.

Every request in Flask, Django and FastAPI, and every `scope()` block, has its
own trace ID. Its log lines and its errors share it, so an error shows the
lines its request logged. A `scope()` inside a request keeps the request's
trace ID.

Lines are sent together from the background thread, every 5 seconds or once
100 are waiting, and when the program exits or you call `flush()`.

## Flask

Flask 2.3 or newer is set up by `init` on its own, before or after you create
the app:

```python
import zapfault
from flask import Flask

zapfault.init(dsn="...")
app = Flask(__name__)


@app.before_request
def identify():
    if current_user.is_authenticated:
        zapfault.set_user({"id": current_user.id})   # for this request only
```

- Every request has its own scope: the user, tags and breadcrumbs set while
  handling it never show on another request's errors.
- An error that a route turns into a 500 is reported as unhandled. HTTP errors
  such as `abort(404)` aren't, and neither are errors your own
  `@app.errorhandler` handles: call `zapfault.capture_exception(error)` there
  to report them.
- Events show the route as written (`GET /orders/<int:order_id>`), the method,
  URL, query string and headers. The body, cookies and the client's IP are
  never sent; `Cookie`, `Authorization` and forwarded-IP headers are left out,
  and headers or query parameters with secret-looking names are sent as
  `[Filtered]`.

Turn it off with `disabled_integrations=["flask"]`.

## Django

Django 4.2 or newer is set up by `init` on its own. Call it in your settings:

```python
# settings.py
import zapfault

zapfault.init(dsn="...")
```

- Every request has its own scope, under WSGI (runserver, gunicorn) and ASGI
  (uvicorn, daphne), in sync and async views: what you set in a middleware or
  view stays with that request.
- An error that becomes a 500, in a view or a middleware, is reported as
  unhandled, also with `DEBUG = True`. `Http404`, `PermissionDenied`,
  `BadRequest` and `SuspiciousOperation` aren't: Django answers them with a 4xx.
- Events show the URL pattern as written (`GET /orders/<int:order_id>/`), the
  request as for Flask, and the signed-in user's ID (`request.user.pk`) unless
  you called `set_user`. These are read only when an event is sent.

Turn it off with `disabled_integrations=["django"]`.

## FastAPI

FastAPI (and any Starlette app, Starlette 0.27 or newer) is set up by `init` on
its own, before or after you create the app:

```python
import zapfault
from fastapi import Depends, FastAPI, Request

zapfault.init(dsn="...")
app = FastAPI()


def identify(request: Request):
    zapfault.set_user({"id": request.state.user_id})   # for this request only


@app.get("/orders/{order_id}", dependencies=[Depends(identify)])
async def order(order_id: int): ...
```

- Every request has its own scope, in async endpoints and in plain `def`
  endpoints, which FastAPI runs in a thread.
- An error that becomes a 500 is reported as unhandled. `HTTPException` and
  errors your own `@app.exception_handler` handles aren't.
- Events show the route as written (`GET /orders/{order_id}`) and the request
  as for Flask.

Turn it off with `disabled_integrations=["fastapi"]`.

## Options

Each option can be passed to `init` or set in the environment. An argument wins
over the environment variable.

| Option | Environment variable | Default |
|---|---|---|
| `dsn` | `ZAPFAULT_DSN` | none: the SDK is off |
| `enabled` | `ZAPFAULT_ENABLED` | `True` |
| `environment` | `ZAPFAULT_ENVIRONMENT`, then `APP_ENV`, `ENVIRONMENT` | `"production"` |
| `release` | `ZAPFAULT_RELEASE`, then your host's commit variable (`GITHUB_SHA`, `VERCEL_GIT_COMMIT_SHA`, …), then `git rev-parse HEAD` | none |
| `service` | `ZAPFAULT_SERVICE` | none |
| `debug` | `ZAPFAULT_DEBUG` | `False`: prints what the SDK does |
| `sample_rate` | `ZAPFAULT_SAMPLE_RATE` | `1.0`: the share of events sent |
| `transport` | `ZAPFAULT_TRANSPORT` | `"http"`; `"console"` prints events instead of sending them |
| `max_queue_size` | | `100`: events waiting to be sent; more are dropped |
| `shutdown_timeout` | | `2.0` seconds |
| `include_local_variables` | | `True`: send your own frames' local variables |
| `in_app_include` | | Module prefixes that count as your code, such as a library you wrote |
| `in_app_exclude` | | Module prefixes that don't count as your code |
| `tags` | | Tags sent with every event, like `{"region": "eu"}` |
| `max_breadcrumbs` | | `100`: breadcrumbs kept for the next error (0 to 100) |
| `logging_breadcrumbs` | | `True`: log records at `INFO` and above become breadcrumbs |
| `enable_logs` | | `False`: `True` sends `zapfault.logger` lines and `logging` records as logs |
| `logging_level` | | `logging.INFO`: the lowest `logging` level sent as logs |
| `before_send_log` | | Called with each log line before it is sent; return it, changed or not, or `None` to drop it. If it raises, the line is dropped. |
| `disabled_integrations` | | Integrations to leave off: `"flask"`, `"django"`, `"fastapi"` |
| `before_send` | | Called with each event and a hint before it is sent; return the event, changed or not, or `None` to drop it. `hint["original_exception"]` is the exception itself. If it raises, the event is dropped. |

## Types

The package ships its types, so editors show every option and function with
its description, and mypy or Pyright catch a misspelled option or level before
the code runs:

```python
from typing import Optional

import zapfault
from zapfault import Event, Hint


class ClientGone(Exception): ...


def before_send(event: Event, hint: Hint) -> Optional[Event]:
    if isinstance(hint["original_exception"], ClientGone):
        return None
    event.get("request", {}).pop("query_string", None)
    return event


zapfault.init(sample_rate=0.5, before_send=before_send)
zapfault.capture_message("Payment provider is slow", level="warn")  # mypy: "warn" is not a Level
```

`Event`, `Hint`, `User`, `Breadcrumb`, `Request` and `Log` are `TypedDict`s;
`Level`, `LogLevel`, `BreadcrumbType` and `Integration` are the allowed strings.

## Functions

| Function | |
|---|---|
| `init(dsn=None, *, options…)` | Turns the SDK on. Calling it again replaces the earlier setup. |
| `capture_exception(error=None)` | Sends an exception; without one, the exception being handled in the current `except` block. Returns the event ID. |
| `capture_message(message, level="info")` | Sends a message. `level` is `fatal`, `error`, `warning`, `info` or `debug`. Returns the event ID. |
| `flush(timeout=2.0)` | Waits until everything captured or logged so far is sent. Use it before a short script or a serverless function ends. |
| `close(timeout=2.0)` | Flushes, then turns the SDK off. |
| `is_enabled()` | Whether the SDK is on. |
| `set_user(user)` | Who was affected: `id`, `email`, `username`, `ip_address`, `attributes`. `None` clears it. |
| `set_tag(key, value)`, `set_tags(tags)` | Searchable key and value pairs. `None` removes a tag. |
| `set_context(name, value)` | A dict shown on the event. `None` removes it. |
| `add_breadcrumb(message=None, category=None, level="info", data=None, type="default")` | Records a step that led up to an error. |
| `scope()` | A `with` block: what the functions above set inside it stays inside it. |
| `logger.trace/debug/info/warn/error/fatal(message, **attributes)` | Sends a log line. |
