# Tools

Settings → Tools → Permissions shows what is available in the active session.
The card groups the registered conversation tools and shows the search provider in use.
Connected plugins supply the browser status and mounted folders, including access mode and
allowed paths. The chat destination comes from the running chat client. A remote chat
destination receives the history and memories included in the turn. Opening the card reads
local runtime metadata without sending a test prompt, opening a folder or contacting a provider.

On eligible turns, Aiko chooses tools before speaking. The runner dispatches
the selected calls, appends the results and then streams her answer. A tool
can therefore change the room before Aiko says a word about the action.

Tools are grouped into **families**. Toggle each family (or the whole registry)
from the web Settings drawer or under the `tools` block in config — see the
[`tools` section of the configuration reference](configuration.md#tools--toolssettings)
for the exact flags and their no-op conditions. With `agent.skill_router_enabled`
on, only the families relevant to a turn are shown to the model (progressive tool
disclosure — see [`skills-framework.md`](skills-framework.md)).

## Fact tools

For things she can't just know:

| Tool | Returns |
|---|---|
| `get_time` | Current ISO date/time. |
| `recall` | Bounded semantic search with subjects, source meaning, dates and source IDs. Whole text is preserved or explicitly omitted; failed/partial reads do not establish absence. |
| `recall_topic` | Pages one matching topic cluster with coverage, alternatives and revision-bound continuation. Withdrawn/changed records require explicit historical inspection. |
| `inspect_memory` | Opens an exact owned memory and bounded original-message context, without writing or confirming anything. Long text has revision-bound pages. |
| `recall_concept` | Explains an understanding with qualified evidence, rationale and uncertainty. Query results skip superseded scopes, scopes outside their validity window and scopes with changed sources. Exact concept IDs still open historical records and report their applicability state. The wider evidence sample is capped at 16 sources. |
| `recall_self_history` | Walks dated understanding changes, including relationship history. Can focus by query/concept and inspect evolution-diary paragraphs or learning events. In Aiko's own timeline, tell changes in order and keep a stated reason with its stage. Nearby events alone leave the reason open. Thin history remains explicitly incomplete. |
| `recall_beliefs` | Reads relevant, unexpired situation-specific interpretations with uncertainty, expiry and cited user words. These are tentative readings, distinct from settled concepts and open hypotheses. |
| `recall_hypotheses` | Lists what she is still **unsure** about: open guesses with a credence, and an `origin` marking whether she derived each from something she noticed (`grounded`) or invented it outright (`invented`). See [`hypotheses.md`](hypotheses.md). |
| `read_diary` | Read-only local diary browsing and ID inspection, including subjective reflections and separately marked research notes. See [Reading the diary](#reading-the-diary) below. |
| `web_search` | Web results, fetched **synchronously inside the turn** so she can answer from them in the same reply. See [Synchronous web search](#synchronous-web-search-d3) below. |
| `get_activity` | What is on the machine right now — foreground app, and a window title only when that app is allowlisted. Live sample when the desktop collector answers within ~250 ms; otherwise the last stored session and how stale it is. Never a screen recording. Gated by `tools.activity`. Independent of `agent.activity_awareness_enabled` for registration — the tool itself reports when awareness is off. |

## Conversation archive (D8)

`conversation_history` reads the current user's retained dialogue across
sessions, with chronological pages, literal topic filtering, neighboring turns
and exact-message drill-down. Its `overviews` mode browses stored daily source
outlines with explicit coverage and missing days. Recent-day outlines collect
during idle time without inference; these are selected excerpts and counts,
not generated topic summaries. See [archive contracts and backfill commands](conversation-archive.md).

## Reading the diary

`read_diary` reuses `SessionController.list_diary` / `diary_count` for browsing
and `MemoryStore.get` for inspection. It creates no storage, jobs or memory
writes. Registration requires `tools.enabled`, `tools.recall`, `memory.enabled`
and an existing memory store; it does not require an embedder or RAG retriever.
It belongs to the existing `recall` family for progressive disclosure.

- `{"action":"list"}` returns the newest five entries.
- List accepts `kind`, `q`, `limit` (1–20) and `offset` (0–10000).
  `q` is a literal, case-insensitive substring of **content**, maximum 200
  characters, not semantic search or a wildcard expression. Filtering happens
  before pagination; `total` counts all matching diary entries.
- `{"action":"get","entry_id":123}` inspects a listed diary ID. Missing IDs,
  non-diary IDs, invalid filters/bounds, and unavailable storage are tool errors,
  not empty successful responses.

Both actions return `id`, `date` (the stored creation timestamp), `kind`,
`content` and the existing `metadata` bag, including linked question/memory IDs
and sources. Text and metadata are not rewritten. Reflections and dreams are
subjective records, questions remain questions, and research notes are not
promoted to verified facts.

The Settings diary includes `curiosity_finding` with a distinct **research**
badge/filter and expandable source details. New finding metadata uses
`research_evidence: [{title, url, snippet}]` and
`evidence_type: "search_excerpt"` alongside the existing `source_urls`.
These are search-result excerpts, not evidence that full pages were read or
claims verified. Older findings still show their saved URLs, or explicitly
report that no source details were recorded.

## Synchronous web search (D3)

`web_search` is the one tool that blocks the turn on a network call, so it
works differently from the rest.

**When it fires.** The P14 gate has to see a search-shaped signal
(a release date, a new season, an announcement, "look it up", a year, …
— see the `web` family in [`tool_pass_gate.py`](../app/core/session/tool_pass_gate.py)),
*and* the model then has to pick the tool over `respond_directly`. On a
sample of 800 real user turns the `web` family opened zero additional
decision passes beyond those already opening for other families, so a
chatty conversation pays nothing for having it registered.

**What it costs when it does fire.** Measured against LangSearch: ~2.7s
for the round-trip, on top of the ~3s decision pass, on top of the usual
~1.5s to first token — so roughly 7s to her first word instead of 1.5s.
Aiko says a short "hang on, let me check" line through TTS before the
dispatch so the pause reads as a lookup rather than a hang; the chat UI
shows the same thing as a tool-activity chip. That line is spoken only —
it never enters the transcript or the persisted message.

**Context cost.** Three results at 400 characters, about 450 tokens, and
only on the turn that searched: the tool result lives in that turn's
message list and is never persisted into history, so it doesn't compound.

**Privacy.** The chat model writes each query with the persona, retrieved
memories and transcript in view. Before sending the query, the shared
privacy filter checks for conversation names, personal phrasing, dates in
private contexts such as appointments, and identifiers such as phone
numbers, email addresses and street addresses. It accepts public calendar
dates and title-cased possessives in work lookups like `My Hero Academia anime
episode count`. If the filter blocks a query, Aiko gets a `ToolError` with
instructions to rephrase. The provider only receives queries that pass.

**No fallback on this lane.** The brain lane builds its own provider with
`search.brain_timeout_seconds` (6s) and *without* the DuckDuckGo
fallback, so a LangSearch outage surfaces as "I couldn't reach the web"
rather than silently reinstating the slow HTML scrape that got this tool
removed from the conversational lane in the first place.

**What she keeps.** Each completed turn owns up to eight search receipts in call order.
A direct question about what Aiko found can open the web tool pass for a historical
fact as well as a recent one. For a factual lookup report, Aiko judges whether a
returned excerpt, a visible saved finding or the user's own statement answers the
specific question. The reply quotes the selected passage with its source. A related
passage can be shared with the requested detail still open. An empty result, a
failed lookup and a turn without a lookup have distinct replies.

A speaking-window job compares the reply and its searches on the configured local or
private-network worker. Saved findings carry the public question, quoted supporting
passage, source URL, retrieval date and any supported edition, region or effective date.
Before saving, the worker must also identify the passage in Aiko’s reply that used the answer.
For a lookup report, only the web excerpt selected as an answer is eligible for
that job. An unresolved detail stays out of public knowledge. A separate personal
note on a lookup turn needs evidence of the person's own statement or Aiko's chosen
practice. Asking a factual question alone supplies no lasting preference. When
someone relays what a label or catalogue says, a personal note can retain their
literal statement and its message ID. That preserves who supplied the wording.
Empty searches, aborted turns and disabled chat history produce no knowledge writes.
Workflow searches keep their evidence with the task. Settings → Memory → Knowledge
shows searchable findings and controls `search.save_brain_searches`. Scheduled
enrichment has its own `agent.knowledge_enrichment_enabled` switch.

**LangSearch allowance.** The brain and background providers share the observed token
usage and backoff deadline in local SQLite. Settings → Memory → Knowledge shows
the tokens reported to this installation. Other clients on the account can consume
additional tokens. HTTP 429 respects Retry-After. Explicit daily exhaustion waits
until at least midnight UTC. An ambiguous 429 defaults to a minute. Snippet mode
or smaller result counts use less of the allowance. Existing extended-text settings
request at most 1,500 characters per result. [LangSearch account limits](https://docs.langsearch.com/limits/api-limits.md)

Switches: `tools.web_search` (the family, shared with the background
workflow skill) and `search.brain_tool_enabled` (this lane alone — turn
it off to get the latency back and keep the background lanes).

## Local reminders (D1)

In Settings → Tools → Reminders, quiet hours use the local clock on the computer running Aiko. The start is inclusive and the end is exclusive. A reminder due during quiet hours is saved as a silent system message. It stays under **Waiting from quiet hours** until you mark it seen. Ending quiet hours leaves that message available without replaying it aloud. Quiet hours start disabled.

The `reminders` tool sets, lists and cancels one-shot, user-requested alarms.
For direct requests with a single 24-hour time marked as local or with
an explicit parenthesized UTC offset, the tool checks the copied hour
against that zone. A repeated or skipped local hour needs clarification.
It is separate from calendar appointments: adding an event does not set a
reminder. The tool requires an explicit time with timezone offset; it may call
`get_time` to resolve a relative date and should ask when the request is
ambiguous. Use Settings → Tools → Reminders to see pending alarms, enter a
local date/time, or cancel one. Recent reminder history shows the last 100
deliveries and cancellations. Open message displays the saved notice and its
chat when a link is available. Deliveries from before schema v55 have no
saved link. `GET /api/reminders?include_history=true` includes this history.
`GET/POST /api/reminders` and
`DELETE /api/reminders/{id}` use the same user-scoped SQLite rows. Set
`tools.reminders` to false to hide the agent tool (the manual panel and
delivery of already-set reminders remain available).

While Aiko runs, due reminders become persistent chat messages within about
30 seconds, even if no browser is connected. The notice goes to the chat
where the reminder was set. If that chat is unavailable, the active chat
gets the notice with an explanation. Older reminders with no saved origin
use the active chat. Only delivery into the active chat produces a live
bubble and, in Live voice mode between turns, speech. If Aiko is stopped at
the due time, she records the overdue reminder on the next start. A closed
tab sees it when the chat history reloads; this is not a browser push or
system notification. There is no recurrence or external sync.

An idle poll reads the due index without requesting a SQLite write lock.
When something is due, delivery checks again under the write lock so a
concurrent cancellation or delivery wins. Saving the message and marking
the reminder fired are atomic. If the database is busy and delivery fails,
the reminder stays pending for the next poll.

## Local calendar (K12)

The `calendar` tool manages local, one-off appointments in SQLite, separately
from goals and reminders. It supports `list`, `get`, `create`, `update` and
`cancel`. Mutations require an explicit user request; the tool schema tells
the model to ask about ambiguous dates, offsets, durations or event matches.
This is a model instruction, not an independent approval dialog. Start and end
must be ISO-8601 timestamps with timezone offsets; results are returned in UTC.
List/get supply the IDs required to change or cancel an event. Listing defaults
to the next 30 days, capped at 100 entries; narrow the interval for crowded
calendars. Cancellation is persistent and idempotent.

Settings → Tools → Calendar lets you browse appointments by local start
month, add a title, start, end and optional notes, or cancel an appointment.
Use Refresh to pick up appointments changed in chat while the panel is open.
The panel works with chat tools turned off. To give Aiko calendar access
in conversation, enable Calendar under Settings → Tools → Permissions.
That choice takes effect immediately and survives restart.

To enable both chat access and anticipation through configuration, merge the following into `config/user.json`.

```json
{
  "tools": {"calendar": true},
  "agent": {"calendar_anticipation_enabled": true}
}
```

The flags are independent and both default false. `tools.enabled` must also be
true to expose the chat tool. Anticipation requires the existing idle scheduler and cue
store; it makes no chat-generation call and creates no alarm. During idle time it queues
at most two confirmed events starting within 48 hours, with one showing per
event revision and a 24-hour cadence. T6 arbitration may withhold the cue for a
question, support conversation, completed exchange or stronger existing move.
Preview/retry/omitted candidates do not consume a showing. Calendar status and
revision are rechecked before rendering and before claiming; edits after a
prompt snapshot can still race that snapshot. Turn-specific event content and
ranking do not enter earlier cached tiers. The existing tool router still
controls which static schemas are exposed on a given turn.

Example request: "Add a portfolio review on October 1, 2026, from 10:00 to 11:00
at UTC+02:00 to my local calendar." Use list/get to inspect the saved result.
There is no external booking, invitation, sync, alarm, recurrence, all-day event,
calendar UI or reopening of cancelled events in this pilot. Existing dated
memories are not imported, and the separate upcoming-memory cue is unchanged.

## Weather tools

Real-world weather (`config.weather`; independent of the passive ambient
`agent.weather_sync_enabled` feed). Home lookups honor the rounding setting.
Named-place questions use the resolved coordinates. See [`weather-sync.md`](weather-sync.md).

| Tool | Returns |
|---|---|
| `get_weather` | Current conditions (temperature, conditions, humidity, wind) for her configured home location or any named city. |
| `get_forecast` | Multi-day forecast for a location. |

## Room tools

For actually inhabiting her room (`WorldStore`) — see [`aiko-room.md`](aiko-room.md).

| Tool | Returns |
|---|---|
| `look_around` | Fresh snapshot of her current spot, posture, and nearby items. |
| `move_to` | Relocate her to a different spot (bed, desk, window seat, ...). |
| `change_posture` | Update posture (sitting / curled_up / ...) + activity. |
| `inspect_item` | Detailed read of one item. Books return one supplied passage (up to 2,000 characters); optional `passage` (1-based) and `offset` support bounded reading without changing progress. |
| `consume_item` | Decrement a consumable (cookies, tea); refuses non-consumables. |

The read-only room tools (`look_around`, `inspect_item`) are intentionally
infrequent because the prompt already carries a passive room summary — the
mutative tools (`move_to`, `change_posture`, `consume_item`) are the ones that
actually change visible state.

When a pass made only confirmed room changes, the next decision round can
end without choosing another tool. An indirect follow-up still has access
to tools with automatic selection (`room_followup`). Fresh signals such as a
new request to act or a question about the time use the normal routing
rules. Providers can differ in how they handle automatic selection.

The room decision uses a short history of confirmed actions by Aiko in this
chat. It counts units consumed by item name and other changes by tool. It
keeps up to 32 changes within an hour in memory, showing the five most
recent categories. An indirect follow-up only gets a reminder that the
previous actions finished, without naming items or reopening a count.
This window limits context and imposes no cooldown.
Inspections, failed attempts, previously applied results and narrated actions
do not count. The history clears on session change and stays off in private
chat. The picker considers fresh intent, concern and promises before another
action. If she passes, a follow-up reply can acknowledge the concern without
claiming a new change. No extra inference pass is added.

A follow-up question about how much remains can be answered directly or by
inspecting the item. Checking the count doesn't require using more. A separate
invitation to use some still leaves that decision to Aiko. For the reply,
`remaining` already includes the deduction and `quantity` from inspection is
an observation. The count stays with its tool result even if another action
follows. When there is no new action or inspection, an explicit count question
naming the last consumable can draw on the previous result as a last known
amount. A newer observation takes precedence. The recent activity tally
alone cannot establish how much is left.

## Goal tools

Aiko's own longer-term goals (K1). Independent of `agent.goals_enabled` (the
prompt block + worker), these let her *act* on goals mid-turn:

| Tool | Returns |
|---|---|
| `add_goal` | Declare a new longer-term goal. |
| `update_goal_progress` | Log progress against an existing goal. |
| `archive_goal` | Retire a goal she's done with. |
| `list_goals` | Review her current goals. |

Related directions can share a conversational slot while each goal keeps its
own ID and journal. The goal block distinguishes personal reflections and
intentions from source-backed steps and outcomes. A goal can become a
conversational invitation when it is new or has fresh reported progress and
fits the turn. An answered opening or relevant completed action settles the
invitation across restarts. Aiko can still discuss an older goal when asked.

For keepsake goals the apartment supplies the actual box and latest slip ID.
When an invitation about it is active, Aiko can consider the latest note or
leave the moment unrecorded. Aiko can amend her latest signed slip when the
same occasion gains a detail or needs a correction. Read and write receipts
provide a revision reference for `leave_keepsake_note(revise=…, text=…)`.
The tool checks the author, latest slip and observed wording in the write
transaction. The edit preserves the slip's ID and original date. An open box
refreshes on an edit. Aiko can include a personal reaction alongside the
reported facts.

For ten minutes after a chat write, another addition requires identifying
the latest Aiko slip with `distinct_from_note_id`. Without it the tool returns
the existing text and revision, including when a paraphrase shares few words.
An exact recent repeat returns the existing slip. Aiko can simply keep talking,
revise the slip, or choose a separate one for a different occasion. Notes
entered directly by the user retain their normal write and retry behavior.

## Inspecting sources and completed work

Use `inspect_memory` with a memory ID returned by recall or concept evidence.
It distinguishes the saved interpretation from original messages, recorded time
from event time, and current source state from withdrawn/untracked support.
Omitted text is not a complete statement. Follow `next_offset` using
`content_offset` and the same `revision`; an edit requires restarting the read.
Long original messages use `conversation_history` message mode with the supplied
message ID. Source receipts do not prove an inference is true.

`check_my_work` defaults to active work; `scope=recent` finds recent task IDs.
An optional `task_id` reads the saved result, failure, cancellation or pending
question, including terminal tasks. Long JSON details use the same revision-bound
continuation fields. Reading a result never starts or restarts work. Missing or
unavailable work is not a successful completion.

`recall_self_history` defaults to its timeline mode. Here `limit` can
stand in for `eras` if the latter is absent. A concept with several
changes includes its six most recent dated events in order, following
recorded merges. For Aiko's own history a small number of matching self
notes can supply her words when the original assistant message still
matches the recorded source. The lifecycle's reason for classifying a
change doesn't explain why Aiko felt differently.

`mode=diary` lists the separate
evolution diary with period/event links; use `diary_entry` plus `entry_id` to open
one and `learning_event` plus `event_id` to inspect its recorded basis. This change
log is separate from the subjective journal returned by `read_diary`. A change in
Aiko's understanding does not prove a change in the user or relationship.

See [implementation and validation](fast-brain-tool-improvements.md) for limits,
including untracked full-message revisions in older belief receipts.

## Beyond the built-ins

- **Bundled plugins.** The `calculator` plugin contributes a synchronous
  exact-arithmetic fast tool (AST whitelist, no `eval`) so Aiko never guesses a
  number. Plugins register their own tools through the ToolPlugin SDK — see
  [`plugins.md`](plugins.md) and [`skills-framework.md`](skills-framework.md).
- **External MCP servers.** Point `mcp_clients.servers` at external MCP servers
  to expose their tools to Aiko as first-class tools — see
  [`mcp-clients.md`](mcp-clients.md).
