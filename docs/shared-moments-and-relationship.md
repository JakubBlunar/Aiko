# Shared moments & relationship depth

This doc covers the v7 schema bump — the `shared_moment` episodic memory
kind, the four-axis `relationship_axes` store, the anniversary surfacing
path, and the new "Together" UI tab.

## Gestures during conversation

Aiko can choose a small gesture while replying, such as a head pat for
reassurance. Text and voice use the first complete gesture tag in a completed
reply. The avatar and chat badge carry the gesture. The tag stays out of the
transcript and spoken words. Cancelling a reply or reaching the model's output
limit before completion leaves the gesture unplayed.
If the model writes a built-in gesture kind as a tag with a label, such as
`[[hug:you're right here]]`, chat and speech discard that markup. Only the
documented `[[touch:…]]` form can produce a gesture receipt.

When a gesture accompanies a conversation, a long reply can be about the
topic. Leaving quickly can have many causes. The affection learner looks
for feedback about the delivered kind on the next turn in that session.
A clear welcome can lift its weight, a request for space can lower it, and
an ambiguous reply leaves the weights alone. This affects style only.
Present boundaries and explicit directions about initiating touch still apply.

An action can be the whole answer. Aiko can invent a short movement in
`[[touch:act::raised an imaginary curtain]]` or `[[touch:raised an imaginary curtain]]`.
Named shortcuts and custom kinds with optional emoji and label still work.
The label supplies the detail. Custom gestures use the rig's generic lean.
On an explicit request for silence the reply prompt offers that format and
the slow-response filler stays off. Aiko can choose it spontaneously too.

In ordinary typed and voice chat a complete standalone touch, optionally
after a reaction, needs a successful dispatch before it counts. A
`gesture_only` outcome saves an empty text body and the descriptor together.
It skips spoken-text learning. The session-scoped avatar event can open a
draft even before any tokens. The normal completion event supplies the
message ID for reactions. Reload shows the action in place of text.
A blocked standalone gesture gets one brief words-only fallback attempt.
Incomplete output, tool turns and autonomous main wakes do not use this
shortcut. Dispatch is evidence of a backend action, not proof someone saw it.

A direct request for physical space applies immediately to the touch channel.
When someone asks who gave or imagined a gesture, the reply can identify the
participants without replaying it on the avatar. The next turn can see the
kind of gesture delivered with the previous reply, including a custom kind.
A new invitation can lead to another gesture. These checks use the current
message and existing badge, with no background inference or cooldown.
Affection learning counts a touch from the dispatched action. An unplayed tag
in the model's raw response contributes no touch signal to the next turn.

“No hugs right now” applies to this reply. “Please don't offer me hugs anymore”
asks Aiko to wait for an invitation in later chats too. Asking for one hug
allows that instance. “You can offer me hugs again” restores her discretion.
The same distinction applies to named head pats, cuddles, high fives, pokes,
boops and nudges. Aiko follows the retained speaker's own words. Editing or
removing a source changes the next reading. The touch callback also checks
for a newer standing request made in another window while she was replying.

A short answer to a single direct offer applies to that gesture for one
turn. “Yes, please” can accept an offered hug. “No thanks. High five?”
leaves the hug out and still invites the high five. Answering a choice
between gestures or accepting another offer does not lift a standing
restriction. Custom action labels are checked too, including recognizable
descriptions of embracing someone or patting their hair.

A request to stop teasing or a short upset after banter can focus the
reply reader on what the speaker says now. This keeps the earlier punchline
out of the recent turns used for that reading. The shared joke remains
available for a different occasion.

## Returning to mixed feelings

When asked how she feels about a named subject, Aiko can revisit her own
earlier anticipation and concern in another chat. The ordinary reply
reader checks up to 1,500 original messages over 14 days for that owner,
excluding private sessions. It can supply the dated remark and up to three
later reports naming the same subject. A proposed check alone has no result.
A partial check can encourage her while leaving the original risk open.
She can also return to what excited her without rehearsing the worry.

A bare test announcement supplies no result. A single named test can carry a
nearby “it worked” report from the same chat across a neutral follow-up.
Two possible subjects leave the result unassigned. Hearing about a good run
can ease her worry without guaranteeing the next one.

This is a narrow English follow-up reader. Pronouns alone don't trigger
cross-chat retrieval. It writes no mood, grievance or permanent resolution.

