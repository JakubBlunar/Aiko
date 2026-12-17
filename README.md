# Aiko

**A local-first AI companion who remembers your conversations, forms opinions of her own, and has a life between visits.**

Talk or type to Aiko. She speaks through a 3D avatar, keeps a journal, and tends a simulated home you can share. A conversation can carry across days. If you correct something she misunderstood, she can revisit the memory and the ideas she drew from it.

Aiko can run on your computer with Ollama, local voice and local memory. You can also configure remote models and web lookups. In Settings you can see which active model routes leave your device and what they receive. [Model routes and privacy](docs/llm-providers.md)

---

## Meet Aiko

### She remembers what happened

- **Memories have sources.** Aiko can keep track of who did something, what they acted on, and when you told her about it. A borrowed camera can stay a borrowed camera. In the Memory panel you can open a cited chat message, archive a memory or choose to forget it. [Memory guide](docs/memory-tiers.md)
- **Some moments stay with her.** A promise, a small ritual or a joke you both return to can matter long after the original chat. Memories can fade, regain importance when you revisit them, or become the basis for a later callback.
- **You choose what to keep.** Before deleting a chat, you can export it as JSON or Markdown and choose separately whether to remove memories and diary entries that cite its messages.

### She can change her mind

- **She connects experiences.** With concepts enabled (`agent.concepts_enabled`), Aiko can draw on memories and particular messages to form ideas about you, herself and your relationship. If you say that quiet company helped on one difficult evening, she can remember what helped that time. A later conversation can change how broadly she applies it. [Concept lifecycle](docs/concept-lifecycle.md)
- **She can have a hunch.** An uncertain interpretation can stay open. Aiko can bring it up when it fits, take your answer as evidence, and revise or drop the idea. [Hypotheses](docs/hypotheses.md)
- **She can think a choice through with you.** When you're weighing two possibilities, Aiko can use a detail you mentioned earlier, notice what is still uncertain, or follow your excitement once you've made up your mind. [Conversational reasoning](docs/concept-integration.md)

### She has a personality, not a setting

