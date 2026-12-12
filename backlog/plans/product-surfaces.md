# Product surfaces and the path around them

Recorded 11 December 2026 from source inspection of the chat shell, settings,
memory and document screens, the local server, and the turn path. This is not
an ordinary-use cohort and not a live latency measurement. Personality pilots,
TTS engines, and the Live2D rig are out of scope: those queues already exist,
and this pass does not add engine or model work.

The personality index is deep on what she should understand. The gaps below
are where a person loses a message, cannot correct a fact, or watches a
failure that looks like personality. Each item names the code that already
exists, the change worth making, and what that change must leave alone.

<a id="where-to-start"></a>

## Where to start

First pass (chat, library, trust, turn path):

1. [AR1](#ar1) and [AR6](#ar6) — the window and the badge should tell the truth about boot.
2. [UX1](#ux1), [UX2](#ux2), [UX3](#ux3) — a dropped connection should not eat the turn.
3. [SF1](#sf1) and [SF3](#sf3) — leaving loopback and deleting a chat are trust bugs.
4. [UX10](#ux10), [UX11](#ux11), [UX12](#ux12) — correct a memory or a document without the internal taxonomy.
5. [AR2](#ar2), [AR3](#ar3), [AR4](#ar4) — the socket and the shared model should finish the turn they started.

Second pass (work, shell, egress, world):

1. [PR1](#pr1) and [PR2](#pr2) — a plugin enable must not mean unsigned code or a silent read.
2. [WK1](#wk1) and [WK2](#wk2) — approvals and starting a job should not require tool jargon.
3. [SH1](#sh1) and [SH3](#sh3) — the phone layout and the offline shell should tell the truth.
4. [PR3](#pr3) — remote workers and embeddings leave more than the chat turn.
5. [WD1](#wd1) and [WD4](#wd4) — a reminder and a shared moment should keep their origin.

**Review priorities, December 11.** Start with [UX1](#ux1), [UX2](#ux2) and
[AR3](#ar3) together. A lost acknowledgement and a lost request look alike
to the sender, but retrying them has different consequences. [PR7](#pr7)
can be tested independently with fictional log messages. [WD1](#wd1) passed
its two-session delivery check.
[SF1](#sf1) matters for installations reachable from another machine.
Measure startup and turn latency before prioritizing the proposed performance
work in [AR1](#ar1) and [AR4](#ar4).

<a id="chat"></a>

## Chat

<a id="ux1"></a>

## UX1. Repair the open turn after a reconnect

**Closed December 12, 2026.** Disconnect releases Stop and marks a partial reply. Reconnecting to the same conversation merges the saved transcript and reloads a continuing turn on completion. Verified with isolated sockets for both offline completion and resumed generation, including a late duplicate proactive event.

**What exists.** The socket retries every 1.5s. `hello` restores the session
and does not reload messages. History loads only when `sessionKey` changes.
A model `error` commits the partial bubble and clears the turn. A socket
`close` does neither. `send` drops the frame when the socket is not open, so
Stop during the retry is a console warning.

**Why.** Sleep, a phone backgrounding the page, or a backend restart leaves
the caret blinking on a reply the database may already have saved. The
composer looks busy. Switching sessions is the only refresh.

**Remaining.** On disconnect, commit or mark the in-flight bubble and clear
the turn. On `hello` for the same session, refetch the tail and replace an
uncommitted stream when the server has a newer row. A "turn still running"
flag on `hello` is optional.

**Do not.** Refetch on every token. Double-append a proactive or user bubble
that already arrived. Treat `finishAssistantBubble` as anything but a no-op
when nothing is streaming.

**Source check:** [useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts),
[useSessionHistory.ts](../../web/src/hooks/useSessionHistory.ts).

<a id="ux2"></a>

## UX2. Keep a send that the server has not echoed

**Closed December 12, 2026.** Each send has a session-scoped ID saved atomically with the user row. The sending tab can retry the same text and uploaded references after a drop or reload. Verified lost requests, lost acknowledgements, uncaptioned attachments and intentional repeats through the queue, WebSocket and Chromium.

**What exists.** Send clears the textarea and the attachment tray, then posts
`{ type: "chat" }`. The user bubble appears only when the `message` echo
arrives. `user_message_saved` later stamps `backendId`. A click that races a
socket closing loses the text. Uploaded attachments leave the tray with it.

**Why.** A slow model and a lost message look the same, and the text is gone
from the box.

**Remaining.** Give each deliberate send a client-generated ID. Carry it
through the pending row, server write, echo and acknowledgement. Retry the
same ID and attachment references when delivery is uncertain. The server
should return the original saved message for a repeated ID in that session.
Two deliberate sends with identical text should still create two rows.
Test disconnects both before the server receives the send and after it saves
the message but before the client receives confirmation.

**Do not.** Append a second bubble when the echo arrives. Persist file bytes
in the browser.

**Source check:** [ChatView.tsx](../../web/src/features/chat/ChatView.tsx),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts).

<a id="ux3"></a>

## UX3. Keep a failure where the person is looking

**Closed December 12, 2026.** Model failures clear the status and leave an alert with the partial reply. Failed tool chips retain their preview, reconnects are labelled, and history and session fetch failures show toasts. Verified each path in Chromium, including the tool linger timeout.

**What exists.** A model error becomes a centered italic system line and does
not clear the header status, so "Preparing reply…" can stay up. The
connection badge is online / connecting / offline and never reads
`lastError`. The close handler clears `lastError`. A failed tool chip shows
"failed" and `turn_done` removes the strip after 12 seconds; the preview the
server already sends is ignored. `loadOlder` and the session-list refresh
only `console.error`. An empty session list and a failed refresh look alike.

**Why.** The italic line scrolls away. A failed search disappears, and the
thin reply has nothing attached that explains it.

**Remaining.** An alert for model errors, clear the status in that case, and
keep a one-line failure on the assistant bubble. Show the tool preview when
`ok` is false and do not auto-dismiss that chip. Toast a load-older or
session-list failure. Put "Reconnecting…" on the badge.

**Do not.** Turn every status string into an alarm. The in-progress tool chip
is also "she is looking something up."

**Source check:** [useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts),
[MessageBubble.tsx](../../web/src/features/chat/MessageBubble.tsx).

<a id="ux4"></a>

## UX4. A way back to the latest line

**Closed December 11, 2026.** Jump to latest is available while reading earlier messages, including when a new reply arrives.

**What exists.** The list sticks to the bottom only while Virtuoso reports
at-bottom. Sending force-scrolls to the end. Nothing else offers a jump.
Streaming and a proactive nudge that arrive while the reader is up-thread
land below the viewport.

**Why.** Leaving the tail to reread something means missing the reply,
especially on a phone, and the way back is a fling through a virtualized list.

**Remaining.** A control when the reader is away from the bottom and a new
tail arrives. Scroll to the end and hide it. Per-session scroll memory is a
later step: a session switch already replaces the list with the latest page,
so a saved index must not pretend older pages are still loaded.

**Do not.** Fight follow-output while the person is scrolling. The send-path
jump stays.

**Source check:** [ChatView.tsx](../../web/src/features/chat/ChatView.tsx).

<a id="ux5"></a>

## UX5. A draft belongs to the session

**Closed December 12, 2026.** Each conversation owns its draft text, staged upload references and in-flight upload state. A matching echo clears only the submitted version. Verified switching, reload, an upload completing in the background and late acknowledgements in Chromium.

**What exists.** The draft, staged attachments, and attach error are one
`useState` in `ChatView`. Nothing resets them when `sessionKey` changes.
Nothing writes the text anywhere that survives a reload.

**Why.** Text written for one thread is still in the box after New or
Switch, and Send posts it into the other thread. A reload drops a long
unsent note.

**Remaining.** Key the draft and staged attachment refs by session. Persist
the text so a reload restores it. Clear that session's draft when its echo
arrives.

**Do not.** Persist file contents. Clear another session's draft on send.

**Source check:** [ChatView.tsx](../../web/src/features/chat/ChatView.tsx).

<a id="ux6"></a>

## UX6. Edit the latest line, copy any line

**Closed December 12, 2026.** Edit latest uses the existing retry, preserving the original row and attachments. Copy and Quote work on transcript text. Verified conflict and rollback paths, queued and direct generation, and the controls in Chromium.

**What exists.** Delete works on any persisted bubble. "Resend latest" is
only the newest user row and keeps that text. There is no edit route. Copy
exists on the diagnostics prompt, not on bubbles. There is no quote-into-composer.

**Why.** Resend is the right tool when the question was right and the reply
was not. It does not cover a typo in the question.

**Remaining.** Edit in place on the latest user message, then the existing
retry. The retry route already refuses a conflict. Copy on any bubble.
Quote-reply can insert a short excerpt into the draft on the client.

**Do not.** Edit an older row. That forks history the retry API does not
support. Do not add a second regenerate path.

**Source check:** [MessageActions.tsx](../../web/src/features/chat/MessageActions.tsx).

<a id="ux7"></a>

## UX7. The transcript works from the keyboard and from a phone

**Closed December 12, 2026.** Completed replies and failures announce once. Keyboard focus follows Send and Stop, Escape stops generation, and touch and keyboard reveal bubble actions. Verified in isolated Chromium, including quiet streaming and reduced motion.

**What exists.** Bubbles are `listitem` and the scroller is not a log. New
replies and errors have no live region. Send and Stop are different buttons,
so focus drops when a turn starts or ends. Escape stops nothing in the chat.
"Mark as moment" and the reaction tray are `opacity-0` until hover, with no
`focus-within`, so a phone never sees them. The streaming caret animates
forever; reduced motion is implemented for the mood mist and not this caret.
Session delete is a button nested inside the session switch button.

**Why.** These are the main controls. Hover-only actions are already built
and unreachable on touch.

**Remaining.** `role="log"` and one polite live region for a completed reply
or an error, not per token. Move focus to Stop when it replaces Send, and
back to the textarea when the turn ends, unless focus is already in the
sidebar or settings. Escape stops the turn. Reveal the trays on
`focus-within` and on a tap. Honor `prefers-reduced-motion` for the caret.
Move session delete out of the switch button.

**Do not.** Announce every token. Open a modal for a reaction.

**Source check:** [MessageBubble.tsx](../../web/src/features/chat/MessageBubble.tsx),
[ChatView.tsx](../../web/src/features/chat/ChatView.tsx),
[SessionSidebar.tsx](../../web/src/features/sessions/SessionSidebar.tsx).

<a id="ux8"></a>

## UX8. Say which window is speaking

**Closed December 12, 2026.** Chat shows remote playback, local mute and microphone ownership. The greeting identifies the browser or desktop mic.

**What exists.** The server elects one audio owner and one voice owner.
Losing audio ownership flushes playback. The mic button turns amber when
another device holds the mic. The chat header still shows the global speaking
state and does not look at who owns audio. The honest sentences live in
Settings. The empty greeting says speech is wired through the desktop runtime
in the browser as well.

**Why.** A persona window, a phone, and the main window can all be open. The
lock is real. A silent window that says she is speaking sends the person to
debug speakers that are behaving.

**Remaining.** One header line when another window owns playback, and when
this window is muted. A visible label when the mic is elsewhere, beside the
existing tooltip. Branch the empty greeting on the desktop shell.

**Do not.** Start a second playback path. The flush on a lost owner stays.
A single window with no owner id stays quiet.

**Source check:** [useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts),
[server.py](../../app/web/server.py).

<a id="ux9"></a>

## UX9. Clear goes through the route that already exists

**Closed December 11, 2026.** The sidebar confirms the active chat and clears it over HTTP. A stale selection or failed request surfaces an error.

**What exists.** New, switch, and delete use REST and surface a system line
on failure. Clear confirms, then `send({ type: "clear" })`. That send is
dropped while the socket is reconnecting. `POST /api/sessions/clear` already
clears the active session and broadcasts `history_cleared`.

**Why.** A confirmed destructive action that silently does nothing invites a
second confirm later, against a thread that has since recovered.

**Remaining.** Call the REST route. Surface a failure the same way delete does.

**Do not.** Drop the confirm. Clear any session other than the active one.
`history_cleared` remains the signal that updates every window.

**Source check:** [SessionSidebar.tsx](../../web/src/features/sessions/SessionSidebar.tsx),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py).

<a id="library"></a>

## Library and setup

<a id="ux10"></a>

## UX10. A memory row a person can find and retire

**Closed December 12, 2026.** Memory rows show friendly labels, original kind and dates, and open the cited message. Archive changes only the tier. Forget asks for confirmation and offers an eight-second undo. Verified the full review and retirement flow at phone width, plus memory and archive route tests.

**What exists.** The memory list filters on the raw kind ids (`self_tagged`,
`topic_digest`, `pursuit_note`, and the rest) and on scratchpad / long-term /
archive. The diary already translates kinds into ordinary words. Each row has
`created_at`, `last_used_at`, and `source_message_id`, and none of those are
shown. Edit writes content, kind, and salience. `PATCH` already accepts a
tier. Forget calls delete immediately. World deletes, concepts, and
hypotheses ask first.

**Why.** "Why does she think this?" and "stop bringing this up" are the
normal corrections. Delete is the only obvious one, and finding the row
requires the internal vocabulary.

**Remaining.** A few labels (about you, about her, a promise, a note) mapped
onto the existing kinds, with the raw kind in a details row. Show when it was
written and last used. If `source_message_id` is set, open that message with
the archive reader. "Keep but stop bringing it up" moves the tier to archive
and says that a strong match can still return it. Confirm forget, with a
short undo.

**Do not.** Let a friendly label retarget `diary` or `knowledge`. Kind changes
who may rewrite the row.

**Source check:** [MemoryTab.tsx](../../web/src/features/settings/MemoryTab.tsx),
[useMemoryController.ts](../../web/src/features/settings/hooks/useMemoryController.ts),
[memory_world_routes.py](../../app/web/rest/memory_world_routes.py),
[memory-tiers.md](../../docs/memory-tiers.md).

<a id="ux11"></a>

## UX11. A re-uploaded document should be a choice

**Closed December 12, 2026.** Knowledge previews the first chunk without indexing, shows indexed dates and actual coverage, and lets the person replace a selected edition, keep both or confirm removal. Isolated REST, LanceDB and browser checks covered same-title siblings, partial coverage and failed replacement recovery.

**What exists.** Documents accepts markdown, text, and PDF up to 16 MB. The
id is a content prefix plus a fresh uuid, and the comment says that suffix
exists so a re-upload does not overwrite. The list shows title and chunk
count, not the indexed date. Remove deletes immediately. Embed failures are
logged while `chunk_count` can still report the pre-skip total.

**Why.** Uploading `notes.md` again adds a second retrievable copy. A PDF
that failed to embed looks uploaded. Stale copies answer from old text.

**Remaining.** Show the indexed date. On a same-title upload, offer Replace
or Keep both. Return how many chunks were actually stored, and say when that
is short of the extracted text. Confirm remove. A preview of the first chunk
must not index on its own.

**Do not.** Replace by title alone without deleting the old id's chunks and
the file under `data/` together.

**Source check:** [document_ingestor.py](../../app/core/rag/document_ingestor.py),
[KnowledgeTab.tsx](../../web/src/features/settings/KnowledgeTab.tsx).

<a id="ux12"></a>

## UX12. Find a diary day, and stop recalling one entry

**Closed December 12, 2026.** Search and local calendar day apply before pagination. Pursuit notes have a badge, and archiving lowers recall priority while preserving the entry. Verified the HTTP filters, durable tier change and phone-width controls.

**What exists.** The diary is read-only, newest-first, 30 per page, with day
headings for the current page. `list_diary` already takes a literal `q` and
applies it before pagination. `GET /api/diary` does not accept `q` and does
not pass it. `pursuit_note` is a diary kind and renders with no badge.

**Why.** Reading is the feature. A wrong line about the person can be removed
only by finding that row again under Memory, by kind. Hiding it from the
diary while leaving it in recall would feel like a lie.

**Remaining.** Pass `q` through and add the search box the facade already
supports. A date control that seeks to that day. A badge for `pursuit_note`.
Per entry, "don't recall this" archives or blocks recall, and says so. Leave
prose editing off; the journal's authorship stays hers.

**Do not.** Change only the list. The action has to change recall.

**Source check:** [DiaryTab.tsx](../../web/src/features/settings/DiaryTab.tsx),
[memory_facade_mixin.py](../../app/core/session/memory_facade_mixin.py),
[memory_world_routes.py](../../app/web/rest/memory_world_routes.py).

<a id="ux13"></a>

## UX13. Find a setting, and turn memory back on from the screen that says it is off

**Closed December 12, 2026.** Find a setting opens the matching area and focuses the control. Memory and Diary save memory enablement and explain the restart for extraction and embedding. Checked both recovery paths in desktop and mobile Chromium layouts.

**What exists.** The drawer has twelve sections and remembers subtabs. Memory
alone has fourteen. There is no search inside the drawer. When
`memory.enabled` is off, Memory and Diary say to edit config and offer no
switch. Most of the configuration cheatsheet never appears in the drawer,
which is fine; the empty state already names the one switch the person needs.

**Why.** The UI sends the person to a file to undo the sentence the UI just
showed them.

**Remaining.** A drawer search that jumps to a section and highlights the
control. On the disabled Memory and Diary states, one "Turn memory on" that
patches `memory.enabled` and says extraction and embedding come back.

**Do not.** Generate the drawer from every memory field. That is thousands of
lines of worker knobs. This is not the feature-flag catalog in DT3.

**Source check:** [MemoryTab.tsx](../../web/src/features/settings/MemoryTab.tsx),
[SettingsNavigation.tsx](../../web/src/features/settings/SettingsNavigation.tsx),
[configuration.md](../../docs/configuration.md).

<a id="ux14"></a>

## UX14. A failed model test should name the next step

**Closed December 12, 2026.** Both probe paths classify provider errors. Routes explains automatic context, shows a targeted next step and identifies the short test on success.

**What exists.** Routes can Test and Save. Test classifies auth, a missing
model, rate limit, and timeout, then shows the code and the provider body.
The context field stores `0` as auto. The warning that an advertised window
will not fit a local GPU is a comment in the component and a row in the
configuration guide, not text next to the field. The probe is a one-token
ping, so it succeeds for a model that will fail on a real prompt.

**Why.** Misconfiguration shows up as a code, or as a later turn that feels
like she stalled.

**Remaining.** Under the context field: `0` uses the advertised size, and a
large local value can fail to load. Map the known test codes to one sentence
and what to change. When the provider returns an out-of-memory or context
error, name the context field.

**Do not.** Guess VRAM. Explain values the person set and errors the probe
already returns. Do not pretend the one-token ping loaded the full prompt.

**Source check:** [LlmRoutesSection.tsx](../../web/src/features/settings/LlmRoutesSection.tsx),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py).

<a id="ownership"></a>

## Ownership and safety

<a id="sf1"></a>

## SF1. A pairing token when the server leaves loopback

**Closed December 12, 2026.** Network binds require pairing for REST, private files and WebSockets. The published MCP listener accepts the operator key. Isolated browser and desktop-origin checks covered pairing, attachments and reconnects.

**What exists.** `web_server.host` defaults to `127.0.0.1`. Docker sets
`AIKO_WEB_HOST=0.0.0.0` and publishes port 6275. CORS allows the Vite and
Tauri origins. `/ws` calls `accept()` with no check. `GET /api/health`
returns `session_key`. A browser loading the UI from that server uses the
same origin for its API requests. Being on the same LAN alone says nothing
about origin, and CORS does not authenticate a client. The debug compose
overlay also publishes the embedded MCP server.

**Why.** Phone-on-LAN and Docker are documented ways to run her. Both
currently mean anyone who can open the port can read chat and memories and
change settings.

**Remaining.** When the bind address is not loopback, require a locally
generated credential on REST and the websocket. Let the trusted local
operator retrieve the initial pairing secret. Keep
`/api/health` as `{ok: true}` for the Tauri probe, and stop putting
`session_key` on that response when the socket is not loopback. The same
gate covers MCP if that port is published.

**Do not.** Put the token in the query string. The macOS shell polls health
before the webview exists and must keep working. Tauri's custom origins stay
a first-class client.

**Source check:** [server.py](../../app/web/server.py),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py),
[docker.md](../../docs/docker.md),
[settings.py](../../app/core/infra/settings.py).

<a id="sf2"></a>

## SF2. A consistent copy of the companion

**Closed December 12, 2026.** The offline companion command holds the same writer lock as app startup, snapshots SQLite and recall vectors, and verifies a versioned manifest before restore. On disposable installs, recall, documents and attachments survived a round trip, and interrupted replacement resumed before startup.

**What exists.** One SQLite file plus a live WAL, a separate LanceDB tree,
documents, attachments, the persona file, and `user.json`. `export_session`
returns role, content, and time for one session and has no callers. The
documented wipe is deleting the Docker volume or reseeding the world.

**Why.** Copying the folder while she is running can tear the database away
from the vector index. Restoring SQLite alone makes recall lie. There is no
"take a copy before I experiment."

**Remaining.** Quiesce writers, snapshot SQLite with its backup API, then
Lance, blobs, and persona, with a manifest and a schema version. Exclude
keychain secrets. Restore only while the process is stopped. If the manifest
and Lance disagree, rebuild the index.

**Do not.** Offer a partial import. Idle workers write during a naive copy.
Do not put provider keys into the bundle.

**Source check:** [chat_database.py](../../app/core/infra/chat_database.py),
[docker.md](../../docs/docker.md).

<a id="sf3"></a>

## SF3. Deleting a chat should say what is still remembered

**Closed December 12, 2026.** Chat deletion offers JSON and Markdown export, removes transcript search and affected outlines, and lets people separately erase memories and diary entries citing the chat. The private-text diagnostic switch controls full turn replies. Isolated API, storage and browser checks covered the choices and deferred vector cleanup.

**What exists.** `clear_messages` deletes messages, summaries, and thread
notes. Its docstring says long-term memories are cross-session and
untouched. `RagStore.delete_messages_for_session` exists and has no callers.
The UI confirm says the delete cannot be undone. Raw replies are also written
to the log on the turn path.

**Why.** The transcript disappears. Vectors, extracted memories, diary lines,
and the log can still carry it. The confirm describes a smaller delete than
the person expects, and a larger one than a blind cascade should perform.

**Remaining.** One action with an explicit checklist: transcript, message
vectors, outlines that quote those ids, and a separate choice about memories
and diary rows that cite them. Offer the existing `export_session` shape as
JSON or Markdown before delete. A log mode that keeps the tag summary and
drops response bodies.

**Do not.** Cascade-delete every memory that mentions the chat. Memories are
cross-session on purpose. Keep the tag lines the debugging guide greps.

**Source check:** [chat_database.py](../../app/core/infra/chat_database.py),
[rag_store.py](../../app/core/rag/rag_store.py),
[SessionSidebar.tsx](../../web/src/features/sessions/SessionSidebar.tsx).

<a id="sf4"></a>

## SF4. One card for what she can do in this session

**Closed December 12, 2026.** Tools shows the registered conversation capabilities, active search provider, connected browser, available folders with access scope and the running chat client’s destination. Isolated REST and phone-width Chromium checks covered runtime changes and both local and remote chat.

**What exists.** Conversation tools include calendar, world, weather,
activity, goals, and workflows. Settings → Tools toggles time, recall, web
search, and reminders. The web toggle is labeled DuckDuckGo. The brain search
lane is LangSearch and does not fall back to DuckDuckGo. The "Active:" line
prints internal tool names. Filesystem and browser plugins ship disabled.
The model picker already says local versus remote.

**Why.** The person cannot see, in one place, whether she can search, whether
a folder is mounted, whether a browser is connected, and whether this turn's
history leaves the machine.

**Remaining.** A read-only card from the live registry and plugin status, in
ordinary words. Fix the DuckDuckGo label. When the chat route is remote, one
line naming the host and that history and memories on this turn leave the
machine.

**Do not.** Invent a second tool catalogue. An "active tools" dump of
internal names is not the card. Do not store another copy of the prompt.

**Source check:** [ToolsTab.tsx](../../web/src/features/settings/ToolsTab.tsx),
[tools.md](../../docs/tools.md).

<a id="sf5"></a>

## SF5. Put the text of a book in from the World tab

**Closed December 12, 2026.** Book rows accept passages, units and credits, preserve read progress on appended text and reject stale edits. Reading and room summaries use their existing bounded views.

**What exists.** Idle reading and `inspect_item` only return passages stored
in `state.chapters`. The room guide says to supply them with PATCH because
the World tab has no passage editor. The tab edits name, description, kind,
and place. `look_around` lists counts.

**Why.** She cannot read a book the person cares about unless someone
hand-patches JSON.

**Remaining.** On a book row: paste passages, set `text_unit`, keep the
source and rights fields the room guide already describes, and show the
passage count. The editor says that idle reading will quote the text later.

**Do not.** Build the shared reader. That is IM3. Do not add a downloader.
Large pastes must not enter the room summary.

**Source check:** [aiko-room.md](../../docs/aiko-room.md),
[WorldItemRow.tsx](../../web/src/features/settings/world/WorldItemRow.tsx).

<a id="sf6"></a>

## SF6. A quiet window for reminders she already delivers

**Closed December 12, 2026.** The owner can save a local quiet window. Due reminders still persist exactly once as silent system messages and wait in the panel until marked seen. Verified restart, same-day and overnight boundaries, active Live speech, owner isolation and phone-width controls.

**What exists.** `ReminderDispatcher` delivers due one-shots about every 30
seconds while the process is up, including with no browser connected. Delivery
writes a proactive chat row. If a Live voice session is active and no turn is
in progress, she speaks the text. Her own sleep state gates the proactive
director and does not gate this path. Nothing consults a user quiet window.
A machine that wakes will deliver the backlog on the next pass.

**Why.** A reminder set for the morning fires into a Live session in the
middle of the night if the machine was asleep, and the only way to stop the
speech is to cancel the reminder.

**Remaining.** A local window. Inside it, still persist the row, do not
speak, and do not treat it as a proactive nudge. Show it as waiting in the
existing reminders panel.

**Do not.** Add recurrence or an OS notification. That is D1-R. Do not drop
the row. A stopped app still delivers on next start.

**Source check:** [reminder_dispatcher.py](../../app/core/goals/reminder_dispatcher.py),
[proactive_presence_mixin.py](../../app/core/session/proactive_presence_mixin.py).

<a id="path"></a>

## The path a turn takes

These sit beside [A1–A9](../personality/architecture.md). They are not a
rewrite of the mixin session or the single brain-loop consumer. Both are
load-bearing. File splits stay [A3](../personality/architecture.md#a3-the-files-over-the-declared-budget--and-the-fact-that-they-grow).
Recounted the same day, the largest modules are still `memory_settings.py`
(5632), `prompt_assembler.py` (4662), `inner_life_part2.py` (4420),
`concept_synthesis_worker.py` (4309), and `inner_life_part1.py` (4212).

<a id="ar1"></a>

## AR1. Listen before the model warmup finishes

**Closed December 12, 2026.** A cold-start regression runs the normal web entry and requests health and readiness over loopback while the fictional chat model is still warming.

**What exists.** Boot constructs the session, calls `prewarm_runtime`, and
only then starts the HTTP server. The chat warmup is a real "Reply with OK"
call that passes `num_ctx` so Ollama does not load a default 256k cache and
reload later. `list_models` and that chat call use the Ollama client timeout,
which defaults to 300 seconds. A dead Ollama fails `list_models` only after
that wait; `__main__` logs the warning and then listens. A failed warmup chat
is a warning inside prewarm and does not by itself prevent listen. The health
route's own comment says the probe should answer before heavier services
warm. Tauri waits on that probe to open the window.

**Why.** First paint waits on a model load. A stuck local server looks like
a process that never started.

**December 12 update.** [AR6](#ar6) moved the normal web listener ahead of warmup
and tested the ordering and the two probes in isolation. The checks used an
unpackaged web client.

**Acceptance.** Bind and serve `/api/health` before the warmup chat returns.
Keep the explicit `num_ctx` on the first warmup call. Keep
`missing_chat_model` on `hello`. Surface "still warming" somewhere the UI
can show, which is [AR6](#ar6).

**Do not.** Move warmup onto the first user message with no status. Do not
make `/api/health` stay false until models are hot. Leave the TTS warmup
contract alone; this item is when the socket opens, not how an engine warms.

**Source check:** [__main__.py](../../app/web/__main__.py),
[voice_mixin.py](../../app/core/session/voice_mixin.py),
[ollama_client.py](../../app/llm/ollama_client.py),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py).

<a id="ar2"></a>

## AR2. One ordered JSON pump, and a cursor for reconnect

**Closed December 12, 2026.** Every socket has one ordered JSON writer, including direct replies and hello. Handshakes carry increasing epochs. An interrupted turn pages forward from the last saved message ID. Verified slow and fast sockets, disconnect cleanup, real handshakes and a 202-row reconnect in Chromium.

**What exists.** Binary audio used to schedule a concurrent `send_bytes` per
frame. Starlette does not serialize those, so a slow link could deliver the
end of one clip after the next clip's start. Audio now has one deque and one
pump. JSON still schedules each `broadcast` as its own task, and each task
awaits `send_text`, so two token broadcasts can pass each other on one
socket. There is no generation on the JSON envelope. Reconnect history is
[UX1](#ux1): a blip misses tokens until the session id changes.

**Why.** A reordered token stream is a corrupted reply. A missed tail is a
reply the UI will not repair by itself.

**Remaining.** One ordered pump for JSON on a socket, the same idea as the
audio pump. A monotonic epoch on `hello`, and "reload messages after id N
if a turn was open."

**Do not.** Replay PCM. Open a second socket for chat. Drop chat frames the
way a full audio queue might drop a clip ([AR8](#ar8)).

**Source check:** [server.py](../../app/web/server.py).

<a id="ar3"></a>

## AR3. A timed-out waiter must not finish a turn it does not own

**Closed December 12, 2026.** A web timeout requests cancellation and silences that stream while the original queue future retains its socket guard. Verified late tokens are ignored and a returning or failing consumer produces exactly one terminal event.

**What exists.** The web chat thread waits on `enqueue_user_message` for 180
seconds. On timeout the future raises, the waiter broadcasts `error`, and
the client commits the partial bubble and clears the turn. The brain-loop
handler is still inside the stream and keeps calling `on_token`. The next
token sees no streaming draft and opens a new bubble. Nothing sends
`turn_done` for that waiter. Per-socket `active_turn` only rejects a second
send on the same socket.

**Why.** A slow turn becomes an error plus a caret that never receives
`turn_done`, and then a second bubble from tokens that are still legitimate.

**Remaining.** Cancel or ignore late tokens for that generation, and send one
terminal event when the handler actually returns. The queue stays the only
chat consumer.

**Do not.** Start a second `chat_once_streaming` to recover. Remove the
per-socket guard.

**Source check:** [server.py](../../app/web/server.py),
[task_orchestration_mixin.py](../../app/core/session/task_orchestration_mixin.py),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts).

<a id="ar4"></a>

## AR4. Admit the user turn ahead of the next worker on a shared model

**Closed December 12, 2026.** Shared local reply generation and tool selection take the next free slot at user-blocking priority. Tested an occupied gate, a queued worker, the full stream lifetime and independent routes. Chromium verified the wait and generating status in chat.

**What exists.** `LlmPriorityGate` is non-preemptive: priority chooses who
starts next, and an in-flight call runs to completion. `USER_BLOCKING` exists
and the module currently reserves it for an in-turn vision pass. Worker
clients are `GatedChatClient`. The chat client the turn actually calls is not
wrapped. On one local model, a maintenance generate already inside Ollama
holds the GPU until it returns, for up to the client timeout, while the
header still says the reply is being prepared.

**Why.** The wait is invisible. It looks like she is thinking.

**Remaining.** The chat call takes the gate at a priority that beats
maintenance, so the next worker does not start while the person is waiting.
Update the gate's contract comment if `USER_BLOCKING` grows to mean the reply
itself. The status line should say when the wait is behind another local
call.

**Do not.** Abort Ollama by closing the socket. Do not pretend the gate can
preempt a generate that has already started. Workers already understand
cancellation between calls.

**Source check:** [llm_gate.py](../../app/llm/llm_gate.py),
[llm_clients_mixin.py](../../app/core/session/llm_clients_mixin.py).

<a id="ar5"></a>

## AR5. A settings revision, and a patch that rejects keys it did not apply

**Closed December 12, 2026.** All user override writes advance a persisted revision, including atomic replacements and migrations. GET settings and socket hello return it. PATCH checks unsupported fields up front and reports HTTP 400 before applying a mixed request. Isolated concurrent writes, reloads and normal REST and socket paths passed.

**What exists.** `user.json` is a deep-merge over defaults, written by atomic
replace. There is no schema version. Unknown keys are dropped at parse and
kept on disk until something rewrites the file. `PATCH /api/settings` is a
hand-written chain of fields and returns `get_settings()` either way. A key
the chain does not read is a success.

**Why.** A typo looks saved. A route that exists only in memory disappears
across a restart with no id to compare.

**Remaining.** A small integer written on every persist, returned by
`GET /api/settings` and `hello`. HTTP 400 when the patch contains a key the
handler did not apply.

**Do not.** Generate the settings drawer from `memory_settings.py`. Do not
reopen the settings-use guard in A7. Background tuners still must not write
`user.json`.

**Source check:** [settings.py](../../app/core/infra/settings.py),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py).

<a id="ar6"></a>

## AR6. Readiness is a different question from liveness

**Closed December 12, 2026.** The shell can reach health during warmup. The chat status and `/api/ready` report missing models, warmup errors, unavailable retrieval, a stopped brain loop and failed or timed-out replies.

**What exists.** `/api/health` returns `{ok, session_key}`. A failed RAG open
logs a warning and sets the store to `None`, so recall is empty. A failed
warmup is a warning. The badge has three labels. The only boot toast is the
Lance rebuild notice. Nothing in the UI says the index did not open, the
model is still loading, or the brain loop is still inside a turn the waiter
already abandoned.

**Why.** "Online" means the socket accepted `hello`. Empty recall and a cold
model look like personality.

**Remaining.** Keep the cheap health probe so Tauri can open the window
during warmup ([AR1](#ar1)). Put reasons on a separate field or
`/api/ready`: model missing, warmup failed or still running, RAG down, brain
loop alive, last turn error. One line in the UI.

**Do not.** Tail the log into the chat. Add a metrics stack. Put
`session_key` on the unauthenticated health probe once [SF1](#sf1) lands.

**Source check:** [sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py),
[session_controller.py](../../app/core/session/session_controller.py).

<a id="ar7"></a>

## AR7. Count a prompt provider that threw

**Closed December 12, 2026.** The existing turn log counts failed provider calls by name, including calls during aggressive reassembly.

**What exists.** `prompt_assembler.py` has dozens of `except Exception`
handlers that log at debug and substitute an empty string. The turn still
answers. The turn log already records assemble time and provider timings.

**Why.** A provider that throws on every turn removes a block. The reply
looks like she chose not to bring it up. Debug logs are not where that shows
up in ordinary use.

**Remaining.** A count of provider failures on the existing turn line, by
provider name. One provider still cannot fail the turn.

**Do not.** Replace the empty-string fallback with a raised error. Do not
unify decline reasons here. That remains A6.

**Source check:** [prompt_assembler.py](../../app/core/session/prompt_assembler.py).

<a id="ar8"></a>

## AR8. Cap the audio outbound queue

**Closed December 12, 2026.** The socket queue has byte and frame budgets. Slow-send tests cover cancelling an in-flight clip, dropping an unsent clip, preserving the other stream and bounded cancellation.

**What exists.** The audio pump keeps submit order, which fixed a real
reorder on slow links. The deque has no maximum. Producers append while the
pump awaits `send_bytes`. This is the socket queue, not an engine change.

**Why.** A phone on a bad link accumulates PCM for the whole reply and then
plays a burst, or holds it for the life of the socket.

**Remaining.** Bound the deque. Drop or cancel a whole clip past the bound,
using the existing cancel frame, and keep submit order for what remains.

**Do not.** Apply that drop policy to chat JSON. Tokens need the cursor in
[AR2](#ar2). Do not change synthesis, gain, or pacing.

**Source check:** [server.py](../../app/web/server.py).

<a id="recorded"></a>

## Recorded, not queued

Worth knowing. Each one is either smaller than the items above or needs a
design the current code does not yet force.

- **Day headings and find-in-thread.** Bubble times are `HH:MM`. The diary
  already has day headings. A find box over the loaded page would help, and
  must say when the match may be older than the loaded page. Archive search
  stays D8. Sidebar titles are an automatic snippet; rename is a small API
  if the snippet is wrong.
- **The confidence band filters the current memory page.** Kind, tier, and
  text search hit the API. The band is applied in the browser after the
  fetch, and the comment says that is deliberate. An empty page then reads
  as an empty memory. Either send the band with the query or say the empty
  state is this page only.
- **Two libraries named knowledge.** The nav label Documents is the RAG
  upload tab. Memory → Knowledge is saved web-search claims. Shared moments
  also appear as diary rows and on Together.
- **Local spend.** Venice usage is an account-wide dashboard and says so.
  Other remote routes and local Ollama have no running total, and nothing
  splits main chat from workers. A local ledger of tokens per role per day,
  with USD only when the provider reports a price, would answer "what did
  this install do." It will not match an invoice when retries and cache
  billing differ.
- **A dropped file on a job.** Chat uploads land in `data/attachments` and
  that directory is a read-only sandbox root. Workflow quotes bind earlier
  user text. Attachments are outside that lookup, so "summarize the file I
  just dropped" has no stable handoff. Store id, media type, and size on the
  job the way quotes are stored. Do not paste the file into the prompt.
- **A browse trail after restart.** Page memory is in-process. The Work
  drawer already shows saved task evidence. A short projection per browser
  step (URL, title, action, one-line summary) would answer what she opened.
  Do not store the accessibility tree by default.
- **The room has no owner.** `assistant.user_id` scopes memories. World rows
  do not. A guest or an experiment shares the apartment, documents, and
  settings. A first slice would stamp world rows and filter task, reminder,
  and document lists. Existing rows need one migration. This is not
  multi-user login.
- **Mixin init is ordered by hand.** `SessionController` calls a fixed series
  of `_init_*` methods. A mixin added to the class and not called from
  `__init__` fails later, on a live turn. A checklist of required attributes
  at the end of init would catch that. Do not replace the mixins with a
  service locator. Tests patch the one object.
- **Head-of-line on the brain loop.** One thread runs the stream to
  completion. A non-chat handler that does real work before the next pop
  delays the reply, and that wait is a log line. If a handler can block for
  seconds, it should enqueue the work and return. The status the UI already
  shows should say the wait is the brain loop. Do not add a second chat
  thread.

<a id="second-pass"></a>

## Second pass · 11 December 2026

A second source inspection of work, the phone and desktop shells, egress,
plugins, reminders, together, and the room. The first-pass IDs above are
unchanged. Recorded notes above stay notes; they were not promoted. TTS
engines and the Live2D rig remain out of scope.

<a id="work"></a>

## Work

<a id="wk1"></a>

## WK1. An approval is not a free-text comment

**Closed December 12, 2026.** Work shows the operation and its redacted fields with three explicit decisions. Settings lists revocable session grants.

**What exists.** Writes and unknown effects stop with options `approve`,
`approve all`, and `deny`, plus a prompt that can include argument JSON.
The drawer shows those buttons and always leaves the free-text box up. A
sentence that does not match the markers is a deny. "Approve all" lasts
for the process session and has no settings list. `TaskStrip` (which would
show the question in the transcript) is not mounted; `WorkStatusStrip`
only says "Needs answer."

**Why.** "yes, but only the notes folder" either grants the original write
or refuses. The click path for a real write should not parse English for
permission markers. Spoken approvals stay D-approval.

**Remaining.** For an approval: effect, tool in plain words, arguments as
fields, credential keys redacted. Buttons: Allow once, Allow this action
until restart, Don't. No free-text box on that question. A settings row
lists session grants and can clear them. Clarifying questions keep the
text box.

**Do not.** Persist "approve all" across restarts. Treat a typed constraint
as new arguments unless the operation is planned again.

**Source check:** [WorkDrawer.tsx](../../web/src/features/tasks/WorkDrawer.tsx),
[approval.py](../../app/core/tasks/approval.py),
[WorkStatusStrip.tsx](../../web/src/features/tasks/WorkStatusStrip.tsx).

<a id="wk2"></a>

## WK2. Start a job without hoping she calls the tool

**Closed December 12, 2026.** Have her do this starts work from a saved user message and opens the drawer. Chat and button share one admission. Settings controls startup.

**What exists.** `start_workflow` is the only spawn path. REST is
deliberately spawn-free. The empty drawer says to ask in the conversation.
If tasks are off, Settings points at `agent.tasks_enabled` in
`config/user.json`.

**Why.** If she answers in prose, the drawer stays empty. The person should
not have to know the tool name, or edit JSON to turn background work on.

**Remaining.** On a user message, "Have her do this" starts the same
orchestrator with that message as the goal and the source message id, then
opens the drawer. A settings toggle for tasks, with one sentence that work
is off, replaces the JSON hint.

**Do not.** Add a second planner. If she also calls `start_workflow`, the
button should be the start and the turn should see that this message
already has a job.

**Source check:** [WorkDrawer.tsx](../../web/src/features/tasks/WorkDrawer.tsx),
[TasksTab.tsx](../../web/src/features/settings/TasksTab.tsx),
[workflow_tools.py](../../app/llm/tools/workflow_tools.py).

<a id="wk3"></a>

## WK3. Read the saved answer and its quotes without asking her

**Closed December 11, 2026.** The drawer copies the full saved answer, links checked quotes to their steps, and opens source on demand.

**What exists.** The result API accepts rendered, source, and projection.
The drawer always requests the default view and renders a `<pre>`. The
certificate's quotes stay inside verification, shown as a status word and
a reason. Step titles are internal (`workflow mcp: …`, `workflow web
search: …`).

**Why.** The evidence is already stored. Reading it should not require
asking "where did you find that?" or parsing a tool log. The browse-trail
note after restart stays a separate recorded item.

**Remaining.** Under the answer, list each certificate quote with its child
id. Open a step as rendered text, with Source when an artifact exists.
Name the step from the call's goal; keep the tool name in a disclosure.
Copy the answer. Auto lines belong under the step, not as chat noise.

**Do not.** Put browser trees or credentials in the default view. Let a
quote be edited into a new claim.

**Source check:** [WorkResultView.tsx](../../web/src/features/tasks/WorkResultView.tsx),
[work_routes.py](../../app/web/rest/work_routes.py),
[work_evidence.py](../../app/core/tasks/work_evidence.py).

<a id="wk4"></a>

## WK4. A finished bad job should stay on the strip

**Closed December 11, 2026.** The strip and Work count retain the latest root needing review until opened or dismissed.

**What exists.** `WorkStatusStrip` keeps only roots that are running,
paused, or awaiting input. The Work count uses the same set. A terminal
chip used to linger on `TaskStrip`; that strip is not on the page. A final
report lands only in the job's original session.

**Why.** Failed, blocked, partial, and unverified jobs vanish from the
header as soon as they end. UX3 covers italic chat errors and tool chips.
This is the durable work outcome disappearing from the chrome.

**Remaining.** Keep the latest bad root on the strip until opened or
dismissed: "Blocked" or "Needs review", one-line findings, Open. Count
that state in the Work button.

**Do not.** Pin every successful completion. Announce the same final twice
if the report also lands in the thread.

**Source check:** [WorkStatusStrip.tsx](../../web/src/features/tasks/WorkStatusStrip.tsx),
[WorkToggle.tsx](../../web/src/features/tasks/WorkToggle.tsx),
[ChatView.tsx](../../web/src/features/chat/ChatView.tsx).

<a id="wk5"></a>

## WK5. Retry a safe miss; warn when a write may have landed

**Closed December 12, 2026.** A safe unsuccessful read can open one fresh attempt with its original request and guidance. Possible writes and cancellation have explicit warnings.

**What exists.** The drawer cancels the root. Settings can cancel one
child. There is no retry or clone route. An interrupted write is stored as
uncertain and must not be repeated. Cancel has no confirmation.

**Why.** A blocked search and a write that may have landed look like the
same dead job. People retry from the place they read the result.

**Remaining.** On cancel, say the current step may already have reached
the other system. For a partial, blocked, or failed read, "Try again"
starts a new job with the same goal and constraints. For uncertain or
submitted, show that it may already have happened and do not offer a
repeat of that step.

**Do not.** Re-dispatch the old child. Gate the button on the shared
outcome state, not on `status === "failed"` alone.

**Source check:** [WorkDrawer.tsx](../../web/src/features/tasks/WorkDrawer.tsx),
[work_outcome.py](../../app/core/tasks/work_outcome.py),
[agent-harness.md](../../docs/agent-harness.md).

<a id="wk6"></a>

## WK6. Say when a job is stalled or missing a capability

**Closed December 11, 2026.** Work detail shows overdue heartbeats and the unavailable skill. Manual resume checks its current availability.

**What exists.** Stale heartbeats are logged; the default action is warn.
`heartbeat_at` is on the snapshot and unused in the UI. A missing skill
pauses with phase `waiting_capability` and no message; the drawer shows
"Waiting", and Resume starts a slice that pauses again.

**Why.** A live plan, a dead thread, and a missing plugin need different
next steps.

**Remaining.** If a running row's heartbeat is older than the stall
threshold, say "No progress since …". For `waiting_capability`, name the
capability and hide Resume until it is back. Do not fail the row from the
UI.

**Do not.** Cancel a write because the heartbeat is old. Use the existing
stall setting.

**Source check:** [task_heartbeat.py](../../app/core/tasks/task_heartbeat.py),
[harness_mixin.py](../../app/core/tasks/workflow/harness_mixin.py),
[WorkDrawer.tsx](../../web/src/features/tasks/WorkDrawer.tsx).

<a id="wk7"></a>

## WK7. Show the expiry before Resume closes the job

**Closed December 12, 2026.** Paused work shows its deadline. Expired work can be closed explicitly or safely restarted through the fresh-attempt path.

**What exists.** A job stores `expires_at` seven days from start. That
field is not in the work snapshot the UI sees. A manual pause is not
auto-woken. The next slice, including Resume, ends with "This work expired
while waiting."

**Why.** A paused investigation looks saved, then Resume finishes it.

**Remaining.** Show the date on a paused job. If it is past, say the job
will close, with a separate "Start a fresh job from this goal" via the
retry path in [WK5](#wk5).

**Do not.** Silently extend the clock on every pause.

**Source check:** [harness_mixin.py](../../app/core/tasks/workflow/harness_mixin.py),
[task_execution_mixin.py](../../app/core/tasks/task_execution_mixin.py).

<a id="wk8"></a>

## WK8. Show this job's allowance while it runs

**Closed December 11, 2026.** The drawer shows usage against all four limits and the extension the runner can grant.

**What exists.** Defaults are planning turns, operations, active seconds,
and reported tokens. The result tab hides usage inside a disclosure.
Continuation adds a fixed extra; the button does not say how much. This is
per-job burn, not the recorded daily spend ledger.

**Why.** The person learns the cap when the job has already paused.

**Remaining.** On the running header: turns, operations, active time, and
reported tokens against the limits, plus a note when tokens were not
reported. The continue button states the extra it will add.

**Do not.** Treat reported tokens as an invoice. Add a second meter for
chat.

**Source check:** [WorkDrawer.tsx](../../web/src/features/tasks/WorkDrawer.tsx),
[task_runtime_mixin.py](../../app/core/tasks/task_runtime_mixin.py).

<a id="shell"></a>

## Shell

<a id="sh1"></a>

## SH1. Reserve the keyboard and the safe area on the phone

**Closed December 12, 2026.** Mobile chat and setup follow the visual viewport, reserve safe areas and scroll long onboarding cards.

**December 13 follow-up.** With a simulated 34 px bottom inset and a
375 × 366 visible area, the keyboard gap fell from 50 px to zero and
the transcript grew from 145 to 203 px in Chromium and WebKit. Checked
multiline drafts, a panned viewport, keyboard dismissal, a 320 px phone
and zero inset. The software keyboard on a physical phone remains unverified.

**What exists.** `viewport-fit=cover` draws under the notch and home
indicator. The app is `height: 100%` with no `visualViewport` listener and
no `interactive-widget`. The only `env(safe-area-inset-bottom)` in the
shell is the work-drawer reply form. First-run is a centered fixed card
with no overflow. I9 is a device check; the reservation is absent in
source.

**Why.** On an installed iPhone PWA the home indicator sits on Send, and
the software keyboard covers the textarea. The first-run audio step can
clip.

**Remaining.** Pad top and bottom safe areas on the chat chrome and the
onboarding card. Listen to `visualViewport` (or an equivalent) so the
composer stays above the keyboard. Make the onboarding card scrollable.

**Do not.** Rebuild the mobile/PWA foundation. UX7 still owns transcript
roles and focus between Send and Stop.

**Source check:** [index.html](../../web/index.html),
[index.css](../../web/src/index.css),
[ChatView.tsx](../../web/src/features/chat/ChatView.tsx),
[FirstRunOnboarding.tsx](../../web/src/features/onboarding/FirstRunOnboarding.tsx).

<a id="sh2"></a>

## SH2. Offer install on a secure origin, and say when it cannot

**Closed December 12, 2026.** Setup and Settings capture the browser’s native install offer, explain insecure origins and support manual home-screen installation.

**What exists.** The production service worker registers outside Tauri.
There is no `beforeinstallprompt` handler and no install step in
onboarding. A phone opened at `http://<lan>:6275` is not a secure context,
so install never succeeds. That is the same phone-on-LAN path [SF1](#sf1)
secures.

**Why.** Apple meta tags and a manifest imply a home-screen app. Nothing
asks, and an insecure origin fails silently.

**Remaining.** A prompt on a secure origin. On an insecure one, one sentence
that this page cannot be installed. Do not rebuild the worker.

**Do not.** Claim I9 is finished by adding a prompt alone. Device
verification stays I9.

**Source check:** [main.tsx](../../web/src/main.tsx),
[manifest.webmanifest](../../web/public/manifest.webmanifest),
[FirstRunOnboarding.tsx](../../web/src/features/onboarding/FirstRunOnboarding.tsx).

<a id="sh3"></a>

## SH3. The offline shell should not pretend she is starting

**Closed December 12, 2026.** Failed browser navigation opens an offline page with device-network status and Retry. Open chat also responds to network changes.

**What exists.** On navigation failure the worker returns the cached `/`.
`/api`, `/ws`, and avatar paths are bypassed. `navigator.onLine` is written
into debug and crash context and never into the badge or empty state.
UX3 owns badge wording; UX8 owns the empty-state desktop sentence.

**Why.** A painted shell still cannot chat. "Offline", "this phone is
online and the computer is asleep", and "the cached page has no backend"
are the same spinner.

**Remaining.** An offline page or empty state that says the companion is
unreachable, and whether this device has no network. Keep network-first
for navigations.

**Do not.** Invent an offline chat mode.

**Source check:** [sw.js](../../web/public/sw.js),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts).

<a id="sh4"></a>

## SH4. The notification bell is a session log, or it asks the OS

**Closed December 12, 2026.** The notification drawer explains its window scope and restores the last 50 entries and their unread count after reload.

**What exists.** The bell opens an in-memory archive (cap 50). On a phone,
toasts skip the corner popup and only increment the badge. Nothing under
`web/` calls `Notification.requestPermission`. A reload drops the archive.
D1-R remains reminder recurrence and OS delivery. SF6 remains the quiet
window for reminder rows.

**Why.** "No notifications yet" after a reload reads as "nothing happened."
A backgrounded PWA gets no alert.

**Remaining.** Either explain that the bell is a session log, or ask once
for permission and say what a denial means. Persist the archive across
reload if it stays the product surface.

**Do not.** Build the reminder OS notifier here.

**Source check:** [notifications.ts](../../web/src/stores/slices/notifications.ts),
[NotificationBell.tsx](../../web/src/features/notifications/NotificationBell.tsx),
[NotificationDrawer.tsx](../../web/src/features/notifications/NotificationDrawer.tsx).

<a id="sh5"></a>

## SH5. Presence chrome for the boolean the server already folds

**Closed December 12, 2026.** The phone header and desktop tray show the shared presence fold and can hold it away across windows or resume automatic focus. Multi-socket reconnect/disconnect checks, a 320px browser, desktop IPC and the Windows Rust tray code covered the control.

**What exists.** Presence is a per-socket boolean, OR-folded. Away is zero
sockets; a backgrounded phone that keeps the WebSocket is not away. Quiet
/ DND for Live and "chime in when I'm not at the window" for typed chat
live only in Settings. Closing the main window hides to the tray and can
leave the persona window keeping the fold present. L20 owns the lifecycle
model; this is the shell chrome.

**Why.** Closing the laptop lid with the persona window open, or locking a
phone with a live socket, looks like she still has company, and there is
no "I'm away" on the top bar or tray.

**Remaining.** A status and a control for the boolean the server already
folds, on the mobile top bar and the tray menu. Do not invent a second
availability model.

**Do not.** Reopen L20's per-device evidence and expiry design here.

**Source check:** [server.py](../../app/web/server.py),
[proactive_presence_mixin.py](../../app/core/session/proactive_presence_mixin.py),
[VoiceTab.tsx](../../web/src/features/settings/VoiceTab.tsx),
[lib.rs](../../web/src-tauri/src/lib.rs).

<a id="sh6"></a>

## SH6. Recover windows off a missing monitor, and honor the always-on-top default

**Closed December 12, 2026.** The tray can bring either window to the pointer display, falling back to the primary work area. The persona defaults on top and restores a saved off preference. Verified native compilation, monitor geometry and preference reload. Physical monitor removal remains a device check.

**What exists.** Window-state restores position with no check that the
monitor still exists. Reset position recenters only the persona window and
lives in Settings → Avatar. Tray "Show main" only shows and focuses.
`tauri.conf.json` sets persona `alwaysOnTop: true`; the store defaults
`aiko.persona.always_on_top` to false and reapplies that on show.

**Why.** Both windows can restore onto an unplugged display, and the reset
control sits on the window the tray cannot move. The first show also drops
her behind other apps against the documented default.

**Remaining.** Tray actions to reset main and persona onto the current
monitor. Align the store default with the config, or stop fighting it on
every show.

**Do not.** Change gaze saturation across monitors. That contract is
already specified.

**Source check:** [lib.rs](../../web/src-tauri/src/lib.rs),
[tauri.conf.json](../../web/src-tauri/tauri.conf.json),
[layout.ts](../../web/src/stores/slices/layout.ts),
[AvatarTab.tsx](../../web/src/features/settings/AvatarTab.tsx).

<a id="sh7"></a>

## SH7. Say when the shell or the service worker changed under you

**Closed December 12, 2026.** Diagnostics displays the loaded backend revision, web build and shell. The production worker is stamped for each build. Chromium verified that a replacement offers an explicit reload and first installation stays quiet.

**What exists.** The Tauri bundle is `0.1.0` with no updater plugin.
`hello` carries no shell or backend build id. The service worker calls
`skipWaiting` and `clients.claim` with no `controllerchange` prompt. I9
still needs to verify an installed update on a device.

**Why.** A new app against an old venv, or a deploy mid-conversation that
claims the client, never surfaces before a lazy chunk loads from a
different build.

**Remaining.** A version row in Settings or Diagnostics, a build id on
`hello` or readiness, and a "reload to update" prompt when the worker
claims. An updater channel for the desktop shell is a later slice.

**Do not.** Auto-reload mid-turn without asking.

**Source check:** [tauri.conf.json](../../web/src-tauri/tauri.conf.json),
[sw.js](../../web/public/sw.js),
[server.py](../../app/web/server.py).

<a id="sh8"></a>

## SH8. Keep the backend launch error the shell already built

**Closed December 12, 2026.** The connection badge retains the launch error through socket retries until hello. Startup guidance reflects the platform, and the crash screen reports delivery status. Verified handshake recovery and a failed crash POST in Chromium.

**What exists.** On Tauri, ensure-backend waits and builds a failure
string that points at a macOS log path on every platform. The socket hook
stores that in `lastError`, then the close handler clears it. The badge
and empty state never render it. AR1 and AR6 own listen order and
readiness. The render boundary claims the crash was logged while a failed
POST is ignored.

**Why.** A failed launch stays "Waiting for Aiko…" for as long as the
retry loop runs, and the one useful sentence is discarded.

**Remaining.** Surface `lastError` on the badge or empty state until a
successful `hello`. Point at the real log path per platform. Make the
crash screen honest when the report POST fails.

**Do not.** Tail `app.log` into the chat.

**Source check:** [lib.rs](../../web/src-tauri/src/lib.rs),
[useAssistantSocket.ts](../../web/src/hooks/useAssistantSocket.ts),
[ErrorBoundary.tsx](../../web/src/components/ErrorBoundary.tsx).

<a id="privacy"></a>

## Privacy and egress

<a id="pr1"></a>

## PR1. Pin bundled plugin packages and say what enable means

**Closed December 12, 2026.** Both bundled npm servers use exact versions, lock digests and SHA-512-verified dependency trees. Settings discloses the operating-system account and signed-in Chrome access. Isolated activation rejected changed package bytes and a modified lock before launch.

**What exists.** Filesystem and browser ship disabled. Enable runs
`npx -y` with no version pin for `@modelcontextprotocol/server-filesystem`
or the browser package. The child runs as the logged-in user. The browser
card does not say a signed-in Chrome session is in reach. P3–P8 stay the
broader plugin platform.

**Why.** Enable is the moment code from the registry starts with the
user's rights. The folder list cannot contain that.

**Remaining.** Pin version and integrity for each bundled server. On the
card: package name, that it runs as this user, and for the browser that
signed-in pages are reachable. Refuse activation when the pin does not
match.

**Do not.** Treat the folder allow-list as a substitute for a pin.

**Source check:** [filesystem/entry.py](../../plugins/filesystem/entry.py),
[browser/entry.py](../../plugins/browser/entry.py),
[manager.py](../../app/mcp/client/manager.py).

<a id="pr2"></a>

## PR2. Do not trust a server's readOnlyHint as a silent pass

**Closed December 12, 2026.** Remote read-only annotations grant no host permission. Debug calls create ordinary generation-bound Work tasks. Checked a signed-in snapshot stand-in, stale approval, per-tool session grants and a stored completion receipt.

**What exists.** Non-filesystem tools become `read` when the server sets
`readOnlyHint`, else `unknown`. Reads run with no approval question.
`call_external_mcp_tool` on the embedded debug server calls the manager
with no task row, no generation check that fails, and no approval.

**Why.** A browser snapshot of a signed-in tab is the read that carries
mail and documents. The prompt the person sees is only for mutations the
server admits.

**Remaining.** Treat `readOnlyHint` as a claim. Keep the filesystem read
list. Require an ask for browser navigation, input, and snapshot until the
tool is on an explicit host allow-list. Make the debug caller take the
same generation check and record the call.

**Do not.** Remove session "approve all" as the per-tool grant it already
is.

**Source check:** [manager.py](../../app/mcp/client/manager.py),
[resource_file_tools.py](../../app/mcp/server_tools/resource_file_tools.py),
[task-approvals.md](../../docs/task-approvals.md).

<a id="pr3"></a>

## PR3. Name every live route that leaves the machine

**Closed December 12, 2026.** LLM routes names active off-device destinations and the data each receives. Embedding changes use the provider catalogue and require permission for non-loopback hosts. Worker and live policy permissions are independent, revocable and checked at generation. Verified isolated request, settings reload, retargeting and browser paths.

**What exists.** Routes label providers local or remote. Search
reformulation refuses a non-private worker. The embedder POSTs raw text to
`{provider.base_url}/api/embeddings` with no host check.
`llm.embedding.provider_id` is not a row in the routes table.
`worker_default` retargets maintenance workers in place. SF4's planned
line names the chat host for this turn.

**Why.** A local chat model with a remote worker still sends transcripts,
memories, and titles. Pointing the embedder at any other host sends
memories, messages, and document chunks there.

**Remaining.** One egress line per live non-loopback route: chat, worker,
workflow, embedding. Put the embedding control next to the other routes
and refuse a non-local host unless the person confirms. Extend the
private-route check to workers that receive transcripts or titles.

**Do not.** Invent a second provider catalogue.

**Source check:** [embedder.py](../../app/llm/embedder.py),
[LlmRoutesSection.tsx](../../web/src/features/settings/LlmRoutesSection.tsx),
[llm_clients_mixin.py](../../app/core/session/llm_clients_mixin.py),
[query_reformulation.py](../../app/core/memory/query_reformulation.py).

<a id="pr4"></a>

## PR4. Strip activity titles the documented rule already describes

**Closed December 12, 2026.** The desktop collector and backend use the same title filter for URLs, hosts and absolute paths. Awareness Settings explains worker access.

**What exists.** Awareness is off by default. Titles are stored for
allowlisted apps. Python drops a title only when it contains `https://`,
`http://`, `www.`, or `file://`. Bare hosts and absolute paths survive.
Those titles go into the interpretation worker prompt. The chat prompt
gets the app name. The Voice → Awareness readout can show a URL that
Python then drops.

**Why.** Mail subjects and document paths leave on a timer when the worker
is remote, and the screen and the disk can disagree.

**Remaining.** One strip in Rust and Python: scheme, bare host, absolute
path. Say on the allowlist field that a stored title is sent to the worker
model. Keep app-name-only in the chat prompt.

**Do not.** Reopen C6's UIA roadmap.

**Source check:** [handlers.py](../../app/core/activity/handlers.py),
[interpretation_worker.py](../../app/core/activity/interpretation_worker.py),
[VoiceTab.tsx](../../web/src/features/settings/VoiceTab.tsx).

<a id="pr5"></a>

## PR5. Name Open-Meteo and stop treating a village as GPS-free

**Closed December 11, 2026.** The panel names both endpoints. Home lookups use the resolved point by default, with optional 0.1° rounding. Saving with shared sky off skips the conditions fetch.

**What exists.** The World weather toggle says "Coarse city only — never
GPS." Saving a city geocodes via Open-Meteo. Refresh sends full float
coordinates. The screen prints four decimals. `tools.weather` defaults
on, so a forecast question geocodes even when sync is off.

**Why.** The control describes a local shared sky. The request is a
third-party lookup of home, resent on the worker cadence.

**Remaining.** Name the host on the toggle and on first save. Round the
stored point to city scale for the ambient feed; keep a precise lookup
only for a question just asked.

**Do not.** Add GPS.

**Source check:** [WorldWeatherSection.tsx](../../web/src/features/settings/world/WorldWeatherSection.tsx),
[providers.py](../../app/llm/weather/providers.py),
[weather_mixin.py](../../app/core/session/weather_mixin.py).

<a id="pr6"></a>

## PR6. Manage the search key from Settings

**Closed December 12, 2026.** Tools manages the write-only search key and provider, shows missing-key fallback, and discloses file-backed credentials.

**What exists.** `PUT /api/settings/search-credentials` and
`has_api_key` already exist. No Settings component calls them. A failed
keychain write stores the key in `user.json`. LangSearch with no key
silently uses DuckDuckGo. The Tools checkbox still says DuckDuckGo
([SF4](#sf4) owns the capability card and that label).

**Why.** The keychain path exists only for a caller who knows the REST
route. A lost key looks like DuckDuckGo from the one checkbox.

**Remaining.** On the web-search control: provider, host, key set or not,
clear, and a one-line failure when the keychain fell back to `user.json`.
Say when a missing LangSearch key selected DuckDuckGo. Keep the key
write-only.

**Do not.** Return the key on GET.

**Source check:** [search_provider_mixin.py](../../app/core/session/search_provider_mixin.py),
[sessions_settings_routes.py](../../app/web/rest/sessions_settings_routes.py),
[ToolsTab.tsx](../../web/src/features/settings/ToolsTab.tsx).

<a id="pr7"></a>

## PR7. Stop logging refused personal text, and rotate crash files

**Closed December 12, 2026.** Diagnostics keeps reason codes while hiding private previews by default. A persistent switch restores private text for debugging. Crash reports and dumps rotate and the clear action targets standard diagnostic files. Verified both switch directions, fictional sentinels, and database preservation.

**What exists.** File logging defaults on. The intact-query refusal logs a
reason without a preview. Other privacy blocks can log an input preview at
INFO, and the redaction path logs both the original and the scrubbed preview.
Diary workers log entry bodies. `data/crashlog.txt` is append-only; Windows also writes
minidumps. SF3 owns dropping chat response bodies from the turn path.

**Why.** A log mode that drops chat bodies still leaves the exact strings
the product refused to send out, with no Settings clear.

**Remaining.** Keep the decision and reason code in diagnostics. Exercise
block, redact and diary writes with distinct fictional sentinel strings.
Assert that none of those strings appear in default INFO logs, including
the pre-redaction input. Give crashlog and minidumps rotation, and one "clear
diagnostic files" action that does not touch the chat database.

**Do not.** Delete the database from that action.

**Source check:** [fact_check_privacy.py](../../app/core/memory/fact_check_privacy.py),
[diary_worker.py](../../app/core/proactive/diary_worker.py),
[crash_logging.py](../../app/core/infra/crash_logging.py).

<a id="pr8"></a>

## PR8. Say that plugin tool text stays with the job

**Closed December 12, 2026.** Plugin cards explain retention. An owned step can delete its saved source, and browser jobs omit raw accessibility snapshots.

**What exists.** External tool results land in `work_result_artifacts` and
survive until the finished task is cleaned up (default 30 days). Running
or paused jobs keep them longer. Browser ranking memory is in-process;
the saved artifact is the underlying text. The browse-trail recorded note
is about showing a trail after restart; this is retention disclosure.

**Why.** Turning a plugin off does not remove a folder read or a Chrome
snapshot from the same database as the transcript.

**Remaining.** On the plugin card, state that tool text is kept with the
job for 30 days. A delete on that job's evidence removes the artifact
row. Do not store a browser accessibility tree by default.

**Do not.** Change the in-process page cache as a drive-by.

**Source check:** [result_artifacts.py](../../app/core/tasks/result_artifacts.py),
[task_cleanup_worker.py](../../app/core/tasks/task_cleanup_worker.py),
[browser-perception.md](../../docs/browser-perception.md).

<a id="world-together"></a>

## World and together

<a id="wd1"></a>

## WD1. A reminder keeps its origin and a history on the panel

**Closed December 11, 2026.** A two-chat regression reproduced delivery into
the wrong chat. After the fix, two delivery passes and a database reopen
left one marked notice in the source chat. The active chat received no
bubble or speech. The Reminders panel keeps delivered and cancelled entries
and opens a retained message through the archive reader. SF6 owns quiet
hours and D1-R owns recurrence and OS delivery.

**Source check:** [chat_database.py](../../app/core/infra/chat_database.py),
[reminders.py](../../app/core/goals/reminders.py),
[RemindersPanel.tsx](../../web/src/features/settings/RemindersPanel.tsx).

<a id="wd2"></a>

## WD2. List the one-off appointments the calendar tool already stores

**Closed December 11, 2026.** Settings → Tools → Calendar lists appointments
by local start month and supports manual creation and cancellation through
the same owner-scoped SQLite store as the chat tool. Permissions controls
Aiko’s access independently. Coverage includes changes in both directions,
crowded months, time offsets and isolation between owners.

**Source check:** [calendar.py](../../app/llm/tools/calendar.py),
[ToolsTab.tsx](../../web/src/features/settings/ToolsTab.tsx),
[RemindersPanel.tsx](../../web/src/features/settings/RemindersPanel.tsx).

<a id="wd3"></a>

## WD3. Edit and archive a goal from the panel that already lists them

**Closed December 11, 2026.** The Goals panel edits summaries and archives
or restores a goal through its journal store. It displays the conversation
progress view for each individual goal. Tests cover a reported step alongside
a personal note, a corrected source, a changed goal, stale edits, and
archive and restore. UX10 owns the general memory browser.

**Source check:** [goal_store.py](../../app/core/goals/goal_store.py),
[GoalsPanel.tsx](../../web/src/features/settings/memory/GoalsPanel.tsx).

<a id="wd4"></a>

## WD4. Open a moment she noticed, and do not invent its date

**Closed December 12, 2026.** Together opens retained evidence for tagged and detected moments, rejects invalid dates and reports the last recorded movement of each relationship score.

**What exists.** Manual pins with one message id get "Open original
message." Moments from `tag` or `llm` store source ids and show `via
tag` / `via llm`, and the origin route refuses them unless the source is
manual. An unparseable `when` is logged and stored as now; anniversaries
use that field.

**Why.** The timeline of things she noticed has no way back to the
exchange, and a typo becomes "on your mind today."

**Remaining.** Open origin for tag and llm moments that have a usable
source id. Reject or re-prompt an invalid date instead of substituting
now. Show when an axis score last moved.

**Do not.** Reopen H22's ritual evidence question.

**Source check:** [TogetherTab.tsx](../../web/src/features/settings/TogetherTab.tsx),
[shared_moments.py](../../app/core/relationship/shared_moments.py),
[world_mixin.py](../../app/core/session/world_mixin.py).

<a id="wd5"></a>

## WD5. Idle-life review in names, with the rejection kinds that matter

**Closed December 11, 2026.** The Idle life panel resolves review flags and
resource changes against the visible room inventory. The timeline exposes
recorded reasons and lets the reader filter by decision stage.

**What exists.** The timeline, flags, and export shipped. Flag text still
says `drink {instance}` and `item {id}` while the World tab has the
names. The event-type filter omits `plan_rejected`, `model_options`, and
related kinds that only appear under "all events" as JSON. The idle-life
plan already deferred daily charts.

**Why.** The November review needed rejection reasons. They are stored,
and the screen still makes you hunt.

**Verified.** A reheat flag retains the vessel ID and drink batch. The panel
labels available items by name, falls back to the ID for missing items, and
shows rejection reasons before the evidence is expanded.

**Do not.** Rebuild the recorder. Leave daily charts deferred.

**Source check:** [WorldIdleLife.tsx](../../web/src/features/settings/WorldIdleLife.tsx),
[idle_life_review.py](../../app/core/world/idle_life_review.py),
[idle-life-context-and-observability.md](idle-life-context-and-observability.md).

<a id="wd6"></a>

## WD6. Take back an undelivered gift

**Closed December 11, 2026.** The giver can cancel a scheduled parcel from
Gifts and seasons. The room keeps cancelled parcels private across retries,
restarts and the delivery date. A parcel already delivered stays with Aiko.

**What exists.** Prepare creates a package. Undelivered packages are
hidden from the room snapshot, so they are not in Belongings where Delete
lives. The Apartment panel expands status and private contents. Submitting
again with a new request key creates a second package.

**Why.** A wrong card or day waits until delivery; the reveal cannot be
undone from the UI.

**Verified.** Cancel twice, retry preparation, reopen the store past the due
date, and attempt cancellation after a separate parcel has been delivered.

**Do not.** Delete a delivered gift without an explicit separate action.

**Source check:** [apartment_mixin.py](../../app/core/world/apartment_mixin.py),
[ApartmentPanel.tsx](../../web/src/features/settings/world/ApartmentPanel.tsx),
[apartment_routes.py](../../app/web/rest/apartment_routes.py).

<a id="wd7"></a>

## WD7. Weather decor should say what it adds, and a failed fetch should not say loading

**Closed December 11, 2026.** Belongings marks weather decor, and the weather panel distinguishes waiting, last success and failed refreshes.

**What exists.** On cold or snowy weather the worker inserts `extra
blanket` (`given_by="weather"`); on clear warm days, `open window`. The
next signature removes them by slug. Belongings badges gifts from the
user only. While `current` is null the panel says "Fetching
conditions…"; worker failures are swallowed. Outfit nudges stay with
avatar work.

**Why.** Room objects appear and disappear as ordinary decor, and a dead
provider looks like a slow first fetch.

**Remaining.** On the weather section: last fetch time, and that the room
may gain or lose named objects. Badge weather-given items. Distinguish a
failed fetch from loading.

**Do not.** Change pajama or outfit selection here.

**Source check:** [weather_mixin.py](../../app/core/session/weather_mixin.py),
[WorldWeatherSection.tsx](../../web/src/features/settings/world/WorldWeatherSection.tsx),
[WorldItemRow.tsx](../../web/src/features/settings/world/WorldItemRow.tsx).

<a id="wd8"></a>

## WD8. Do not claim an activity the room did not do

**Closed December 12, 2026.** Reading advances a supplied passage through the household action and Make tea uses the station and a real vessel. Belongings shows remaining portions. Checked stale and repeated requests, an empty station, and the Chromium book picker.

**What exists.** Where / Posture / Activity call `PATCH /api/world/state`
and write the room prompt line. A reading activity names the latest book
without a read action or a passage. Give → Tea still creates a consumable
food named tea, while the kitchenette portions and vessels are a different
system. `state.supplies` is not shown. SF5 owns pasting book passages.

**Why.** The overview can say she is reading a book the room never opened,
and she can be out of tea while Belongings only shows a station name.

**Remaining.** Activity that implies reading or tea should go through the
household action that can fail. Show kitchenette supplies next to the
drink UI. Leave passage editing with SF5.

**Do not.** Let the dropdown invent passage progress.

**Source check:** [WorldTab.tsx](../../web/src/features/settings/WorldTab.tsx),
[world_store.py](../../app/core/world/world_store.py),
[WorldDrink.tsx](../../web/src/features/settings/WorldDrink.tsx).

<a id="left-in-place"></a>

## Already owned elsewhere

Left where they are, on purpose.

- Personality pilots, cue quality, concept lifecycle, and ordinary-use
  validation stay in the [personality index](../personality/index.md).
- TTS engines, synthesis streaming, and pacing parity stay in the voice
  notes and P24. AR8 is the outbound queue only.
- Live2D channels, blink, gaze, and outfit changes on the rig stay in the
  avatar and live-mode entries. UX8 is the header telling the truth about
  an owner the server already elects.
- Bookmarks (D9), archive semantic search (D8), rehearsal (D11), the
  relationship inspector (DT2), the feature-flag catalog (DT3), reminder
  recurrence and OS notifications (D1-R), spoken approvals (D-approval),
  the shared reader (IM3), live availability lifecycle (L20), desktop
  sensory channel (C6), calendar recurrence and sync (K12), and the
  plugin platform (P3–P8) were not re-filed. SH5 is shell chrome only;
  WD2 is the one-shot list beside Reminders; PR1 is pin-and-disclose for
  bundled servers.
- Connection ownership (A2), layering (A4), commit gates (A5), provider
  frames (A6), the settings-use guard (A7), and the post-turn brain-loop
  block (P16) stay in their entries. AR5 and AR7 are the narrow edges of
  A7 and A6, and they say so.
- First-pass UX1–UX14, SF1–SF6, and AR1–AR8 were not rewritten. Recorded
  notes (day headings, confidence band, local spend, attachment handoff,
  browse trail, room owner, mixin checklist, brain-loop head-of-line)
  stay recorded, not promoted.