When asked about a changed routine, the opinion reader can also use a
reported change to a lease, contract or membership. It keeps past pleasure
with the speaker who expressed it. Estimated savings, a lower cost and a
refund have different implications. An activity ending alone establishes
neither free time nor a purchase.

## Familiarity in conversation

A large topic cluster lets Aiko skip the introduction. Specific nicknames,
in-jokes, past occasions and routines still need their own evidence. A simple
greeting can stand alone. Added news or a request still deserves a response.
These are cues for composing the reply and leave the transcript intact.

When invited to choose something for her own project, Aiko can take
account of direct feedback about how she talks about her work. Enjoying
her excitement while losing the thread in long explanations can guide
a shorter answer. A temporary need for rest leaves future detail open.
Current instructions and later corrections take priority.

## Remembering a nickname

For a direct question about a named nickname, Aiko can check the original
exchange in the existing six-month conversation window (up to 1,500 messages).
An explicit invitation belongs to the person who gave it. A short acceptance
must immediately follow the proposal in the same conversation within fifteen
minutes. A proposal alone stays open. A scoped yes, refusal, replacement and
withdrawal each apply to the person addressed. A second grant can make the
same nickname mutual.

The check uses retained dialogue for this owner and skips private chats.
It handles short, explicit exchanges and single-word names. It does not
change the profile.

For a simple greeting, Aiko can choose a recent, explicitly welcomed nickname.
The optional suggestion uses only a capitalized single name from the last
14 days (up to 1,500 messages). Her own usage never extends that window.
A replacement supersedes the older choice. A scoped invitation, withdrawal,
or closeness pacing cue withholds the suggestion. Recent use in the last six
messages encourages a break. This narrower address window is independent of
her ability to recall the older naming exchange.

An explicit request to use a real name while doing an activity pauses a
nickname suggestion. The speaker can report finishing that same activity.
The original invitation must still be valid. An unrelated ending or the
assistant's own words cannot lift the pause.

## Playing tic-tac-toe

Open **Settings → Together → Tic-tac-toe** and select **Play with Aiko**. You
play X. Pick an empty square and Aiko places O if the game is still in play.
You can pause mid-game, close the tab, and return to the same board. Resign
to finish early or select **Play again** after a result.

The local profile has one shared board across chats and windows. Aiko's move
comes from the game rules. Both marks are saved together, and each window
uses the board version it saw when you clicked. Reading the board and playing
moves need no inference. Starting a new game clears the previous result.

Mentioning a little free time can give Aiko room to suggest a variation
on something she enjoyed or simply stay in the conversation. She can
distinguish her past enjoyment from playing along at someone's request.
This creates no game, reminder or scheduled retry.

If you leave a shared activity up to Aiko, she can suggest the board, choose
something else or just chat. This choice needs no board lookup. A short yes
to a choice between activities leaves the selection open. When
you accept her invitation, chat can point you to the control for the current
game. Choose **Resume** to keep a paused position. You place the first X
on the board yourself. An invitation, an acceptance, or a change of topic
in chat leaves the marks where they are.

## Why

Before v7 the relationship surface was flat:

- `RelationshipTracker` only tracked **phase + total turns + a handful
  of calendar milestones**.
- `relationship_pulse` wrote one `self_tagged` memory per week.
- Episodic memory had no `(when, what, vibe)` shape — `event` /
  `callback` / `reflection` rows were loosely episodic but
  unstructured.

The plan was to give Aiko **structured episodic memory** and a
**multi-dimensional relationship state** so that the prompt can surface
"a month ago today …" naturally and Aiko's tone can drift slowly with
the relationship instead of snapping between hard-coded phases.

## Schema (v6 → v7)

`app/core/infra/chat_database.py` bumps `_SCHEMA_VERSION` from `6` to `7` and
applies two changes:

1. **`memories.metadata TEXT` column** — a nullable JSON blob. Today
   it carries the shared-moment structured payload
   (`when`, `what`, `vibe`, `participants`, `source_message_ids`,
   `last_anniversaried_at`) but the column is intentionally generic so
   future structured kinds can ride the same column without another
   schema bump.
2. **`relationship_axes` table** — one row per user keyed by `user_id`
   with four `REAL` columns (`closeness`, `humor`, `trust`, `comfort`)
   and an `updated_at` ISO timestamp.

Old v6 databases get both via `ALTER TABLE memories ADD COLUMN
metadata TEXT` and a `CREATE TABLE IF NOT EXISTS` for the axes table.
Existing rows survive intact (their `metadata` defaults to `NULL`).

## Detection (three tracks)

