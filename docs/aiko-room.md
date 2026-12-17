# Aiko's room

The [idle life guide](idle-life-quality-improvements.md) explains when
Aiko can choose these activities herself and how to inspect a decision.

## Grounded idle activity

The apartment and garden are simulated places with authoritative stored state;
they are not desktop sensors or permission to use external tools. Idle activity
only uses items in the current scene (or carried items). Failed item mutations
are reported as failures, not journalled as completed experiences.

Reading requires actual supplied text in a book's `state.chapters` (a non-empty
list of non-empty strings). A title, blurb or legacy progress counter alone does
not enable reading. Each successful step retains a bounded `last_read_excerpt`;
finishing does not invent replacement book contents. Under World → Belongings,
open a book’s passage editor to paste text, select chapters or passages, and
record the author, source URL and rights. Editing already-read text resets
progress. Adding passages preserves the portion Aiko already read.

### Public recommendations

Ask “Could you recommend a real book?” or “Which painting would you pick for me?”
Aiko can choose or pass. For simple English requests the conversation supplies
a small [offline catalogue](../app/core/conversation/public_works.py) with
thirteen entries across books, songs, compositions, paintings, film and anime.
Each entry has a source link and check date. They give Aiko no reading,
listening or viewing history. Ask “Where can I find The Time Machine?” for
the matching listing. Explicit searches still use the configured lookup path.
You can also ask “Do you remember who directed Spirited Away?” or “Who
was The Time Machine written by?” Aiko checks the requested role and medium.
A fictional credit and a public namesake can both come up, with separate sources.

When Aiko picks a public book, song, composition, film or anime, she can add
what the title makes her picture. Follow up with “Who wrote it?” or “Where
can I find it?” The recent exchange must still identify the exact listing.
A song's writing credit alone leaves its performer open. The same applies
to a film's director and the composer of its score. Asking if she has read,
watched or heard the work keeps the limits of that listing in view.

Ask which other anime has the same director as a named film. Shared credits use
curated identities. You can also ask “What else did they direct?” after
a recommendation or a named credit. If Aiko finds another title, “Where
can I find it?” now refers to that second work. Follow-ups within the
recent exchange skip works already offered.

Any resemblance is still an interpretation. A small
[geography example](../app/core/conversation/public_geography.py) distinguishes
a river's immediate outlet from the next step downstream. Ask “Where does
the Anacostia River flow into, and then what?” to see both sources.

During her usual idle decision, Aiko can browse a couple of offline entries at
the desk if a sampled interest of hers matches. A title, a credit or a type
of work can suggest a connection. Aiko might see a painting with a garden in
its title because she likes gardens. The menu favours listings absent from the
recent journal and leaves room for a different direction. The title alone
says little about the contents or how she'll feel. She can pick one title,
choose another activity or leave it alone. An optional second look lasts until the
next step for up to a day. That choice can include another credit by the same
creator. The dated away journal records only the listing she inspected and its
source. Browsing never advances a book, starts a search or adds a preference.

