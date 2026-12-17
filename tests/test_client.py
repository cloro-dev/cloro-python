"""Unit tests — no network; all HTTP is served by httpx.MockTransport."""
from __future__ import annotations

import json

import httpx
import pytest

import cloro
from cloro import (
    AuthenticationError,
    Cloro,
    CloroError,
    RateLimitError,
    TaskFailedError,
    TaskTimeoutError,
)


def make_client(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return Cloro(api_key="sk_test", http_client=http, **kwargs)


def test_requires_api_key(monkeypatch):
    monkeypatch.delenv("CLORO_API_KEY", raising=False)
    with pytest.raises(CloroError):
        Cloro()


def test_api_key_from_env(monkeypatch):
    monkeypatch.setenv("CLORO_API_KEY", "sk_env")
    assert Cloro().api_key == "sk_env"


def test_monitor_chatgpt_request_and_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = httpx.Request(
            request.method, request.url, content=request.content
        ).content.decode()
        return httpx.Response(200, json={"success": True, "result": {"text": "hi"}})

    client = make_client(handler)
    res = client.monitor.chatgpt(prompt="hello", country="US", include={"markdown": True})

    assert res["result"]["text"] == "hi"
    assert seen["url"] == "https://api.cloro.dev/v1/monitor/chatgpt"
    assert seen["auth"] == "Bearer sk_test"
    assert '"prompt":"hello"' in seen["body"]
    assert '"markdown":true' in seen["body"]


def test_monitor_google_uses_query():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.google(query="best crm", country="US", pages=2)
    assert seen["url"].endswith("/v1/monitor/google")


def test_monitor_google_sends_infinite_scroll_only_when_set():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.google(query="best crm", country="US")
    client.monitor.google(
        query="best crm", country="US", device="mobile", pages=10, infinite_scroll=True
    )
    assert bodies == [
        {"query": "best crm", "country": "US"},
        {
            "query": "best crm",
            "country": "US",
            "device": "mobile",
            "pages": 10,
            "infiniteScroll": True,
        },
    ]


def test_monitor_bing_sends_pages_and_first_only_when_set():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.bing(query="best crm", country="US")
    client.monitor.bing(query="best crm", country="US", pages=3, first=41)
    assert bodies == [
        {"query": "best crm", "country": "US"},
        {"query": "best crm", "country": "US", "pages": 3, "first": 41},
    ]


def test_monitor_bing_aimode_request_and_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "text": "hi",
                    "sources": [{"position": 1, "label": "A", "url": "https://a.example"}],
                    "citationPills": [
                        {"position": 1, "label": "A", "url": "https://a.example",
                         "domain": "a.example", "citationPillId": 1}
                    ],
                },
            },
        )

    client = make_client(handler)
    res = client.monitor.bing_aimode(
        prompt="hello", country="US", state="CA", include={"markdown": True, "html": True}
    )

    assert seen["url"] == "https://api.cloro.dev/v1/monitor/bing/aimode"
    assert seen["body"] == {
        "prompt": "hello",
        "country": "US",
        "state": "CA",
        "include": {"markdown": True, "html": True},
    }
    assert res["result"]["citationPills"][0]["citationPillId"] == 1


def test_monitor_bing_aimode_drops_unset_state():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.bing_aimode(prompt="x", country="GB")
    assert seen["body"] == {"prompt": "x", "country": "GB"}


def test_async_create_bing_aimode_task():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "task": {"id": "t-2", "taskType": "BING_AIMODE", "status": "QUEUED",
                         "priority": 1, "createdAt": "2026-11-07T12:00:00.000Z"},
                "credits": {"creditsToCharge": 4, "creditsCharged": None},
            },
        )

    client = make_client(handler)
    task = client.async_tasks.create(
        task_type="BING_AIMODE", payload={"prompt": "x", "country": "US"}
    )
    assert seen["url"] == "https://api.cloro.dev/v1/async/task"
    assert seen["body"] == {"taskType": "BING_AIMODE", "payload": {"prompt": "x", "country": "US"}}
    assert task.task_type == "BING_AIMODE"


