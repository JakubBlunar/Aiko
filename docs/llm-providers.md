# LLM providers

Aiko's LLM layer is **catalogue-based**: you save N providers (each
with its own URL + key + headers) into `llm.providers`, then map
roles like `main_chat` and `worker_default` to them through
`llm.routes`. Two routes pointing at the same provider share a
single underlying connection through the shared client cache.

**Settings → Models → LLM routes** lists each running model route that leaves
loopback, its destination and the data it handles. Background workers can send
transcripts, memories and titles. Public worker and live policy destinations
require separate permission for that origin. Research drafts keep their
private-network check even when a
public worker has permission for other tasks.

The embedding control uses the same provider catalogue. Embedding sends raw
messages, memories and document chunks to the selected Ollama endpoint. Every
non-loopback embedding destination, including a LAN or Docker host, requires
confirmation. Revoking permission stops future network requests immediately.
Changing the embedding provider or model takes effect on restart, when the
recall index can check its model and vector dimensions. The panel distinguishes
the active destination from a saved change waiting for restart.

Switch between providers at runtime from **Settings → Models → Routes** — no
restart required. Models includes these subtabs:

1. **Routes** — the role → provider/model table. One row
   per active role; pick a provider, a model, a context window, a
   max-tokens budget. Saving rebuilds the live clients immediately.
2. **Providers** — the catalogue list: add from a template,
   edit, test credentials, delete entries.
3. **Usage** — Venice account tokens, prompt caching, billed request
   counts, spend, balances and current prices. Billing access requires a separate
   Admin key; see [Provider usage](provider-usage.md) for setup and accounting scope.
4. **Diagnostics** — context use, latency, prompt inspection and UI debug logs.

Each role targets a provider independently, so a Gemini free-tier
quota survives a long conversation by keeping `worker_default` on
`local_ollama` while `main_chat` runs on Gemini.

For a local Ollama workflow, the route's temperature sets the default for
structured planning, evidence review and report calls. An empty value uses
zero. An individual operation can specify its own temperature. The two local
roles can share a GPU gate and use different sampling settings.

Settings → Routes → Test sends a short prompt to the selected model. For
Ollama, the test passes an explicit route context window to the loader. A
successful reply confirms the short test worked. The route shows suggested
changes for authentication, connectivity, quota, model, memory and context
errors, with provider details available below.

## Curated presets

| Preset | Provider | Endpoint | Recommended models | Free tier |
|---|---|---|---|---|
| **Local Ollama** | `ollama` | `http://127.0.0.1:11434` | `qwen3.5:9b`, `jaahas/qwen3.5-uncensored:9b`, `qwen3.6:27b` | Unlimited (runs on your machine) |
| **Ollama Cloud** | `ollama` | `https://ollama.com` | `llama3.1:70b`, `qwen2.5:72b` | Paid plan required |
| **Google Gemini** | `openai_compatible` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3.6-flash`, `gemini-2.5-flash-lite` | Yes (rate-limited) |
| **OpenAI** | `openai_compatible` | `https://api.openai.com/v1` | `gpt-4o-mini`, `gpt-4o`, `gpt-4.1-mini` | Paid (no free tier) |
| **Groq** | `openai_compatible` | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` | 30 req/min |
| **OpenRouter** | `openai_compatible` | `https://openrouter.ai/api/v1` | `anthropic/claude-3.5-sonnet`, `openai/gpt-4o-mini`, `google/gemini-2.5-flash` | Pay-per-token (some free) |
| **Custom** | either | (bring your own) | (free-text) | — |

The catalogue is served verbatim by `GET /api/llm/presets`; the React
drawer renders one card per template under **Add provider**. Picking a
card pre-fills the endpoint URL and links out to wherever that provider
hands out API keys, so the common path is "click → paste API key →
Save → assign it to a role".

The Local Ollama preset pins `default_context_window` to 65 536 rather
than leaving it on auto-detect. Auto-detect asks Ollama for the model's
advertised maximum, and recent Qwen tags advertise 256 k — a KV cache
that size doesn't fit on a consumer GPU alongside the weights.

## Gemini walkthrough (free-tier)