**Online art discovery** is off by default. In **Settings → Memory → Knowledge**,
allow Aiko to explore paintings. During normal idle decisions with a supported
interest she can choose a broad topic, including an adjacent idea. Only a fixed
search term goes to the [Art Institute of Chicago](https://api.artic.edu/docs/).
The topic can disclose an interest. Personal labels and conversations stay out
of the museum request. Existing private reading and name checks, idle curiosity
switch and hourly and daily allowances still apply. A search spends one request,
with at least an hour between attempts and a day before repeating a topic.
There is no LangSearch fallback.
The art and music catalogues check separate parts of a mixed preference
when offering and authorizing a topic. For example, enjoying mist while
disliking portraits can support a fog search. The excluded subject stays
out even when a broader interest would allow other suggestions.
A past interest, fatigue or a pause can withhold a direction without
editing the original taste. A clear return can make the named subject
eligible again.
A comparison gives the preferred direction priority. The alternative
needs support of its own, such as enjoying both. Aiko can still choose
either supported topic or skip the search.
Enjoying or disliking making something alone doesn't decide whether she
wants to browse it. A separate interest in looking or learning can still
support catalogue exploration.

Up to three public-domain painting listings are available for a day. She can
keep one, dismiss them or do something else. Up to twelve kept records are
usable for thirty days, separate from personal memory. Ask “Which painting did
you keep?” or “Who painted …?” for the museum attribution. The source link
is available via “Where can I find …?” A label alone gives no viewing experience.
Turning discovery off stops new requests. Stored entries remain available locally.

Before an idle research lookup, an exact question about a composer,
recording artist or museum credit can be settled by a unique current
saved listing. Aiko keeps a receipt on the question. The shelf still
owns the credit and its original expiry. This costs no search allowance,
doesn't establish listening or viewing and doesn't create a second
personal memory. A title alone or a credit in another role won't do.

For a recommendation, try “Could you recommend a painting you've actually
seen?” or “Which painting would you pick from your saved listings?” Aiko
can pick one or pass. A general painting request can also draw on the
offline catalogue. She can share an observation or her reaction to a
reproduction with her pick. A recommendation alone establishes neither
a visit nor a preference.

You can follow a pick with “Who painted it?”, then “And what did you
notice about it?” and “How did it make you feel?” Aiko checks the
original choice and each intervening answer against the same local
record. A listing alone can supply a credit and a link. A changed
record can't inherit an earlier viewing.

**Looking at a painting** has its own switch just below discovery, also off
by default. With both on and a local Ollama worker that supports vision,
Aiko can open one suggested or kept work. This sends its image ID to the
museum and shares the search cooldown and idle request budget. A valid JPEG
costs one local vision call when she chooses to look. There is no camera,
private file access or remote model fallback.

The model receives the reproduction without the museum label. Up to two
current interests of Aiko's can inform her response locally. She describes
a visible feature separately from what it makes her feel or imagine.
Ask “What did you notice in …?” for the observation. She can react
positively, negatively, feel mixed or leave it open. Viewing never saves
the listing as a favourite or creates a preference. Her observation can
be mistaken. Up to six dated notes retain the source record, image URL,
hash of the submitted image, model and optional reaction. The shelf
stores no image bytes. Notes are usable for thirty days from the listing
fetch. Ask “Which painting did you look at?”, “Have you seen …?” or
“Did you like …?” A failed view leaves only the listing to go on.

**Making connections.** Aiko can notice a pattern in a passing remark
such as “The lanterns along the canal are lighting up one at a time.”
You can describe a scene directly, without saying “I noticed” or asking
for a comparison. She decides whether a resemblance is worth sharing.
When descriptions overlap, she can compare how things happen or how they
are arranged. Chance in one scene and coordination in another can be what
makes the comparison interesting. A shared word or colour may mean little.
You can ask how far the analogy holds. She can reconsider whether the
shared feature remains when you correct the story and distinguish the
resemblance from any explanation of how it came about.
She can draw on earlier remarks from either of you, original chat excerpts
already recalled, or a recent observation from a reproduction she viewed.
A saved title alone supplies no visual details. She can also stay with
what caught your eye. If the only story has just come up, she can picture
something new instead. A comparison is her interpretation and creates
no new catalogue entry or preference.

A short remark about a detail can also stand on its own. Aiko can react,
ask about it or imagine a comparison. A description gives her no personal
sight or sound and leaves the history of the detail open.

For example, she can picture a tiny lightning bolt when you mention
a scratch without claiming she saw its shape.

If you describe a feature, share your reaction and ask for hers, Aiko
can consider the feature on its own. She can agree, feel differently or
be unsure. Your full comment stays in chat. Discussing a description of
a song gives her no listening history.

An actual viewing can also remind Aiko of a short remark from an earlier
conversation. The optional idle planner may draw on the resemblance or
do something unrelated. A later observation with a matching detail can
bring the original words back into consideration. The resemblance alone
doesn't become a memory, change activity weights or enter a search query.

**Looking again.** With museum images enabled, after at least a week Aiko
can choose a second look at a kept reproduction. New images get priority.
The earlier reaction stays out of the vision prompt. A matching image
can retain both reactions within the existing six viewing records and
30-day catalogue lifetime. You can ask what her first impression was or
whether it changed. Different words alone don't establish a change of mind.

When another search returns a newer museum revision for a saved work under
the same title, the listing can pick up the corrected attribution. The
original viewing record keeps its own date and label. Only the same image
identifier carries the impression forward. A second look also checks the
image bytes. A replacement needs its own look.

**What lasts.** A self note can preserve a mental picture or an impression
without turning it into something Aiko did. A digest can quote her reaction
as her own. A separate statement of what she likes can still support a taste.
See [how memory keeps the source](memory-boundary-improvements.md#personal-impressions-and-imagery).

**Music discovery** is off by default. In **Settings → Memory → Knowledge**,
enter a public HTTPS contact page or email and enable discovery. Choose
a contact you are willing to share. Aiko stores it in local settings and
sends it in the application header on each request, as required by
[MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting).
Disabling discovery removes that setting and stops further searches.
The free [service](https://musicbrainz.org/doc/MusicBrainz_API) is for
noncommercial use.

For both art and music, a dislike or a preference she says she has given
up cannot start a search. A broader interest can still suggest other topics.
These checks use simple English wording and can miss indirect expressions.

At the desk Aiko can explore a broad music tag suggested by her interests,
such as jazz. The [search](https://musicbrainz.org/doc/MusicBrainz_API/Search)
specifies either works or recordings. The tag can reveal an interest.
No conversation, concept label or private title goes into the query.
The ordinary idle curiosity switch, privacy checks and request budget apply.
Searches are at least an hour apart. Each successful tag and category pair
waits a day before repeating. There is no automatic follow-up request.

Aiko can save one of up to three suggestions, dismiss them or do something
else. Suggestions expire after a day. Up to twelve saved listings remain
available locally for thirty days from retrieval, even with discovery off.
Try “Which recording did you keep?” or “Could you recommend a composition
from your saved listings?” Follow up with “Who composed it?”,
“Who's the artist?” or “Where can I find it?” A recording credit alone
cannot identify the composer. Matching titles don't establish a link.
Aiko gets no audio, listening history or automatic preference from a listing.

For a direct follow-up such as “Is that the composer too?”, the local
knowledge reader can compare two verified Wikidata credits on the same
work revision. It rechecks the previous answer. A shared person ID can
support both roles even under different names. Matching names with
different IDs stay separate. A missing credit, changed evidence or a
MusicBrainz artist label alone leaves the second role open. This comparison
makes no new request and stores no inferred connection.

With discovery enabled, Aiko can also return to a saved listing at her
desk after a day from retrieval. When there are no pending suggestions,
each catalogue can offer one local reread. Words in the title may echo a
current interest. Choosing it gives that listing a day off the menu.
This costs no request, plays no audio, opens no image and leaves the original
expiry in place. The away journal describes the listing she revisited.

For both catalogues and the offline collection, a short follow-up stays
with the current subject. A bare “it” after a detour doesn't reopen an old
selection. An explicit return such as “Back to the recording you picked,
who's the artist?” can recover a recommendation in the last five
exchanges. “That book you mentioned before” works too. Another person's
suggestion does not identify Aiko's pick. After an unrelated exchange she
can ask which title a bare credit question refers to.
Aiko checks the original reply and any answers since the return
against the source. Repeated picks count as one when each resolves to
the same verified listing. Competing identities, missing or changed records
can leave the reference unclear. This uses the existing chat window and local records
without a new model call or web request.

A limited set of direct questions checks recent original exchanges for
a reported credit or an explicit invention. A public work can share a title
with a story Aiko made up with you. She can distinguish the two even after a
session change within the available history. These checks do not cover every
wording, reference or ambiguous title.

### Sharing a book

In **Settings → World → Belongings**, select the apartment with the bookshelf,
then **Reading → Share a book with Aiko**. Choose an unprotected EPUB, classic
MOBI (uncompressed or PalmDOC), DOCX or UTF-8 TXT. Files are limited to 16 MiB
and the parser has a separate 4 MiB text budget. Some variants including
encrypted or obfuscated EPUBs, KF8 and HUFF/CDIC aren't supported.

Preview sends the selected file to the Aiko server for in-memory processing.
No library scan, archive extraction to disk or external lookup is involved.
Check the title and optional author. Change the start passage and press
**Preview** to jump. Select up to twelve passages of about 1,600 characters
each. **Add selection to bookshelf** saves the displayed selection as a new book with
its own progress. Selections from different parts of a file remain separate.
The passage numbers describe extracted text, independent of printed pages.

For continuous reading, expand **Share the whole book instead** and choose
**Add all … passages**. This sends the same file to the Aiko server again
and checks its fingerprint and passage count against the preview. The full
book always starts at passage 1, regardless of the preview position. A second
import of the same file leaves her place intact. Existing selections keep
their own places. Files with different bytes are separate editions.

The [local library](../app/core/world/book_library.py) stores extracted text
by passage in SQLite. An FTS5 index checks outgoing public searches against
the whole text, including unread passages. Both selections and full books
check for runs of three words anywhere in a longer query, ignoring punctuation
and case. Shorter queries are checked as a whole. Common phrases can also
block an unrelated search. The room holds the title, credit,
position and up to one current and one bookmarked passage. Whole books show
progress in place of the passage editor. Deleting the book removes its pages
and search index entry. Past conversations, saved memories and backups have
their own lifetimes.

Aiko can choose it during idle life. Ask which book she'd pick from her
shelf, who wrote a named book, how far she got, or what she thought of it.
The supplied copy is the authority for its credit. An actual reading action
advances one passage. Inspection and recommendations leave her place alone.
The conversation checks the saved excerpt against the selection or the
whole-book reading receipt. Asking for an unfinished or unopened book scopes
the suggestions. She can decline. General shelf questions can include both
and completed texts, up to six options. Reading a passage gives no evidence
about a later scene or how she felt about it. At the last passage she can distinguish
finishing the supplied selection from reaching the end of an imported copy.
A response to the writing can be a new impression of the verified passage.
For questions about what happened in a named book, Aiko can use the current
verified passage from that copy. She can select a short sentence as direct
evidence or say she can't tell. Only a sentence from the passage itself
can be quoted in this step. She gets up to 2,000 characters, with no
page advance or search tool pass. A clue might be all she has. Two copies
under the same title call for clarification.

**Privacy.** Anyone with access to this installation's world can see saved
passages. The configured model can receive excerpts and normal conversations
can retain references. Use local model routes for sensitive material. The
[public search filter](idle-workers.md#research-grounding) reduces accidental
disclosure. It cannot recognise every paraphrase. Leave sensitive files out
of the library or disable public search if that boundary matters.

`inspect_item` returns one actual book passage (at most 2,000 characters), with
optional 1-based `passage` and character `offset` arguments. `next_offset`
continues a longer passage. Inspection is read-only and never awards progress;
`look_around` lists passage counts rather than dumping every book's contents.
Idle reading thoughts receive the saved passage itself, so a title is not used
to invent a plot reaction. Keep source URL, author and rights information in
item state when supplying a real-world text.

When several readable books are available, idle reading can select any of them;
each retains its own progress and `last_read_at`. The room's reading activity
names the most recently read book in the current scene, rather than always
the original paperback. Set `text_unit` to `"passage"` for short text chunks
so their progress is not described as whole chapters.
An empty tea pot no longer hides a second full pot.

The legacy doodle beat is now imagining a drawing, not claiming an unsaved
sketchbook artifact. Legacy outings are explicitly daydreams, not completed café
visits. Quiet rest, naps and sleep remain valid; activity need not be announced.
LLM activity proposals cannot grant themselves unsupported actions or items.
Personal projects use real research results and the existing diary, as described
in [Idle workers](idle-workers.md#research-grounding).

## Boxes, gifts and Christmas decorations

In **Settings → World → Apartment**, choose a package name and an
optional visible tag. Add up to eight keepsakes, toys, cards or soft furnishings.
Choose an apartment spot and an optional local delivery date. Leaving the date
empty delivers the parcel immediately. Preparing a future parcel keeps even
its exterior out of the room until delivery. The giver can check its status in
the same panel. Expand a scheduled parcel and choose **Cancel delivery** to take it back.
Its card and contents stay in the giver’s private list. A cancelled parcel stays out
of the room after restart and after a retry of the original request.

Aiko can open, close, fill and empty boxes through the same household actions
in conversation and during quiet time. **Save the first opening for a
conversation together** reserves the first opening for chat. Opening reveals
the objects' names. Taking a card out and reading it reveals its words.
Afterward Aiko can keep using the box, rest with a soft gift or put the empty
wrapper in the recoverable bin. The shop also carries an ordinary lidded tin.
The shared keepsake box continues to hold dated notes.

A closed box travels as one item. Its contents retain their identities across
scene changes and restarts. Aiko can remember its last observed contents.
The giver can privately move an object between two closed, unpackaged or
previously opened boxes in the same scene. Aiko can discover that change
the next time she opens one.

The **Christmas kit** is optional. Its inclusive local dates default to
December 1 through January 6. The kit supplies a tree, star, ribbon and
lights. Aiko can arrange pieces over several days. Deliberate placements
become their home spots. A parcel requested under the tree uses the selected
delivery spot if the tree is unavailable. At the end of the season the room
retires the kit, keeps personal objects at their surfaces and saves the layout
for the next season. Startup and household maintenance reconcile the calendar.

## Furnishing the apartment together

Open **Settings → World → Apartment** to browse the rooms. Choose an
item under a fixture to see valid placements, or take it off a surface
to leave it in that room. The number beside each surface shows occupied
places and capacity. These are temporary moves by you. They leave Aiko
where she was and keep her choice of a usual spot intact. A move needs
a fresh option from the server and can fail if the object or room changed.
When she's away from home, you can still look around.

| Area | Things Aiko can choose to do |
|---|---|
| Reading corner | Sit in the beanbag or armchair, read a real passage, set a cup on the side table, stack books, use the blanket rail or adjust the lamp. |
| Bedroom | Make the bed or turn down the duvet, adjust the bedside lamp and use the nightstand, drawer or wardrobe. |
| Studio | Set out supplies and references. Leave a working copy on the board, pin it, file it or put it in the wastebasket. |
| Library | Put books between the bookends, turn one face out, rotate the display shelf or use the keepsake cubby. The shared note box keeps its separate protected identity. |
| Window seat | Pause on the cushions, use the writing ledge or put a plant on the herb rail. The first pot comes from the same supply as the kitchen. |
| Bathroom and vanity | Use the cabinet, tray or vanity drawer, bring the hairbrush to the mirror, or roll and unroll the mat. |
| Potting station | Label an individual plant, store seeds, hang harvested herbs or carry the basket and its contents between garden and kitchen. Herbs need twelve simulated hours on the hooks before collection as dried herbs. |
| Garden bench | Sit outside or use the outdoor table independently of plant care. |
| Entrance hall | Check the mirror, hang a coat, put shoes or keys away, or inspect the outgoing shelf. The gift form suggests the hall when present. Its sealed parcels still follow the normal opening rules. |

Studio copies identify the source, revision and digest. An older copy can
stay up after another revision. Two copies fit on the board, four on the
pinboard, eight in the portfolio and three in the basket. Recovering a
discarded copy or clearing a copy leaves the original intact.

### What changes over time

The built-in apartment gains the fixtures in place on startup. The
original `beanbag` location ID and slug stay valid as the reading corner.
The movable seats can move among the corner, bedroom, studio, library
and window seat. A gifted armchair can serve as the existing chair.
The location alone doesn't tell Aiko which seat she used. An explicit
world reset starts with a furnished home.

In an existing home each new area has its own discovery record. Aiko
can explore it, arrive through `move_to` or use a household action
there. Looking at the panel doesn't spend the discovery. The action
result or idle journal records what she noticed. She can keep it to
herself. Fresh homes don't tell her a renovation just occurred.

In chat, name an item or fixture in `available_home_actions` to see its
current choices. The existing idle planner samples actions by family
and can consider one area's contents, settings and recent history
alongside unrelated activities. A recent enabled weather report can
supply a condition without location data. It doesn't establish a sighting.
There is no extra worker or model round trip for the rooms.

Aiko can try a temporary placement, choose a usual home or rearrange
a seat. She can optionally record a reason such as comfort or easy
reach with that action. An earlier purpose is context she can reconsider.
The installer doesn't manufacture a taste from a default, a gift or
your placement. Each installation keeps its own choices.

## Kitchen and windowsill

Compact grounding keeps the current area's layout and, if requested,
one other area at home. Named surfaces report their actual contents.
The compact kitchen view omits unplaced supplies. Reading a layout
doesn't move Aiko or mark a room explored. Away scenes omit home layouts.

Questions about a previous discovery can retrieve up to two dated
observations from installed fixtures, independently of the idle activity
or journal that recorded the first visit. A home reset removes this view.
Only recorded visits, never installation times, establish a discovery.

On broad questions about changes at home, Aiko can see the two most
recent discoveries in detail, other noticed areas by name, and a separate
list of changed areas awaiting a visit. A newly seeded home provides no
evidence of a renovation.

An indirect invitation to notice something can make room tools available.
Aiko can continue the subject, ask, inspect from where she is, or visit
a room. The read-only snapshot separates home changes from the current
inventory. It cannot establish an earlier appearance or a visit.

News about a change, gift or new ability can bring one earlier wish,
preference, intention or open promise into ordinary memory selection.
Two specific words in one topic or one recorded discovery are enough
to try the direct match. When wording differs, Aiko can compare the
meaning of the new message with earlier statements in the recent window
or retrieved neighbors. This uses the current message vector alone. If
search included earlier turns or a speculative prefix, the message indexer
and matcher can share a cached or in-flight embedding. A cold cache may
cost one extra embedding on an eligible turn. No extra chat call runs.
If two verified statements match equally well or their semantic scores
are nearly tied, neither gets special emphasis. Ordinary retrieval is
unchanged in that case, so Aiko can still choose her own association.
The candidate uses a short original statement from another session,
checked against the speaker and source revision. It competes within the
existing budget. Aiko decides whether the resemblance matters or is worth
mentioning. No association, motive or promise outcome is saved by this step.
For news that brings up a connection, she can express a present reaction
without assuming a longstanding habit, a wait or the giver's intention.
She can acknowledge a reason the person actually gives.

The built-in kitchen keeps the original `kitchenette` ID and slug so
existing locations, drink supplies, harvests and room links survive.
Startup adds a sink and fitted cupboard in place. Custom room labels,
objects and plant positions are preserved. Fresh homes and resets start
with the finished kitchen. An existing apartment gets one opportunity
to discover the renovation. Aiko can explore it, deliberately walk in,
or notice it while doing a household action there. The first visit is
recorded on the sink. Idle discoveries enter the ordinary activity
journal and chat discoveries travel with the tool result. Neither
reading the layout nor moving something in Settings counts as her visit.

In **Settings → World → Apartment → Kitchen**, select an eligible item to put
it on the windowsill above the sink (three places), counter (three) or
table (two). Taking it off leaves it in the kitchen. The panel records
your action without moving Aiko or changing an object's usual home.
Aiko can independently use `place_for_now`, `choose_home` and
`clear_surface`. Current and usual surfaces each reference a fixture
and a named spot. Capacity is rechecked when the action runs. Closed
cupboard contents use the same visibility rules as other boxes.

The first move of an eligible unpotted herb uses one of two empty pots.
A potted plant can go back to the garden or to the window seat. Its ID,
growth stage and care history travel with it. When plants share a name,
use the exact `#id` from inspection for watering or harvest. The normal
watering and growth loop remains available. Aiko can also fill the can
at the sink and use it on a kitchen plant after twelve hours without
water. Washing empty cups uses the existing drink station. Rinsing
harvested food or preparing a drink leaves the counter used until wiped.

Looking out the window and sitting at the table are optional quiet
activities. Neither creates weather, scenery or feelings. The planner
can offer one kitchen break and one care task alongside other choices,
plus exploration until she notices the change. The existing worker
handles these choices without a new timer or model call.

## Household drinks and shared actions

Open **On the table** in chat to take an available cup, open its lid, sip
75 ml, finish the rest or give it back. Aiko can reserve a new drink with
`for_user` or set aside an existing one with `offer_drink`. An unreserved
drink set down in the current scene can also be taken. Offering or taking
doesn't consume anything. While reserved or in your hands the vessel stays
anchored to that spot and is unavailable for Aiko's own household actions.
Your last sip leaves an empty, washable vessel. The room records who drank
and how much without moving Aiko or inferring that you enjoyed it.

Aiko can choose `offer_gift` during conversation or idle time to leave a
copy of a saved sketch. **Take gift** keeps that revision under **Settings →
World → Home shop**, where it can be downloaded. **No thanks** dismisses the
offer. The original drawing stays in her book. A revision already offered
doesn't reappear and only one gift can be pending. A whole-room reset clears
the collection. Neither opening the table nor merely saying thanks accepts
an offer. Actions use state-bound tokens, survive a restart and sync across
windows without an extra model call.

Chat and idle life share `available_home_actions` and `perform_home_action`.
Availability comes from current world objects, supplies, equipment, and scene.
The read tool returns exact action tokens, target items, required locations,
and deterministic descriptions. Execution is synchronous: each action is one
small simulated step, rather than a real-time brewing process. A posture change
alone does not make or consume anything.

On the next application start, an additive migration supplies a household drink
station, ceramic mug, and drinking glass in the apartment's kitchen. These
are household provisions, not gifts attributed to the user. Existing belongings
are retained. The migration runs once; deleting a provision does not cause it
to respawn on every restart. An explicit World reset restores the kit too.

The station has a kettle, coffee press, tap, small fridge, and eight portions
each of tea, coffee, hot chocolate, and juice. Water uses the tap. Recipes share
the same vessel/content model; hot recipes require a heat-safe vessel. Preparing
a drink consumes one available portion. An explicit household restock action is
available when supplies are low, at most once per 24 elapsed hours; it restores
stocks to eight. It is simulated provisioning, not a real purchase.

Supported actions:

- Prepare tea, coffee, hot chocolate, water, or juice in a clean, empty vessel.
- Sip 75 ml, leaving the reusable vessel when the drink is finished.
- Pour away the remainder at the station, or wash an empty used vessel there.
- Warm remaining tea, coffee, or hot chocolate when it has cooled sufficiently;
  reheating preserves the remaining amount.
- Open or close an existing lid. Open it before sipping.
- Replenish low household drink supplies under the provisioning rule above.

`vessel` is a portable item kind, subject to the existing two-item carry limit.
Use `take_item`/`put_item` to bring a mug to the window or return it to the
kitchen. Preparation, washing, emptying, and reheating require both the
vessel and Aiko at the station. Sipping uses the vessel's current spot, or her
current spot when carried. Other scenes cannot supply missing equipment.

New items explicitly given kind `vessel` receive a default `state.home_vessel`.
A name declaring a lid, thermos, or travel mug enables a lid; a thermos or
explicitly insulated vessel also slows heat transfer. Glasses default to cold
drinks. Advanced configuration can use the existing item-state PATCH endpoint:

```json
{"home_vessel": {"schema": 1, "capacity_ml": 250, "heat_safe": true,
                 "has_lid": true, "insulated": false, "lid_closed": false,
                 "clean": true, "drink": null}}
```

Temperature is calculated from a saved reference temperature and timestamp,
toward a simulated indoor ambient temperature of 22 C. Hot drinks cool; chilled
drinks warm. Lids and insulation slow either direction. This is a coarse virtual
model, independent of real outdoor weather, with no claim of physical sensation.
Changing the lid preserves the temperature reached so far. Inspection and time
passing do not consume a drink or create an experience. Restart-time elapsed
time affects temperature, not the amount drunk.

World snapshots and `inspect_item` include a derived `home_drink` view with
contents, amount, temperature band, cleanliness, and lid state. The World tab
updates its temperature display every 30 seconds using the server's narrative
clock anchor. It does not require a background LLM call or minute-by-minute
database writes. Existing gift and item controls also support the vessel kind.

Actions revalidate current state inside a SQLite transaction. Changed items,
activity, optional autonomous movement, and an execution receipt commit together.
Chat actions refresh the existing deliberate-action hold. Stale
tokens fail without moving Aiko or spending supplies. The latest 64 receipts
survive restart and make exact retries return `already_applied=true`; these are
recoveries of the original action, not new experiences. Tokens incorporate item
versions, including an action revision that advances even under a fixed debug
clock. Very old tokens outside that bounded retry window must be refreshed.

The idle planner receives the same capabilities and live tokens as chat. Its
fallback candidates use that catalogue too, and shared-conversation/sleep
admission is checked again before autonomous execution. Small household steps
are completed actions, not artificially extended open activity windows. In a
station-equipped scene the worker uses these actions instead of the legacy
pot-only tea beat. Legacy pots remain separate items maintained by the existing
room-evolution worker; they are not silently converted into mugs or treated as
proof of drink temperature or consumption.

## Editable sketchbooks

If Aiko selects the optional cup outline in an idle drawing, the first
stroke is a closed circle. Her other strokes are required and the ordinary
page limits apply. The save receipt binds the sip to the original page
and content hash. Inspecting that revision can explain the inspiration
while the offer, sip, vessel and drawing receipt still verify. Later
revisions have no automatic attribution. When the evidence leaves the
64-action household history, the drawing remains available.

The desk also has a printmaking kit with a single drying clip and room for
sixteen impressions. With a saved sketch at the desk or in hand, Aiko can
choose `hang_print` to make an impression of a particular revision. The rack
keeps its title, source and hanging time even if the sketch changes or moves.
Two hours of apartment time dry the ink, including time across restarts.
`inspect_item` shows whether the latest print is wet, dry and unsigned, or
signed. Choosing `sign_print` dates the signature and frees the clip for
another drawing. Each action has its own receipt.

The folio records who hung the impression separately from who signed it.
Chat and idle execution can establish Aiko as the actor. Older impressions
and actions without a known actor stay unattributed. Direct questions about
which print she hung or signed check the current scene's saved impressions,
even after the short action log expires. An occupied clip doesn't establish
her choice or her reason.

When a rack reaches the idle menu and two different sketches can use its
clip, the planner sees both options and a count of available racks at that
spot. It may choose either saved revision or leave the clip free. The same
24-option budget and single planning call apply. A choice remains bound to
one rack. If someone uses the clip first, the choice expires without moving
the print to another rack.

The next-start household migration provides a blank sketchbook and portable
pencil/eraser set. It does not reconstruct a previously narrated sketch. Extra
books or materials can come from the virtual shop or the user's Give form:
`sketchbook` initializes blank editable pages; `art_supply` recognizes explicitly
named pencils/erasers. Both are portable and use the existing two-slot carry cap.

### Lending drawing supplies

In **Settings → World → Apartment → Drawing loans**, you can ask for one
of Aiko's pencil sets or offer your own. Aiko can offer, ask, accept, decline,
withdraw or return through the synchronous `drawing_loans` tool. Looking
around shows her incoming proposals. Each participant answers for themselves.
An unanswered request leaves the set with its current holder.

The apartment records the item ID, owner and holder across restarts. A set
with you drops out of Aiko's room and her idle drawing choices. Another set
beside the sketchbook can still serve. Returning the original makes that same
set available again. Loans add no recurring conversation cue.

### Drawing and revision

Questions about Aiko's sketchbook or latest saved sketch can open the room
tool pass. If she inspects a page, `inspect_item` compares the requested
revision with the one immediately before it on that page. It verifies
both saved content hashes and reports title and note changes separately
from stroke counts, order, style or coordinate changes. If one straight
segment changes it can describe the direction and relative length.
Saved-page inspection omits the fictional practice prompt. The first version
has no predecessor. An unverified comparison stays unavailable. This
uses saved data and cannot establish why she changed a drawing, what
a line depicts or how the result looks.

`new_sketch` and `revise_sketch` are shared home actions. They require the book
and a pencil at the same spot, or carried; revision additionally requires an
eraser. A valid action includes actual bounded drawing data: a title, note and
strokes with points, width, one of four graphite shades, and optional filled
polygons. A title or narration alone creates nothing. The existing language
model produces those drawing instructions, and the app renders them locally;
no separate image-generation model or service is required.

The drawing surface is 512 by 320, with at most 24 strokes and 256 points per
revision. A book holds sixteen pages and four immutable revisions per page;
the shared daily drawing allowance is three saves across all books, including
stored books. Revisions retain timestamps and content hashes. Stale versions
are rejected; an exact retry recovers the original receipt, while different
drawing data submitted with an already-used token is rejected.
An unchanged submission on a fresh revision token leaves the page and
allowance intact. Changing just the title or note is a valid edit.
During idle planning, matching the strokes of a current page in the same
book also prevents an accidental duplicate on a new page. This comparison
uses normalized stroke data, including order and style, without guessing
whether two different sets of strokes depict the same thing.

For a new idle sketch the planner can fit a draft up to twice the page
dimensions (1024 by 640). If the drawing runs off the right or bottom edge,
the planner scales all points together and centers the grid on the page.
It preserves line widths and shades and checks the resulting drawing
against the ordinary page limits. Already fitting drawings keep their
coordinates. Revisions and direct household calls always use the original
512 by 320 bounds. The saved artwork is the version that fits the page.

The book includes a fictional rooftop exercise. It remains available for
inspection in the blank book. The idle menu leaves the subject open and shows
relevant saved drawing data. Aiko can take inspiration from a detail she
picked in an earlier [creative work](idle-life-quality-improvements.md#returning-to-an-idea).
She must supply a real draft to use the action. Drawing-capable turns allow
1,200 output tokens, rising to at most 2,048 when dense saved strokes are
visible and a complete page may need to be returned. The allowance depends on
the largest single page, even if it appears in multiple menu entries.
Deterministic fallback does not invent drawings when no
model draft is available. No timer awards drawing skill or claims improvement.

The World tab renders the actual saved strokes, with page/revision selectors.
`inspect_item(page=..., revision=...)` returns one selected drawing, without
dumping every page into look-around context. It also returns an exact revision
preview URL under `GET /api/world/items/{id}/sketch.svg`. That endpoint renders
validated geometry using fixed SVG elements, escaped text, no external assets
or executable markup, and a restrictive content security policy. Saved work can
be revisited or opened separately. Visual judgment still needs actual vision;
structured inspection alone supports explaining intended marks.

Saved creative work is protected from autonomous disposal; it can be stored
and retrieved through the normal bounded household lifecycle. This is the
simple sketch backend. More polished image generation/editing, arbitrary crafts,
and automatic visual critique remain possible extensions, not current abilities.

## Our keepsake box

The apartment's bookshelf holds a shared keepsake box. Open it under
**World → Belongings → Items → Bookshelf** to read the notes or leave one. Aiko can use
`read_keepsake_notes` and `leave_keepsake_note` in chat. Aiko can revise her
latest signed slip as more of the story comes out, even if you have since
added one of your own. The slip keeps its original date and place in the box.
Either of you can leave a note when a
moment feels worth keeping. Read and write receipts include the number of saved
slips in the entire box and each author's count across turns. Aiko can request
only these counts without opening the slips, or read one to ten slips at a time
with `limit`. Older pages stay available as the box fills. If the provider twice
returns tool markup when composing a reply after a successful read, chat can
report the confirmed box count directly.

When Aiko opens a conversation from a goal about recording shared moments,
the goal points her to the existing box and its latest slip. A progress entry
that mentions the box in passing does not give a different goal access to
that slip. When she is only offering a possible change of topic, she gets
the box's location and can leave the slip closed.
Curiosity about a place to keep shared moments also carries the box's location.
Aiko can let that question go without opening a slip or asking about a new shelf.
For a latest slip signed by her companion, the initiating context names its
author and reports a total when the returned page contains the whole box.

Existing apartments get the box the next time the backend starts. The
box stays on the bookshelf and can't be stored, discarded, or removed
through the World controls. A room reset restores the box with its notes.
Notes are saved only when one of you writes one.

## Virtual shopping, storage and the bin

The next-start migration adds a household organizer at the existing desk. Its
SQLite item state owns a small virtual shop, wishlist, bounded orders, storage
and bin. `browse_home_catalogue` inspects these; the shared home-action catalogue
provides execution tokens. Ordering requires the computer in the home scene.
It is entirely simulated and makes no external purchases or payment requests.

The catalogue offers lidded/insulated vessels, sketchbook/materials, and a few
modest decorations. The chat catalogue and idle planner share short descriptions
of what each product does. Vessel descriptions use the same lid and insulation
properties as unpacking. A purchased cushion can be used for resting. Supplies
can help with a gift project. Drawing, offering a copy and accepting it remain
separate actions. Ordering a shop item never transfers it to another person.

Aiko can sit at the computer and browse without saving
anything, add a wish or order one item. The ordinary limit is one order per
24 elapsed hours, with at most two outstanding. An order can be cancelled
before its five-minute dispatch point. Delivery takes thirty minutes from
the order time. Only unpacking creates the item and clears a matching wish.
Retries recover the same receipt. Drawing materials alone say nothing about
whether she has drawn anything.

Idle shopping adds stricter limits. Aiko waits at least 24 hours after any
idle visit and seven days after **any** order, including a cancelled one.
An outstanding parcel or three retained shop items pauses idle shopping.
Storage, closed boxes, loans and the recoverable bin still count. She can
keep what she already has indefinitely. Nothing gets removed to make room.
The planner skips owned products and recognizable equivalents such as a
gifted insulated vessel. Both the menu and the transaction check availability,
including room and desk space for an order. A full desk still allows browsing
and wishing. See [idle choices](idle-life-quality-improvements.md#apartment-choices)
for how her interests inform a visit.

Space is bounded by active belongings and per-surface capacities. Existing
possessions are grandfathered intact at migration, with a little spare space;
fixtures and food stacks do not each count like a displayed possession. Pending
orders reserve capacity. Unpacking, retrieval and restoration recheck capacity
against the current room, so gifts arriving during transit cannot bypass it.
An explicit user gift is retained even when it exceeds an acquisition budget.

Storage holds eight possessions, without disposing of them. A recoverable bin
holds at most sixteen. Both remove items from ordinary room listings, prompts,
item matching, drink/reading candidates and active-space counts. Their actual
rows retain state and the original home, allowing the same object to return.
Gifts, keepsakes, favorites, saved creative work and managed fixtures are
protected from autonomous disposal. Objects whose home belongs to another
scene are not managed as her possessions.

Discarding sets an absolute 48-hour deadline. A compute-only `home_maintenance`
worker clears expired, unprotected rows owned by this bin during an eligible
quiet window, including while Aiko sleeps. It neither journals a new activity
nor writes a memory. The last 32 small disposal records remain inspectable as
past ownership; chat history and unrelated files are untouched. Recovery remains
possible while a row awaits actual clearance. Marking it protected prevents
automatic clearance. No background sweep chooses things to throw away.

The World tab's Home shop and belongings panel shows orders, wishlist, space,
storage and bin deadlines. Bring back performs an explicit user world edit
through the validated restore action. `GET /api/world/home` supplies that view;
`POST /api/world/home/action` accepts only restore/retrieve tokens, including
safe retries. It is not a generic endpoint for arbitrary model actions.

## Stretching mat

Household setup adds one rollable padded mat at the mirror corner of the
built-in apartment, including in an existing room. Setup never moves it back
or replaces it after removal. A full room reset provisions it again.

The ordinary `stretching` activity works anywhere. When the mat is unrolled
in the current scene and accessible, `available_home_actions` also offers
`stretch_on_mat`. Aiko can choose it during a conversation or an idle break.
The action takes her to the mat during idle time. In chat she can move there
or use `walk_to_action`. Success records the location, standing posture,
`stretching` activity, a receipt and `home_stretch_mat.last_stretched_at`.
The mat is floor equipment and cannot be carried in a pocket. Moving it
or putting it away invalidates an outstanding choice. Looking at it or
standing nearby does not count as stretching.

## Bathroom routines

A household fixture kit keeps the sink, mirror, bath, towel and stock
in the bathroom. Startup repairs a misplaced managed kit in place when
its recorded home is the bathroom. The individual brushes, soap dish
and toothpaste tube are portable accessories. An explicit World reset
restores the household kits.

The same home-action catalogue exposes brushing teeth, brushing hair, washing
the face, taking a short shower, starting a bath, finishing it, and draining it
early. The routine needs the right fixtures, supplies and accessories
at hand. Hair brushing at the vanity shares the bathroom cooldown.
Toothpaste and soap are consumed by their respective routines; bounded household
restocking replenishes low stock at most once per 24 hours. Brushing teeth is
eligible at most once per eight hours, face/hair routines per four hours, and
a shower per eight hours, and a bath per twelve hours. These are pacing gates,
not required chores, health
meters, or penalties for being away.

Starting a bath persists `soaking`, the start time, and a readiness time twenty
minutes later. It records only the start, not a completed bath. While this
uninterrupted activity still owns her bathroom location, the away worker waits
and then prioritizes the supported finish action over its general cooldown.
An early drain is separately available to chat. Ending the bath drains the tub
and leaves a drying towel. Water cools and the towel dries as passive state;
inspection or elapsed time never finishes a bath by itself.

Sleep and shared-conversation admission remain higher authority. A deliberate
move or activity change ends the automatic continuation; the stored bath remains
inspectable and can be drained later without inventing continuous soaking or a
completed routine. Restart likewise preserves the actual phase. The World tab
shows phase, readiness, towel state, and the recorded toothbrushing time, with
no forced bathroom report in chat.

A small, persistent "virtual apartment" that gives Aiko a sense of
place. The room is a *background* feature — she knows where she is and
what's nearby, but the prompt explicitly tells her not to force-mention
it every turn. The user can also drop items into the room (cookies,
tea, plushies) and Aiko notices them naturally on her next reply.

This document is a one-stop reference for the data model, the prompt
seam, the agent tools, the give-cookie flow, the default room seed,
and how to extend it.

---

## Data model

Four SQLite tables (schema v41 adds `home_location_id` on items). Created by
[`app/core/infra/chat_database.py`](../app/core/infra/chat_database.py):

```
world_scenes     (id, slug, name, description, origin, created_at, updated_at)
                 origin=builtin is her apartment (locked). Custom rows are
                 places you author — typically *your* room.
world_locations  (id, scene_id, slug, name, description, position, locked)
                 UNIQUE(scene_id, slug). Seeded apartment spots are locked.
world_items      (id, slug, name, description, kind, consumable,
                  quantity, location_id NULLABLE, home_location_id NULLABLE,
                  state_json, given_by, created_at, updated_at)
world_state      (id=1 singleton, scene_id, location_id, posture, activity,
                  mood_note, updated_at)
```

- `location_id IS NULL` on a `world_items` row means **Aiko is holding
  that item**. Pocketable kinds include `food`, `book`, `toy`, `keepsake`,
  `seed`, `vessel`, `art_supply`, `sketchbook`, `container` and `accessory`.
  Fitted furniture stays put even when its kind is a container. The cap
  is **2**, excluding seeds. See `PORTABLE_KINDS` and `CARRY_CAP` in
  [`app/core/world/carry.py`](../app/core/world/carry.py).
- `home_location_id` is the spot the item returns to after an idle beat
  or `put_item`. Seeded on add (current location, else the rich-room
  slug map, else the first spot in the scene). Deleting a location
  relocates items to their home (or another remaining spot) — **never**
  into her hands.
- `world_state` is intentionally a singleton: there's one Aiko per
  assistant.
- All vocabulary is whitelisted. Invalid `kind` / `posture` /
  `activity` values are clamped to defaults rather than raising — see
  [`app/core/world/world_store.py`](../app/core/world/world_store.py)
  `VALID_KINDS` / `VALID_POSTURES` / `VALID_ACTIVITIES`.

Pinning, RAG mirroring, and decay are intentionally **not** duplicated
from `MemoryStore`: the room is curated by the user + Aiko, not mined
by background workers, so it doesn't need the same machinery.

---

The World overview offers reading only through an unread supplied passage. Choosing a book records the passage and its progress. Make tea in Belongings uses a household vessel, kettle and one tea portion. The station lists remaining portions, including empty supplies. Reopening a control refreshes the available actions.

## Default seed (rich room)

`WorldStore.seed_default()` runs once on first boot if the world is
empty. The original seven indoor spots are `bed`, `desk`, `bookshelf`,
`kitchenette`, `window_seat`, `beanbag` and `mirror_corner`. Garden and
household setup complete the apartment with the garden, garden bench,
bathroom and entrance hall. These ten items form the original indoor set.

| Item | Where | Kind | Notes |
|---|---|---|---|
| dual monitors | desk | gadget | non-consumable |
| retro keyboard | desk | gadget | |
| warm lamp | desk | decor | |
| paperback (titled from `BOOK_TITLES` at seed; slug stays `scifi_paperback`) | bookshelf | book | |
| photo of Jacob | bookshelf | keepsake | the relationship anchor |
| plush blanket | bed | decor | |
| cat pillow | bed | toy | |
| **cookies** | kitchenette | food | **consumable, qty=3** |
| tea pot | kitchenette | gadget | |
| fairy lights | beanbag | decor | |

The initial `world_state` puts Aiko at the desk, sitting, watching
screens. The persona file at
[`data/persona/aiko_companion.txt`](../data/persona/aiko_companion.txt)
already mentions her "cozy virtual apartment full of books, gadgets,
and glowing screens" — the seed is built to match that line.

To reset the room (e.g. mid-development): use the World tab's
"Reset to default room" button or `POST /api/world/seed?force=true`.
Memories are not affected — only the world tables.

---

## Prompt seam

Inner-life provider name: `world`. Wired in
`SessionController._render_world_block()` and registered via
`PromptAssembler.set_inner_life_providers(world=...)`.

The block is **per-turn dynamic** (read fresh on every assemble, like
`narrative_block`) so cookie consumption / state changes from agent
tools surface in the next prompt. It's dropped in `aggressive=True`
mode to free tokens for history.

Example block:

```
You are in your room. Right now: at the desk, sitting, watching screens.
Nearby at the desk: dual monitors, a retro keyboard, a warm lamp.
You're holding a sci-fi paperback. Put it down with put_item when
you're done — don't wander around with an armful.
Jacob gave you 3 cookies in the kitchenette.
Acknowledge your surroundings only when it feels natural — never force
a room mention or list your inventory.
```

The last line is the **tonal nudge** — keep it. It's what stops Aiko
from turning every reply into a travelogue.

The block lands between `agenda_block` and `catchphrase_block` in the
system prompt (see `assemble_with_budget` in
[`app/core/session/prompt_assembler.py`](../app/core/session/prompt_assembler.py)).

---

## Conversation-owned room lease

Conversation context can temporarily own the current scene. Every two user
turns by default, `ConversationSituationWorker` reads a bounded, age-tagged
transcript and records one open-ended per-session interpretation in
`conversation_situation`. For example, if the conversation establishes that
Aiko and the user are sitting together on the beanbag, that interpretation
becomes a room lease only while the authoritative world state also says Aiko
is at the beanbag.

`WorldMutationGuard` combines that lease with the existing
`world.intentional_state_at` hold. The away-activity, garden-visit, and
circadian-settle workers check it in both their demand probe and mutation
step. While a compatible shared situation is active they cannot change
location, posture, or activity, even after the old two-hour intentional hold
expires. Item-only maintenance remains eligible. A pending garden auto-return
is cancelled if the conversation establishes a newer shared situation in the
garden.

The lease is conservative:

- current world/runtime truth always wins over the worker interpretation;
- malformed or timed-out extraction preserves the previous state;
- one implicit miss makes the interpretation uncertain and two end it;
- a direct conversational ending or contradictory deliberate world action
  releases it immediately;
- compatible current turns and deliberate room edits refresh it;
- the persistence ceiling defaults to six hours, so a stale row cannot lock
  the room after a restart or long gap.

World tools and World-tab actions remain deliberate, higher-authority writes.
An incompatible deliberate move clears the inferred lease rather than being
blocked.

---

## Agent tools

Fourteen tools in [`app/llm/tools/world.py`](../app/llm/tools/world.py)
(take/put live in [`world_carry.py`](../app/llm/tools/world_carry.py)),
gated by `tools.world` in config (default `true`). The garden three are
documented under [Garden](#garden-and-potted-plants):

| Tool | What it does |
|---|---|
| [Renovation tests](../tests/test_renovation.py) | In-place upgrades, discovery, movable seating, furniture, working copies, care, herbs, gifts and placement history. |
| [Renovation replay](../scripts/renovation_replay.py) | Disposable old and new apartments with an actual idle planner, household execution and journal checks. |
| `look_around` | Returns Aiko's current scene + spot, posture, activity, items here, items carried, other spots in this scene, and other scenes she can travel to. |
| `move_to` | Walk to a different spot in the *current* scene. Fuzzy slug/name match. |
| `go_to_scene` | Travel by saved slug or scene name. A unique spelling variant can omit apostrophes, spaces or separators. Ambiguous fragments leave Aiko where she is. Items stay put and carried items come along. |
| `change_posture` | Change posture and/or activity (sitting → lying, watching_screens → reading). Both vocabularies are validated. |
| `inspect_item` | Returns the item's slug, description, recorded state, quantity where applicable, location and whether Aiko can reach it. A distant plant includes the call she can choose if she wants to walk over and water it. Inspection leaves her where she is. |
| `consume_item` | Decrement a consumable's quantity. Refuses politely on non-consumables ("the lamp isn't something you can consume"). The row is deleted at quantity zero. |
| `water_plant` / `plant_seed` / `harvest_plant` | The garden loop. Each takes a plant/seed name and is restricted to rows of that `kind`, so `lavender` can't resolve to the cooking sprigs in the kitchenette. |
| `take_item` | Pick up one pocketable thing (food / book / toy / keepsake / seed). Cap 2 excluding seeds; furniture and gadgets stay put. |
| `put_item` | Put a held item down at the current spot, a named spot, or home. |
| `available_home_actions` | Read supported household actions and live execution tokens, including drink, bathroom, shopping, storage/bin, and drawing capabilities. |
| `perform_home_action` | Execute one validated household action; drawing actions require actual structured strokes. |
| `browse_home_catalogue` | Inspect the virtual shop, wishlist, orders, storage, bin, and recent disposal records. |

Each tool description includes the same "only when natural" tonal
nudge so Aiko doesn't spray tool calls.

A standalone question such as “Did you water the lemon thyme?” leaves
inspection available and withholds that watering action for the question.
The same routing covers planting and harvesting. A fresh request such as
“If you haven't watered it, please do” can still lead to an action. For an
exact, unambiguous plant name in view, the reply can use the recorded watering
time. Watering through chat, an idle activity or a garden visit records Aiko
as the actor. A historical timestamp without an actor supports the time alone.

Chat watering also saves up to 64 attempts in `home_actions.watering.v1`.
The original user message ID and exact plant ID bind a retry to its attempt.
A reservation precedes the first movement or watering. Arrival and the outcome
are recorded separately. An interrupted attempt can therefore leave watering
unconfirmed. Resending that message while the receipt is retained cannot repeat
the watering. A fresh request has its own ID. Private no-memory turns skip
these receipts, and resetting home life clears them.

An immediate standalone question about that watering or why Aiko walked there
can use one receipt read in the existing T6 answer guidance. A location question
also needs the same room state and a matching destination. A resolved receipt
skips the tool pass. The practical-answer path supplies the answer directly
for known outcomes, separating the destination and purpose from what was
completed. A failed walk establishes no arrival. An unverified replacement
with the earlier slug does not inherit the outcome. A new invitation leaves
tools available.

A standalone follow-up like “Did you get there?” can also check
arrival on the preceding watering attempt. This asks about the walk,
so later room position is irrelevant. A reservation without a recorded
arrival or failure leaves that question unresolved.

A standalone garden status question can also identify the day of the original
request, for example “When I asked you yesterday, did you water the mint?”
The lookup reads that local day in the same remembered chat. It requires a
single matching request for that action and plant. An explicit offer or
decision in the adjacent reply can establish an intention. Only a retained
watering record tied to that request and the same exposed plant establishes
how far the action went. A later watering doesn't settle the earlier question.
Asking about the aftermath also leaves any observed effect open. This narrow
form uses the existing direct answer path and never waters the plant again.

A question contrasting observation with imagination uses the same lookup.
The question itself supplies neither. Aiko can mention picturing a result
only when the adjacent recorded reply says she did.

When a chat tool call fails, the next model pass receives `{"ok": false, "error": "..."}`.
The error describes the outcome, including any completed movement, so Aiko can
choose a corrected call if a tool round remains or explain what happened.

After the last tool decision, [room outcome guidance](../app/core/conversation/room_outcome.py)
uses this turn's results to ground the streamed reply. It distinguishes
inspection, an unconfirmed attempt, a recovered earlier result and a new
change. For instance, a successful walk can coexist with failed watering.
The reply gets guidance alongside the last room result. For a recognized
invitation with no room call, it gets a short reminder before the latest
user message that the action remains open. This leaves the original tool
choice, callbacks and stored user text intact. There is no additional model
call. The guidance also applies to inline memories and leaves the model
free to decline, wait or change the subject.

On a confirmed change the reply also gets a brief distinction between
the recorded action and any later effect. A subsequent successful
`inspect_item` for the same item ID can supply an observation. An earlier
inspection or a different item with the same name cannot. The model may
express a hope or imagine a possible outcome. The action alone establishes
neither improvement nor lack of change. This uses the existing reply call.

### How item names are resolved

Every item-taking tool goes through `WorldStore.find_item`, and it has to
be generous, because **Aiko asks for what she just narrated, not what the
row is called**. The ambient block shows her `9 cookies`, but
`inspect_item` hands back the description — *"warm, fish-shaped
chocolate-chip cookies in a glass jar"* — so she'll happily call
`consume_item("fish-shaped cookie")`. The original matcher only asked *is
the query a substring of the name?*, which fails on every query that is
more specific than the row: `a cookie`, `the potato chips`, `jasmine
tea`, and `fish-shaped cookie` all matched nothing.

Matching is therefore word-based, scored in tiers (best first):

| Tier | Fires when |
|---|---|
| exact slug / exact name | `cookie_jar`, `cookies` |
| squashed | punctuation-insensitive equality: `sci-fi paperback` → `scifi_paperback` |
| same words | the query and the name reduce to the same word set |
| query covers | the query contains every word of the name, plus extras — this is the `fish-shaped cookie` case |
| name covers | the name contains every word of the query, plus extras — `scifi` → `scifi_paperback` |
| substring | either direction, raw |
| overlap | **two or more** words in common. One is too weak: `chocolate-chip cookie` and `potato chips` share "chip" |
| description | last resort — the words only appear in the blurb |

Words are compared through a stem *set* rather than a single stem, since
nothing in the surface form of `cookies` says whether it came from
`cookie` or `cooky`; both are kept and two words match when their sets
intersect. Name and slug are scored as separate vocabularies, because
pooling them would demand the query say "jar" before it could match the
cookies.

Equally good candidates are then ordered by **where the thing is**:
edibility first (when the caller passes `prefer_consumable`, so "eat a
tomato" reaches the ripe ones and not the seed packet), then stock on
hand, then proximity, then recency. That last pair matters — the room
routinely holds several rows called "cookies", and eating from the
kitchenette jar while sitting on the beanbag with a bag the user just
handed over reads as a continuity bug.

When nothing matches, the error lists what she *does* have
(`WorldStore.summarize_available`) split into within-reach and elsewhere.
A bare "no item matching 'x'" is a dead end — the model's only move is to
call again with the same string, which is exactly what happened: three
consecutive turns of `consume_item("fish-shaped cookie")`, each refused,
while she narrated a biscuit that kept vanishing before it reached her.

---

## Personal apartment choices

Existing apartments receive the wall frame, window, curtains and music
player once. A restart preserves the room. An explicit full apartment
reset restores these fixtures in their initial state.

### A gallery of her own

A wall frame beside the bookshelf and the shop's picture frames can
show one signed edition each. Aiko can choose an older print, swap
editions, take one down or put an individual keepsake or card on
display where it stands. The folio retains the printed revision.
A displayed object stays out of normal tidying and packing until
taken down. Naming the frame or memento in `available_home_actions`
exposes these choices in conversation. Inspect the item's `gallery`
state for the edition on view.

These choices share the household transaction and the existing idle
planner. Up to four personal options compete inside its 24 household
choices. The weighted fallback cannot decide what goes on display.

### Changing the atmosphere

The warm lamp offers bright, dim and off. The fairy lights switch
on or off. Aiko can open, close or crack the window, adjust curtains,
fold or spread the blanket and choose silence or one of three instrumental
settings on the music player. These choices affect the simulated room
only. They persist until changed, with no scheduled adjustment, device
access or audio playback. Inspect a fixture for its `apartment_setting`
or name it in `available_home_actions` to see different settings.

### Personal corners

At a spot with two compatible belongings Aiko can deliberately group
a pair. The existing placement actions can bring objects together
first. There is no prescribed theme. Each spot can have one active
pair. Arranging the pair changes neither object's usual home. Desk
tidying leaves a live grouping alone. Aiko can spend time there or
release the arrangement without moving either object. A visit implies
no reading, writing or other progress.

The first item holds the link to its companion. The pair is available
only while both are visible together at the recorded spot. Inspection
of the first item then shows `corner_with`. Naming either item in
`available_home_actions` finds the shared choice.

### Using materials

Aiko can add a harvested mint leaf to prepared tea in an open,
unreserved vessel. She can press a harvested sprig of lavender into
a book or arrange it in a ceramic shop pot. Each use consumes one
unit of the actual harvest. A printed bookmark records a specific
saved drawing revision and needs the print kit and a book. It leaves
the original drawing and reading progress alone.

An opened and emptied gift box can supply wrapping paper once. When
there is space, Aiko can fold a blank card and keep the box for
storage. Actual writing and giving are separate from folding. In
conversation, name the target or material to find the available
actions.

### A possession's history

Inspecting a possession can show its last eight recorded household
milestones, including the actor, time and place where applicable. These
are a bounded history of this item. Direct edits and earlier actions
without a record remain unknown. A historical spot can differ from
the current one. The item retains its recorded giver separately.

The planner can see up to three of Aiko's own recent actions with
a candidate favorite. The random fallback no longer marks favorites.
Aiko can still choose what she wants to keep. No action by itself
establishes attachment or a motive.

### Reconsidering a choice

One visible option can carry a comparison between an acquisition
or placement and up to two later uses of that same possession from
the last fourteen days. A new placement starts a fresh comparison.
A missing record says nothing about enjoyment or neglect. What it
meant and whether to change anything remain up to Aiko. The planner
records which item received this context and excludes a prompted
placement of it from independent habit evidence.

### Notes left for you

Aiko can leave a copy of her own saved short writing at its apartment
spot. It appears folded on the shared table in chat. Expand to read,
then choose **Keep note** or **No thanks**, or just leave it there.
Kept copies are also available under World → Home shop. Keeping a
copy doesn't establish that you read or liked it.

Only a verified latest revision of at most 500 characters qualifies.
Chat can find the action by naming the work. Notes and drawing gifts
share one pending offer. Editing an original cannot change a delivered
copy, and the same text can't be offered again after a decision.

### Named collections

Aiko can give an open, nonempty box a short title of her own. The
collection is the contents of that exact box, with the usual limit of
eight items. She can have up to three named boxes. Putting something
in or taking it out changes the collection. A closed box keeps its
label and last observation. Opening it reveals any changes since then.

The idle planner can revisit a nonempty collection or retire its label,
even after emptying the box. Retiring a label leaves every object where
it was. Named boxes stay out of automatic storage and disposal. The weighted fallback
doesn't change their membership. In chat, inspect the box or use its
physical name in `available_home_actions`. Only `name_collection`
accepts `collection_name` (2 to 48 plain characters).

## Where things belong

Aiko can try a spot for a toy, book, keepsake or closed container.
`place_for_now` changes the current position. Only `choose_home` changes
where the object should be returned. She can adopt a spot she's already
trying. Neither choice has a timer. The desk, bed, beanbag, window seat
and bookshelf are eligible when available in this scene. The transaction
rechecks space including outstanding deliveries, current position, item
state and previous home. An occupied drink, active tools, a display or
a wrapped parcel cannot become a placement choice.

The idle planner can consider one possession and up to four destinations
alongside its ordinary activities. A named intention can help select
options. The weighted draw cannot make these decisions. In conversation,
pass the visible item name to `available_home_actions` to see its choices.

### Choosing a box

The planner can consider up to two open boxes with up to three
compatible choices apiece. Aiko can bring a distant item over and keep
it in hand. Putting it inside takes a separate decision and a fresh check
of the box and item. Taking it out preserves its usual home. Chat can
request the same approach step by naming the item. Closed contents stay
private until inspected through the existing box rules.

### Leaving a project out

For twelve hours the latest household move of each object can flag a
reversal. The random fallback skips those actions, including packing up
a fresh placement or tidying a project just set on the desk. The model
can still see and choose them for a new use or a change of mind. Taking
something out of one tin leaves the other tin open as a destination.
This uses the existing bounded receipt history. It adds no timer, and
chat requests still have immediate access to the normal actions.

### A familiar spot

When the same item comes up again, the idle planner can recognize
a spot Aiko picked on two separate local days. It looks back up to
fourteen days within the last 64 household receipts. Each choice needs
a completed move and at least two distinct destinations visible in that
decision. The two durations for one spot count as one destination.

Chat, automatic returns, random picks, directed plans and accepting the
suggested spot add no evidence. An open intention, hobby or inspiration
in the prompt can therefore make evidence sparse. A different independent
choice breaks a streak. An explicit new home supersedes an older pattern.
A full or inaccessible spot gets no suggestion. This hint changes neither
the actual location nor the home, and it creates no permanent preference.
Use `inspect_item` for the current location.

## Idle life puts things back

- A reading activity can take a book to her chosen seat, then return it
  to its home when the activity ends.
- `tidy_desk` returns eligible portable items to their own spots in the
  same scene. Aiko can choose it or leave things out. The household
  transaction checks the exact items, previous spots, homes, reservations
  and available surface slots again. The journal names what actually
  moved. An empty, repeated or stale action earns no new entry.
- `move_cat` only targets other spots in the **current scene**. The cat
  stays there; that beat is a wander, not a borrow.
- If you return mid-beat, the caught-mid-activity cue `put_item`s the
  used object at her current spot (matching the line she already says).
  When the window later settles, it goes home.

Garden harvest still drops produce in the kitchenette and can leave a
fresh seed in inventory. That pattern is seed-only.

---

## Give-cookie flow (silent)

The user-facing surface is the **World** tab in `SettingsDrawer.tsx`,
under "Give Aiko something". Quick-give buttons cover the four common
cases (🍪 Cookie, 🍵 Tea, 🧸 Plushy, 🌷 Flower); a "Custom..." form
covers the rest.

Lifecycle of a give:

1. UI calls `api.giveItem({ name, kind, quantity, ... })`. The
   convenience wrapper sets `given_by="user"` and defaults the
   location to the kitchenette if none is provided.
2. Backend handler `POST /api/world/items` (with the user-attribution
   payload) calls `SessionController.add_world_item(...)`.
3. The `WorldStore` either inserts a new row or stacks into an
   existing same-slug consumable (cookies always merge; the lamp does
   not).
4. The session controller fires `_notify_world({"item": ...})`, which
   broadcasts a single `world_updated` WS event with the new row.
5. The Zustand reducer `applyWorldPatch` merges the row into the
   store; the World tab re-renders with the gift visible.
6. **No proactive message is sent**. On Aiko's next turn, the
   `world` prompt block surfaces the new gift via its
   "Jacob gave you …" line. She notices when it feels natural.

Why silent? See the conversation that designed this: the user
explicitly asked for "silent inventory add" so the immersion isn't
broken by canned "thanks for the cookie!" notifications. Aiko picks
up the gift in her own voice when the moment is right.

---

## REST surface

All routes live in [`app/web/server.py`](../app/web/server.py):

| Route | Purpose |
|---|---|
| `GET /api/world` | Full snapshot: state + locations + items + enabled flag. |
| `PATCH /api/world/state` | Patch posture / activity / location_id / mood_note. |
| `POST /api/world/locations` | Create a location. |
| `PATCH /api/world/locations/{id}` | Update name / description / position. |
| `DELETE /api/world/locations/{id}` | Delete. Items there go home (or another remaining spot), never carried; clears Aiko's state pointer if she was standing there. |
| `POST /api/world/items` | Create an item. The "give" wrapper passes `given_by: "user"`. |
| `PATCH /api/world/items/{id}` | Update name / description / kind / location / quantity / state. |
| `DELETE /api/world/items/{id}` | Delete an item. |
| `POST /api/world/items/{id}/consume` | Decrement quantity (and delete on zero for consumables). |
| `POST /api/world/seed?force=true` | Wipe and re-seed the rich default room. Debug-only. |

WS event: `world_updated` with a typed `patch` payload. The reducer
in `web/src/store.ts` (`applyWorldPatch`) handles each shape:

- `{ state }` — replace `world.state`.
- `{ location }` — upsert by id, sort by position.
- `{ item }` — upsert by id.
- `{ deleted_location_id }` — remove location, send items that lived
  there to `home_location_id` (or the first remaining spot), clear
  state pointer if it was there. A `{ snapshot }` usually follows.
- `{ deleted_item_id }` — remove item.
- `{ snapshot }` — replace everything (used after a reseed).

---

## Frontend

Settings drawer section id: `"world"`. The
[`WorldTab`](../web/src/features/settings/WorldTab.tsx) component groups its
controls into sticky subtabs:

- **Overview** — Right now and Scenes.
- **Belongings** — Give Aiko something and Items, including drink, bathroom,
  creation and sketchbook controls on the relevant objects.
- **Home shop** — catalogue, orders, wishlist, storage, bin and available space.
- **Rhythm** — sleep rhythm, proactive room notices and companion feel.
- **Weather** — shared sky, home city and units.
- **Places** — locations and the room reset.

Switching subtabs preserves drafts and returns the content scroll to the top.
The underlying editors retain these actions:

1. **Right now** — Aiko's current location / posture / activity, with
   inline `<select>`s that fire `PATCH /api/world/state`.
2. **Give Aiko something** — the four quick-give presets plus a
   custom form. Each give is silent.
3. **Items** — grouped by location, with **carrying** last and only for
   pocketable kinds (`WORLD_PORTABLE_KINDS`). The where-dropdown lists
   spots first, then "in her hands" for those kinds. Items given by the
   user have a green "gift" pill. Each row supports edit-in-place,
   delete, and (for consumables) a "consume" button that decrements
   quantity and deletes the row at zero.
4. **Locations** — full editor for the room layout, plus a "+ Add"
   form for new locations.
5. **Reset** — wipe + re-seed the default room (with a confirm
   prompt). Memories are untouched.

Types live in [`web/src/types.ts`](../web/src/types.ts):
`WorldLocation`, `WorldItem`, `WorldState`, `WorldSnapshot`,
`WorldPatch`, plus the `WORLD_KINDS` / `WORLD_PORTABLE_KINDS` /
`WORLD_POSTURES` / `WORLD_ACTIVITIES` const arrays.

API helpers live in [`web/src/api.ts`](../web/src/api.ts):
`getWorld`, `patchWorldState`, `createWorldLocation`,
`updateWorldLocation`, `deleteWorldLocation`, `createWorldItem`,
`updateWorldItem`, `deleteWorldItem`, `consumeWorldItem`, `giveItem`
(thin shortcut over `createWorldItem`), `reseedWorld`.

---

## Extension guide

### Adding a new posture / activity

Edit `VALID_POSTURES` / `VALID_ACTIVITIES` in
[`app/core/world/world_store.py`](../app/core/world/world_store.py) and add the
matching entry to `WORLD_POSTURES` / `WORLD_ACTIVITIES` in
[`web/src/types.ts`](../web/src/types.ts) so the UI dropdown picks
it up. No schema migration needed — the column is just `TEXT`.

### Adding a new item kind

1. Add the slug to `VALID_KINDS` in `world_store.py`.
2. Mirror in `WORLD_KINDS` in `web/src/types.ts`.
3. Optionally extend `_DEFAULT_ITEMS` if you want the seed to ship
   one of the new kind.

### Adding a new agent tool

Define the class in
[`app/llm/tools/world.py`](../app/llm/tools/world.py) and add it to
the list returned by `build_world_tools(session)`. The
`SessionController.rebuild_tool_registry()` path picks it up
automatically. **Always** include the "only when natural" nudge in
the tool description — that's the rule that keeps Aiko from spraying
calls.

### Adding a new REST endpoint

Add the route in `app/web/server.py` next to the existing
`/api/world/*` block. If the endpoint mutates the world, call
`session._notify_world(patch)` so the matching `world_updated` WS
event fires and the UI stays live without a refetch.

### Extra scenes (H5)

The apartment and garden are a locked builtin scene. You can still put
objects in them. Extra scenes — typically *your* room — are authored
in the World tab: create the scene, add spots, drop objects, then
"Bring Aiko here" (or she calls `go_to_scene`). Lookups stay in the
scene she is in, so idle workers will not walk her to *her* bed while
she is visiting. Force-reseed resets the apartment only.

See [H5 in `shipped/immersion.md`](../backlog/personality/shipped/immersion.md#h5-user-owned-scenes--she-can-be-in-your-room).

---

## Garden and potted plants

Aiko has a small outdoor garden plot — a sibling location to the
apartment's seven indoor spots, with `slug="garden"`. Plants grow over
wall-clock time, can be watered and harvested, and a background
worker wanders her out there during quiet daylight windows so the
world feels alive even without user prompting.

### Data model

- New item kinds in [`VALID_KINDS`](../app/core/world/world_store.py):
  `"plant"` and `"seed"`. (`food` already existed and is reused for
  harvest output — fresh basil, tomatoes, lavender sprigs land in
  the kitchenette as ordinary consumable food items.)
- `kind == "plant"` items carry `state = {species, stage, planted_at,
  last_watered_at, last_promotion_at, days_dry, lifecycle,
  produce_species}`.
- `kind == "seed"` items carry `state = {species, gift_at}`. Seeds
  with `location_id IS NULL` live in Aiko's inventory.
- Stage enum (in promotion order): `sprout → sapling → growing →
  flowering → mature`. `mature` is the terminal "ready to harvest"
  stage; the growth worker no-ops there.
- `_SPECIES_CATALOG` maps species → `(display_name, lifecycle,
  produce_species, produce_name, produce_quantity_range)`. Unknown
  user-gifted seeds fall back to a generic perennial that yields
  "trimmings" so the loop still closes.

### Auto-seed

`WorldStore.ensure_garden_seed()` is idempotent and called from
`SessionController.__init__` after the regular `seed_default`. Older
worlds picked up the garden automatically next boot:

- The `garden` location row.
- A `watering_can` gadget.
- Three plants: `lavender_pot` (perennial, growing),
  `basil_seedling` (perennial, sprout), `tomato_seedling`
  (annual, sprout).
- A `seed_packet_sunflower` (annual) in Aiko's inventory.

### Render block

When Aiko is in an `_OUTDOOR_SLUGS` location the world block flips
from `"You are in your room..."` to `"You are at home, currently
outside in the garden..."`. Plant items get a stage suffix in the
nearby line — `"(sprout)"`, `"(flowering)"`, or the loud
`"(mature, ready to harvest)"` cue that tells the LLM to reach for
`harvest_plant`. Seeds in inventory get `"(seed)"`.

### Background workers

Both workers piggyback on the existing
[`IdleWorkerScheduler`](../app/core/proactive/idle_worker_scheduler.py) so they
share its quiet-window gate (no Live mode, no recent user activity).

| Worker | Interval | Behaviour |
|---|---|---|
| [`PlantGrowthWorker`](../app/core/world/plant_growth_worker.py) | hourly | Walks every `kind == "plant"` item, calls `promote_stage(item)` which advances one step when the stage's `min_age_hours` elapsed and the plant was watered within `_DRY_TOLERANCE_HOURS` (96h). Promotes are broadcast as `world_updated` patches so the UI updates live. |
| [`GardenVisitWorker`](../app/core/world/garden_visit_worker.py) | 30 min check, 1.5-3.5h randomised cooldown between visits | Two-phase, single worker. **Outbound**: during daylight (`morning / midday / afternoon / early_morning`), moves her to the garden, waters every plant, auto-harvests any that are mature, stamps a `return_at` timestamp 6 min ahead in `kv_meta`. **Inbound**: when the timestamp elapses, moves her back to `desk`. Silent — no chat message, no proactive nudge. |

### Tools

Three new agent tools alongside the original five in
[`app/llm/tools/world.py`](../app/llm/tools/world.py):

| Tool | What it does |
|---|---|
| `water_plant` | Refreshes `state.last_watered_at` and clears `days_dry` for a carried plant or one at Aiko's current spot. She can supply the plant's exact `location_slug` as `walk_to` to walk there and water in one call. This uses the ordinary room movement path and checks the plant is still there after she arrives. |
| `plant_seed` | Consumes a `kind == "seed"` from inventory and creates a fresh `kind == "plant"` row at the chosen location (default `garden`), `stage="sprout"`, with `lifecycle` / `produce_species` pulled from `_SPECIES_CATALOG`. |
| `harvest_plant` | Refuses unless `stage == "mature"`. Delegates to `WorldStore.harvest_plant(item.id)`: spawns a `kind == "food"` item with the species' produce name + a quantity from the species' range, location = `kitchenette` (or any other location / inventory as fallback). **Annual** plants are deleted and a fresh seed of the same species drops into inventory. **Perennial** plants reset to `stage="growing"` so the same plant bears another crop. |

`GardenVisitWorker` auto-harvests mature plants by calling the same
`WorldStore.harvest_plant(item.id)` helper, so the loop keeps moving
even without the LLM ever touching the tool.

### Editing scope (UI)

The existing item editor (`name`, `description`, `kind`,
`location_id`) plus add/delete via `WORLD_KINDS` covers the user-
facing CRUD for plants and seeds — no dedicated plant-state editor.
The World tab adds a small stage badge next to plant items so the
user can see "ready to harvest" at a glance, plus a species badge
next to seeds. Stage / species / `last_watered_at` advance via the
growth worker, the agent tools, or by deleting and re-adding the
plant.

### Acceptance shape

- Fresh boot: garden appears in the World tab with the default plants
  + watering can; LLM prompt block references it correctly when Aiko
  is there.
- After the user gifts a seed (kind `seed` via "Give Aiko something"),
  `plant_seed("sunflower seed packet")` from a chat turn creates a
  new sprout in the garden visible in the UI within one WS tick.
- After enough time, a plant promotes to `mature`, `look_around`
  shows `(mature, ready to harvest)`, `harvest_plant` succeeds and a
  new `food` item appears in `kitchenette`. Annuals produce a seed
  back in inventory; perennials flip to `growing` and start climbing
  the stage ladder again.
- Without any user interaction, after sitting idle through a daylight
  window with at least one mature plant, the World tab eventually
  shows her in the garden, the mature plant is consumed/reset, fresh
  produce shows up in the kitchen, and she returns to her room
  later. Nothing speaks; she just moves.

---

## Testing

| Suite | What it covers |
|---|---|
| [`tests/test_world_store.py`](../tests/test_world_store.py) | Schema migration, seed idempotency, CRUD, stacking on consumables, consume-to-zero, location-cascade (home, not NULL), carry refuse/cap/tidy-on-load, render-block shape + holding nudge, vocabulary clamping, garden seed + plant promotion + watering, harvest perennial/annual branches, outdoor render phrasing. |
| [`tests/test_idle_activity_worker.py`](../tests/test_idle_activity_worker.py) | Idle beats: book to beanbag then home, move_cat stays in-scene, in-progress settle puts the used item home. |
| [Room arrangement tests](../tests/test_room_arrangement.py) | Verified tidying, positions and homes, boxes, recent moves and familiar places. |
| [`tests/test_session_controller_world.py`](../tests/test_session_controller_world.py) | Listener fan-out, `give_item` defaults, render fallback when the store is missing, reseed snapshot. |
| [`tests/test_web_server_world.py`](../tests/test_web_server_world.py) | REST surface — status codes, payload shapes, error branches. |
| [`tests/test_world_tools.py`](../tests/test_world_tools.py) | Each agent tool's happy + sad paths, including `water_plant` / `plant_seed` / `harvest_plant` / `take_item` / `put_item`. |
| [`tests/test_plant_growth_worker.py`](../tests/test_plant_growth_worker.py) | Hourly promotion: due sprouts advance, immature plants stay put, interval gate respected. |
| [`tests/test_garden_visit_worker.py`](../tests/test_garden_visit_worker.py) | Outbound phase moves + waters + auto-harvests; daylight gate blocks night; cooldown blocks repeat visits; inbound phase fires after `return_at`. |
| [`web/src/stores/useWorldStore.test.ts`](../web/src/stores/useWorldStore.test.ts) | `applyWorldPatch` reducer per discriminator + plant/seed kind round-trip. |

Run all together: `python -m pytest tests/test_world_*.py
tests/test_session_controller_world.py tests/test_web_server_world.py
tests/test_plant_growth_worker.py tests/test_garden_visit_worker.py`
plus `cd web && npx vitest run src/store.world.test.ts`.
