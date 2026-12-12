import asyncio
import json
from unittest import IsolatedAsyncioTestCase

from app.web.server import _Hub


class Socket:
    def __init__(self, gate=None):
        self.gate = gate
        self.frames = []
        self.writing = False

    async def send_text(self, text):
        assert not self.writing
        self.writing = True
        if self.gate:
            await self.gate.wait()
        await asyncio.sleep(0)
        self.frames.append(json.loads(text))
        self.writing = False


class JsonOrderTests(IsolatedAsyncioTestCase):
    async def test_handshake_precedes_queued_events_and_slow_clients_do_not_delay_fast_ones(self):
        hub = _Hub()
        slow_gate = asyncio.Event()
        fast, slow = Socket(), Socket(slow_gate)
        first = hub.add(fast, "fast", wait_for_hello=True)
        second = hub.add(slow, "slow", wait_for_hello=True)
        assert second > first
        hub.broadcast({"type": "preexisting"})
        await hub.send_json_text(fast, json.dumps({"type": "hello", "epoch": first}), hello=True)
        slow_hello = asyncio.create_task(hub.send_json_text(
            slow, json.dumps({"type": "hello", "epoch": second}), hello=True,
        ))
        await asyncio.to_thread(lambda: [hub.broadcast({"token": i}) for i in range(120)])
        await asyncio.wait_for(hub.send_json_text(fast, '{"type":"pong"}'), 2)
        assert fast.frames == [{"type": "hello", "epoch": first}, {"type": "preexisting"},
                               *[{"token": i} for i in range(120)], {"type": "pong"}]
        assert not slow.frames
        slow_gate.set()
        await slow_hello
        await hub.send_json_text(slow, '{"type":"done"}')
        assert slow.frames[1:-1] == fast.frames[1:-1]
        hub.discard(fast)
        hub.discard(slow)

    async def test_disconnect_releases_queued_waiters_and_new_socket_starts_clean(self):
        hub = _Hub()
        socket = Socket(asyncio.Event())
        epoch = hub.add(socket, "old")
        hub.broadcast({"token": "old"})
        pending = asyncio.create_task(hub.send_json_text(socket, '{"type":"pong"}'))
        await asyncio.sleep(0)
        hub.discard(socket)
        with self.assertRaises((asyncio.CancelledError, ConnectionError)):
            await asyncio.wait_for(pending, 2)
        replacement = Socket()
        assert hub.add(replacement, "new") > epoch
        await hub.send_json_text(replacement, '{"type":"hello"}', hello=True)
        assert replacement.frames == [{"type": "hello"}]
        hub.discard(replacement)