Detection is **belt-and-braces** so we get coverage without spamming
LLM calls:

- **Track 1 — inline tag.** Aiko emits `[[moment:vibe:short summary]]`
  inline during a reply (max one per turn). The reply stripper hides
  the tag from the user-visible transcript. `extract_inline_tags` in
  `app/core/relationship/shared_moment_extractor.py` pulls every match.
  Vibe is normalised onto a closed vocabulary
  (`VIBE_VOCABULARY`); unknown labels collapse to `general`.

- **Track 2 — speaking-window LLM detector.** Mirrors
  `PromiseExtractor`: `MomentDetector.should_run_llm` gates each call
  on `min_turn_gap` user turns + `cooldown_seconds` wall-clock + at
  least one signal. These include Aiko's resolved emotional reaction or a raw
  moment-grade tag, feedback about an interaction, an explicit report of a
  completed first activity together, a milestone, a kept promise, or a gift.
  Signals only select exchanges for review. The LLM is asked to return one
  JSON object describing the moment, or `null` when nothing genuinely
  worth remembering happened. Strict-by-default; the detector is
  designed to **miss** small moments rather than over-tag.

  When a proposed exchange drops the condition from a short, cited
  statement of welcome, the detector can recheck the complete original
  words as feedback. A complete nested claim can be checked even if
  the response lacks the final outer brace. The same source checks apply.

  A learned occasion for saying good night can match other ways of
  turning in. A current limit on a gesture takes precedence over that
  example. Saying someone is too tired for a particular gesture can
  hold it back for one turn without updating their standing preference.

  `GET /api/shared-moments` includes process-local `detector_stats`.
  Each screened turn counts once as eligible, throttled or lacking a signal.
  First-report and reaction counters overlap those totals. Compare them with
  calls started (`llm_scheduled`) and accepted writes (`llm_persisted`) to see
  where an opportunity stopped. These counters contain no conversation text.

- **Track 3 — manual "Mark as moment".** A hover action on chat
  message bubbles in `ChatView.tsx` calls
  `POST /api/chat/messages/{id}/mark-moment` with a vibe. These are
  pinned by request. Together's **Open original message** reads the selected
  bubble by message ID and source conversation, even after its caption is
  edited. It shows the speaker, timestamp and up to 1,200 characters. Removing
  the moment leaves the conversation intact. A deleted bubble has no
  retrievable origin. The default caption identifies the speaker. Opening
  the pin reads the current wording from chat. Giving the pin a descriptive
  title in Together makes that title searchable as a shared moment and it
  survives removal of the source. Untitled pins have no topical search vector.

  Moments Aiko tags or detects can open a retained source message from the
  same conversation. Together rejects invalid dates on creation and editing.
  Each relationship score shows the last observed change to that score;
  older scores acquire a timestamp the next time they move.

  Schema v54 removes older automatic captions and matching caption history
  when the exact original bubble still verifies the copied wording. It
  preserves independently written titles. A legacy caption whose origin
  had already disappeared or changed can require manual review.

## Storage (`SharedMomentsStore`)

`app/core/relationship/shared_moments.py` is a thin lens over `MemoryStore` that
serialises / deserialises the structured metadata. CRUD surface used
by `SessionController` + the REST layer:

- `add(summary, vibe, ..., pinned=False)` / `add_from_candidate(cand)`
- `update(moment_id, **fields)` — including `pinned`
- `stamp_anniversary(moment_id, when_iso)` — merge-only patch on
  `metadata.last_anniversaried_at`
- `delete(moment_id)`
- `list(offset, limit, vibe=None) -> (rows, total)`
- `iter_all()`

## Anniversary surfacing

`app/core/relationship/anniversary.py` is pure functions. `pick_anniversary` walks
the list of `SharedMomentRow`s and matches against calendar windows
(`1 month`, `3 months`, `6 months`, `1 year`, then yearly) with a
±1-day tolerance. Tie-breakers, in order:

1. **Window precedence** — longer windows first (`1y` beats `1mo`).
2. **Pinned > unpinned**.
3. **Newer `when` first** (within the same window).
4. **Higher salience**.

A 6-hour `last_anniversaried_at` rate-limit prevents the same moment
from firing the anniversary block on every turn during a long chat. The
prompt provider also enables `limit_family`: any recently stamped moment
blocks another anniversary offer for that interval, even if a different
moment matches. This reads the existing persisted stamps, so restarting
does not re-arm the family. The Together view retains per-moment selection.

