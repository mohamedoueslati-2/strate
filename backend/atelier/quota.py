"""Coordinate Gemini requests from the worker, chat and MCP on this installation."""

import math
import re
from contextlib import contextmanager
from contextvars import ContextVar
from email.utils import parsedate_to_datetime
from time import sleep, time

from google.genai.errors import APIError

from . import config
from . import db as catalogue
from .db import connect

_active_source = ContextVar("gemini_source", default=None)


class GeminiQuotaError(Exception):
    """A quota that the current request cannot wait out."""


@contextmanager
def for_source(source_id):
    token = _active_source.set(source_id)
    try:
        yield
    finally:
        _active_source.reset(token)


def reserve(model):
    interval = 60 / config.GENERATION_RPM if model != config.EMBEDDING_MODEL else 0
    model = catalogue.owner.get() + ":" + model
    while True:
        with connect() as db:
            db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (model,))
            row = db.execute(
                "SELECT next_request_at FROM gemini_request_windows WHERE model=%s", (model,)
            ).fetchone()
            now = time()
            due = row["next_request_at"] if row else now
            if due <= now:
                db.execute(
                    "INSERT INTO gemini_request_windows VALUES(%s,%s) ON CONFLICT(model) DO UPDATE SET next_request_at=excluded.next_request_at",
                    (model, now + interval),
                )
                if source_id := _active_source.get():
                    db.execute("UPDATE sources SET quota_retry_at=NULL WHERE id=%s", (source_id,))
                return
            if due - now > 300:
                raise GeminiQuotaError(
                    f"Gemini demande encore {math.ceil(due - now)} s avant une nouvelle requête."
                )
            if (source_id := _active_source.get()) and due - now >= 5:
                db.execute("UPDATE sources SET quota_retry_at=%s WHERE id=%s", (due, source_id))
        # Never hold a database lock while waiting on another request or on Google.
        sleep(max(0, due - time()))


def google_error(exc):
    """LangChain wraps the SDK exception, which carries Google's structured quota details."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, APIError):
            return exc
        exc = exc.__cause__ or exc.__context__
    return None


def retry_delay(error):
    payload = error.details if isinstance(error.details, dict) else {}
    details = payload.get("error", payload).get("details") or []
    message = str(error.message or "")
    delays = []
    for entry in details:
        if not isinstance(entry, dict):
            continue
        for violation in entry.get("violations", []):
            if str(violation.get("quotaValue")) == "0":
                raise GeminiQuotaError(
                    "Le projet Google dispose d’un quota nul pour ce modèle."
                ) from error
            message += (
                " "
                + str(violation.get("quotaId", ""))
                + " "
                + str(violation.get("description", ""))
            )
        if match := re.fullmatch(r"(\d+(?:\.\d+)?)s", str(entry.get("retryDelay", ""))):
            delays.append(float(match[1]))
    if re.search(r"per[\s_-]*day|daily", message, re.I):
        raise GeminiQuotaError(
            "Le quota journalier Gemini est atteint. Relancez après son renouvellement."
        ) from error
    if match := re.search(r"retry in\s+(\d+(?:\.\d+)?)s", message, re.I):
        delays.append(float(match[1]))
    headers = getattr(error.response, "headers", {})
    if header := headers.get("retry-after"):
        try:
            seconds = float(header)
        except (TypeError, ValueError):
            try:
                seconds = parsedate_to_datetime(header).timestamp() - time()
            except (TypeError, ValueError, OverflowError):
                seconds = 0
        if math.isfinite(seconds):
            delays.append(seconds)
    # Without RetryInfo, allow a full minute before retrying a short-window quota.
    return max(1, math.ceil(max(delays, default=60)))


def request(model, operation):
    for attempt in range(4):
        reserve(model)
        try:
            return operation()
        except Exception as exc:
            error = google_error(exc)
            if error is None:
                raise
            if attempt == 0 and error.code in {500, 502, 503, 504}:
                sleep(1)
                continue
            if error.code != 429:
                raise
            delay = retry_delay(error)
            with connect() as db:
                db.execute(
                    """INSERT INTO gemini_request_windows VALUES(%s,%s)
                    ON CONFLICT(model) DO UPDATE SET
                    next_request_at=greatest(gemini_request_windows.next_request_at,excluded.next_request_at)""",
                    (catalogue.owner.get() + ":" + model, time() + delay),
                )
            if attempt == 3 or delay > 300:
                raise GeminiQuotaError(
                    f"Gemini limite temporairement les requêtes. Réessayez dans au moins {delay} s."
                ) from error