1. Visit [ai.google.dev](https://ai.google.dev), grab a free API key.
2. Open **Settings → Models → Providers → + Add provider** and
   click the **Google Gemini** card.
3. Hit **Edit** on the new row and paste the key into **API key** (a
   password input; the key is never echoed back through any GET
   endpoint), then **Save**.
4. Click **Test** on the row. A green toast with the latency in ms
   means everything is wired correctly; a red one shows Gemini's
   verbatim error (most often `unauthorized` for a typo'd key).
5. In **Role assignments**, set `main_chat`'s provider to Gemini. The
   **Model** combobox suggests `/v1/models` plus the preset's curated
   names — see the model table below.
6. Click **Save** on the row. The change takes effect on your next
   message — no restart needed.

Leave `worker_default` and `workflow` pointed at `local_ollama`.
Background workers (reflection, dream, memory extraction, belief
inference, ~24 jobs total) fire many times per hour and would drain a
free-tier daily budget in well under an hour. Point them at Gemini too
if you'd rather not run a local model at all — the remote provider's
quota is on you in that case.

## Venice AI (uncensored chat)

Venice exposes an OpenAI-compatible Chat Completions API. Add a saved provider
with base URL `https://api.venice.ai/api/v1`, kind `openai_compatible`, and API
style `chat_completions`. Set `api_key_env` to `AIKO_VENICE_API_KEY` to keep the
credential out of the config file. The backend process must inherit that
environment variable; restart it after setting the variable if necessary.

### DeepSeek V4.1 Flash Uncensored: recommended chat starting point

Tested on 23 October 2026 with model ID `deepseek-v4-1-flash-uncensored`.
For `main_chat`, start with provider `venice`, reasoning effort `low`,
context window `256000`, and maximum completion tokens `1024`. Keep worker,
workflow and embedding assignments independent; changing the chat model does
not require moving background jobs to a paid provider.

An isolated Docker check passed streaming replies, conversation recall, native
tool-call/result round trips and simple structured output. Warm ordinary
replies completed in roughly one second; a time-tool turn took roughly three
seconds. These are small-sample observations, not latency guarantees or a
full evaluation of the cognitive workers and long-term companion behavior.

The existing stable prompt-prefix ordering works with Venice's automatic
cache. Warm requests exceeded 95% cached input in some checks, but cache hits
varied; no additional cache-key strategy was needed. Reasoning consumes the
completion allowance, so very small output limits can leave no visible reply.
The larger advertised context window was not fully tested.

Provider-independent reply cleanup removes echoed leading history-age labels
before chat display, speech dispatch and transcript storage. Prompt guidance
also distinguishes those labels from dialogue and discourages invented shared
history. Clear closing messages end previous-tool continuity, avoiding repeated
lookups after a goodbye while preserving substantive follow-ups and pending work.

Only this summary is retained. Raw evaluation outputs, conversation samples,
request traces, configuration snapshots and reproduction artifacts were removed.

#### Follow-up review: stream integrity and remaining migration checks

Synthetic regressions found shared client gaps, rather than demonstrated
DeepSeek service failures. Chat Completions now rejects in-stream provider
errors, explicit refusal signals, streams ending without a completion signal,
and reasoning-only replies with no answer. These failures do not commit an
assistant transcript or reach the normal completed-turn learning path. Already
streamed text/audio cannot be recalled if an error arrives later.

Inline thinking blocks are filtered incrementally before reply tags can be
interpreted, matching the existing non-streaming cleanup. Separate
`reasoning_content` remains private. SSE decoding is explicitly UTF-8, including
servers that omit their charset, as required by the
[SSE standard](https://html.spec.whatwg.org/multipage/server-sent-events.html#parsing-an-event-stream).
Only possible tag suffixes wait; ordinary replies still stream immediately.

The Chat Completions prose stream also filters serialized DSML tool-call
envelopes before text reaches chat, speech or memory extraction. If a normal
chat turn returns only such an envelope, the client requests prose once more
using the tool results already in the conversation. Only the structured tool
phase can perform actions. A second markup-only response takes the existing
empty-answer error path.

The first three follow-ups are implemented:

- **Learning provenance:** each attempt records its provider, model, route
  fingerprint and completion status in SQLite's additive `turn_outcomes` table.
  Completed assistant messages and their provenance commit atomically. Cancelled,
  truncated, empty, failed and explicitly blocked replies do not enter saved
  assistant history or normal affect/trust/tag learning. The user's message is
  retained. Reflection memories carry their source; delayed writes recheck that
  the completed source still exists. Existing legacy evidence stays unknown.
  The route fingerprint identifies configuration, not a provider's model weights.
  Plain-text declines still cannot be reliably classified from wording alone. See
  [K107](../backlog/personality/patterns.md#k107-provider-outcomes-are-not-character-evidence).
- **Tool argument validation:** malformed JSON stays an error through OpenAI,
  Responses and Ollama parsing; it cannot execute a no-argument tool by becoming
  an empty object. The registry validates required fields, types, enums, bounds
  and nested values before execution, with no type coercion. Named parameter
  schemas reject extra fields unless explicitly extensible. Errors retain the
  original call ID so a later decision round can correct the call. Existing
  per-tool checks and decision-round limits remain in force. This adds no
  automatic replay of completed tool actions.
- **Reasoning-aware metrics:** Chat Completions and Responses record reported
  reasoning tokens separately, including streaming calls. Completion/billing
  totals stay intact; answer throughput subtracts reasoning when the split is
  known. Diagnostics and the context popover expose both counts. Missing details
  display as `Not reported`, including a merged turn where any nonempty call
  lacks a split; such turns retain the previous completion-rate fallback.
  Venice documents the token breakdown in its
  [reasoning guide](https://docs.venice.ai/guides/features/reasoning-models).

Still awaiting the user's longer behavioral check:

- **Behavior across several turns:** compare retained corrections, shared-history
  grounding, affection preferences, quiet goodbyes and interrupted speech with
  the cognitive features enabled. The earlier minimal controller check did not
  establish those properties. Use synthetic sessions, equal budgets and human
  review of tone; keep only aggregate notes in this document.

No inference request or live conversation was needed for this follow-up source
review and deterministic regression checks. No raw evaluation artifacts were
recreated. Low reasoning and the existing cache strategy remain the starting point.
Validation includes 225 targeted Python tests, representative database,
memory, tool, sleep and provider-switch integrations, 171 related frontend
tests, and `npm run lint`. Shared database/client imports make the selector
reach 384 test files, so representative integrations were used instead of the
full suite. Rebuild/restart the backend image and refresh the frontend to load
the changes; the running installation was not changed by these checks.

### GLM 4.7 Flash Heretic

For GLM 4.7 Flash Heretic, assign this route after testing the provider:

```json
{
  "main_chat": {
    "provider_id": "venice",
    "model": "olafangensan-glm-4.7-flash-heretic",
    "context_window": 200000,
    "max_tokens": 4096,
    "temperature": null,
    "reasoning_effort": "low"
  }
}
```

Keep the existing worker, workflow, and embedding routes unless you also intend
to move those calls to the paid API. Keep the previous chat provider saved so
you can switch back without rebuilding its credentials.

On the direct `api.venice.ai` endpoint, Aiko disables Venice's additional system
prompt so the configured persona remains authoritative. Configured reasoning
effort is sent on reply calls; tool-selection calls use `none` to protect their
small completion budget. Leave reasoning effort unset for Venice models that
do not support it. These adjustments are host-specific and do not apply to an
OpenRouter endpoint hosting the same model family.

GLM 4.7 Flash Heretic on this direct endpoint uses `tool_choice: "auto"` and a
focused instruction on the pre-stream tool-selection pass only. With a full
companion context, forced `required` picks returned an opening bracket and
padding until the 512-token cap, not a native function call, even with reasoning
disabled. Automatic selection also needs the focused instruction to avoid a
conversational answer instead of a call. The ordinary reply prompt is unchanged.
Restart the backend after updating this client code; a route edit does not reload
Python modules.

Check the exact hosted model's `supportsFunctionCalling` flag in
[Venice's model catalogue](https://docs.venice.ai/models/overview). Model-family
support alone does not establish that a particular endpoint accepts tools.
Verify both streaming replies and a native tool-call/result round trip before
replacing a working chat route. Reasoning shares the completion budget with the
visible answer. Use 4096 tokens with low reasoning as a starting point: the
1024-token cap passed tiny connectivity probes but exhausted its allowance
before producing any visible text on actual Aiko turns. The budget is a ceiling,
not a requested reply length. If latency matters more than deliberation, this
model also accepts `reasoning_effort: "none"`.

Venice API usage requires spendable credits and an allowance on the API key.
A `402` response saying `API key USD spend limit exceeded` means that key's
configured spending limit is exhausted, even if the account still has credits.
Adjust it in [Venice API settings](https://venice.ai/settings/api) before
retrying; changing the model or resending the request will not fix the limit.

## LM Studio on another machine

This is a good fit for Aiko's role-based routing. A Mac can serve one or more
worker models over the LAN while the Windows GPU remains available for
`main_chat` and the larger `workflow` model. LM Studio exposes an
OpenAI-compatible endpoint, so the basic arrangement works with the existing
`openai_compatible` client; no vendor SDK or LangChain integration is needed.

The recommended split for a 32 GB Apple Silicon Mac is:

| Role | Host | Suggested purpose |
| --- | --- | --- |
| `main_chat` | Existing Windows Ollama/provider | Conversation |
| `workflow` | Existing Windows Ollama/provider | Larger goal-planning model and agent jobs |
| `worker_default` | LM Studio on the Mac | Extraction, summarisation and maintenance workers |
| `live_policy` | LM Studio on the Mac, optional second model | Small, low-latency Live policy decisions |

Whether two particular models fit at once depends on their quantisation, context
length, KV cache and LM Studio runtime. "32 GB RAM" is not by itself a guarantee.
Start with conservative context windows, load both, and inspect macOS memory
pressure before increasing either. On Apple Silicon an MLX build is often the
natural first model variant, but Aiko only sees the server API and does not
depend on GGUF versus MLX.

### LM Studio setup

1. Install/load the desired models on the Mac. Record the exact identifiers LM
  Studio reports; Aiko must send those identifiers verbatim.
2. In LM Studio's server settings, enable **Serve on Local Network**, choose a
  stable port (default `1234`) and enable **Require Authentication**. The CLI
  equivalent for the network bind is `lms server start --bind 0.0.0.0`.
3. Give the Mac a DHCP reservation or stable hostname. Prefer a trusted private
  LAN; the endpoint is plain HTTP unless a reverse proxy/VPN adds TLS. Do not
  expose port 1234 to the internet.
4. Permit inbound TCP 1234 in the Mac firewall only from the trusted subnet or
  Aiko host. From Windows, verify `http://<mac-address>:1234/v1/models` before
  editing Aiko.
5. Add one Aiko provider with kind `openai_compatible`, base URL
  `http://<mac-address>:1234/v1`, API style `chat_completions`, the LM Studio
  token, and a generous inference timeout. Assign the Mac model ids to the
  worker routes.

Illustrative `config/user.json` fragment (merge with the existing catalogue and
route rows; do not replace unrelated settings):

```json
{
  "llm": {
   "providers": [
    {
      "id": "mac_lmstudio",
      "name": "Mac LM Studio",
      "kind": "openai_compatible",
      "base_url": "http://aiko-mac.local:1234/v1",
      "api_key_env": "LM_STUDIO_API_TOKEN",
      "timeout_seconds": 600,
      "api_style": "chat_completions"
    }
   ],
   "routes": {
    "worker_default": {
      "provider_id": "mac_lmstudio",
      "model": "<worker-model-id>",
      "context_window": 32768,
      "max_tokens": 1024,
      "contention_group": "mac-lmstudio"
    },
    "live_policy": {
      "provider_id": "mac_lmstudio",
      "model": "<small-live-model-id>",
      "context_window": 16384,
      "max_tokens": 512,
      "temperature": 0,
      "contention_group": "mac-lmstudio"
    }
   }
  }
}
```

Keep the existing `main_chat` and `workflow` rows in the real file. The example
uses an environment-backed token so it does not put a credential in JSON; using
the Settings drawer stores a write-only credential through Aiko's normal secret
path instead.

Ollama workers, workflows and Live policy on the worker's endpoint share its
priority gate by default, including when they use different model tags. The
default gate capacity is one generating request and covers an entire stream.

Use the same `contention_group` on both Mac LM Studio routes. Aiko otherwise treats two
model ids as independent resources and may ask them to infer concurrently. They
share one Mac and its unified memory bandwidth, so serial admission is the safe
starting point even when both sets of weights remain loaded. `live_policy` keeps
its higher priority within that shared gate. Raise concurrency only after
measuring memory pressure, throughput and Live latency.

### Cold loads and timeouts today

LM Studio supports just-in-time loading and defaults JIT-loaded models to a
60-minute idle TTL. It also exposes native model management endpoints:
`POST /api/v1/models/load`, `POST /api/v1/models/unload`, and model state from
`GET /api/v0/models`. Loading can specify context length and returns the load
time and effective configuration.

Aiko does **not currently call those native endpoints**. The provider's
`keep_alive` field is Ollama-only and is deliberately ignored by
`OpenAICompatibleClient`; setting it to `-1` will not keep an LM Studio model
loaded. Aiko's provider connection test sends a tiny real completion, so testing
each model will trigger a cold JIT load, but it is a manual warm-up rather than a
startup contract.

`timeout_seconds` is currently one provider-wide HTTP timeout for connection,
model load and generation. Setting it to `600` is a reasonable first cold-load
allowance, but it also means an unreachable Mac can take too long to fail. Once
both models are already loaded, reduce it based on observed worst-case worker
latency (often back toward the shipped `300`). A long timeout does not keep the
model resident and does not make a dead LAN connection healthy.

For the first deployment, prefer one of these operational approaches:

- Load both models in LM Studio before starting Aiko and set LM Studio's idle
  TTL long enough for the expected quiet periods.
- Run explicit load calls on the Mac after its server starts, using the same
  context lengths as Aiko's route budgets, then start Aiko.
- Allow JIT loading and accept the first worker call's cold-start delay, with a
  600-second Aiko provider timeout. This is the least predictable option.

Do not use periodic dummy prompts as the final keep-warm mechanism. They spend
compute, distort usage telemetry and can contend with actual worker requests.
An explicit load/TTL lifecycle is cheaper and observable.

### JSON output and reasoning

Set the provider's `dialect` to `lm_studio` for JSON-producing workers, not
only for native prewarm. LM Studio rejects `response_format.type=json_object`;
Aiko maps schema-less JSON requests to an unrestricted object `json_schema`
for this dialect. Explicit schemas, including Live policy's schema, remain
unchanged. This applies to both streaming and non-streaming Chat Completions.

For Qwen3.5 used by `live_policy`, the **Reasoning Parsing** start/end strings
only separate reasoning from answer text; they do not disable thinking.
The model's Jinja template opens `<think>` by default. In **My Models**, open
the 4B model's gear, override **Prompt Template** using its existing Jinja
template, and prepend:

```jinja
{%- set enable_thinking = false %}
```

Keep the rest of the template intact, save the per-model default, and reload
the 4B model. If Prompt Template is hidden in the Advanced Configuration
sidebar, right-click that sidebar and select **Always Show Prompt Template**.
This selects the template's empty, closed thinking block before generation.
See [LM Studio's prompt-template guide](https://lmstudio.ai/docs/app/advanced/prompt-template).

Aiko's `think=False` does not currently disable reasoning through this
compatible endpoint, and the tested `chat_template_kwargs` request flag was
ignored on this host. With thinking enabled, schema-constrained JSON can
arrive in `reasoning_content` while answer `content` is empty. Aiko does not
promote that reasoning into an answer.

### Aiko-managed prewarm

Native prewarm is an opt-in provider lifecycle feature, not a special case
hidden inside the generic OpenAI client and not hostname sniffing for `1234`.
Select the **LM Studio** provider dialect in Settings, or configure it directly:

```json
{
  "dialect": "lm_studio",
  "prewarm": {
   "enabled": true,
   "roles": ["worker_default", "live_policy"],
  "connect_timeout_seconds": 5,
   "load_timeout_seconds": 900,
   "required": false,
   "max_parallel_loads": 1
  }
}
```

The settings drawer shows per-model readiness and provides an explicit
**Prewarm** action. The same non-blocking diagnostics are available from
`GET /api/llm/lifecycle`; `POST /api/llm/providers/{id}/prewarm` schedules a
fresh state check/load and returns `202` without waiting. The implementation:

1. Start prewarm asynchronously after settings and routes load; app startup and
  chat remain usable while the Mac is offline or loading.
2. Deduplicates `(provider, model, context)` requests, queries LM Studio's native
  `/api/v1/models` state (with `/api/v0/models` fallback for older servers), and
  loads missing models sequentially. Concurrently loading two large models is
  avoidable memory pressure.
3. Applies a short prewarm connect timeout, a separate long model-load timeout,
  and the provider's normal `timeout_seconds` to inference.
4. Pass the route's explicit context length to the load request and compare the
  echoed effective configuration. A loaded instance at the wrong context is not
  silently "warm enough".
5. Record per-role states such as unreachable, loading, ready, degraded and
  failed, including load time, instance id and effective context. Never log the
  token.
6. Retries network/server failures with bounded exponential backoff and checks
  failed hosts again after one minute. A model that does not fit is a persistent
  failure requiring configuration, not an endless retry target.
7. Reconciles immediately after route/model/context/provider changes, checks
  healthy hosts every five minutes for LM Studio restarts, and detects network
  reconnects through the failed-host retry. It never unloads a model.
8. Warm only configured enabled roles. A disabled plugin cannot cause its
  preferred model to load merely by registering a worker.

The first inference can still race prewarm. It waits on the same per-model load
state within the configured load deadline and never starts a second explicit
load. During network backoff it fails fast with the lifecycle reason rather than
spending the provider's full inference timeout repeatedly.

### Failure and fallback policy

Do not silently send private worker prompts to a cloud provider when the Mac is
offline. Default to queue/backoff for maintenance work and surface degraded
health. Conversation-critical workers may skip their optional contribution;
goal workflows stay on their separately configured Windows route. Any fallback
must be explicit per role and re-run data-egress policy before sending content.

The Mac must never be considered a second independent lane merely because it is
remote. The two LM Studio models contend with each other, while the Mac lane and
Windows workflow GPU can genuinely execute in parallel. Aiko's gate telemetry
should be used to verify that this arrangement lowers Windows GPU contention
without building an ever-growing worker backlog.

Suggested acceptance test before relying on it:

1. Cold boot LM Studio and time sequential loading of both configured models.
2. Confirm both show loaded with the intended context lengths and fit without
  swap/memory-pressure warnings.
3. Run a worker and Live-policy request together; verify Aiko serializes them and
  Live gets the next slot.
4. Run a Windows workflow concurrently; verify it is not queued behind the Mac
  worker gate.
5. Let the LM Studio TTL expire, then verify one cold reload completes within the
  configured allowance and does not trigger a retry storm.
6. Stop LM Studio and disconnect the LAN; verify chat stays healthy, maintenance
  backs off, no cloud fallback occurs and diagnostics explain the outage.
7. Restart LM Studio with one model missing or too large; verify partial readiness
  is visible and the healthy model remains usable.

LM Studio references reviewed for this design: [OpenAI-compatible API](https://lmstudio.ai/docs/developer/openai-compat),
[LAN serving](https://lmstudio.ai/docs/developer/core/server/serve-on-network),
[idle TTL](https://lmstudio.ai/docs/developer/core/ttl-and-auto-evict), and
[model loading](https://lmstudio.ai/docs/developer/rest/load).

### Which Gemini model

Aiko's spend is lopsided: a large, mostly stable prompt against a
handful of reply tokens. A real chat turn runs on the order of 15 k
input tokens to a few hundred output ones, so the **input** and
**cached input** columns decide the bill and the output column barely
registers.

| Model | Input $/M | Cached $/M | Output $/M | Notes |
|---|---|---|---|---|
| `gemini-2.5-flash-lite` | 0.10 | 0.025 | 0.40 | Cheapest. Previous generation, and the only tag here that can switch thinking off entirely. |
| `gemini-3.1-flash-lite` | 0.25 | 0.025 | 1.50 | Cheapest current generation; same rates as `gpt-5-mini`. |
| `gemini-3.5-flash-lite` | 0.30 | 0.03 | 2.50 | ~2x the throughput of 3.1 Flash-Lite. Best latency for the money. |
| `gemini-3.6-flash` | 1.50 | 0.15 | 7.50 | The step up in capability, at 6x the input price. |

All four carry a 1 M native window, capped to 128 k here for the same
reason as every other provider (see "Tuning the context window").

**Caching is not automatic in the way OpenAI's is.** Google's implicit
cache only engages on a sufficiently long, byte-identical prefix, which
is exactly what the T0→T6 prompt-block ladder in
[`prompt_assembler.py`](../app/core/session/prompt_assembler.py) is
built to preserve — so the discount lands as long as you don't reorder
prompt blocks per turn. Watch the cached-token share on the first day.

### Reasoning effort on Gemini

Every Gemini from 2.5 onwards is a thinking model, thinking tokens bill
at the **output** rate, and the defaults are not cheap — 3.6 Flash
thinks at `medium` and 3.1 Pro at `high` unless told otherwise. Sending
no `reasoning_effort` therefore buys latency and spend you didn't ask
for, so the client always sends one:

- **Default `low`**, from the preset's `default_reasoning_effort`. Not
  `minimal`: the 3.x Flash tags accept it but 3.1 Pro rejects it, and
  Google's own mapping collapses it to `low` there anyway.
- **The tool-decision pass drops to the floor** for the model's
  generation — `none` on 2.5 (minus Pro), `low` on everything else.
  That pass emits a function name and a little JSON; a reasoning trace
  there is pure latency on every single turn.
- **`none` is clamped to `low`** on models that can't stop thinking
  (all of Gemini 3, plus 2.5 Pro), which otherwise answer
  `400 Invalid reasoning_effort`. So a route carried over from a 2.5
  Flash setup keeps working when you point it at a 3.x tag.
- **Set the route's effort to `omit`** to send nothing at all and let
  Google apply its own default. That's the escape hatch if a new tag
  disagrees with the vocabulary above.
- Gemini 1.5 / 2.0 predate thinking and never receive the parameter.

## Provider catalogue + role mapping

The schema lives in [`app/core/infra/settings.py`](../app/core/infra/settings.py)
as four slotted dataclasses on `AppSettings.llm`:

```python
@dataclass(slots=True)
class LlmProvider:
    id: str                       # stable, unique
    name: str                     # display name
    kind: str                     # "ollama" | "openai_compatible"
    base_url: str
    api_key: str = ""             # explicit (write-only via PUT)
    api_key_env: str = ""         # env-var fallback
    extra_headers: dict[str, str] = field(default_factory=dict)
    timeout_seconds: int = 300
    keep_alive: str = "30m"
    dialect: str = ""             # "" | "lm_studio"
    prewarm: LmStudioPrewarmSettings = field(default_factory=...)
    reasoning_effort: str = ""    # GPT-5 / o-series / Grok
    api_style: str = "auto"       # auto | responses | chat_completions
    think_num_predict_headroom: int = 2048

@dataclass(slots=True)
class LlmRoute:
    provider_id: str              # references LlmProvider.id
    model: str
    context_window: int | None = None
    max_tokens: int = 512
    temperature: float | None = None
    reasoning_effort: str = ""    # overrides the provider's value

@dataclass(slots=True)
class LlmEmbedding:
    provider_id: str = "local_ollama"
    model: str = "qwen3-embedding:0.6b"
    num_ctx: int | None = None    # VRAM lever
    num_gpu: int | None = None    # 0 forces CPU

@dataclass(slots=True)
class LlmSettings:
    providers: list[LlmProvider] = field(default_factory=list)
    routes: dict[str, LlmRoute] = field(default_factory=dict)
    embedding: LlmEmbedding = field(default_factory=LlmEmbedding)
```

Canonical roles are exported from `settings.py` as
`LLM_ROLE_MAIN_CHAT = "main_chat"`,
`LLM_ROLE_WORKER_DEFAULT = "worker_default"` and
`LLM_ROLE_WORKFLOW = "workflow"`. New roles can be added without a
schema change — the table is keyed by role string.

A typical `user.json`:

```json
"llm": {
  "providers": [
    {
      "id": "local_ollama",
      "name": "Local Ollama",
      "kind": "ollama",
      "base_url": "http://127.0.0.1:11434"
    },
    {
      "id": "openai",
      "name": "OpenAI",
      "kind": "openai_compatible",
      "base_url": "https://api.openai.com/v1",
      "api_key_env": "OPENAI_API_KEY"
    }
  ],
  "routes": {
    "main_chat":      { "provider_id": "openai",       "model": "gpt-5-mini", "context_window": 131072 },
    "worker_default": { "provider_id": "local_ollama", "model": "qwen3.5:9b", "context_window": 65536 },
    "workflow":       { "provider_id": "local_ollama", "model": "qwen3.5:9b", "context_window": 65536 }
  },
  "embedding": {
    "provider_id": "local_ollama",
    "model": "qwen3-embedding:0.6b",
    "num_ctx": 2048,
    "num_gpu": 0
  }
}
```

The shipped defaults put all three roles on `qwen3.5:9b` at 65 536
tokens: ~6.6 GB of weights plus a 64 k KV cache is the largest
combination that fits comfortably in 12 GB of VRAM, and one model
across all three roles means Ollama keeps a single copy resident.

### Shared client cache

[`app/llm/factory.py`](../app/llm/factory.py) exposes a `ClientCache`
keyed by `(kind, base_url, resolved_api_key)`. Two routes pointing at
the same provider share one underlying `ChatClient` instance — no
duplicated HTTP connection pools, no duplicated keep-alive cost.
Edit a provider's credentials and the cache slot is invalidated; the
next `get()` rebuilds. App shutdown drains the cache.

Inspect the live cache state from MCP with `get_client_cache_stats()`:

```json
{
  "entries": 1,
  "providers": 2,
  "keys": [
    {"kind": "ollama", "base_url": "http://127.0.0.1:11434",
     "has_api_key": false, "provider_ids": ["local_ollama"]}
  ]
}
```

`entries=1` with `providers=2` means both providers share one slot
— that's the cache earning its keep.

### How the routing works under the hood

`SessionController` keeps two `ChatClient` references side by side:

- `self._chat_client` — used by `TurnRunner` (the live chat path) and
  `ProactiveDirector` (typed/voice proactive nudges), plus
  `SecondThoughtWorker` (the post-reply pass, which reuses the chat
  prompt's cached prefix). Built from
  `routes.main_chat` and the matching `LlmProvider`.
- `self._worker_client` — used by the other background workers
  (`ReflectionWorker`, `DreamWorker`, `MemoryExtractor`,
  `BeliefInferenceWorker`, `MemoryConflictWorker`,
  `IdleFactChecker`, `CuriosityWorker`, `CuriositySeedWorker`,
  `GoalWorker`, `IdleCuriosityWorker`, `ArcSmootherWorker`,
  `MomentDetector`, `NarrativeWeaver`, `PromiseExtractor`,
  `MemoryConsolidator`, `RelationshipPulseWorker`, `UserProfileWorker`,
  `DialogueActTagger`, `AgendaWorker`,
  `SummaryWorker`, and a few more). Built from `routes.worker_default`.

Both implement the structural [`ChatClient`](../app/llm/chat_client.py)
protocol and are built by `build_client_for_route()` — at boot, and
again on every `update_route(...)` call, which rebuilds the whole
topology in place so the workers already holding a reference follow
along.

When `main_chat` and `worker_default` agree on both provider *and*
context window they resolve to the same client. They need separate
instances otherwise: the client's transport carries the default
`num_ctx`, which is what sizes Ollama's KV cache on first load.

`self._ollama` is a back-compat alias for `self._worker_client` — too
many worker init sites (24+) reference it for a one-shot rename to
buy us anything. New code should use the explicit names.

## Migrating from the legacy `chat_llm` / `ollama` config

Both blocks were retired — `llm` is the only LLM config surface. On
the first boot after upgrading, [`_migrate_legacy_llm`](../app/core/infra/settings.py)
synthesises the new block from whatever the old ones held (it runs
whenever `llm.providers` is empty):

1. **Local Ollama** is always created from `ollama.base_url` /
   `ollama.timeout`. Id: `local_ollama`.
2. If `chat_llm.provider` is anything other than `ollama` (or the
   `base_url` doesn't match the local Ollama), a second provider is
   created from the `chat_llm` block. The id comes from
   `chat_llm.provider_preset` when set (`"openai"`, `"gemini"`, …),
   falling back to `"chat_migrated"`.
3. `main_chat` → the chat provider; `worker_default` and `workflow`
   → `local_ollama`. Model + context_window + max_tokens come from
   `chat_llm`; the worker model from `ollama.chat_model`.
4. `ollama.embedding_*` folds into `llm.embedding`.

The result is written to `user.json` and the `chat_llm` / `ollama`
keys are **deleted** — otherwise they'd keep winning the deep merge
and shadowing the block that replaced them. Later boots parse `llm`
directly. Any API key sitting in the retired keychain account is
re-filed onto the `main_chat` provider's account rather than orphaned.

Nothing is required of you, but be aware the migration reads what was
on disk: if you had hand-edited both blocks into disagreement, check
**Settings → Models → Routes** afterwards. Deleting `llm` from `user.json`
re-runs the migration on the next boot only if the legacy keys are
still there; otherwise you fall back to the shipped defaults.

## API key storage (OS keychain)

API keys are **not** written as plaintext to `config/user.json`. They
live in the operating system's secure credential store — Windows
Credential Manager, macOS Keychain, or the Freedesktop Secret Service
on Linux — via the [`keyring`](https://pypi.org/project/keyring/)
package, wrapped by [`app/core/infra/secret_store.py`](../app/core/infra/secret_store.py).

How it works:

- **Write-through.** Every credential save (UI →
  `update_provider_credentials` / `add_provider`) routes the key
  through `secret_store.store_or_passthrough(account, key)`. When a
  keychain backend is present the secret is stashed there and `""` is
  written to disk. When **no** backend is usable (headless box, locked
  keychain) the key falls back to plaintext in `user.json` so it is
  never silently lost.
- **In-memory only.** The resolved key still lives on the in-memory
  `LlmProvider.api_key` dataclass for the life of the process, so every
  read / cache-key / `has_api_key` masking path is unchanged — only
  *persistence* is redirected.
- **Boot migration + hydration.** `SessionController._init_secret_storage`
  (first thing in `__init__`) moves any leftover plaintext key from
  `user.json` into the keychain and blanks it on disk, and conversely
  hydrates an in-memory key from the keychain when the on-disk value is
  blank. A key left under the retired `chat_llm` account is adopted onto
  the `main_chat` provider's account (`provider:<id>`) and the old
  account deleted, so there is no second, drift-prone copy.
- **Accounts.** Service namespace `aiko-assistant`; one account per
  credential — `provider:<id>` per catalogue row.
- **Inert under pytest** so the test suite never touches the developer's
  real keychain (the historical plaintext-config behaviour is preserved
  in tests).

## API key resolution order

When the chat client is built, the in-memory `api_key` is sourced in
this order (the keychain is consulted at boot to populate it — see
above):

1. **Explicit value** in `provider.api_key` (populated via the UI
   write-through, or hydrated from the keychain at boot).
2. **Environment variable** named in `api_key_env`. Empty `api_key_env`
   falls back to a per-host hint (see `_PROVIDER_ENV_HINTS` in
   `session_controller.py` / `factory.py`):
   - `api.openai.com` → `OPENAI_API_KEY`
   - `api.groq.com` → `GROQ_API_KEY`
   - `openrouter.ai` → `OPENROUTER_API_KEY`
   - `api.x.ai` → `XAI_API_KEY`
   - `generativelanguage.googleapis.com` → `GEMINI_API_KEY`
   - `ollama.com` → `OLLAMA_API_KEY`

Setting the key via an environment variable is still supported and also
keeps it out of `config/user.json`. The drawer treats a populated
env-var value the same as a typed-in key — both surface as
`has_api_key: true` in the masked snapshot.

## REST surface

### Catalogue + role mapping

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/llm/providers` | List the saved provider catalogue with credentials masked. |
| `POST` | `/api/llm/providers` | Add a provider. Body: `{template_id?: str, draft: {...}}`. Returns 409 on id collision. |
| `PATCH` | `/api/llm/providers/{id}` | Edit non-credential fields. `api_key` / `api_key_env` are **stripped** here as a safety net. |
| `PUT` | `/api/llm/providers/{id}/credentials` | Replace `api_key` / `api_key_env` on a saved provider. Rejects whitespace in the key. |
| `DELETE` | `/api/llm/providers/{id}` | Delete a provider. 409 when still referenced by a route — retarget the route first. |
| `POST` | `/api/llm/providers/{id}/test` | One-token probe against the saved credentials. Body (optional): `{model?: str, context_window?: int}`. |
| `GET` | `/api/llm/routes` | List role assignments. |
| `PATCH` | `/api/llm/routes/{role}` | Set `provider_id` / `model` / `context_window` / `max_tokens` / `temperature` / `reasoning_effort` for a role. Unspecified keys keep their current value. Persists, then rebuilds the live clients and cascades to the TurnRunner, the proactive director and every worker. 404 when `provider_id` is unknown. |

### Models

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/llm/presets` | Returns the curated template catalogue (the Add-provider cards). Read-only. |
| `GET` | `/api/models?provider=…` | Model list. `provider` is a catalogue provider **id**; omit it for the active chat provider. Prepends the configured model so the dropdown always has a working selection. |
| `GET` | `/api/models/required` | Which locally-hosted models the current routes need, and whether each one is actually downloaded. Unlike `/api/models` this reports the provider's real inventory, so "configured but never pulled" is visible. Backs the first-run model step. |
| `POST` | `/api/models/pull` | Start downloading a model onto an Ollama provider. Body: `{model, provider_id?}`. Returns **202** immediately — a multi-GB pull outlives any HTTP timeout — and streams `model_pull_progress` WS events until one carries `status: "done"` or `status: "error"` (every other `status` is Ollama's own phase string). 409 on a concurrent pull of the same model, 400 for a hosted provider (nothing to download). |
| `POST` | `/api/llm/test-connection` | Dry-run one-token chat ping against **candidate** creds that haven't been saved yet. Never persists, never touches the shared client cache. Use `/api/llm/providers/{id}/test` for a saved provider. |

The `llm_settings_changed` WebSocket event broadcasts every time the
catalogue or the routes change. Payload carries two top-level keys:
`providers` (masked catalogue) and `routes` (role table).

## Provider quirks

- **Gemini's OpenAI-compat layer** does not accept `system` role on
  every model. The `OpenAICompatibleClient` collapses every `system`
  message into the first `user` message (with a blank line as a
  separator) when the configured model starts with `gemini-` or
  `models/gemini-`. The persona is preserved; the wire shape is
  different. The collapsed text still leads the request, so the stable
  prefix Google's implicit cache keys on survives.
- **Gemini has no `/v1/responses` surface**, so its preset pins
  `api_style: "chat_completions"` rather than relying on the model-name
  auto-detection happening not to match a Gemini tag. Reasoning effort
  rides along as a flat `reasoning_effort` field on that surface — see
  "Reasoning effort on Gemini" above.
- **Truncation logging** is unified. Both `OllamaClient` and
  `OpenAICompatibleClient` log a WARNING when the response stops on a
  `length` / `finish_reason: "length"` sentinel, with the same
  `surface=` / `model=` / `completion_tokens=` fields. Grep
  `tail_logs(module_contains="ollama", level="WARNING")` for Ollama
  and `module_contains="openai"` for the remote path.
- **OpenRouter** wants two extra headers for analytics:
  `HTTP-Referer` and `X-Title`. Drop them into **Advanced → Extra
  headers** (JSON object). Empty values are filtered out
  automatically.

## Picking a model — free-text combobox

The Model field in each **Role assignments** row is a free-text
combobox (`<input list>` + `<datalist>`), not a hard `<select>`. That
means:

- The suggestion list shows the **union** of the matching preset's
  `recommended_models` (e.g. for OpenAI: `gpt-5-mini`, `gpt-5-nano`,
  `gpt-4.1-mini`, `gpt-4.1-nano`) and the live `/v1/models` response
  for the chosen provider — so `gpt-5-mini` stays pickable even when
  OpenAI's API doesn't return it for an unverified org.
- You can also **type any model id** the suggestion list doesn't
  contain — a brand-new release, an experimental preview, an
  OpenRouter-prefixed id like `anthropic/claude-3.5-sonnet`, a
  fine-tuned model id, anything. Save accepts it as-is.
- **Test before Save** when you type a custom id. A typo gets caught
  immediately by the provider's `400` / `404` response surfaced under
  the row. Saving an unrecognised id and *then* finding out at the
  next chat turn is the slow path.

## Tuning the context window

The chat path's prompt-assembly budget is resolved at boot and on
every route change with three-step precedence:

1. **Explicit route value** — `llm.routes[role].context_window`,
   editable from the row's **Context window** number input. Set to
   `0` / blank to fall through to the next step. **Recommended for
   local models**: step 2 asks Ollama for the model's advertised
   maximum, and recent Qwen tags advertise 256 k, which won't fit
   in consumer VRAM alongside the weights.
2. **Client lookup** — the active `ChatClient` answers
   `get_context_length(model)`. `OllamaClient` hits `/api/show`
   per model. `OpenAICompatibleClient` consults a static
   prefix-keyed table (see `_CONTEXT_WINDOW_TABLE` in
   [`app/llm/openai_compatible_client.py`](../app/llm/openai_compatible_client.py))
   that maps known cloud model ids to **conservative caps**:

   | Family | Cap | Reason |
   |---|---|---|
   | `gpt-5*` (mini, nano, pro, 5.1, 5.2, 5.4-*, 5.5-*) | 131 072 | Native 400 k, capped at 128 k |
   | `gpt-4.1*` | 131 072 | Native 1 M, capped at 128 k |
   | `gpt-4o*`, `gpt-4-turbo` | 131 072 | Native 128 k |
   | `gpt-4` | 8 192 | Native 8 k |
   | `gpt-3.5-turbo` | 16 385 | Native 16 k |
   | `o1`, `o3`, `o4-mini` | 200 000 | Native 200 k |
   | `gemini-2.5-*` (`models/gemini-2.5-*` also) | 131 072 | Native 1-2 M, capped at 128 k |
   | `llama-3.3-*`, `llama-3.1-*` | 131 072 | Native 128 k |
   | `claude-3*`, `claude-4` (incl. `anthropic/claude-*`) | 200 000 | Native 200 k |
   | unknown | — | falls through to step 3 |

3. **Hardcoded fallback** — `8192`. Only hit when neither the
   override nor the client lookup produces a value (typically only
   for truly unknown remote model ids).

The current source is reported by
`SessionController.context_window_source` (`config`, `client`, or
`fallback`) and surfaces in `get_status` and the Diagnostics tab.

### Why a cap, not the model's true max?

`gpt-4.1-mini`'s real context is 1 M tokens; `gemini-2.5-pro`'s
is 2 M. We cap both at 128 k because:

- **Real conversational use rarely exceeds 50 k.** A 1 M budget
  just gives compaction a permission slip to be lazy.
- **Memory and CPU.** The prompt assembler builds a token-budget
  estimate per provider for every turn — wider budgets are
  measurably slower.
- **Billing cliff.** OpenAI's `gpt-5.4` / `gpt-5.5` long-context
  tier roughly doubles input price above 200 k tokens. Capping
  at 128 k stays firmly in the cheaper short-context column.

You can bump the override up from 131 072 if you genuinely need
more (very long-form chat, in-app document Q&A, etc.) — but the
default makes the typical case both fast and cheap.

## Responses API (`/v1/responses`) for the dotted GPT-5.x line

The original GPT-5 models (`gpt-5`, `gpt-5-mini`, `gpt-5-nano`,
`gpt-5-pro`) and the o-series work fine on `/v1/chat/completions`.
The **decimal-versioned** siblings (`gpt-5.1`, `gpt-5.4-mini`,
`gpt-5.5-*`, …) moved reasoning behind the **Responses API**: on
`/v1/chat/completions` they return

```
400 — Function tools with reasoning_effort are not supported for
gpt-5.4-mini in /v1/chat/completions. Please use /v1/responses instead.
```

So `OpenAICompatibleClient` auto-routes any model matching the dotted
pattern (`_use_responses_api` →
[`app/llm/openai_compatible_client.py`](../app/llm/openai_compatible_client.py))
through `POST /v1/responses` for **every** call — the tool-decision
pass, the streaming reply, JSON workers, and the test-connection probe.
No config flag is needed; pick the model and it just works.

What the client translates between the two shapes:

| Concept | `/v1/chat/completions` | `/v1/responses` |
|---|---|---|
| Messages | `messages: [...]` | `input: [...]` (tool calls become `function_call` / `function_call_output` items) |
| Reasoning | `reasoning_effort: "low"` (flat) | `reasoning: {effort: "low"}` |
| Function tools | `{type:"function", function:{name,...}}` | `{type:"function", name, ...}` (flattened) |
| Forced tool | `tool_choice:{type:"function",function:{name}}` | `{type:"function",name}` |
| Output budget | `max_completion_tokens` | `max_output_tokens` |
| JSON mode | `response_format:{type:"json_object"}` | `text:{format:{type:"json_object"}}` |
| Visible text | `choices[0].message.content` | `output[]` → `message` → `output_text` parts |
| Tool calls | `choices[0].message.tool_calls` | `output[]` → `function_call` items |
| Usage | `prompt_tokens` / `completion_tokens` | `input_tokens` / `output_tokens` |
| Truncation | `finish_reason="length"` | `status="incomplete"` + `incomplete_details.reason="max_output_tokens"` |

**Reasoning-token reserve.** On the Responses API `max_output_tokens`
caps reasoning **and** visible tokens *combined* — a tight budget lets
the reasoning trace eat the whole allowance and return an empty
`incomplete` response. To preserve the caller's intended *visible*
budget (`llm.routes[role].max_tokens` → `num_predict`), the client adds a
per-effort reserve on top of it (`_RESPONSES_REASONING_RESERVE`:
`minimal=256`, `low=1024`, `medium=4096`, `high=8192`, `xhigh=16384`,
`none=0`). It's a ceiling, not a floor — the model only spends what it
needs, so the reserve costs nothing on easy turns and prevents silent
truncation on hard ones.

Temperature is never sent for these models (the reasoning family locks
it to the default and 400s on any other value). The legacy
chat-completions omit-hack (`_tools_with_reasoning_unsupported`) is kept
as a fallback for the rare case a dotted model is forced onto
chat-completions, but the normal path never reaches it.

### Data retention on this surface

`/v1/responses` **stores by default.** Omitting `store` means the
provider keeps the entire request and response as application state for
30 days, retrievable by id and rendered in the vendor's dashboard Logs
tab. That is a bigger deal here than on most APIs that use it, because a
single Aiko request carries the persona, the retrieved memories, chunks
of any uploaded document, the K-series blocks and the recent transcript —
the material the fact-check privacy gate exists to keep out of a *search
query* is in every prompt in full.

So `llm.providers[].store` defaults to `false` and the flag is sent
explicitly either way, making retention a decision that is readable from
the request rather than an inherited default. Three consequences:

- **Reasoning replay needs the encrypted form.** A tool round appends the
  provider's `response.output` back verbatim, reasoning items included
  (`_RESPONSES_OUTPUT_KEY`). Those normally reference server-side state,
  so a stateless request also sends
  `include: ["reasoning.encrypted_content"]` and the provider decrypts it
  in memory for the follow-up. Only tool passes ask for it — nothing
  replays the streaming reply's own output.
- **Prompt caching is unaffected.** It keys on the prefix plus
  `prompt_cache_key`, not on stored state, so the ~90 % discount below
  survives the opt-out.
- **Abuse-monitoring retention is separate** — also 30 days, and no
  request parameter turns it off. `store: false` removes the copy you can
  see in the dashboard, not every copy that exists.

On `/v1/chat/completions` the field is sent only when the host is
`api.openai.com`: OpenAI documents storing chat completions by default
for newer accounts, but the compatible clones we route to (Gemini, Groq,
OpenRouter, llama.cpp) don't all define `store` and a strict one 400s on
an unknown key — losing a turn to protect data that endpoint may not be
keeping.

### What we never send

The Responses API can also run tools *on the provider's side* — web
search, file search, code interpreter, hosted shell, image generation,
computer use, remote MCP. All of them are opt-in through the same `tools`
array, and none of them is reachable from this codebase: the array is
populated only from the per-turn tool registry, whose entries are
`{"type": "function", …}` schemas that `_tools_to_responses` flattens
into function tools. Aiko's own `web_search` is one of those — the model
asks *us* to run it and our DuckDuckGo call happens locally
([`app/llm/search/providers.py`](../app/llm/search/providers.py)). A
hosted tool would need someone to add a literal
`{"type": "web_search"}`-shaped entry, which is worth remembering as the
one line that would move a search off this machine.

## OpenAI prompt caching

OpenAI's API automatically applies a ~90 % discount on cached
**input** tokens — any prefix that exactly matches a previous
request within ~5–10 minutes counts as cached. The cached-input
column in the [official pricing
page](https://openai.com/api/pricing) shows the discounted rate:

| Model | Input | **Cached input** | Output |
|---|---|---|---|
| `gpt-5-mini` | $0.25 / M | $0.025 / M | $2.00 / M |
| `gpt-5-nano` | $0.05 / M | $0.005 / M | $0.40 / M |
| `gpt-4.1-mini` | $0.40 / M | $0.10 / M | $1.60 / M |
| `gpt-4.1-nano` | $0.10 / M | $0.025 / M | $0.40 / M |

Aiko's prompt assembler builds a very stable prefix: the persona
block, RAG memories that aren't churning, the bulk of recent
chat history. So most turns after the first hit OpenAI's cache
on a large fraction of the input.

A realistic per-turn cost at 50 k context + 250 output tokens
(typical for `max_tokens=512`):

| Model | Effective per turn | Per 100 turns |
|---|---|---|
| `gpt-5-nano` | ~$0.0004 | ~$0.04 |
| `gpt-5-mini` | ~$0.0021 | ~$0.21 |
| `gpt-4.1-nano` | ~$0.0015 | ~$0.15 |
| `gpt-4.1-mini` | ~$0.0058 | ~$0.58 |

No code change required — caching is transparent on OpenAI's
side. The prompt assembler is laid out specifically to maximise the
cached prefix, and the per-turn telemetry surfaces the hit-rate so
you can verify it. Three ergonomic notes:

- **Cache TTL is 5–10 min.** A long silence triggers a full-price
  re-warm on the next turn. Aiko's proactive nudges in
  typed-silence mode keep the cache warm "by accident".
- **`prompt_tokens_details.cached_tokens`** is the field the API
  returns to tell you how many input tokens hit the cache. It is
  lifted onto `ChatUsage.cached_tokens` and surfaces in two places:
  the `turn done:` INFO line as `cached=N cached_pct=%.1f` (grep
  `data/app.log` for `cached_pct=` to chart hit-rate over time),
  and the MCP `get_last_response_detail` tool under
  `usage.cached_tokens` / `usage.cached_tokens_pct`.
- **Prefix-stability is enforced in code.** The prompt assembler
  arranges `system_parts` from most-stable (T0) to most-volatile
  (T6); adding a new block in the wrong tier is the single most
  common reason cache-hit-rate stays low. The contract +
  contributor guide live in [`docs/prompt-caching.md`](prompt-caching.md);
  cross-tier invariants are pinned by
  `tests/test_prompt_assembler.py::PromptCachePrefixOrderingTests`.

## See also

- [configuration.md](configuration.md) — cheatsheet for every
  `config/default.json` key.
- [prompt-caching.md](prompt-caching.md) — the prefix-stability
  ladder that drives the cached-input column above, plus the
  contributor guide for adding new prompt blocks without breaking
  the cache.
- [AGENTS.md](../AGENTS.md) — top-level project conventions (the
  "Debugging via logs" section covers the wrong-provider symptom
  and the "Low cache-hit rate on OpenAI" diagnosis flow).