`SessionController._render_anniversary_block` produces a terse prompt
line — `"On your mind today — a month ago today: …"` — placed right
after `relationship_block` in `PromptAssembler` and dropped in
`aggressive` mode.

Small bonus: `RagRetriever` adds `+0.05` to a shared-moment row's
score when its `metadata.when` is hitting an anniversary today, so
the standard memory block gravitates toward the same row the
anniversary block called out.

## Relationship axes

`app/core/relationship/relationship_axes.py` defines:

- `RelationshipAxesState` — `{user_id, closeness, humor, trust,
  comfort, updated_at}`, all four axes clamped to `[-1, 1]`.
- `RelationshipAxesStore` — SQLite CRUD with **decay-on-read**
  (exponential, ~30-day half-life, only applied past a 60-second
  staleness threshold so we don't decay on every tick).
- `RelationshipAxesUpdater.apply_turn(...)` — cheap, no LLM. Combines
  reaction-tag deltas (`_DELTAS_REACTION`), moment-vibe deltas
  (`_DELTAS_MOMENT_VIBE`), milestone bumps, gift / promise-kept
  flags, and a tiny user-text keyword hint. Every per-axis delta is
  capped at `±0.08` per turn so no single bursty turn can pin an
  axis at saturation.

Rendering: `render_axes_block` returns `""` unless at least one axis
crosses `±0.5`. When it does, the renderer surfaces **at most the top
two** axes, never the full dashboard, so the LLM doesn't start
narrating numbers.

When a pause already qualifies for a typed or spoken continuation and Aiko
has to choose her own subject, the same axes can help her choose between
open threads. A running joke may fit a playful exchange. The handling examples
show how a speaker's “my” changes when Aiko answers, and how shared or
unspecified ownership can carry through the joke. Low comfort, trust
or closeness favors an easier, concrete subject. If the person has picked a
subject or put one aside, their choice takes precedence. Aiko selects the
topic and writes the line in a single model call. Only the line reaches chat
and speech. Prepared messages and task results keep their own subjects.

In a running joke Aiko can invent the character's next move or picture herself
in the scene. When a proactive line adds a personal anecdote to a subject the
speaker described as fiction, the delivered line can keep a complete opening
punchline or explicitly frame the scene as imagined. If the person asks what
Aiko actually did and then asks what the character might do, the same model
call can supply a source and a separate punchline. An earlier exchange or a
factual self-memory already in context can establish the real action. When
that detail is missing, she can say so and still answer the imagined part.
For the punchline, Aiko chooses who acts, what they might do, and how certain
to sound. A line like “The ferryman would hand me a tiny oar” can go straight
to chat or speech. If an invented detail could sound like part of Aiko's own
history, she can place it explicitly in her version of the story.

Aiko can use an observation from earlier dialogue or a factual self-memory to
ground a detail in the punchline, even when the remembered setup came from a
different sentence. Remembering that she made a ticket establishes the ticket.
A separate observation can establish the ink on it. The comparison checks the
feature, its location and the owner using close source wording. If the owner is
ambiguous or the reports conflict, the feature can stay imaginary. A proposed
move such as whispering a haiku to get past a ghost can stay conditional
regardless of past experience.

When someone brings a joke back days later, Aiko can search the conversation
archive for its distinctive name and read the lines on either side. An old
reply can establish what she imagined for the joke. The speakers' reports
establish who saw the real detail. If the exchange ended before anyone gave
the character a role, Aiko can remember leaving that part open.

## "Together" UI tab

Lives inside `SettingsDrawer.tsx`. Shows:

- **Header** — phase chip, days known, total turns, total sessions.
- **Anniversary card** — highlighted when `summary.anniversary_today`
  is set, with vibe + window label.
- **Axes bars** — four horizontal bars, live-updated from a debounced
  `relationship_axes_updated` WebSocket event.
- **Milestones** — vertical list with crossed-off dates.
- **Moments timeline** — paginated list (page size 20). Each card is
  a date pill + vibe pill + summary. Row actions: edit, delete,
  pin / unpin. Vibe filter dropdown above the list. "+ Add manually"
  opens an inline form for a manual moment.

Backed by `togetherView` slice in `web/src/store.ts` and the
`/api/together` + `/api/shared-moments` + `/api/chat/messages/{id}/mark-moment`
REST surface in `app/web/server.py`.

## Picking separately

Ask in chat, for example, `Which title for our story, "Last Tram" or "Night Window"? Keep your pick hidden.`
Aiko sees just the two or three quoted options when making her private choice.
She saves the title and her reason before asking for your vote. Reply with the
title, or say `I pick Last Tram because it feels like a departure.` The reveal
shows both choices and the reasons each person gave.

Before voting, `Change "Last Tram" to "First Ferry".` starts a fresh round.
The current round belongs to this chat and survives reopening it. After a
reveal, `Reveal our picks` brings back the result. Starting another round
replaces the private ballot. Earlier public reveals remain in the transcript.

## Taking a noticing walk

Before a walk, ask Aiko for one thing to listen for or look for. On returning,
you can tell her what caught your attention, including something different
from what she suggested. If you just say you're back, she has room to ask.
Saying you stayed in closes the invitation.

This exchange uses the recent turns in the same chat. Aiko's response draws
on the speaker's own description. The invitation itself schedules no check-in.

## Remembering what helped after a misunderstanding

A mood dip can affect the tone of a reply regardless of its cause.
The personal check-in and repair watch also need a direct indication
of friction with Aiko. Indirect or ambiguous remarks can pass without
a repair cue. The short watch looks for both a recovered mood
and a direct confirmation that things are okay between the participants.
A laugh, an apology or its acceptance alone leaves the watch running until
it expires. The shared moment links the initial message and the confirming
exchange. Details of what helped still need evidence of their own.

J14 currently covers listening versus offering ideas when the user explicitly
opens a vent. Aiko can use a standing request such as “When I vent, please
listen first,” or an accepted offer from an exchange where the user clarified
what they wanted. A work-specific preference can apply to a vent explicitly
about work. The latest applicable preference in that scope guides the reply,
and a direct request in the current turn takes precedence.

A normal reply gets just the response guidance. When the user asks what they
agreed or whether listening helped, Aiko can consult the dated exchange.
The archive keeps the request, offer and endorsement distinguishable. An
outcome requires a separate user report. The person can describe the
occasion and then say in the next sentence whether it helped. A report
that Aiko listened establishes the action alone. A cheerful turn or an affect-based
repair moment supplies no evidence of agreement or success.

For a direct question about whether listening first helped, Aiko can answer
from the latest explicit report for each named setting. Work and home can have
different outcomes. If the person gave a reason, Aiko can quote their words.
An unresolved setting stays open, and feedback on one occasion creates no
standing preference. A separate request can change what to do next
even when it follows feedback in the same message. A request to
offer ideas during work vents leaves other contexts alone.
A short question asking both what the user requested when venting and
whether it helped can use the same factual reply path. It keeps a
listening trial separate from feedback, checks that the trial followed
the request, and keeps work and home outcomes separate. An outcome
alone does not establish a standing request. Longer questions still
use the normal generated reply. A short “that didn't help this time” can refer back to the
same exchange when the person opened a vent and Aiko explicitly listened.
The lookup rechecks all three messages. A general “did it help?” following
an unspecified action leaves the reference open. If the person also states
what they want next time, that request can guide the next matching vent.

Aiko also uses explicit feedback about her own response before an interview,
audition, presentation, exam, recital or performance. For example, “Your joke
before my interview helped” can guide a gentle joke when the user is nervous
before an audition. Disappointment after the audition gets the ordinary
response. A later “Actually, what helped was that you stayed with me” switches
the guidance to quiet company. Aiko acknowledges direct feedback briefly and
lets the user leave it there. The user can also withdraw the earlier feedback.

A report can name its own occasion. A short follow-up can refer back to the
feedback or to Aiko's reply to pre-event nerves in the same exchange, within
ten minutes. The response-mode diagnostic includes the supporting message IDs.
Only the guidance reaches the reply prompt. Feedback stays scoped to these
pre-event situations and leaves the relationship axes untouched.

Aiko can also form a tentative impression of how someone receives her
self-expression. On an invitation to discuss her own creative work, she
can draw on direct appreciation for her enthusiasm or for the way she
weighs a choice. On questions of taste, encouragement to disagree about
a subject stays with that subject. Agreement remains an option. No feeling,
motive, project history or relationship score is inferred from silence.

A compliment and a qualification can coexist. If enthusiasm is welcome but
the listener gets lost in detail, Aiko can keep the excitement and share one
detail. An immediate correction can lift the brevity cue. Fatigue on one
evening does not establish a lasting preference. Praise without a named
project needs an adjacent project question and Aiko's own enthusiastic reply.

The latest explicit report for that situation replaces the earlier one.
An immediate correction or withdrawal can refer back within the same chat
over a short acknowledgment (up to fifteen minutes). A request for brevity
or quiet can take priority for one turn without erasing the earlier report.
Only a short cue goes to the model. The response-mode diagnostic retains
the evidence IDs. This is a narrow reader of English feedback.

The [support-preference lookup](../app/core/conversation/support_preferences.py)
reads at most 400 original messages from the preceding 30 days for the
current owner. The first pass recognizes short English statements and offers,
with adjacent messages within ten minutes for an agreement. It reads the
current transcript each time, so changed or deleted evidence takes effect on
the next lookup. It adds no model call, background job or separate memory
record. The existing `agent.implicit_need_enabled` setting controls the
response-mode provider.

When someone asks for help picking a single next step, the response-mode
cue narrows to that request. Explicitly ending the planning can close it
again. Neither change establishes how the next conversation should go.

## Privacy + cost posture

- **Track 2 LLM cost gate.** The Track-2 detector is *off* by default
  unless a moment-worthy signal fires AND cadence/cooldown both
  allow. In a casual chat session it should fire **zero** LLM calls.
  Per-turn stats expose `llm_scheduled`, `llm_completed`,
  `llm_returned_null`, `llm_skipped_throttled`,
  `llm_skipped_no_signal` so any regression in gating is observable.
- **Persona never recites the system line.** The persona file
  explicitly tells Aiko to bring up an anniversary naturally if it
  fits, never to force a "remember when" or quote the system line.
- **All disabling switches live in settings.** Disabling
  `shared_moments_enabled` cuts inline tag persistence and the
  Track-2 detector; disabling `shared_moments_llm_enabled` keeps
  the inline-tag path but skips the LLM call;
  `anniversary_surfacing_enabled` mutes the prompt block;
  `relationship_axes_enabled` mutes the axes block and updater.

## Disabling switches (`AgentSettings`)

| key                            | default | effect |
|--------------------------------|---------|--------|
| `shared_moments_enabled`       | `true`  | master switch for moment persistence and the Together tab |
| `shared_moments_llm_enabled`   | `true`  | enables the Track-2 LLM detector specifically |
| `shared_moments_min_turn_gap`  | `5`     | minimum user turns between Track-2 runs |
| `shared_moments_cooldown_seconds` | `300` | wall-clock cooldown between Track-2 runs |
| `anniversary_surfacing_enabled`| `true`  | turns the anniversary inner-life block on/off |
| `relationship_axes_enabled`    | `true`  | enables both axes updater and prompt block |

## Out-of-scope follow-ups

- **Multi-user moments / participant attribution beyond Jacob.**
  Single-user is fine for v1; everything keys on `user_id = "jacob"`.
- **Exportable timeline (Markdown / PDF).** Adding now would balloon
  the UI work; deferred.
- **Multi-room / outdoor scene linkage** for moments — out of scope
  for the world feature already, and stays out of scope here.

## Where to look next

- Schema: `app/core/infra/chat_database.py`
- Memory layer: `app/core/memory/memory_store.py`, `app/core/relationship/shared_moments.py`
- Detection: `app/core/relationship/shared_moment_extractor.py`
- Axes: `app/core/relationship/relationship_axes.py`
- Anniversary: `app/core/relationship/anniversary.py`
- Prompt assembly: `app/core/session/prompt_assembler.py` (`_anniversary_provider`, `_axes_provider`)
- Session wiring: `app/core/session/session_controller.py`
  (`_post_turn_inner_life`, `_maybe_schedule_moment_llm_job`,
   `_render_anniversary_block`, `_render_axes_block`)
- REST + WS: `app/web/server.py` (`/api/together`, `/api/shared-moments`,
  `/api/chat/messages/{id}/mark-moment`, broadcasts)
- Frontend types + store: `web/src/types.ts`, `web/src/store.ts`,
  `web/src/api.ts`, `web/src/hooks/useAssistantSocket.ts`
- UI: `web/src/components/SettingsDrawer.tsx` (Together tab),
  `web/src/components/ChatView.tsx` (mark-as-moment hover action)
- Persona: `data/persona/aiko_companion.txt`
- Tests: `tests/test_memory_store_metadata.py`,
  `tests/test_shared_moment_extractor.py`,
  `tests/test_shared_moment_detector_llm.py`,
  `tests/test_relationship_axes.py`,
  `tests/test_anniversary_provider.py`,
  `tests/test_web_server_together.py`,
  `web/src/store.together.test.ts`,
  `web/src/components/TogetherTab.test.tsx`
