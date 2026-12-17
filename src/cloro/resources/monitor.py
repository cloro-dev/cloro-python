"""Synchronous monitor endpoints — one call per AI engine, Google Search or Bing Search."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from .._client import Cloro


class MonitorResource:
    """Real-time ``POST /v1/monitor/*`` endpoints.

    Each method blocks until the engine responds and returns the parsed
    ``{"success": ..., "result": {...}}`` envelope. For high-volume or
    long-running work, prefer the async task queue (:attr:`Cloro.async_tasks`).
    """

    def __init__(self, client: "Cloro") -> None:
        self._client = client

    def _run(self, path: str, body: Dict[str, Any]) -> Any:
        payload = {k: v for k, v in body.items() if v is not None}
        return self._client.request("POST", path, json=payload)

    # -- AI answer engines (prompt-based) -------------------------------

    def chatgpt(
        self, prompt: str, country: str, *, include: Optional[Dict[str, bool]] = None, **extra: Any
    ) -> Any:
        """Monitor ChatGPT. ``POST /v1/monitor/chatgpt``."""
        return self._run(
            "/v1/monitor/chatgpt",
            {"prompt": prompt, "country": country, "include": include, **extra},
        )

    def gemini(
        self, prompt: str, country: str, *, include: Optional[Dict[str, bool]] = None, **extra: Any
    ) -> Any:
        """Monitor Google Gemini. ``POST /v1/monitor/gemini``."""
        return self._run(
            "/v1/monitor/gemini",
            {"prompt": prompt, "country": country, "include": include, **extra},
        )

    def aimode(
        self, prompt: str, country: str, *, include: Optional[Dict[str, bool]] = None, **extra: Any
    ) -> Any:
        """Monitor Google AI Mode. ``POST /v1/monitor/aimode``."""
        return self._run(
            "/v1/monitor/aimode",
            {"prompt": prompt, "country": country, "include": include, **extra},
        )

    def bing_aimode(
        self,
        prompt: str,
        country: str,
        *,
        state: Optional[str] = None,
        include: Optional[Dict[str, bool]] = None,
        **extra: Any,
    ) -> Any:
        """Monitor Bing AI Mode. ``POST /v1/monitor/bing/aimode``.

        The prompt can have a maximum of 3,500 characters after URL encoding.
        ``state`` is a US state code and is valid only with ``country="US"``.
        ``include`` accepts ``markdown`` and ``html``.
        """
        return self._run(
            "/v1/monitor/bing/aimode",
            {"prompt": prompt, "country": country, "state": state, "include": include, **extra},
        )

    def meta_ai(
        self,
        prompt: str,
        country: str,
        *,
        state: Optional[str] = None,
        include: Optional[Dict[str, bool]] = None,
        **extra: Any,
    ) -> Any:
        """Monitor Meta AI. ``POST /v1/monitor/meta-ai``.

        The prompt can have a maximum of 10,000 characters. Meta AI is not
        available in CN and RU. ``state`` is a US state code and is valid only
        with ``country="US"``. ``include`` accepts ``markdown`` and ``html``.
        """
        return self._run(
            "/v1/monitor/meta-ai",
            {"prompt": prompt, "country": country, "state": state, "include": include, **extra},
        )

    # -- Google Search (query-based) ------------------------------------

    def google(
        self,
        query: str,
        country: str,
        *,
        location: Optional[str] = None,
        uule: Optional[str] = None,
        device: Optional[str] = None,
        pages: Optional[int] = None,
        infinite_scroll: Optional[bool] = None,
        include: Optional[Dict[str, bool]] = None,
        **extra: Any,
    ) -> Any:
        """Monitor Google Search (SERP). ``POST /v1/monitor/google``.

        ``pages`` is the number of results pages to get. Without
        ``infinite_scroll``, it is 1 to 3 on every device: Google asks for
        sign-in on page 4 and later, so a request past result 30 returns a 400.

        ``infinite_scroll=True`` is for phones only (``device`` ``"mobile"``,
        ``"ios"`` or ``"android"``; ``"desktop"`` returns a 400). With it,
        ``pages`` is 1 to 10. The API loads pages 2 to ``pages`` below page 1
        and returns them as one page: every result has ``page`` 1, and
        ``position`` counts on from 1. It costs the same as the same number of
        ``pages``. The SDK sends ``infiniteScroll`` only when you set it.
        """
        return self._run(
            "/v1/monitor/google",
            {
                "query": query,
                "country": country,
                "location": location,
                "uule": uule,
                "device": device,
                "pages": pages,
                "infiniteScroll": infinite_scroll,
                "include": include,
                **extra,
            },
        )

    def google_news(
        self, query: str, country: str, *, include: Optional[Dict[str, bool]] = None, **extra: Any
    ) -> Any:
        """Monitor Google News. ``POST /v1/monitor/google/news``."""
        return self._run(
            "/v1/monitor/google/news",
            {"query": query, "country": country, "include": include, **extra},
        )

    # -- Bing Search (query-based) --------------------------------------

    def bing(
        self,
        query: str,
        country: str,
        *,
        pages: Optional[int] = None,
        first: Optional[int] = None,
        include: Optional[Dict[str, Any]] = None,
        **extra: Any,
    ) -> Any:
        """Monitor Bing Search (SERP). ``POST /v1/monitor/bing``.

        The query can have a maximum of 3,500 characters after URL encoding.
        The country selects the Bing market. ``pages`` is 1 to 10. ``first`` is
        the result to start at, and 1 is the first result. Bing shows no AI
        Overview when ``first`` is more than 1. ``include`` accepts ``html`` and
        ``aioverview``. ``aioverview`` is ``True`` or ``{"markdown": True}``.
        """
        return self._run(
            "/v1/monitor/bing",
            {
                "query": query,
                "country": country,
                "pages": pages,
                "first": first,
                "include": include,
                **extra,
            },
        )
