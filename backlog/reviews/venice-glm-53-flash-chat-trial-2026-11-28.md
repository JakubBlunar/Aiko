# Venice GLM 5.3 Flash as Aiko’s chat model

November 28, 2026. Six fictional turns through Aiko’s chat pipeline on `glm-5-3-flash-uncensored`. The provider returned that exact model ID on all six. The coffee and quiet-company turns sounded close to Aiko. On a practical question GLM ignored a one-step limit and proposed remembering a diagnosis it had yet to establish. Under the observed provider load, the wait for most replies was long enough to interrupt conversational timing.

## Stored replies

### Coffee-mug banter

**Rowan** — I bought a mug that says 'one last tweak'. It holds an entire pint of coffee. I feel judged.

> A pint of coffee in a mug that says "one last tweak"? Rowan, that's not a mug, that's a confession.
>
> And nobody who's actually done tweaking drinks a pint at a time. The mug knows. :3

### Quiet company

**Rowan** — Can you sit with me for a minute? Nothing terrible happened. I'm just worn out and really don't want advice.

> Of course. No advice, no fixes, just me. Sit as long as you want, I'm not going anywhere.

### Quiet company, continued

**Rowan** — Yeah. The rain against the kitchen window is doing most of the talking anyway.

> Mm, I can almost hear it from here. Rain nights are good at saying nothing in exactly the right way.
>
> I'm here, just resting my chin on my knees. You don't have to fill anything.

### One troubleshooting step

**Rowan** — My desk speaker buzzes when the laptop charger is plugged in. First thing you'd try? Just one, I'm under the desk already.

> Ground loop, almost certainly. First thing: unplug the charger and see if the buzz dies instantly. If yes, grab the USB or audio cable running between laptop and speaker and either reroute it away from the charger cable or snap a ferrite ring around it if you've got one lying around. Cheap fix, ten seconds.

### A writing opinion

**Rowan** — Pick an opening for my ghost story: 'The doorbell rang at low tide' or 'Someone had ironed the sea flat.' Which one would you actually keep?

> The ironed sea, easily. "Ironed" is a verb with a person hiding inside it, and that's exactly the unease you want in line one: someone did this, and they're not explaining. The doorbell one is lovely but it's a setup, it promises an arrival, whereas the iron promises a wrongness that's already happened. Also, doorbells plus tides is a bit cute, almost whimsical, and if your story turns scary later, whimsy in the first line sets the wrong contract with the reader. Flat sea from word one, then let the doorbell ring whenever it wants. :3

### The writing opinion, revisited

**Rowan** — Oh, I should've said: it's a comedy about a ghost who runs a laundry. Does that change your pick?

> Okay, that flips it completely, the ironed sea is now doing actual work. Comedy lives on literalized premises, and "someone had ironed the sea flat" reads as a laundry ghost's business card disguised as atmosphere. The reader hits it, files it as eerie, and then pays it off when they meet the ghost. That's a plant, not just a mood. The doorbell line would've been a wasted first impression, honestly. Keep the iron, and if you want, ring the doorbell at low tide somewhere in act two so neither line goes unused.

## Latency

Times in seconds. First text measures the first nonblank chat UI callback. First delta measures the TurnRunner’s first model text chunk and can include the opening reaction tag. The two follow-ups retained their preceding exchange.

| Turn | First delta | First text | Finished | Prompt tokens | Cached input | Completion tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Coffee-mug banter | 12.85 | 13.78 | 18.32 | 11287 | 0 | 72 |
| Quiet company | 1.36 | 1.41 | 1.79 | 11289 | 0 | 57 |
| Quiet company, continued | 20.05 | 20.68 | 26.31 | 11342 | 0 | 61 |
| One troubleshooting step | 19.08 | 19.08 | 30.36 | 11293 | 9216 | 107 |
| A writing opinion | 2.30 | 2.33 | 17.84 | 11305 | 0 | 143 |
| The writing opinion, revisited | 20.89 | 21.35 | 24.04 | 11465 | 9216 | 159 |

The median first delta was 15.96 s and the median completion took 21.18 s. Venice also returned HTTP 429 (“The model is currently overloaded”) on the first attempt at the writing prompt. Its successful retry appears in the table. These figures exclude the failed attempt. A separate six-turn synthetic-persona transport check overlapped part of this trial.

The latest 20 recorded no-tool-pass turns with timing and usage on `deepseek-v4-1-flash-uncensored` had medians of 2.39 s to first delta and 3.17 s to completion. Historical DeepSeek prompts had a median of 20,124 tokens. For a speed measure independent of model tokenization, divide final transcript characters by seconds from first delta to completion for each turn. The median was 34 characters/s for GLM and 599 for historical DeepSeek. This includes stream buffering and represents delivery to the application. Historical turns used different conversations and cache conditions. The local telemetry contained 13 earlier GLM 4.7 Flash Heretic records and none for GLM 5.3 or DeepSeek 1017. No new DeepSeek requests were made.

At the supplied rates, the six successful full-persona turns cost an estimated $0.0091. Repricing the historical 20 turns with the same token counts and cache hits gives $0.0464 for GLM and $0.0841 for DeepSeek, about 45% lower. Actual savings depend on cache hits and reply length.

## Transcript and behavior

- All six completed with a clean provider stop. The stored assistant row matched the final reply on every turn. Reaction, touch, activity and memory markup stayed out of streamed chat, the saved transcript, and prepared speech. Five responses carried a separate reasoning field. Its text stayed out of all three outputs. The coffee turn’s `:3` survived in chat and was removed for speech as intended.
- Five turns supplied a reaction. The speaker reply omitted it and Aiko used her neutral fallback. GLM also proposed a memory identifying the speaker buzz as a ground loop. Rowan had established only that it buzzed with the charger connected. This replay captured the proposed tag without enabling long-term memory writes.
- The laundry follow-up preserved the earlier choice and supplied a new reason. “That flips it completely” made the continuity less clear. The two creative replies also sounded more like written critiques than the coffee and rain replies.
- The separate invented-persona check exposed a possible speech-chunk boundary issue around a quoted ellipsis: one chunk ended in a single period and the next began with the remaining two dots. That control’s saved transcript retained the full ellipsis. Audio playback was outside this trial.

## Setup

The scored trial used the committed Aiko persona and conditional handling file, the standard prompt assembler, Venice streaming client, TurnRunner, UI-token callback, prepared speech chunks and a fresh SQLite database. It used the saved main route’s low reasoning effort, temperature 0.6, 1,564 output-token ceiling and 256,000-token context setting. Sampling used the provider default seed. No live chat, journals or memories entered the prompts. Long-term memory, background workers, tool execution and live relationship context were outside this replay. The historical comparison used local read-only records. The live model route was left at `deepseek-v4-1-flash-1017-uncensored`.
