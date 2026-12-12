"""Ask each provider what a model ID points to. Uses only free metadata calls.

Docs (checked 2026-12-12):
  Anthropic  https://platform.claude.com/docs/en/api/models/retrieve
  OpenAI     https://developers.openai.com/api/docs/deprecations
  Gemini     https://aistudio.google.com/docs/models
"""

import json
import os
import time
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from . import __version__
from .lockfile import Entry

KEYS = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
}
Fetch = Callable[[str, dict[str, str]], dict[str, Any] | None]


class LookupFailed(Exception):
    """The provider could not be asked. This says nothing about the model."""


def fetch(url: str, headers: dict[str, str], attempts: int = 3) -> dict[str, Any] | None:
    """GET JSON. Returns None for 404. Errors never include the headers."""
    request = Request(url, headers={**headers, "User-Agent": f"llm-model-lock/{__version__}"})
    for attempt in range(1, attempts + 1):
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 404:
                return None
            if error.code in (401, 403):
                raise LookupFailed("the API key was refused") from None
            problem = f"HTTP {error.code}"
            retry = error.code == 429 or error.code >= 500
            wait = error.headers.get("Retry-After", "") if error.headers else ""
        except (URLError, TimeoutError, json.JSONDecodeError) as error:
            problem, retry, wait = str(getattr(error, "reason", error)), True, ""
        if not retry or attempt == attempts:
            raise LookupFailed(problem)
        time.sleep(min(int(wait) if wait.isdigit() else 2**attempt, 30))
    raise LookupFailed("no attempts")


def _day(value: Any) -> str | None:
    """Accept an ISO date, an ISO timestamp or Unix seconds."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, UTC).date().isoformat()
    if isinstance(value, str) and value:
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            return None
    return None


def _key(provider: str, environment: Mapping[str, str]) -> str:
    for name in KEYS[provider]:
        if environment.get(name):
            return environment[name]
    raise LookupFailed(f"set {KEYS[provider][0]} to look this up")


def resolve(
    key: str, today: date, environment: Mapping[str, str] = os.environ, fetch: Fetch = fetch
) -> Entry | None:
    """Look up ``provider:model``. None means the provider doesn't serve it."""
    provider, _, model = key.partition(":")
    secret, name = _key(provider, environment), quote(model, safe="")
    if provider == "anthropic":
        headers = {"x-api-key": secret, "anthropic-version": "2023-06-01"}
        data = fetch(f"https://api.anthropic.com/v1/models/{name}", headers)
    elif provider == "openai":
        data = fetch(f"https://api.openai.com/v1/models/{name}", {"Authorization": f"Bearer {secret}"})
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{name}"
        data = fetch(url, {"x-goog-api-key": secret})
    if data is None or data.get("lifecycle") == "retired":
        return None
    if provider == "gemini":
        # There is no alias target or date here, so watch the published version.
        parts = [str(data[field]) for field in ("displayName", "version") if data.get(field)]
        return Entry(" ".join(parts) or model, None, today.isoformat())
    retires = data.get("retires_at") or data.get("shutdown_date")
    return Entry(str(data.get("id") or model), _day(retires), today.isoformat())