def test_countries_for_bing_aimode():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=["US", "GB"])

    client = make_client(handler)
    client.countries(model="bing_aimode")
    assert seen["url"] == "https://api.cloro.dev/v1/countries?model=bing_aimode"


def test_monitor_meta_ai_request_and_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "text": "hi",
                    "sources": [{"position": 1, "label": "A", "url": "https://a.example"}],
                    "citationPills": [
                        {"position": 1, "label": "A", "url": "https://a.example",
                         "domain": "a.example", "citationPillId": 1}
                    ],
                },
            },
        )

    client = make_client(handler)
    res = client.monitor.meta_ai(
        prompt="hello", country="US", state="CA", include={"markdown": True, "html": True}
    )

    assert seen["url"] == "https://api.cloro.dev/v1/monitor/meta-ai"
    assert seen["body"] == {
        "prompt": "hello",
        "country": "US",
        "state": "CA",
        "include": {"markdown": True, "html": True},
    }
    assert res["result"]["citationPills"][0]["citationPillId"] == 1


def test_monitor_meta_ai_drops_unset_state():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.meta_ai(prompt="x", country="GB")
    assert seen["body"] == {"prompt": "x", "country": "GB"}


def test_async_create_meta_ai_task():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "task": {"id": "t-4", "taskType": "META_AI", "status": "QUEUED",
                         "priority": 1, "createdAt": "2026-11-28T12:00:00.000Z"},
                "credits": {"creditsToCharge": 4, "creditsCharged": None},
            },
        )

    client = make_client(handler)
    task = client.async_tasks.create(
        task_type="META_AI", payload={"prompt": "x", "country": "US"}
    )
    assert seen["body"] == {"taskType": "META_AI", "payload": {"prompt": "x", "country": "US"}}
    assert task.task_type == "META_AI"


def test_countries_for_meta_ai():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(200, json=["US", "GB"])

    client = make_client(handler)
    client.countries(model="meta_ai")
    assert seen["url"] == "https://api.cloro.dev/v1/countries?model=meta_ai"


def test_monitor_bing_request_and_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "organicResults": [
                        {"position": 1, "title": "A", "link": "https://a.example",
                         "displayedLink": "a.example", "snippet": "s", "page": 1}
                    ],
                    "aioverview": {"text": "hi", "sources": [], "markdown": "hi"},
                },
            },
        )

    client = make_client(handler)
    res = client.monitor.bing(
        query="best crm", country="US", include={"html": True, "aioverview": {"markdown": True}}
    )

    assert seen["url"] == "https://api.cloro.dev/v1/monitor/bing"
    assert seen["body"] == {
        "query": "best crm",
        "country": "US",
        "include": {"html": True, "aioverview": {"markdown": True}},
    }
    assert res["result"]["organicResults"][0]["link"] == "https://a.example"
    assert res["result"]["aioverview"]["markdown"] == "hi"


def test_async_create_bing_task():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "task": {"id": "t-3", "taskType": "BING", "status": "QUEUED",
                         "priority": 1, "createdAt": "2026-11-21T12:00:00.000Z"},
                "credits": {"creditsToCharge": 3, "creditsCharged": None},
            },
        )

    client = make_client(handler)
    task = client.async_tasks.create(task_type="BING", payload={"query": "x", "country": "US"})
    assert seen["body"] == {"taskType": "BING", "payload": {"query": "x", "country": "US"}}
    assert task.task_type == "BING"


def test_discontinued_engines_are_not_exposed():
    client = Cloro(api_key="sk_test")
    assert not hasattr(client.monitor, "copilot")
    assert not hasattr(client.monitor, "perplexity")


def test_none_values_are_dropped_from_body():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"success": True, "result": {}})

    client = make_client(handler)
    client.monitor.chatgpt(prompt="x", country="US")  # include omitted
    assert "include" not in seen["body"]


