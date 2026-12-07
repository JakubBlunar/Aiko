# Awareness and grounding

Reviewed 24 Oct 2026 against checkout 8c666cf. Only unfinished implementation, explicit validation
and deferred decisions are listed below. Existing tests were inspected, not rerun; source inspection
is not live/model/device verification. Completed slices and superseded proposals are in [the shipped
audit](shipped/audit-2026-10-24.md).

## F4. Source-cited memories

**Status: Partial.**

**Implemented / available:** Knowledge/curiosity findings already retain source metadata; Diary
UI/tool expose research sources.

The general Memory tab now shows recorded web research links and citations from the
fact-check receipt. A cited search result can be expanded to inspect its excerpt.

**Remaining:** Review citation coverage for tool and document writers and older memories
without source receipts.

[Implemented slice](shipped/audit-2026-10-24.md#awareness-f4).

**Source check:** [idle_knowledge_worker.py](../../app/core/proactive/idle_knowledge_worker.py),
[MemoryTab.tsx](../../web/src/features/settings/MemoryTab.tsx),
[DiaryTab.tsx](../../web/src/features/settings/DiaryTab.tsx),
[test_idle_curiosity_worker.py](../../tests/test_idle_curiosity_worker.py),
[memory_store.py](../../app/core/memory/memory_store.py),
[web_search.py](../../app/core/tasks/handlers/web_search.py).

### F4 follow-up. Validate and select topic digest claims at recall

**Status: Partial.** The
[18 November review](../reviews/grounded-cognition-review-2026-11-18.md#2-let-clusters-organize-recall-and-preserve-each-claims-authority)
found a mixed digest stored with claim-level authorities and an expired digest
accepted by cluster lookup despite the ordinary temporal gate. Another digest
added precise time and event details beyond its cited memory.

Ordinary recall, cluster expansion and the recall tool now check the saved
source IDs, revisions, eligibility and expiry before showing a clause. Subject,
scope, source domain and citation IDs stay attached to their clause. Cluster
expansion uses its ordinary sibling budget when no clause survives. Fixtures
cover source edits, deletion, supersession, expiry and an unchanged clause in a
partially stale digest. See [Topic digest recall](../../docs/longitudinal-memory.md#topic-digest-recall).

- A 4 December [mixed-digest replay](../../scripts/topic_digest_replay.py) contrasted
  the stamp a visitor received with the one in a museum guide. Only one complete
  clause fit. In saved order, two of four cases retrieved the requested source.
  Query-aware ordering retrieved it in all eight cases across seeds 71 and 97
  on the local Qwen 9B model, with the correct stamp in every reply. Direct,
  expanded and tool recall also retained the order for neutral and combined
  questions in storage tests. This exercises an existing mixed digest.
- The same replay checks editions 2.1 and 2.10 of the guide. Before the
  source applicability check, both questions elicited the 2.1 answer.
  At seeds 71 and 97 the matching edition answered all four times, and in
  all four missing-edition replies the model distinguished the visitor's
  account from what the guide said. It still volunteered details of the visit.
- The missing-edition follow-up covered a museum guide and a workshop handbook
  at both seeds. Aiko omitted unrelated visit details, recalled what the visitor
  used when asked separately, pointed to a saved photo without claiming to have
  read it, and answered from a newly supplied passage. The handbook replay also
  checked the persisted reply through the normal turn. Ordinary conversation
  remains a separate source of evidence.
- Review broader question wording and other time scopes. Score unsupported
  dates, agency and details at digest construction
  as a separate check from retrieval freshness. Preserve topic assignments while
  assessing whether authority-aware selection fixes the observed problem.

**Acceptance.** Both read paths reject stale clauses. A valid clause remains
available after an unrelated member changes if its own support still applies.
When the summary is unavailable, an eligible direct source can still reach the
reply. An external generalization stays separate from a user's lived experience.

## F11. Relevance-driven memory resurrection (latent recall from the archive)

**Status: Implemented and replay-tested.** Archived personal observations can now
qualify for a long-arc callback through a shared active topic. The existing
callback pool provides pacing and source-checked retries.
[Current behavior](../../docs/memory-tiers.md#returning-to-an-earlier-activity).

On 4 December, the baseline offered the recording workaround in all three
fictional turns. With topic-aware nomination, the local Qwen 9B model recalled
what cut the echo during an earlier vocal take, stayed with the new duvet cover
on the bedding turn, and talked about the studio when its echo was already
handled. The note was visible on all three turns. Only the two recording turns
nominated it for a callback. All six normal-turn checks passed across seeds 71
and 97. [Replay](../../scripts/episode_chat_replay.py).

**Remaining:** Observe callback frequency across ordinary conversations. F15
memory repair now shares this pacing. F11 stays open for real conversations.

**Source check:** [post_turn_helpers_mixin.py](../../app/core/session/post_turn_helpers_mixin.py),
[rag_retriever.py](../../app/core/rag/rag_retriever.py),
[memory_decay_worker.py](../../app/core/memory/memory_decay_worker.py),
[memory_promotion_worker.py](../../app/core/memory/memory_promotion_worker.py),
[topic_graph.py](../../app/core/conversation/topic_graph.py),
[long_arc_callback.py](../../app/core/conversation/long_arc_callback.py).

<a id="f12-revival-is-a-bag-of-words-test-and-it-credits-the-wrong-party---semantic-half-shipped"></a>

## F12. Attributable user-side memory retention credit

**Status: Partial.**

**Implemented / available:** Shared lexical/semantic echo, discounted semantic revival and
threshold-based scratchpad retention are implemented.

**Remaining:** Design attributable user-side retention credit and decide tiers-disabled recording.
Coordinate attributable user outcomes with H34/RS9. The [F17 decision](shipped/awareness.md#f17-retention-credit-for-semantic-echoes) covers the existing semantic discount.

[Implemented slice](shipped/audit-2026-10-24.md#awareness-f12).

**Source check:** [echo_detector.py](../../app/core/memory/echo_detector.py),
[post_turn_helpers_mixin.py](../../app/core/session/post_turn_helpers_mixin.py),
[engagement_tracker.py](../../app/core/affect/engagement_tracker.py),
[post_turn_mixin.py](../../app/core/session/post_turn_mixin.py),
[memory_store.py](../../app/core/memory/memory_store.py),
[memory_settings.py](../../app/core/infra/memory_settings.py).

## F17. Should a semantic echo earn full retention credit?

Closed 22 November. [Item-level review and retention decision](shipped/awareness.md#f17-retention-credit-for-semantic-echoes).

## F15. Memory repair requests -- admit the hole instead of getting vaguer

**Status:** Implemented for low-confidence, single-detail practical memories.
Aiko can use the existing callback opportunity to check one detail. If she
asks, the exact memory retains the question across sessions. A clear answer
updates that record and links both messages. An uncertain or unrelated answer
leaves the detail open. [Current behavior](../../docs/memory-tiers.md#asking-about-an-uncertain-detail).

The [fictional replay](../../scripts/memory_repair_replay.py) follows two
similar sketchbooks through the decision, the next answer, and later recall.
All eight cases passed with local Qwen 9B at seeds 71 and 97. Eight simulated
days later Aiko recalled the corrected material or kept an unanswered detail
open. When the drawing was selected for a show, she could follow that news
even with the old question available.
On 5 December two more cases covered a correction starting with the rejected
material. Rejecting the material in Aiko's question updated the original
sketchbook. Rejecting a different material left the memory open. A later turn
about the first book also exposed an incorrect reference to the second book's
thread, which led to the project-specific recall check. All ten scenarios passed
at seeds 71 and 97. On the mismatched correction the immediate reply still
acknowledged the new material, although the store and later recall left the
project detail unresolved.
Ordinary conversations can show whether Aiko's timing feels helpful and which
additional answer phrasings deserve support.

The spoken-correction replay also checked “not linen, it was waxed cotton”
and “not linen, it was something else.” The first saved the material on the
named book and recalled it eight simulated days later. The second left the
material open on recall. The neighboring book kept its own thread in both cases.
The same replay now covers a speaker changing “silk thread” to “waxed cotton
thread” in one answer and a speaker who is still unsure about the second
material. Only the definite correction updates the asked-about book.
The first immediate acknowledgment sounded definite even though later recall
kept the material open. The follow-up tests the actual acknowledgment as well
as the later record. It pairs “I meant waxed cotton thread” with “I meant maybe
waxed cotton thread” and includes a short “Perhaps braided hemp?” The new-story
control also checks that Aiko can respond to the drawing getting into the show
without asking about its binding.
All fifteen fictional scenarios passed with local Qwen 9B at seeds 71 and 97.
Eight simulated days later the clear correction was still attributable to
the person and the tentative material remained open.

## Moved out of the active queue

- **F7** — retired: [record](shipped/audit-2026-10-24.md#awareness-f7).
