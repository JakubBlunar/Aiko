"""One JSON writer on the event loop that owns a web socket."""
from __future__ import annotations

import asyncio
from collections import deque
from concurrent.futures import Future, InvalidStateError


class JsonOutbox:
    def __init__(self, socket, loop: asyncio.AbstractEventLoop, *, wait_for_hello: bool):
        self.socket = socket
        self.loop = loop
        self.queue: deque[tuple[str, Future | None]] = deque()
        self.ready = not wait_for_hello
        self.task: asyncio.Task | None = None
        self.closed = False

    def submit(self, payload: str, receipt: Future | None = None, *, hello: bool = False):
        # Thread-safe submissions are ordered before the loop drains them, including
        # direct replies such as pong. Each socket advances at its own speed.
        try:
            self.loop.call_soon_threadsafe(self._enqueue, payload, receipt, hello)
        except RuntimeError:
            self._finish(receipt, ConnectionError("Socket event loop closed"))

    def _enqueue(self, payload: str, receipt: Future | None, hello: bool):
        if self.closed:
            self._finish(receipt, ConnectionError("Socket closed"))
            return
        if hello:
            self.queue.appendleft((payload, receipt))
            self.ready = True
        else:
            self.queue.append((payload, receipt))
        if self.ready and self.task is None:
            self.task = self.loop.create_task(self._drain())

    @staticmethod
    def _finish(receipt: Future | None, error: BaseException | None = None):
        if receipt is None:
            return
        try:
            if error is None:
                receipt.set_result(None)
            else:
                receipt.set_exception(error)
        except InvalidStateError:
            pass  # The awaiting handler may have disconnected on another loop.

    async def _drain(self):
        try:
            while self.queue:
                payload, receipt = self.queue.popleft()
                try:
                    await self.socket.send_text(payload)
                except asyncio.CancelledError:
                    self._finish(receipt, ConnectionError("Socket closed"))
                    self._clear()
                    return
                except Exception as exc:
                    self._finish(receipt, exc)
                    self._clear()
                    try:
                        await self.socket.close(code=1011)
                    except Exception:
                        pass
                    return
                self._finish(receipt)
        finally:
            self.task = None

    def close(self):
        try:
            self.loop.call_soon_threadsafe(self._close)
        except RuntimeError:
            pass  # The socket event loop has already stopped.

    def _clear(self):
        self.closed = True
        while self.queue:
            _, receipt = self.queue.popleft()
            self._finish(receipt, ConnectionError("Socket closed"))

    def _close(self):
        self._clear()
        if self.task:
            self.task.cancel()