def test_status_error_mapping():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "bad key"}})

    client = make_client(handler)
    with pytest.raises(AuthenticationError) as exc:
        client.monitor.chatgpt(prompt="x", country="US")
    assert exc.value.status_code == 401
    assert "bad key" in str(exc.value)


def test_rate_limit_retries_then_succeeds():
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow down"})
        return httpx.Response(200, json={"success": True, "result": {"text": "ok"}})

    client = make_client(handler, max_retries=2)
    res = client.monitor.chatgpt(prompt="x", country="US")
    assert res["result"]["text"] == "ok"
    assert calls["n"] == 2


def test_rate_limit_exhausts_retries():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow down"})

    client = make_client(handler, max_retries=1)
    with pytest.raises(RateLimitError):
        client.monitor.chatgpt(prompt="x", country="US")


def test_async_create_returns_task():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "success": True,
                "task": {"id": "t-1", "taskType": "CHATGPT", "status": "QUEUED", "priority": 1,
                         "createdAt": "2026-04-09T15:00:00.000Z"},
                "credits": {"creditsToCharge": 5, "creditsCharged": None},
            },
        )

    client = make_client(handler)
    task = client.async_tasks.create(task_type="CHATGPT", payload={"prompt": "x", "country": "US"})
    assert isinstance(task, cloro.AsyncTask)
    assert task.id == "t-1"
    assert task.status == "QUEUED"


def test_async_wait_polls_until_completed():
    states = iter(["QUEUED", "PROCESSING", "COMPLETED"])

    def handler(request: httpx.Request) -> httpx.Response:
        state = next(states)
        body = {"task": {"id": "t-1", "status": state}, "credits": {"creditsToCharge": 5,
                "creditsCharged": 5 if state == "COMPLETED" else None}}
        if state == "COMPLETED":
            body["response"] = {"success": True, "result": {"text": "done"}}
        return httpx.Response(200, json=body)

    client = make_client(handler)
    result = client.async_tasks.wait("t-1", poll_interval=0.0, backoff=1.0)
    assert result["task"]["status"] == "COMPLETED"
    assert result["response"]["result"]["text"] == "done"


def test_async_wait_raises_on_failed():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"task": {"id": "t-1", "status": "FAILED"},
                                          "credits": {"creditsToCharge": 5, "creditsCharged": 0}})

    client = make_client(handler)
    with pytest.raises(TaskFailedError):
        client.async_tasks.wait("t-1", poll_interval=0.0)


def test_async_wait_times_out():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "task": {"id": "t-1", "status": "QUEUED"},
            "credits": {"creditsToCharge": 5, "creditsCharged": None},
        })

    client = make_client(handler)
    with pytest.raises(TaskTimeoutError):
        client.async_tasks.wait("t-1", poll_interval=0.0, timeout=0.0)


def test_create_batch_returns_results():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={
            "success": True,
            "summary": {"total": 2, "succeeded": 1, "failed": 1},
            "results": [
                {"success": True, "index": 0, "task": {"id": "t-1", "status": "QUEUED"},
                 "credits": {"creditsToCharge": 5, "creditsCharged": None}},
                {"success": False, "index": 1, "error": {"code": "VALIDATION_ERROR",
                 "message": "bad", "timestamp": "2026-04-09T15:00:00.000Z"}},
            ],
        })

    client = make_client(handler)
    results = client.async_tasks.create_batch([
        {"task_type": "CHATGPT", "payload": {"prompt": "a", "country": "US"}},
        {"task_type": "CHATGPT", "payload": {}},
    ])
    assert len(results) == 2
    assert results[0]["task"]["id"] == "t-1"
    assert results[1]["error"]["code"] == "VALIDATION_ERROR"


