"""Bound pending socket audio while preserving submit order under the hub lock."""
from collections import deque

from app.web import audio_frames as frames


def _stream(frame: bytes) -> int:
    if frame[0] in (frames.FRAME_AUDIO_START, frames.FRAME_AUDIO_END, frames.FRAME_AUDIO_CANCEL):
        return frame[1]
    return frame[0]


class AudioOutbox:
    # About two seconds of 48 kHz mono PCM, or 128 small frames.
    def __init__(self, *, max_bytes: int = 192_000, max_frames: int = 128):
        self._frames: deque[bytes] = deque()
        self._bytes = 0
        self._max_bytes = max_bytes
        self._max_frames = max_frames
        self._dropping: set[int] = set()

    def __bool__(self) -> bool:
        return bool(self._frames)

    def append(self, frame: bytes) -> None:
        kind = frame[0]
        stream = _stream(frame)
        if kind == frames.FRAME_AUDIO_CANCEL:
            # An explicit playback stop also cancels completed buffered clips.
            self._frames = deque(pending for pending in self._frames if _stream(pending) != stream)
            self._frames.append(frame)
            self._bytes = sum(map(len, self._frames))
            self._dropping.add(stream)
            return
        if kind == frames.FRAME_AUDIO_START:
            self._dropping.discard(stream)
        elif stream in self._dropping:
            return

        if len(self._frames) < self._max_frames and self._bytes + len(frame) <= self._max_bytes:
            self._frames.append(frame)
            self._bytes += len(frame)
            return

        # A new clip that never reached the wire can be dropped outright.
        self._dropping.add(stream)
        if kind == frames.FRAME_AUDIO_START:
            return

        # Remove the pending tail of this clip only. Earlier completed clips
        # and frames from the other stream keep their original ordering.
        discard = []
        unsent_start = False
        for index in range(len(self._frames) - 1, -1, -1):
            pending = self._frames[index]
            if _stream(pending) != stream:
                continue
            if pending[0] in (frames.FRAME_AUDIO_END, frames.FRAME_AUDIO_CANCEL):
                break
            discard.append(index)
            if pending[0] == frames.FRAME_AUDIO_START:
                unsent_start = True
                break
        for index in discard:
            self._bytes -= len(self._frames[index])
            del self._frames[index]
        if not unsent_start:
            # At most one extra two-byte cancel per active stream. A fresh
            # start must be admitted before new samples on it can accumulate.
            cancel = frames.build_audio_cancel(stream)
            self._frames.append(cancel)
            self._bytes += len(cancel)

    def popleft(self) -> bytes:
        frame = self._frames.popleft()
        self._bytes -= len(frame)
        return frame
