"""Outbound TTS frames must reach the socket in submit order.

Each ``send_audio_bytes`` used to ``create_task`` a concurrent
``ws.send_bytes``. Starlette does not serialise those, so on a slow hop
(phone over Tailscale) the last PCM of clip N could land after clip N+1's
``audio_start`` -- leftover syllable at the start of the next sentence.
The hub now drains one deque with one pump; this test gives ``send_bytes``
an artificial delay so overlap would reorder without that pump.
"""
from __future__ import annotations

import asyncio
import unittest

from app.web import audio_frames as frames
from app.web.audio_outbox import AudioOutbox
from app.web.server import _Hub


class _SlowWs:
    def __init__(self) -> None:
        self.sent: list[bytes] = []

    async def send_bytes(self, frame: bytes) -> None:
        await asyncio.sleep(0.01)
        self.sent.append(bytes(frame))


def test_slow_socket_cancels_started_clip_and_preserves_other_stream():
    queue = AudioOutbox(max_bytes=24, max_frames=4)
    tts = frames.FRAME_TTS_PCM
    ear = frames.FRAME_EARCON_PCM
    start = frames.build_audio_start(tts, 24_000, 1)
    cue = frames.build_audio_start(ear, 24_000, 1)
    queue.append(start)
    assert queue.popleft() == start  # already in flight
    queue.append(cue)
    queue.append(frames.build_tts_pcm(b"1234"))
    queue.append(frames.build_tts_pcm(b"x" * 24))
    for _ in range(1000):
        queue.append(frames.build_tts_pcm(b"discarded"))
    queue.append(frames.build_audio_end(tts))
    queue.append(start)
    assert [queue.popleft() for _ in range(3)] == [cue, frames.build_audio_cancel(tts), start]
    assert not queue


def test_frame_budget_drops_unsent_clips_as_units_and_bounds_cancel_frames():
    queue = AudioOutbox(max_frames=3)
    tts = frames.FRAME_TTS_PCM
    start = frames.build_audio_start(tts, 24_000, 1)
    end = frames.build_audio_end(tts)
    queue.append(start)
    queue.append(end)
    for _ in range(1000):
        queue.append(start)
        queue.append(frames.build_tts_pcm(b"samples"))
        queue.append(end)
    assert [queue.popleft(), queue.popleft()] == [start, end]
    assert not queue
    for _ in range(100):
        queue.append(frames.build_audio_cancel(tts))
        queue.append(frames.build_audio_cancel(frames.FRAME_EARCON_PCM))
    assert queue.popleft() == frames.build_audio_cancel(tts)
    assert queue.popleft() == frames.build_audio_cancel(frames.FRAME_EARCON_PCM)
    assert not queue


class AudioSendOrderTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_sends_stay_in_submit_order(self) -> None:
        hub = _Hub()
        hub.attach_loop(asyncio.get_running_loop())
        ws = _SlowWs()
        hub.add(ws, "phone")  # type: ignore[arg-type]
        hub.set_client_presence("phone", True)
        hub.recompute_audio_owner()
        self.assertEqual(hub.audio_owner_id, "phone")

        frames = [bytes([i]) for i in range(1, 9)]
        for frame in frames:
            hub.send_audio_bytes(frame)
        await asyncio.sleep(0.25)
        self.assertEqual(ws.sent, frames)
