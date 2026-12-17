# Topic health and linked recall, 17 December

Each section records fictional replay evidence. Model runs use numeric
loopback Ollama with baytout3/qwen3.5-uncensored:9b, seed 71 unless noted.
The deterministic replays inject the specific bad draft, clock or failure
at the worker boundary. No installed memories, messages or indexes are fixtures.
See the [overlapping group plan](../plans/typed-memory-groups.md).

## 1. Expiry before focus selection

`python -m scripts.topic_health_replay --seed 71` kept a 35-day-old
observation about a painted moth in the saved and recalled summary. The
expired representative was absent from the model input. With only two
usable sources left, generation was skipped. The managed tests also
check the earlier clock, fingerprint change, archival membership and demand.
