# cloro Python SDK

The official Python SDK for [**cloro**](https://cloro.com), the API for AI answers.
It returns structured JSON from nine engines: ChatGPT, Google Search, Google News,
Google AI Overview, Google AI Mode, Gemini, Bing Search, Bing AI Mode (Copilot
Search in Bing) and Meta AI. cloro also runs an [MCP server](https://cloro.com/docs/integrations/mcp) that exposes
its monitor endpoints as tools for Claude, Codex, Cursor or your own agent.

cloro also has an official JS SDK,
[`@cloro-dev/cloro`](https://www.npmjs.com/package/@cloro-dev/cloro).

Use the SDK, or [just `curl` it](https://cloro.com/docs): same clean response
either way. The SDK adds typed methods, sensible retries, and a polling helper
for the async task queue so you don't hand-roll it.

## Installation

```bash
pip install cloro
```

Requires Python 3.8+.

## Quickstart

```python
from cloro import Cloro

client = Cloro(api_key="sk_live_...")  # or set CLORO_API_KEY

res = client.monitor.chatgpt(
    prompt="What do you know about Acme Corp?",
    country="US",
    include={"markdown": True},
)

print(res["result"]["text"])
for source in res["result"]["sources"]:
    print(source["position"], source["url"], source["label"])
```

The API key is read from the `CLORO_API_KEY` environment variable when you don't
pass `api_key=`. Get a key (and up to 3,000 free credits a month) at
[dashboard.cloro.com](https://dashboard.cloro.com/).

## Engines

Every engine is a method on `client.monitor`. AI engines take a `prompt`;
Google Search, Google News and Bing Search take a `query`.

```python
client.monitor.chatgpt(prompt="...", country="US")
client.monitor.gemini(prompt="...", country="US")
client.monitor.aimode(prompt="...", country="US")           # Google AI Mode
client.monitor.bing_aimode(prompt="...", country="US")      # Bing AI Mode
client.monitor.meta_ai(prompt="...", country="US")          # Meta AI

client.monitor.google(query="best crm", country="US", pages=1)
client.monitor.google_news(query="acme corp", country="US")
client.monitor.bing(query="best crm", country="US")         # Bing Search
```

Pass `include={...}` to request extra formats: `markdown`, `html`,
`searchQueries`, `shopping`, and more, depending on the engine.

### Bing AI Mode

`bing_aimode()` gets the answer from Bing AI Mode. The
result has `text`, `sources` and `citationPills`. Set `include` to get
`markdown`, or `html` (a URL to the HTML of the page that Bing shows). Use
`state` to target a US state. `state` is valid only with `country="US"`.

```python
res = client.monitor.bing_aimode(
    prompt="best running shoes for flat feet",
    country="US",
    state="CA",
    include={"markdown": True, "html": True},
)

print(res["result"]["text"])
for pill in res["result"]["citationPills"]:
    print(pill["citationPillId"], pill["domain"], pill["url"])
```

The prompt can have a maximum of 3,500 characters after URL encoding. Non-Latin
scripts take more characters when encoded, so the limit for them is lower. A
request costs 4 credits, plus 2 credits for a sync request and 2 credits when
you set `state`. An async task (`BING_AIMODE`) does not have the 2-credit sync
charge. `client.countries(model="bing_aimode")` gives the supported countries.

### Meta AI

`meta_ai()` gets the answer from Meta AI. The result has `text`, `sources` and
`citationPills`. Set `include` to get `markdown`, or `html` (a URL to the HTML
of the page that Meta AI shows). Use `state` to target a US state. `state` is
valid only with `country="US"`.

```python
res = client.monitor.meta_ai(
    prompt="which crm do small agencies use most?",
    country="US",
    include={"markdown": True},
)

print(res["result"]["text"])
for pill in res["result"]["citationPills"]:
    print(pill["citationPillId"], pill["domain"], pill["url"])
```

The prompt can have a maximum of 10,000 characters. A request costs 4 credits,
plus 2 credits for a sync request and 2 credits when you set `state`. An async
task (`META_AI`) does not have the 2-credit sync charge. Meta AI is not
available in CN and RU. `client.countries(model="meta_ai")` gives the supported
countries. Meta AI answers without a login, and it gives no answer to some
product prompts (for example "best X"). Those requests fail, and a retry does
not help.

### Bing Search

`bing()` gets the Bing results with the AI Overview. The result has
`organicResults`, `ads` when the page has ads and, when you request it and Bing
shows one, `aioverview`. They have the same shapes as in Google Search. Set `include` to get `html` (the
results page), or `aioverview`. Set `aioverview` to `True`, or to
`{"markdown": True}` to also get the AI Overview as markdown. `pages` (1 to 10, 2 credits for each
page after the first) and `first` (the result to start at, default 1) select the
results. Bing shows its AI summary only on the first page. Bing Search has no
`state` or `device`. The country selects the Bing market.

```python
res = client.monitor.bing(
    query="best running shoes for flat feet",
    country="US",
    include={"aioverview": {"markdown": True}},
)

for r in res["result"]["organicResults"]:
    print(r["position"], r["link"], r["title"])
if "aioverview" in res["result"]:
    print(res["result"]["aioverview"]["markdown"])
```

The query can have a maximum of 3,500 characters after URL encoding. Non-Latin
scripts take more characters when encoded, so the limit for them is lower. A
request costs 3 credits, plus 2 credits for a sync request and 2 credits when
you set `aioverview`. An async task (`BING`) does not have the 2-credit sync
charge. `client.countries(model="bing")` gives the supported countries.

## Async task queue

For high-volume or long-running work, enqueue tasks and poll them to completion.
`run()` does create-then-wait in one call:

```python
result = client.async_tasks.run(
    task_type="CHATGPT",
    payload={"prompt": "What is cloro?", "country": "US"},
)
print(result["response"])       # present once COMPLETED
print(result["credits"])        # credits reserved / charged
```

Prefer to manage the lifecycle yourself:

```python
task = client.async_tasks.create(
    task_type="GOOGLE",
    payload={"query": "serp api", "country": "US"},
    priority=5,
)
status = client.async_tasks.retrieve(task)   # non-blocking snapshot
result = client.async_tasks.wait(task, timeout=120, poll_interval=2)
```

Batch up to 500 tasks in a single request (results preserve input order):

```python
results = client.async_tasks.create_batch([
    {"task_type": "CHATGPT", "payload": {"prompt": "q1", "country": "US"}},
    {"task_type": "GEMINI", "payload": {"prompt": "q2", "country": "GB"}},
])
for item in results:
    if item["success"]:
        client.async_tasks.wait(item["task"]["id"])
    else:
        print("failed:", item["error"]["message"])
```

Queue-wide status:

```python
client.async_tasks.status()   # queued / processing counts, concurrency usage
```

Valid `task_type` values: `CHATGPT`, `GEMINI`, `AIMODE`, `BING_AIMODE`,
`GOOGLE`, `GOOGLE_NEWS`, `BING`, `META_AI`.

## Configuration

```python
client = Cloro(
    api_key="sk_live_...",
    base_url="https://api.cloro.dev",  # override if needed
    timeout=320.0,                      # per-request seconds (the default)
    max_retries=2,                      # timeouts, connection errors, 429/5xx
)
```

A request that can charge credits twice is retried only when the server cannot
have run it. A `client.monitor.*` call, or an async task without an
`idempotency_key`, is retried when the connection did not open, and on a 429,
500 or 503. It is not retried after a timeout, a dropped connection, a 502 or a
504, because the server can complete the first request and charge for it. Use
the async queue with an `idempotency_key` if you want retries in those cases.

The client is a context manager and pools connections:

```python
with Cloro() as client:
    client.monitor.chatgpt(prompt="...", country="US")
```

## Error handling

All errors subclass `CloroError`. HTTP failures map to status-specific types:

```python
from cloro import Cloro, AuthenticationError, RateLimitError, CloroError

try:
    client.monitor.chatgpt(prompt="...", country="US")
except AuthenticationError:
    ...  # 401 — bad or missing API key
except RateLimitError as e:
    ...  # 429 — back off and retry
except CloroError as e:
    ...  # everything else
```

`BadRequestError` (400), `PermissionDeniedError` (403), `NotFoundError` (404),
`ConflictError` (409), and `InternalServerError` (5xx) are also available, along
with `TaskFailedError` / `TaskTimeoutError` from the poller and
`APITimeoutError` / `APIConnectionError` from the transport.

## Reference data

```python
client.countries()             # supported countries
client.countries(model="chatgpt")
client.countries(model="bing_aimode")
client.countries(model="bing")
client.countries(model="meta_ai")
client.states()                # US states for the `state` field (ChatGPT, Gemini, Bing AI Mode, Meta AI)
client.states(country="US")    # the same, with the country given
```

## Links

- [cloro.com](https://cloro.com): the hosted SERP + AI answer-engine API
- [SERP API](https://cloro.com/serp-api/): the Google Search endpoint this SDK wraps
- [Python guide](https://cloro.com/integrations/python/): quickstart, recipes, and production patterns
- [Docs](https://cloro.com/docs) and [API reference (OpenAPI)](https://cloro.com/docs/api-reference/openapi.json)
- [Pricing](https://cloro.com/pricing/) · [Dashboard](https://dashboard.cloro.com/)
- TypeScript SDK: [cloro-node](https://github.com/cloro-dev/cloro-node)

## License

MIT