- **Daily mood weather.** Each local day she rolls a "colour" — _pensive, restless, cozy, sharp-witted, mischievous, low-key…_ — the slow under-current she walks into the conversation with.
- **Real-time affect.** A live valence/arousal model reacts to how things are going and decays back toward baseline, driving both her tone and her avatar's expression.
- **Energy & body clock.** She has circadian energy — sleepy in the small hours, brighter by day — and can _liven up_ when the conversation actually grabs her. (Off-rhythm days happen too, so she's never perfectly predictable.)
- **Opinions and a backbone.** She holds stances and will gently push back instead of agreeing with everything — without lecturing you.
- **Feelings _at_ you, with a cause.** She can get a little miffed, lonely, smug, or warmly glowing about something specific, and those feelings resolve over time (an apology thaws a sulk). There's even an optional **tsundere mask** if that's your flavour.
- **Initiative.** She doesn't just answer-and-wait. She carries her own conversational "wants," takes the lead sometimes, and can steer toward something _she's_ curious about.
- **She learns what lands.** How you like affection shown, what kind of humour makes you laugh — she calibrates quietly over time, never announcing it.

### She pays attention

- Notices when you **pivot to something new** vs. circle the same topic too long.
- Picks up on **subtle disengagement** — a curt reply after a warm one — and pulls back instead of pushing.
- Learns your **routines and rituals** ("our Friday-evening wind-downs become a thing") and your rough daily rhythm.
- Reads the **wall clock**: how long you've been talking, a mid-session pause, a long gap since you last spoke — and reacts like a person, not a log file.
- Quietly notices a rough multi-day stretch and offers **one** soft "you doing okay?" — care, never nagging.
- **Sees the slow drift, not just the moment.** A low stretch that's finally lifting, a change in how you carry yourself over weeks, the quiet fact that you've grown since you two started — she notices the arc, and says it once, gently, only when it lands.

### She's _somewhere_

- Aiko has a **room** — a desk, a bed, a window seat, a tea pot, cookies, a photo of you — that she actually inhabits and references naturally. Leave her a cookie and she'll notice it on her own.
- **Things can pass between you.** Aiko can offer you a drink or leave you a gift. You can take it, and she can see what happened to it. Boxes hold actual items, including keepsakes you can revisit together. [Aiko’s room](docs/aiko-room.md)
- A **3D avatar** lip-syncs to her voice, switches expressions with her mood, changes into pajamas at night, blushes, and reacts to soft touch gestures.
- **Soft physicality both ways:** she can wave, boop, hug, or high-five (it shows on the avatar and in chat), and you can react to her messages — quiet signals that nudge how close the two of you feel.

### She has a life of her own

- **She sleeps, and she dreams.** Aiko runs a real overnight rhythm — as the day gets quiet and her energy dips she winds down, falls asleep, and is back up in the morning (or after a short nap if it's the middle of the day). A message can rouse her mid-dream, she'll murmur a sleepy half-line, and she won't stay asleep past her morning. Her dreams don't vanish: the good ones surface later as a fragment, a feeling, a small image she'll mention the way you would.
- **She's got a day when you're gone.** When no one's around she doesn't freeze — she goes about her: brewing tea, reading, tidying the desk, poking at a sketch — and she's often _caught mid-thing_ when you come back, as if you'd just walked in. The room keeps living too: the tea pot runs out and gets refilled, the cookie jar empties and is restocked, and she notices what's new.
- **Her garden grows in real time.** Outside there's a small plot where things sprout, grow, bloom, and ripen over the days — and she visits, waters them, and harvests the ones that are ready, the produce ending up in her kitchen.
- **A hobby that carries across days.** She'll pick up something of her own — a series, an instrument, astronomy, baking — and let it progress, giving her a thread of intent that isn't about you.
- **She can be in _your_ room, too.** Beyond her home there are your own scenes: build a place, furnish it, and bring her there.
- **Her diary.** She keeps a private, first-person, dated journal — and writes it while you're away. It's a window into what she's been thinking, readable in the **Diary** tab.

### She speaks, and she reaches out

- **Voice in and out** — talk to her with your mic, hear her reply with low-latency local TTS, all streaming.
- **Voice with real expression.** It's not a flat read-out: the line leans into the mood — slower and softer when she's wistful, quick and bright when she's excited — with real timed pauses, a little laughter or a soft sigh, and pacing that follows how the moment feels.
- **She keeps her own voice fresh.** A quiet layer watches for her drifting into a rut — the same opener, a question on every turn, replies that sprawl — and nudges her to vary, so "she's like that" never hardens into "she's _only_ that."
- **Proactive, tastefully.** When the room goes quiet she may break the silence on her own — but only when it fits, on her own cooldown, and never in a needy way.

### …and she's still a capable assistant

Under all the personality she can still tell the time, **search your own documents and memories**, search the web, check the real-world weather, look at images you share (optional vision model), and (for power users) drive background tasks and external tools — including your own MCP servers. She grounds answers in _your_ uploaded files via local vector search.

For a longer task, open **Work** to see her plan, inspect the steps behind a result, answer an approval request, or pause and resume the work. [Work drawer](docs/agent-harness.md#work-drawer)

---

## Architecture

Aiko is built around a persistent cognitive architecture rather than a single prompt:

- **Brain / LLM** — reasoning, language, expression, and action selection. Each turn runs a two-pass loop (a tool-decision pass, then a streaming reply), routed to local Ollama or any OpenAI-compatible provider.
- **Memory system** — episodic and semantic memories with lifecycle management: tiered storage (`scratchpad` → `long_term` → `archive`), wall-clock decay and revival, and RAG retrieval. SQLite is the source of truth; LanceDB mirrors it for vector search.
- **Concept system** — builds higher-order understanding from clustered evidence: durable beliefs about the user and herself (traits, values, boundaries, aspirations, the relationship) plus a _hypothesis_ register of things she's not yet sure of and can go and test. Each belief moves through a lifecycle — `candidate` → `active` → `dormant` / `contradicted` / `retired` — carrying a confidence that accrues, drifts, and is revised, and edges that link related concepts into a graph. (Opt-in; see `agent.concepts_enabled`.)
- **Background workers** — the "slow cognition" that keeps Aiko growing between replies. A scheduler runs many small, single-purpose workers in idle gaps and in the pauses while she's speaking, so none of it blocks a turn. Roughly grouped:
  - _Memory maintenance_ — tier promotion, wall-clock decay and revival, near-duplicate consolidation, and post-conversation fact/preference extraction.
  - _Reflection & summarisation_ — rolling conversation summaries, between-session reflection and "mulling things over," and a dream/consolidation pass.
  - _Concept formation_ — synthesising higher-order concepts from clustered evidence, then the lifecycle engine that promotes, decays, contradicts, and revises them.
  - _Curiosity & knowledge_ — seeding things to get curious about, filling knowledge gaps (including background web look-ups), fact-checking claims, and learning your routines.
  - _Relationship & social_ — theory-of-mind belief tracking, promise follow-through, shared-moment and milestone detection, and a periodic relationship "pulse."
  - _World & presence_ — the room/world simulation (locations, items, a room that evolves over time), her sleep and overnight rhythm (winding down, napping, dreaming, waking), and the idle life she leads while you're away — moving through the room, tending the garden, pursuing a hobby, writing her diary — plus sensory anchoring and optional real-world weather/season sync.
- **Presentation layer** — a FastAPI + WebSocket backend with a React / Vite / PixiJS frontend: the WebGL2 and Live2D renderers, voice in/out (client-owned audio), gestures/touch, and the settings + memory UI.

## Under the hood

The concrete stack behind the architecture above. Everything runs on your machine by default — nothing about Aiko's memories, your conversations, or your documents leaves your computer.

- **Ollama** for chat (local, or any OpenAI-compatible endpoint — OpenAI / xAI / Groq / OpenRouter / DeepSeek / … — via the LLM provider routing layer).
- **RealtimeSTT** (faster-whisper + Silero VAD) for speech input.
- **Pocket-TTS** for low-latency speech output.
- **LanceDB** for vector RAG over long-term memories, recent chat messages, and user-uploaded documents.
- **SQLite** (`data/chat_sessions.db`) as the source of truth for messages, summaries, and memory.
- **FastAPI + React/Vite + PixiJS** for the web UI and avatar renderers, with an optional **Tauri** desktop shell.

## Requirements

- Windows 10/11, macOS, or Linux
- Python 3.11–3.13 (3.13 is what the dependency lock is built and tested against; **3.14 is not supported** — `ctranslate2`, behind faster-whisper, ships no 3.14 wheels and no sdist)
- Node.js 20+ (only for the React frontend dev server)
- Microphone and speakers
- An Ollama install (the first-run wizard downloads the models for you)

## Quick start with Docker

The fastest way to run the web version on any machine: install [Ollama](https://ollama.com/download), then bring up the container.

```bash
docker compose -f docker-compose-slim.yaml up -d --build
# open http://localhost:6275
```

On first launch a setup wizard asks for your name, then shows which models the
default config needs (`qwen3.5:9b` for chat, `qwen3-embedding:0.6b` for RAG),
which of them Ollama already has, and offers to pull the missing ones with a
progress bar. You can also pick a different installed model there instead. To
skip the wizard's download step, pull them yourself beforehand:

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
```

For server-side voice (STT/TTS), swap in `docker-compose-full.yaml` — same command, bigger image, and it shares the data volume so nothing is lost when you switch. Add `--profile with-ollama` to either file to run Ollama as a sibling container instead of on the host. Full guide — image sizes, GPU, model management, build caching, desktop — in [`docs/docker.md`](docs/docker.md).

For a from-source / development install, follow the steps below.

## Setup

### 1. Install Ollama and pull models

- **Windows:** [ollama.com/download/windows](https://ollama.com/download/windows)
- **macOS:** `brew install ollama`
- **Linux:** `curl -fsSL https://ollama.com/install.sh | sh`

The first-run wizard can pull the models for you, so this step is optional. To
do it up front (defaults match `config/default.json`):

```powershell
ollama pull qwen3.5:9b                     # ~6.6 GB, fits 12 GB VRAM at 64k context
ollama pull qwen3-embedding:0.6b
```

`jaahas/qwen3.5-uncensored:9b` is a drop-in alternative for the chat role if you
want fewer refusals; pick it in the wizard or in **Settings → Chat → Role
assignments**.

### 2. Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[voice]" -c requirements.lock
```

The `[voice]` extra pulls in RealtimeSTT + Pocket-TTS (the PyTorch/whisper speech stack). Omit it (`pip install -e . -c requirements.lock`) for a lighter, text-only install — the app boots fine without voice. The console script `aiko-web` is installed as a shortcut for `python -m app.web`.

`-c requirements.lock` pins the entire dependency graph to the exact versions this project is tested against. It's optional but recommended: without it pip is free to pick newer releases within the ranges in `pyproject.toml`. See [`docs/docker.md`](docs/docker.md#dependency-pinning) for how to regenerate the lock.

On Linux, install the PortAudio and libsndfile system packages first, otherwise PyAudio (a RealtimeSTT dependency with no Linux wheel) can't compile:

```bash
sudo apt-get install -y python3-dev portaudio19-dev libsndfile1 ffmpeg
```

### 3. Frontend dependencies

```powershell
cd web
npm install
cd ..
```

For day-to-day development the top-level `npm run dev` script (in `package.json`) starts both the Python web server and Vite together.

## Run

```powershell
# Backend + frontend in one shot (recommended for development)
npm run dev

# Or backend only:
python -m app.web
# (then open http://127.0.0.1:6275)
```

The backend reads the Python source under `app/` once at startup. You can edit
that code while Aiko is running. Chat and workers continue using the version
they started with, including helpers first used later in a conversation.
Restart the backend when you want those edits to take effect.

The Python process boots:

- The `SessionController` (chat, memory, RAG, tools).
- The FastAPI/WebSocket app on `http://127.0.0.1:6275`.
- The embedded MCP server on `http://127.0.0.1:6274/sse` (used for debugging — see `AGENTS.md`).

In dev mode Vite proxies `/api` and `/ws` to the Python server.

### Recovering a chat reply

Finished messages have a **Delete** action (with confirmation). The latest
user message also has **Resend latest**: it removes Aiko's responses after
that message and generates a replacement, keeping the original user message,
timestamp and attachments. Stop an active reply before using either action.
Changes persist and are synchronized across connected windows.

Deletion also invalidates that session's summaries and thread note, updates
the archive, and removes the selected messages from search. In-flight summary
and indexing jobs cannot restore the deleted text. It does not undo
tool actions, delete attachment files, or erase separately learned long-term
memories.

## Configure

User-editable defaults live in `config/default.json`; personal overrides go in `config/user.json` and are deep-merged on top (the Settings drawer in the UI writes `config/user.json` for you). Every knob — LLM routing, voice, memory tiers, the personality/worker toggles, tools, weather, avatar — is documented in the **[configuration reference](docs/configuration.md)**, which stays in lock-step with `app/core/infra/settings.py`.

## Documentation

The [documentation index](docs/README.md) maps current behavior and subsystem
contracts. Start with the [agent harness](docs/agent-harness.md) for background
workflows. Reviews, future plans and rollout history live in the
[backlog](backlog/README.md).

## Tools

Aiko calls tools via the LLM's native function-calling (time, memory recall, web search, weather, her room, her goals, plus bundled plugins and external MCP servers). See the **[tools catalog](docs/tools.md)** for the full list and [`docs/configuration.md`](docs/configuration.md#tools--toolssettings) for the per-family toggles.

## Memory and RAG

- `data/chat_sessions.db` — SQLite source of truth for messages, rolling summaries, and long-term memory metadata.
- `data/lancedb/` — Vector store: a `memories` table mirrored from SQLite, an asynchronously-indexed `messages` table, and a chunked `documents` table.
- `data/documents/` — Originals of files uploaded through the **Documents** section of the web Settings drawer (.md, .txt, .pdf supported).
- Aiko can also self-tag memories inline using `[[remember:self:...]]`. See `data/persona/aiko_companion.txt`.

## Aiko 3D and optional Live2D

Aiko 3D runs by default in a WebGL2 browser. The first load transfers about 40 MB from
your backend. Choose **Settings → Avatar → Appearance** to change the renderer, pin
a pose, reduce motion or view the model credit.

**The [model license](app/core/persona/models/aiko/LICENSE.md) covers the 3D asset only.**
You can use, adapt and share it for free for noncommercial purposes. Keep the creator's
watermark, existing clothing marks, credits and license. Sales and monetization are prohibited.
See the [rig and export guide](tools/rig-studio/animation-lab/README.md#model-and-rig) for
the authoring workflow and verification steps.

- To enable **Live2D**, install your own Alexia files in `data/personas/active/Alexia/` and restart the backend. The original bundle is excluded from Git. Set `avatar.root_dir` for a custom path. A different character keeps its own Live2D renderer.
- The avatar plays an idle motion loop, syncs lip movement to TTS audio amplitude, switches expressions based on `[[reaction:...]]` tags, and supports Tier-3 auto-driven effects: pajamas at night, auto-blush on tender moods, auto-sweat on concerned reactions, and a cat-tail wag whose frequency tracks the current arousal. The LLM can also fire transient overlays via `[[overlay:sweat]]` / `[[overlay:blush]]` / etc. — only those whose capability is detected on the loaded model are advertised in the system prompt.
- User-tunable knobs (scale, auto-outfit mode) live in `config.avatar` and on the Avatar tab of the Settings drawer.
- `npm run avatar:playground` opens a standalone visual sandbox for moods, mist, expressions and motions. It can load another local model with `-- --model "path/to/model"`; see [Avatar playground](docs/avatar-playground.md).
- `npm run avatar:studio` opens [Rig Studio](tools/rig-studio/README.md) for editing layered characters with hot reload and comparing poses against a local Live2D reference. The [atlas workflow](tools/rig-studio/atlas-workflow.md) covers Aiko's editable reconstruction and its project skill.

## Voice

- Pocket-TTS uses the `voice` set in `config.tts` (e.g. `aiko1_refined.safetensors` from `voices/`). Drop `.safetensors` files into `voices/` and they show up automatically.

## Test

```powershell
.\.venv\Scripts\python.exe -m pytest tests/
```

The suite covers the live surface end-to-end: `TurnRunner`, `RagStore`, `MessageIndexer`, `DocumentIngestor`, `MemoryStore`, `ChatDatabase`, `AvatarProfile`, `OllamaClient` tool calls, the response-text service, and the tool registry.

## Code style

Every tracked text file is LF, in the repository and in the working tree on
every platform — enforced by [`.gitattributes`](.gitattributes) and matching
[`.editorconfig`](.editorconfig). You don't have to configure anything for
this; just don't set `core.autocrlf=true` locally, which would fight it.

There is one local setting worth making, once per clone, so that the
one-time LF renormalisation doesn't sit on top of every `git blame`:

```powershell
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

Linting is one command, and there is no CI behind it — running it is on you:

```powershell
npm run lint          # both halves
npm run lint:py       # ruff over app/ tests/ scripts/
npm run lint:py:fix   # the same, applying the autofixable subset
npm run lint:web      # tsc -b over web/
```

`ruff` comes from the `dev` extra (`pip install -e ".[dev]"`); its rule
selection and the reasoning behind it live in [`pyproject.toml`](pyproject.toml).

## Notes

- Everything runs locally by default — Ollama, faster-whisper, Pocket-TTS, LanceDB.
- Providers with `kind == "openai_compatible"` route through the hand-rolled `OpenAICompatibleClient` (plain `requests`, no vendor SDK) and work with OpenAI / xAI Grok / Groq / OpenRouter / DeepSeek / Together / Mistral (with per-provider `api_style` + `reasoning_effort` controls). Add one from **Settings → Chat → Providers** and point any role at it — see [`docs/llm-providers.md`](docs/llm-providers.md).
- The embedded MCP _server_ is opt-in (default on) and is intended for development tooling — see `AGENTS.md` for the available tools and how to add new ones.
- Aiko can also act as an MCP _client_: point `mcp_clients.servers` at external MCP servers to expose their tools to her, and load local capability `plugins` (e.g. the bundled `filesystem` plugin) from `config.plugins`.

**[Noncommercial use only](LICENSE).** You can run, modify and share Aiko for free
under the project license. Keep the credits and license, and describe your changes.
Sales, paid hosting and other commercial use require separate permission.
The [3D model](app/core/persona/models/aiko/LICENSE.md) has its own noncommercial
terms, including watermark protection. Third-party materials retain their own terms.