def test_states_sends_country():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json=[{"code": "CA", "name": "California"}])

    client = make_client(handler)
    assert client.states() == [{"code": "CA", "name": "California"}]
    client.states(country="GB")
    assert seen == [
        "https://api.cloro.dev/v1/states?country=US",
        "https://api.cloro.dev/v1/states?country=GB",
    ]


# -- retries --------------------------------------------------------------


@pytest.fixture(autouse=True)
def no_backoff_sleep(monkeypatch):
    monkeypatch.setattr("cloro._client.time.sleep", lambda _s: None)


def counting_handler(*outcomes):
    """Return a handler that gives each outcome in turn, and a call counter.

    An outcome is an exception class to raise, or a status code to return.
    The last outcome repeats.
    """
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        outcome = outcomes[min(calls["n"], len(outcomes) - 1)]
        calls["n"] += 1
        if isinstance(outcome, type):
            raise outcome("boom", request=request)
        return httpx.Response(outcome, json={"success": outcome == 200})

    return handler, calls


def test_monitor_does_not_retry_read_timeout():
    handler, calls = counting_handler(httpx.ReadTimeout, 200)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APITimeoutError):
        client.monitor.chatgpt(prompt="x", country="US")
    assert calls["n"] == 1


def test_monitor_does_not_retry_after_the_request_was_sent():
    handler, calls = counting_handler(httpx.RemoteProtocolError, 200)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APIConnectionError):
        client.monitor.chatgpt(prompt="x", country="US")
    assert calls["n"] == 1


@pytest.mark.parametrize("exc", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout])
def test_monitor_retries_when_the_request_was_not_sent(exc):
    handler, calls = counting_handler(exc, 200)
    client = make_client(handler, max_retries=2)
    assert client.monitor.chatgpt(prompt="x", country="US")["success"] is True
    assert calls["n"] == 2


@pytest.mark.parametrize("status", [502, 504])
def test_monitor_does_not_retry_gateway_errors(status):
    handler, calls = counting_handler(status, 200)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.InternalServerError):
        client.monitor.chatgpt(prompt="x", country="US")
    assert calls["n"] == 1


@pytest.mark.parametrize("status", [500, 503])
def test_monitor_retries_errors_that_did_not_charge(status):
    handler, calls = counting_handler(status, 200)
    client = make_client(handler, max_retries=2)
    assert client.monitor.chatgpt(prompt="x", country="US")["success"] is True
    assert calls["n"] == 2


@pytest.mark.parametrize("outcome", [httpx.ReadTimeout, 502])
def test_get_retries_timeouts_and_gateway_errors(outcome):
    handler, calls = counting_handler(outcome, 200)
    client = make_client(handler, max_retries=2)
    client.countries()
    assert calls["n"] == 2


def test_async_create_retries_timeout_only_with_idempotency_key():
    handler, calls = counting_handler(httpx.ReadTimeout)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APITimeoutError):
        client.async_tasks.create(task_type="CHATGPT", payload={"prompt": "x", "country": "US"})
    assert calls["n"] == 1

    handler, calls = counting_handler(httpx.ReadTimeout)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APITimeoutError):
        client.async_tasks.create(
            task_type="CHATGPT", payload={"prompt": "x", "country": "US"}, idempotency_key="k-1"
        )
    assert calls["n"] == 3


def test_async_batch_retries_timeout_only_when_every_task_has_a_key():
    task = {"task_type": "CHATGPT", "payload": {"prompt": "x", "country": "US"}}

    handler, calls = counting_handler(httpx.ReadTimeout)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APITimeoutError):
        client.async_tasks.create_batch([{**task, "idempotency_key": "k-1"}, task])
    assert calls["n"] == 1

    handler, calls = counting_handler(httpx.ReadTimeout)
    client = make_client(handler, max_retries=2)
    with pytest.raises(cloro.APITimeoutError):
        client.async_tasks.create_batch(
            [{**task, "idempotency_key": "k-1"}, {**task, "idempotencyKey": "k-2"}]
        )
    assert calls["n"] == 3
