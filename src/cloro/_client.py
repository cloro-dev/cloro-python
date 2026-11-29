"""HTTP client for the cloro API."""
from __future__ import annotations

import os
import platform
import time
from typing import Any, Dict, Optional

import httpx

from ._exceptions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    CloroError,
    ConflictError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
from ._version import __version__
from .resources.async_tasks import AsyncTasksResource
from .resources.monitor import MonitorResource

DEFAULT_BASE_URL = "https://api.cloro.dev"
# The server stops a sync request after 5 minutes. The extra 20 seconds let
# the client get that response before its own timeout starts.
DEFAULT_TIMEOUT = 320.0
DEFAULT_MAX_RETRIES = 2

_STATUS_MAP = {
    400: BadRequestError,
    401: AuthenticationError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    429: RateLimitError,
}

# Status codes that are safe to retry with backoff.
_RETRY_STATUS = {429, 500, 502, 503, 504}

# The subset that is safe to retry for a request that is not idempotent.
# The server charges credits only for a 200, so a 429, 500 or 503 from the
# API did not charge. A 502 or 504 comes from a gateway, and the API can
# still complete the request and charge for it after the gateway responds.
_RETRY_STATUS_NOT_IDEMPOTENT = {429, 500, 503}


def _backoff(attempt: int) -> float:
    """Exponential backoff: 0.5s, 1s, 2s, ... capped at 8s."""
    return min(0.5 * (2 ** (attempt - 1)), 8.0)


def _parse_retry_after(response: httpx.Response) -> Optional[float]:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _make_status_error(response: httpx.Response) -> APIStatusError:
    try:
        body: Any = response.json()
    except Exception:
        body = None

    message: Optional[str] = None
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            message = err.get("message")
        elif isinstance(err, str):
            message = err
    message = message or (response.text or f"HTTP {response.status_code}")

    cls = _STATUS_MAP.get(response.status_code)
    if cls is None:
        cls = InternalServerError if response.status_code >= 500 else APIStatusError
    return cls(
        message,
        status_code=response.status_code,
        response=response,
        body=body,
    )


class Cloro:
    """Client for the cloro API.

    One API for Google Search, Bing Search and every AI answer engine (ChatGPT,
    Gemini, AI Overview, Google AI Mode, Bing AI Mode, Meta AI). Real-time, structured JSON.

    Args:
        api_key: Your cloro API key (``sk_live_...``). Falls back to the
            ``CLORO_API_KEY`` environment variable.
        base_url: Override the API base URL (default ``https://api.cloro.dev``).
        timeout: Per-request timeout in seconds (default 320).
        max_retries: Retries for timeouts, connection errors, and 429/5xx.
            A request that is not idempotent (``client.monitor.*``, or an
            async task without an ``idempotency_key``) is retried only when
            the server cannot have run it: a connection that did not open,
            a 429, a 500 or a 503. The client does not retry it after a
            timeout, because the server can complete the first request and
            charge for it.
        http_client: Inject a preconfigured ``httpx.Client`` (proxies, custom
            transport, testing). If provided, ``timeout`` is ignored.

    Example:
        >>> from cloro import Cloro
        >>> client = Cloro(api_key="sk_live_...")
        >>> res = client.monitor.chatgpt(
        ...     prompt="What do you know about Acme Corp?",
        ...     country="US",
        ...     include={"markdown": True},
        ... )
        >>> res["result"]["text"]
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        api_key = api_key or os.environ.get("CLORO_API_KEY")
        if not api_key:
            raise CloroError(
                "No API key provided. Pass api_key=... or set the "
                "CLORO_API_KEY environment variable."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout)

        self.monitor = MonitorResource(self)
        self.async_tasks = AsyncTasksResource(self)

    # -- reference data -------------------------------------------------

    def countries(self, model: Optional[str] = None) -> Any:
        """List supported countries, optionally filtered by engine ``model``."""
        params = {"model": model} if model else None
        return self.request("GET", "/v1/countries", params=params)

    def states(self, country: str = "US") -> Any:
        """List the states that ``country`` supports for the ``state`` field.

        The ``state`` field is available on ChatGPT, Gemini, Bing AI Mode and
        Meta AI requests. A country without state targeting returns an empty
        list.
        """
        return self.request("GET", "/v1/states", params={"country": country})

    # -- transport ------------------------------------------------------

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"cloro-python/{__version__} (python {platform.python_version()})",
        }

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[Dict[str, Any]] = None,
        idempotent: Optional[bool] = None,
    ) -> Any:
        """Send a request, with retries.

        ``idempotent`` tells if the request is safe to send again after it
        possibly reached the server. It defaults to ``True`` for GET and to
        ``False`` for all other methods.
        """
        if idempotent is None:
            idempotent = method.upper() == "GET"
        retry_status = _RETRY_STATUS if idempotent else _RETRY_STATUS_NOT_IDEMPOTENT
        url = f"{self.base_url}{path}"
        attempt = 0
        while True:
            try:
                response = self._client.request(
                    method, url, json=json, params=params, headers=self._headers()
                )
            except httpx.TimeoutException as exc:
                # A connect or pool timeout means the request was not sent.
                not_sent = isinstance(exc, (httpx.ConnectTimeout, httpx.PoolTimeout))
                if (idempotent or not_sent) and attempt < self.max_retries:
                    attempt += 1
                    time.sleep(_backoff(attempt))
                    continue
                raise APITimeoutError(f"Request to {url} timed out") from exc
            except httpx.HTTPError as exc:
                not_sent = isinstance(exc, httpx.ConnectError)
                if (idempotent or not_sent) and attempt < self.max_retries:
                    attempt += 1
                    time.sleep(_backoff(attempt))
                    continue
                raise APIConnectionError(str(exc)) from exc

            if response.status_code >= 400:
                if response.status_code in retry_status and attempt < self.max_retries:
                    attempt += 1
                    retry_after = _parse_retry_after(response)
                    time.sleep(retry_after if retry_after is not None else _backoff(attempt))
                    continue
                raise _make_status_error(response)

            if not response.content:
                return None
            return response.json()

    # -- lifecycle ------------------------------------------------------

    def close(self) -> None:
        """Close the underlying HTTP client (only if the SDK created it)."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "Cloro":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.close()
