"""FastAPI app: REST + WebSocket bridge between the React UI and the SessionController.

Design notes
============
- The **client** owns the audio interfaces. Each connected browser /
  Tauri webview opens its own ``getUserMedia`` mic and ``AudioContext``
  speaker; binary WS frames carry PCM in both directions (see
  ``app.web.audio_frames`` for the type table). JSON events still
  carry tokens, transcripts, state, etc.
- Only one client at a time is the **voice owner** — the one whose
  mic frames the server actually consumes. Every other connected
  client still receives Aiko's TTS audio, transcripts, and chat
  events so multiple tabs / devices stay in sync.
- The chat call is synchronous on a worker thread: the UI POSTs
  ``chat`` over the websocket and we run
  :meth:`SessionController.chat_once_streaming` in a thread,
  forwarding tokens as they arrive.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time

from concurrent.futures import Future
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.llm.search.musicbrainz import valid_contact

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles


if TYPE_CHECKING:
    from app.core.session.session_controller import SessionController

from app.core.persona.avatar_actions import offered
from app.web.chat_sends import ChatSends
from app.web.json_outbox import JsonOutbox
from app.core.infra import crash_logging
from app.core.session.live_session import LiveSession
from app.core.infra.settings import (
    settings_revision,
    OUTFIT_MODES,
    _parse_grounding_line_mode,
    persist_user_overrides,
)
from app.web import audio_frames as _frames
from app.web.audio_outbox import AudioOutbox
from app.web.ws_live_commands import (
    client_owns_live_impulses,
    handle_live_ws_command,
    live_impulse_owner_id,
    turn_done_event,
)


log = logging.getLogger("app.web.server")
live_log = logging.getLogger("app.live")





def _search_public_snapshot(search: Any) -> dict[str, Any]:
    """Masked snapshot of the ``search`` block — never echoes the raw key.

    Defensive: returns safe DuckDuckGo defaults when ``search`` is
    ``None`` / a stub without the fields, so a test session whose
    ``_settings`` lacks a real ``SearchSettings`` still serialises.
    """
    if search is None:
        return {
            "provider": "duckduckgo",
            "has_api_key": False,
            "api_key_env": "LANGSEARCH_API_KEY",
            "langsearch_summary": True,
            "langsearch_freshness": "noLimit",
            "langsearch_count": 10,
            "fallback_to_duckduckgo": True,
            "timeout_seconds": 12.0,
            "langsearch_min_interval_seconds": 1.1,
            "query_reformulation_enabled": True,
            "brain_tool_enabled": True,
            "save_brain_searches": True,
            "wikidata_enabled": False,
            "art_enabled": False,
            "art_images_enabled": False,
            "musicbrainz_enabled": False,
            "brain_timeout_seconds": 6.0,
        }
    from app.llm.search.providers import resolve_api_key
    from app.llm.search.langsearch_usage import account_usage

    resolved = resolve_api_key(
        getattr(search, "api_key", "") or "",
        getattr(search, "api_key_env", "") or "",
    )
    return {
        "provider": getattr(search, "provider", "duckduckgo"),
        "has_api_key": bool(resolved),
        "api_key_env": getattr(search, "api_key_env", ""),
        "langsearch_summary": bool(getattr(search, "langsearch_summary", True)),
        "langsearch_freshness": getattr(search, "langsearch_freshness", "noLimit"),
        "langsearch_count": int(getattr(search, "langsearch_count", 10)),
        "fallback_to_duckduckgo": bool(
            getattr(search, "fallback_to_duckduckgo", True)
        ),
        "timeout_seconds": float(getattr(search, "timeout_seconds", 12.0)),
        "langsearch_min_interval_seconds": float(
            getattr(search, "langsearch_min_interval_seconds", 1.1)
        ),
        "query_reformulation_enabled": bool(
            getattr(search, "query_reformulation_enabled", True)
        ),
        "brain_tool_enabled": bool(getattr(search, "brain_tool_enabled", True)),
        "save_brain_searches": bool(getattr(search, "save_brain_searches", True)),
        "wikidata_enabled": getattr(search, "wikidata_enabled", False) is True,
        "art_enabled": getattr(search, "art_enabled", False) is True,
        "art_images_enabled": getattr(search, "art_images_enabled", False) is True,
        "musicbrainz_enabled": valid_contact(getattr(search, "musicbrainz_contact", "")),
        "langsearch_usage": account_usage.snapshot(),
        "brain_timeout_seconds": float(
            getattr(search, "brain_timeout_seconds", 6.0)
        ),
    }


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DIST_DIR = _PROJECT_ROOT / "web" / "dist"

# The PWA manifest is served via the SPA fallback's ``FileResponse``, which
# infers the content type from the extension. ``.webmanifest`` isn't in the
# stdlib table, so register it (browsers want ``application/manifest+json``).
import mimetypes as _mimetypes

_mimetypes.add_type("application/manifest+json", ".webmanifest")
# ``data/persona`` is unrelated to the Live2D pipeline — it stores the
# editable persona text used by the prompt. We rename the static
# mount to ``/persona-text/`` so it doesn't collide with the new
# ``/avatar/`` mount and so future readers don't confuse the two.
_PERSONA_TEXT_DIR = _PROJECT_ROOT / "data" / "persona"


# ── Connection registry ────────────────────────────────────────────────


class _Hub:
    """Thread-safe registry of active websockets with broadcast helpers.

    Holds one entry per connection — each tagged with a ``client_id``
    so the voice-owner lock can target a single socket and so
    ``voice_owner_changed`` events identify who's holding the mic.
    Binary frames (TTS / earcon PCM, see :mod:`app.web.audio_frames`)
    are broadcast via :meth:`broadcast_bytes`; JSON state still goes
    through :meth:`broadcast`.
    """

    def __init__(self) -> None:
        # Map: WebSocket -> client_id. Sockets without an id (briefly,
        # during accept) are stored under ``None``.
        self._sockets: dict[WebSocket, str] = {}
        self._writers: dict[WebSocket, JsonOutbox] = {}
        self._epoch = time.time_ns() // 1000
        self.chat_sends = ChatSends()
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._voice_owner_id: str | None = None
        self._last_live_impulse_owner: str | None = None
        # Single elected "audio owner" — the one client that actually
        # plays TTS / earcon PCM. The desktop shell keeps the persona
        # window's webview alive-but-hidden in the background (see
        # ``hide_persona_window`` in ``src-tauri``); without an owner
        # lock BOTH that hidden webview and the visible main window
        # would receive the broadcast PCM and play it ~tens of ms apart,
        # which the user hears as an echo/mumble on the first sentence
        # of every turn. We elect one owner (preferring a visible
        # window) and send binary audio frames only to it. ``None`` when
        # no clients are connected. Lipsync ``audio_amplitude`` JSON
        # still broadcasts to every window so a hidden persona can keep
        # animating its mouth without playing sound.
        self._audio_owner_id: str | None = None
        # Per-client visibility cache. The WS layer writes the latest
        # ``presence`` frame from each client here and folds the dict
        # via :meth:`any_client_visible` so the proactive director can
        # gate on "is *any* connected window visible right now?" rather
        # than racing on a single session-wide flag overwritten by
        # whichever client wrote last. Disconnects drop the entry so
        # closing every window flips the fold to ``False`` automatically.
        # Keys are ``client_id`` strings (not ``WebSocket`` objects) so
        # ``discard`` -- which already returns the freed id -- can clean
        # up without an extra back-pointer.
        self._actions: dict[WebSocket, tuple[str, ...]] = {}
        self._action_revision: dict[WebSocket, int] = {}
        self._last_chat: tuple[WebSocket, threading.Event] | None = None
        self._visible_by_client: dict[str, bool] = {}
        self._manual_away = False
        # Per-client audio mute. A muted client is removed from the audio
        # owner election entirely (see ``_elect_audio_owner_locked``) so
        # the user can silence any one device while another keeps playing
        # -- and muting every device yields ``owner=None`` (silence). The
        # toggle lives client-side (persisted in ``localStorage``) and is
        # pushed up via the ``audio_mute`` WS command. Defaults to unmuted.
        self._audio_muted_by_client: dict[str, bool] = {}
        # "Most-recently-active" ordering for the audio-owner election.
        # ``_active_seq`` is a monotonic counter bumped whenever a client
        # becomes active (its window goes visible/focused, or the user
        # unmutes it); ``_last_active_by_client`` records each client's
        # latest stamp. The owner is the highest-stamped *unmuted* client,
        # preferring a visible one -- so audio follows whichever device
        # the user most recently picked up, while still only ever playing
        # on ONE device (no cross-window echo). Connect alone does NOT
        # stamp (so a second, still-hidden window can't steal audio from
        # the incumbent); the client's eager first ``presence`` frame is
        # what stamps it active.
        self._active_seq: int = 0
        self._last_active_by_client: dict[str, int] = {}
        # Ordered outbound audio. Each ``send_audio_bytes`` used to
        # ``create_task`` a concurrent ``ws.send_bytes``, and Starlette
        # does not serialise those -- on a slow hop (phone over
        # Tailscale) the last PCM of clip N can land after clip N+1's
        # ``audio_start``, which the client then schedules on the new
        # clip's timeline (leftover syllable at the start of the next
        # sentence). One deque + one pump keeps start/pcm/end/cancel
        # in the order the TTS thread submitted them. TCP then keeps
        # that order to the browser.
        self._audio_pending = AudioOutbox()
        self._audio_pump_scheduled: bool = False

    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def add(self, ws: WebSocket, client_id: str, *, wait_for_hello: bool = False) -> int:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = self._loop
        with self._lock:
            self._epoch += 1
            if loop is not None:
                self._writers[ws] = JsonOutbox(ws, loop, wait_for_hello=wait_for_hello)
            self._sockets[ws] = client_id
            # Default to ``False`` until the client sends its first
            # ``presence`` frame. Defaulting to ``True`` would let a
            # stale-boot value override a correctly-reported ``False``
            # from another open window (and the React reporter sends
            # its initial frame eagerly on mount, so the gap is small).

            self._visible_by_client.setdefault(client_id, False)
            self._audio_muted_by_client.setdefault(client_id, False)
            return self._epoch

    def discard(self, ws: WebSocket) -> str | None:
        """Remove ``ws``; if it owned the mic, return the freed id."""
        released: str | None = None
        with self._lock:
            writer = self._writers.pop(ws, None)
            if writer:
                writer.close()
            self._actions.pop(ws, None)
            self._action_revision.pop(ws, None)
            if self._last_chat and self._last_chat[0] is ws:
                self._last_chat = None
            client_id = self._sockets.pop(ws, None)
            if client_id is not None:
                self._visible_by_client.pop(client_id, None)
                self._audio_muted_by_client.pop(client_id, None)
                self._last_active_by_client.pop(client_id, None)
                if self._voice_owner_id == client_id:
                    released = client_id
                    self._voice_owner_id = None
        return released

    def set_avatar_actions(self, ws: WebSocket, msg: dict) -> None:
        with self._lock:
            revision = msg.get("revision")
            if (
                ws in self._sockets and msg.get("version") == 1
                and type(revision) is int and revision >= self._action_revision.get(ws, 0)
            ):
                self._action_revision[ws] = revision
                self._actions[ws] = (
                    offered(msg.get("actions")) if msg.get("renderer") == "3d" else ()
                )

    def note_chat_display(self, ws: WebSocket, done: threading.Event) -> None:
        with self._lock:
            self._last_chat = (ws, done)

    def avatar_actions(self) -> tuple[str, ...]:
        """Use the active typed turn, then the voice owner, then recent focus."""
        with self._lock:
            visible = [
                (ws, cid) for ws, cid in self._sockets.items()
                if self._visible_by_client.get(cid)
            ]
            if not visible or self._manual_away:
                return ()
            chat = self._last_chat
            ws, _ = max(visible, key=lambda pair: (
                chat is not None and not chat[1].is_set() and pair[0] is chat[0],
                pair[1] == self._voice_owner_id,
                self._last_active_by_client.get(pair[1], 0),
            ))
            return self._actions.get(ws, ())

    def _stamp_active_locked(self, client_id: str) -> None:
        """Mark ``client_id`` as the most-recently-active client.

        Caller holds ``self._lock``. Bumps the monotonic sequence so the
        next election prefers this client. Used on a hidden->visible
        transition and on unmute.
        """
        self._active_seq += 1
        self._last_active_by_client[client_id] = self._active_seq

    def set_client_presence(self, client_id: str, visible: bool) -> None:
        """Record the latest ``presence`` frame from ``client_id``.

        No-op for unknown ids (e.g. a disconnect raced the frame); the
        dict only grows on :meth:`add` so the cache can't leak across
        reconnects. A hidden->visible transition stamps the client active
        so audio follows the device the user just brought to the front.
        """
        with self._lock:
            if client_id not in self._visible_by_client:
                return
            was_visible = self._visible_by_client[client_id]
            self._visible_by_client[client_id] = bool(visible)
            if visible and not was_visible:
                self._stamp_active_locked(client_id)

    def set_client_audio_muted(self, client_id: str, muted: bool) -> None:
        """Record a client's audio-mute toggle.

        No-op for unknown ids. Unmuting is a strong "I want sound here"
        signal, so it stamps the client active -- it will win the
        most-recently-active election and become the audio owner.
        """
        with self._lock:
            if client_id not in self._audio_muted_by_client:
                return
            self._audio_muted_by_client[client_id] = bool(muted)
            if not muted:
                self._stamp_active_locked(client_id)

    def presence_state(self) -> dict[str, bool]:
        with self._lock:
            return {
                "present": not self._manual_away and any(self._visible_by_client.values()),
                "manual_away": self._manual_away,
            }

    def set_manual_away(self, away: bool) -> None:
        with self._lock:
            self._manual_away = away

    def any_client_visible(self) -> bool:
        """Whether the existing visibility fold currently reports someone present."""
        return self.presence_state()["present"]

    def client_count(self) -> int:
        """Number of currently-connected websocket clients.

        Distinct from :meth:`any_client_visible` — a backgrounded PWA
        keeps its socket open but reports ``visible=False``. The diary
        worker gates on *connected* (this) rather than *visible* so it
        only writes when {user} is genuinely away (no UI attached at
        all)."""
        with self._lock:
            return len(self._sockets)

    def snapshot(self) -> list[tuple[WebSocket, str]]:
        with self._lock:
            return list(self._sockets.items())

    # ── Audio-playback owner election ──────────────────────────────

    def _elect_audio_owner_locked(self) -> str | None:
        """Pick the single client that should play audio. Caller holds
        ``self._lock``.

        Policy: the **most-recently-active** *unmuted* client wins,
        preferring one that is currently visible. "Active" is stamped
        when a client's window goes visible/focused or the user unmutes
        it (see :meth:`_stamp_active_locked`), so audio follows whichever
        device the user most recently picked up while only ever playing
        on ONE device (no cross-window echo).

        Rules, in order:
          1. Drop muted clients entirely. If every client is muted the
             result is ``None`` (silence everywhere -- the user asked for
             it explicitly on every device).
          2. Among the unmuted clients, prefer the *visible* ones (a
             hidden persona webview reports ``visible=False`` so it is
             never chosen while a real window is up); fall back to all
             unmuted clients (incl. hidden) so audio is never silently
             lost when no window is foregrounded.
          3. Within that pool pick the highest activity stamp; ties break
             toward the current owner, then insertion order -- so a
             second, still-hidden window connecting can never steal audio
             from the incumbent before it reports activity.
        """
        client_ids = list(self._sockets.values())
        if not client_ids:
            return None
        unmuted = [
            cid for cid in client_ids
            if not self._audio_muted_by_client.get(cid, False)
        ]
        if not unmuted:
            return None
        visible = [cid for cid in unmuted if self._visible_by_client.get(cid)]
        pool = visible or unmuted
        current = self._audio_owner_id

        def _rank(cid: str) -> tuple[int, bool]:
            return (
                self._last_active_by_client.get(cid, 0),
                cid == current,
            )

        return max(pool, key=_rank)

    def recompute_audio_owner(self) -> tuple[bool, str | None]:
        """Re-elect the audio owner. Returns ``(changed, owner_id)``.

        Call after any event that can change eligibility: connect,
        disconnect, a ``presence`` update, or an ``audio_mute`` toggle.
        """
        with self._lock:
            new_owner = self._elect_audio_owner_locked()
            changed = new_owner != self._audio_owner_id
            self._audio_owner_id = new_owner
            n_clients = len(self._sockets)
        if changed:
            log.info(
                "audio-owner elected: owner=%s clients=%d (most-recently-active)",
                new_owner,
                n_clients,
            )
            self._maybe_log_live_impulse_owner(reason="audio_elect")
        return changed, new_owner

    @property
    def audio_owner_id(self) -> str | None:
        with self._lock:
            return self._audio_owner_id

    def _audio_owner_socket_locked(self) -> WebSocket | None:
        owner = self._audio_owner_id
        if owner is None:
            return None
        for ws, cid in self._sockets.items():
            if cid == owner:
                return ws
        return None

    def send_audio_bytes(self, frame: bytes) -> None:
        """Queue a binary audio frame for the elected owner only.

        Replaces :meth:`broadcast_bytes` for TTS / earcon PCM so only
        one window plays the stream (see ``_audio_owner_id``). Frames
        are drained by a single pump so ``send_bytes`` never overlaps.
        """
        if not frame:
            return
        with self._lock:
            self._audio_pending.append(frame)
            start_pump = not self._audio_pump_scheduled
            if start_pump:
                self._audio_pump_scheduled = True
        if start_pump:
            self._schedule(self._pump_audio_out())

    async def _pump_audio_out(self) -> None:
        """Send queued audio frames one at a time, in submit order."""
        try:
            while True:
                with self._lock:
                    if not self._audio_pending:
                        return
                    frame = self._audio_pending.popleft()
                await self._deliver_audio_frame(frame)
        finally:
            with self._lock:
                if self._audio_pending:
                    # A producer raced the empty-check. Stay marked
                    # scheduled and drain the rest.
                    self._schedule(self._pump_audio_out())
                else:
                    self._audio_pump_scheduled = False

    async def _deliver_audio_frame(self, frame: bytes) -> None:
        with self._lock:
            ws = self._audio_owner_socket_locked()
        if ws is None:
            # No elected owner (no clients, or owner raced a disconnect).
            return
        try:
            await ws.send_bytes(frame)
        except Exception:
            # Owner vanished mid-stream; drop it and re-elect so the
            # next frame finds a live socket.
            self.discard(ws)
            self.recompute_audio_owner()

    @property
    def voice_owner_id(self) -> str | None:
        with self._lock:
            return self._voice_owner_id

    def claim_voice(self, client_id: str) -> tuple[bool, str | None]:
        """Try to give ``client_id`` mic ownership.

        Returns ``(claimed, previous_owner_id)``. A claim by the
        current owner is idempotent (claimed=True, previous=client_id).
        We allow takeover by default — the most-recent claimant wins
        so a user moving devices doesn't get stuck if they forget to
        release the mic on the other browser.
        """
        with self._lock:
            previous = self._voice_owner_id
            self._voice_owner_id = client_id
        if previous != client_id:
            self._maybe_log_live_impulse_owner(reason="voice_claim")
        return True, previous

    def _maybe_log_live_impulse_owner(self, *, reason: str) -> None:
        owner = live_impulse_owner_id(self)
        if owner == self._last_live_impulse_owner:
            return
        previous = self._last_live_impulse_owner
        self._last_live_impulse_owner = owner
        live_log.info(
            "live owner: voice=%s audio=%s impulse=%s previous=%s reason=%s",
            (self.voice_owner_id or "-")[:8],
            (self.audio_owner_id or "-")[:8],
            (owner or "-")[:8],
            (previous or "-")[:8],
            reason,
        )

    def release_voice(self, client_id: str) -> bool:
        """Release the lock if ``client_id`` is the current owner."""
        with self._lock:
            if self._voice_owner_id == client_id:
                self._voice_owner_id = None
                released = True
            else:
                released = False
        if released:
            self._maybe_log_live_impulse_owner(reason="voice_release")
        return released

    def _schedule(self, coro: Any) -> None:
        """Submit ``coro`` onto the hub's asyncio loop.

        Works from both on-loop (WS handlers calling broadcast as
        a synchronous side-effect) and off-loop (background worker
        threads — TTS, MCP) callers. The on-loop path uses
        ``loop.create_task`` directly to avoid the
        ``run_coroutine_threadsafe`` quirk where same-thread
        submissions can fail to dispatch under the FastAPI test
        client's portal.
        """
        loop = self._loop
        if loop is None or loop.is_closed():
            coro.close()
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        try:
            if running is loop:
                loop.create_task(coro)
            else:
                asyncio.run_coroutine_threadsafe(coro, loop)
        except Exception:
            log.debug("broadcast scheduling failed", exc_info=True)
            try:
                coro.close()
            except Exception:
                pass

    def broadcast(self, message: dict[str, Any]) -> None:
        """Schedule a JSON broadcast onto the asyncio loop from any thread."""
        payload = json.dumps(message, default=str)
        with self._lock:
            for writer in self._writers.values():
                if not writer.loop.is_closed():
                    writer.submit(payload)

    def broadcast_bytes(self, frame: bytes) -> None:
        """Schedule a binary-frame broadcast onto the asyncio loop.

        Used for TTS / earcon PCM streams. The frame must already be
        type-byte-prefixed (see :mod:`app.web.audio_frames`).
        """
        if not frame:
            return
        self._schedule(self._broadcast_bytes_async(frame))

    async def broadcast_and_wait(self, message: dict[str, Any]) -> None:
        payload = json.dumps(message, default=str)
        receipts = []
        with self._lock:
            for writer in self._writers.values():
                receipt = Future()
                writer.submit(payload, receipt)
                receipts.append(asyncio.wrap_future(receipt))
        await asyncio.gather(*receipts, return_exceptions=True)

    async def send_json_text(self, ws: WebSocket, payload: str, *, hello: bool = False) -> None:
        receipt = Future()
        with self._lock:
            writer = self._writers.get(ws)
            if writer is None or writer.loop.is_closed():
                raise ConnectionError("Socket is no longer connected")
            writer.submit(payload, receipt, hello=hello)
        await asyncio.wrap_future(receipt)

    async def _broadcast_bytes_async(self, frame: bytes) -> None:
        for ws, _cid in self.snapshot():
            try:
                await ws.send_bytes(frame)
            except Exception:
                self.discard(ws)


# ── App factory ────────────────────────────────────────────────────────


def create_web_app(session: "SessionController") -> FastAPI:
    """Build the FastAPI app wired to ``session``.

    Side effect: subscribes a message + TTS-state listener on the controller
    so any assistant event (UI- or MCP-triggered) reaches every connected
    websocket.
    """
    from app.web.pairing import CLIENT_ORIGINS, NetworkPairing

    app = FastAPI(title="Aiko Web", version="0.2.0")
    configured = getattr(getattr(session.settings, "web_server", None), "host", None)
    app.state.bind_host = configured if isinstance(configured, str) else "127.0.0.1"
    app.add_middleware(NetworkPairing, host=lambda: app.state.bind_host, web=True)

    @app.get("/api/pairing/status")
    def local_pairing_status():
        return {"required": False, "paired": True}

    # Origins we accept cross-origin requests from:
    # - Vite dev server on :5173
    # - The Tauri 2 webview, which serves bundled assets from
    #   ``tauri://localhost`` on Windows / Linux and
    #   ``http://tauri.localhost`` on macOS. Both must be allowed for
    #   the desktop shell to reach the FastAPI backend.
    # In production (no Tauri, served by FastAPI), the React bundle is
    # same-origin and CORS doesn't apply.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CLIENT_ORIGINS,
        expose_headers=["WWW-Authenticate"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    hub = _Hub()
    bind_actions = getattr(session, "bind_avatar_actions", None)
    if callable(bind_actions):
        bind_actions(hub.avatar_actions)

    # ── SessionController -> hub bridges ────────────────────────────

    def _on_message(
        speaker: str, text: str, message_id: int | None = None, *, send_info: dict | None = None,
    ) -> None:
        # Map the legacy "You / Assistant / You (MCP)" speaker convention to
        # an explicit role so the React store doesn't have to guess.
        lowered = (speaker or "").strip().lower()
        kind: str | None = None
        if lowered.startswith("you"):
            role = "user"
        elif lowered.startswith("assistant"):
            role = "assistant"
            if "proactive" in lowered:
                kind = "proactive"
            elif "live" in lowered:
                kind = "live_micro"
        else:
            role = "system"
        payload: dict[str, Any] = {
            "type": "message",
            "role": role,
            "speaker": speaker,
            "content": text,
        }
        if send_info:
            payload.update(send_info)
        if kind is not None:
            payload["kind"] = kind
        # K32: proactive bubbles persist a row but bypass the streamed
        # turn_done path, so carry the id here so the client can stamp
        # backendId and enable the reaction tray on the new bubble.
        if message_id is not None:
            payload["message_id"] = int(message_id)
        hub.broadcast(payload)

    session.add_history_listener(hub.broadcast)

    def _on_tts_state(event: str, **payload: Any) -> None:
        hub.broadcast({"type": "tts_state", "event": event, **payload})

    def _on_metrics_updated(snapshot: dict[str, Any]) -> None:
        hub.broadcast({"type": "metrics_update", "metrics": snapshot})

    def _on_mood_state(payload: dict[str, Any]) -> None:
        hub.broadcast({"type": "mood_state", **payload})

    def _on_backchannel(hint: str, partial: str) -> None:
        hub.broadcast({
            "type": "backchannel",
            "hint": hint,
            "partial": partial,
        })

    def _broadcast_context_window() -> None:
        hub.broadcast({
            "type": "context_window",
            "context_window": session.context_window_size,
            "context_source": session.context_window_source,
            "model": session.effective_chat_model,
        })

    # Throttle amplitude broadcasts to <=30 Hz so we don't drown the WS.
    _amp_state: dict[str, float] = {"last_sent": 0.0, "last_level": 0.0}
    _AMP_INTERVAL = 1.0 / 30.0

    def _on_amplitude(level: float) -> None:
        import time as _time
        now = _time.monotonic()
        last_sent = _amp_state["last_sent"]
        last_level = _amp_state["last_level"]
        # Always emit zero immediately so the mouth closes when speech ends.
        if level == 0.0 and last_level == 0.0:
            return
        if level != 0.0 and (now - last_sent) < _AMP_INTERVAL:
            return
        _amp_state["last_sent"] = now
        _amp_state["last_level"] = level
        hub.broadcast({"type": "audio_amplitude", "level": float(level)})

    # Throttle partial broadcasts to <=5 Hz. Frontend renders a single
    # transient "Hearing: ..." line that updates in place — sub-200ms
    # updates would make it strobe.
    _partial_state: dict[str, Any] = {"last_sent": 0.0, "last_text": ""}
    _PARTIAL_INTERVAL = 1.0 / 5.0

    def _on_stt_partial(text: str) -> None:
        import time as _time
        text = (text or "").strip()
        if not text:
            return
        now = _time.monotonic()
        if text == _partial_state["last_text"]:
            return
        if (now - _partial_state["last_sent"]) < _PARTIAL_INTERVAL:
            return
        _partial_state["last_sent"] = now
        _partial_state["last_text"] = text
        hub.broadcast({"type": "stt_partial_live", "text": text})

    # Audio frames: TTS / earcon PCM flows from PocketTtsService /
    # EarconPlayer through SessionController, out to every connected
    # client as ``0x10`` / ``0x11`` binary frames. We bracket each
    # clip with ``audio_start`` / ``audio_end`` so the client knows
    # when to spin up / flush its scheduler.
    _stream_started: dict[str, bool] = {"tts": False, "earcon": False}
    _audio_delivery_ids: dict[str, str] = {"tts": "", "earcon": ""}

    def _on_audio_frame(stream: str, sample_rate: int, channels: int, pcm: bytes) -> None:
        if not pcm:
            return
        stream_byte = _frames.stream_byte(stream)
        if stream_byte == 0:
            return
        if not _stream_started.get(stream, False):
            delivery_id = ""
            if stream == "tts":
                delivery_id = session.delivery_ledger().offer_audio(str(hub.audio_owner_id or ""))
            _audio_delivery_ids[stream] = delivery_id
            hub.send_audio_bytes(
                _frames.build_audio_start(
                    stream_byte, sample_rate, channels, delivery_id=delivery_id,
                )
            )
            _stream_started[stream] = True
        if stream_byte == _frames.FRAME_TTS_PCM:
            hub.send_audio_bytes(_frames.build_tts_pcm(pcm))
        elif stream_byte == _frames.FRAME_EARCON_PCM:
            hub.send_audio_bytes(_frames.build_earcon_pcm(pcm))

    def _on_audio_frame_end(stream: str) -> None:
        stream_byte = _frames.stream_byte(stream)
        if stream_byte == 0:
            return
        if _stream_started.get(stream, False):
            if stream == "tts":
                session.delivery_ledger().end_audio(_audio_delivery_ids[stream])
            hub.send_audio_bytes(_frames.build_audio_end(stream_byte))
            _stream_started[stream] = False

    def _on_audio_frame_cancel(stream: str) -> None:
        stream_byte = _frames.stream_byte(stream)
        if stream_byte == 0:
            return
        # Deliberately not gated on ``_stream_started``. An ``audio_end``
        # closes the *sending* side but the client keeps playing what it
        # already holds, so a stop landing just after one still has to
        # reach a client with the pre-roll queued. Clearing the flag makes the
        # next clip re-announce its format, which is what we want: the
        # client has thrown its schedule away and needs a fresh start.
        hub.send_audio_bytes(_frames.build_audio_cancel(stream_byte))
        if stream == "tts":
            session.delivery_ledger().cancel_audio()
        _stream_started[stream] = False

    try:
        session.set_audio_frame_listener(
            _on_audio_frame,
            end_listener=_on_audio_frame_end,
            cancel_listener=_on_audio_frame_cancel,
        )
    except Exception:
        log.debug("audio frame listener wiring failed", exc_info=True)

    session.add_message_listener(_on_message)
    session.add_tts_state_listener(_on_tts_state)
    try:
        session.add_metrics_listener(_on_metrics_updated)
    except Exception:
        log.debug("metrics listener subscription failed", exc_info=True)
    try:
        session.add_mood_state_listener(_on_mood_state)
    except Exception:
        log.debug("mood state listener subscription failed", exc_info=True)

    def _on_live_embodiment(payload: dict[str, Any]) -> None:
        try:
            hub.broadcast(dict(payload))
        except Exception:
            log.debug("live embodiment broadcast failed", exc_info=True)

    try:
        session.add_live_embodiment_listener(_on_live_embodiment)
    except Exception:
        log.debug("live embodiment listener subscription failed", exc_info=True)
    try:
        session.add_backchannel_listener(_on_backchannel)
    except Exception:
        log.debug("backchannel listener subscription failed", exc_info=True)
    try:
        session.add_tts_amplitude_listener(_on_amplitude)
    except Exception:
        log.debug("amplitude listener subscription failed", exc_info=True)
    try:
        session.add_stt_partial_listener(_on_stt_partial)
    except Exception:
        log.debug("stt partial listener subscription failed", exc_info=True)

    def _on_memory_added(memory: Any) -> None:
        try:
            payload = memory.to_dict() if hasattr(memory, "to_dict") else dict(memory)
        except Exception:
            return
        hub.broadcast({"type": "memory_added", "memory": payload})

    try:
        session.add_memory_listener(_on_memory_added)
    except Exception:
        log.debug("memory listener subscription failed", exc_info=True)

    # K2: belief CRUD listener bridge.
    def _on_belief_added(payload: dict[str, Any]) -> None:
        try:
            hub.broadcast({"type": "belief_added", "belief": dict(payload)})
        except Exception:
            log.debug("belief_added broadcast failed", exc_info=True)

    def _on_belief_updated(payload: dict[str, Any]) -> None:
        try:
            hub.broadcast({"type": "belief_updated", "belief": dict(payload)})
        except Exception:
            log.debug("belief_updated broadcast failed", exc_info=True)

    def _on_belief_deleted(payload: dict[str, Any]) -> None:
        try:
            hub.broadcast({"type": "belief_deleted", **dict(payload)})
        except Exception:
            log.debug("belief_deleted broadcast failed", exc_info=True)

    try:
        session.add_belief_added_listener(_on_belief_added)
        session.add_belief_updated_listener(_on_belief_updated)
        session.add_belief_deleted_listener(_on_belief_deleted)
    except Exception:
        log.debug("belief listener subscription failed", exc_info=True)

    # I3: agenda live-update bridge. A single ``agenda_updated`` event
    # carries the affected row (upsert by id on the client) for every
    # write path -- inline tags, the groom worker, and REST edits.
    def _on_agenda_updated(payload: dict[str, Any]) -> None:
        try:
            hub.broadcast({"type": "agenda_updated", "item": dict(payload)})
        except Exception:
            log.debug("agenda_updated broadcast failed", exc_info=True)

    try:
        session.add_agenda_listener(_on_agenda_updated)
    except Exception:
        log.debug("agenda listener subscription failed", exc_info=True)

    def _on_tool_event(event: str, payload: dict[str, Any]) -> None:
        # Tool calls and results stream out as a small event so the UI can
        # show "Aiko is checking the time / searching the web / recalling
        # your notebook..." indicators while the model decides.
        try:
            hub.broadcast({"type": "tool_event", "event": event, "payload": dict(payload)})
        except Exception:
            log.debug("tool event broadcast failed", exc_info=True)

    try:
        session.add_tool_event_listener(_on_tool_event)
    except Exception:
        log.debug("tool event listener subscription failed", exc_info=True)

    def _on_activity_request(request_id: str) -> None:
        # C7: JS is a dumb pipe. The sample comes back on user_activity
        # with request_id set; never poll OS APIs on this thread.
        try:
            hub.broadcast({
                "type": "activity_request",
                "request_id": str(request_id),
            })
        except Exception:
            log.debug("activity_request broadcast failed", exc_info=True)

    try:
        session.add_activity_request_listener(_on_activity_request)
    except Exception:
        log.debug("activity request listener subscription failed", exc_info=True)

    def _on_avatar_settings(settings_snapshot: dict[str, Any]) -> None:
        # Inline the resolved outfit + circadian period so the
        # frontend cross-fade reacts the *moment* the LLM emits
        # [[outfit:X]] (or the user flips auto_outfit), instead of
        # waiting for the next mood_state broadcast.
        hub.broadcast({
            "type": "avatar_settings_changed",
            "settings": dict(settings_snapshot),
            "resolved_outfit": session.resolve_auto_outfit(),
            "circadian_period": session.current_circadian_period(),
        })

    def _on_avatar_overlay(payload: dict[str, Any]) -> None:
        hub.broadcast({"type": "avatar_overlay", **payload})

    def _on_avatar_motion(payload: dict[str, Any]) -> None:
        hub.broadcast({"type": "avatar_motion", **payload})

    def _on_avatar_touch(payload: dict[str, Any]) -> None:
        """K31: forward an ``avatar_touch`` event to every webview.

        Both the chat window and the persona overlay subscribe to
        the same WS hub; the store reducer routes the event to
        the avatar engine (lean-in animation) AND to the bubble
        badge / persona-banner surface.
        """
        hub.broadcast({"type": "avatar_touch", **payload})

    def _on_message_reaction_updated(payload: dict[str, Any]) -> None:
        """K32: rebroadcast a reaction-counter update.

        Payload shape: ``{"message_id": int, "reactions":
        dict[str, int]}``. The frontend reducer merges the
        new map onto the matching message row so both windows
        stay in sync (a heart click in chat shows up in the
        persona action banner too).
        """
        if payload.get("message_id") and any((payload.get("reactions") or {}).values()):
            session.delivery_ledger().acknowledge(int(payload["message_id"]))
        hub.broadcast({"type": "message_reaction_updated", **payload})

    try:
        session.add_avatar_settings_listener(_on_avatar_settings)
    except Exception:
        log.debug("avatar settings listener subscription failed", exc_info=True)
    try:
        session.add_avatar_overlay_listener(_on_avatar_overlay)
    except Exception:
        log.debug("avatar overlay listener subscription failed", exc_info=True)
    try:
        session.add_avatar_motion_listener(_on_avatar_motion)
    except Exception:
        log.debug("avatar motion listener subscription failed", exc_info=True)
    try:
        session.add_avatar_touch_listener(_on_avatar_touch)
    except Exception:
        log.debug("avatar touch listener subscription failed", exc_info=True)
    try:
        session.add_message_reaction_listener(_on_message_reaction_updated)
    except Exception:
        log.debug(
            "message reaction listener subscription failed", exc_info=True,
        )

    # ── Live (continuous voice) session ─────────────────────────────
    # One global instance per backend; SessionController already serializes
    # mic/STT access so a single loop is the right shape.

    def _on_live_event(name: str, payload: dict[str, Any]) -> None:
        # Translate LiveSession callback events into WS frames.
        if name == "voice_state":
            hub.broadcast({"type": "voice_state", "state": payload.get("state", "off")})
        elif name == "audio_level":
            hub.broadcast({"type": "audio_level", "level": payload.get("level", 0.0)})
        elif name == "stt_partial":
            text = str(payload.get("text") or "")
            if text:
                hub.broadcast({"type": "stt_partial", "text": text})
                # Route through the SessionController so the backchannel
                # classifier + scheduler urgent-cancel hooks both fire.
                try:
                    session.feed_stt_partial(text)
                except Exception:
                    log.debug("feed_stt_partial failed", exc_info=True)
        elif name == "stt_final":
            text = str(payload.get("text") or "").strip()
            if not text:
                return
            # Two parallel surfaces: the chat list (via _notify_message) and
            # the live "you said: ..." subtitle pill (via stt_final). The
            # store's lastTranscript drives the pill; the chat bubble comes
            # from the message event.
            hub.broadcast({"type": "stt_final", "text": text})
            session.notify_user_message("You (voice)", text)
        elif name == "token":
            chunk = payload.get("chunk", "")
            if chunk:
                hub.broadcast({"type": "token", "chunk": chunk})
        elif name == "turn_done":
            hub.broadcast(turn_done_event(session, hub, payload.get("metrics")))
        elif name == "error":
            hub.broadcast({
                "type": "error",
                "message": str(payload.get("message", "voice error")),
            })

    live_session = LiveSession(session, _on_live_event)

    # ── REST: sessions ──────────────────────────────────────────────

    from app.web.rest import (
        sessions_settings_routes,
        memory_world_routes,
        tasks_files_routes,
        reminders_routes,
        calendar_routes,
        goals_routes,
    )

    sessions_settings_routes.register(
        app, session, hub, _broadcast_context_window, live_session
    )
    memory_world_routes.register(
        app, session, hub, _broadcast_context_window, live_session
    )
    tasks_files_routes.register(
        app, session, hub, _broadcast_context_window, live_session
    )
    reminders_routes.register(app, session)
    calendar_routes.register(app, session)
    goals_routes.register(app, session)

    # ── Avatar / static assets ──────────────────────────────────────

    # Optional Live2D files. Aiko 3D uses the separate /api/avatar/rig route.
    avatar_root = session.avatar_root
    avatar_root.mkdir(parents=True, exist_ok=True)
    app.mount(
        "/avatar",
        StaticFiles(directory=str(avatar_root), check_dir=False),
        name="avatar",
    )

    # D2 Part B: serve uploaded in-chat attachments so the composer +
    # chat bubbles can render image thumbnails. The dir is the managed
    # ``Attachments`` sandbox root; gitignored + auto-created.
    from app.core.tasks.attachments import ensure_attachments_dir

    _attach_dir = ensure_attachments_dir()
    app.mount(
        "/attachment-files",
        StaticFiles(directory=str(_attach_dir), check_dir=False),
        name="attachment-files",
    )

    # Persona text mount (serves files under data/persona/). Named
    # ``/persona-text/`` to avoid the singular-vs-plural footgun the
    # avatar work introduced.
    if _PERSONA_TEXT_DIR.exists():
        app.mount(
            "/persona-text",
            StaticFiles(directory=str(_PERSONA_TEXT_DIR)),
            name="persona-text",
        )

    if _DIST_DIR.exists():
        app.mount(
            "/assets",
            StaticFiles(directory=str(_DIST_DIR / "assets")),
            name="assets",
        )

        @app.get("/")
        def root_index() -> FileResponse:
            return FileResponse(str(_DIST_DIR / "index.html"))

        # SPA fallback: every non-API GET returns index.html so React Router works.
        # The reject list holds prefixes owned by a dedicated ``app.mount`` (or
        # the WS endpoint) — those must 404 instead of falling through to
        # index.html. ``live2d/`` is intentionally NOT here: those runtime
        # scripts are copied by Vite from ``public/live2d/`` into the dist root
        # and have no mount, so they must reach the ``target.is_file()`` branch
        # below to be served (otherwise they 404 only in the FastAPI/production
        # path while working in dev, where Vite serves ``public/`` directly).
        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str) -> FileResponse:
            if full_path.startswith(("api/", "ws", "avatar/", "attachment-files/", "persona-text/", "assets/")):
                raise HTTPException(404, "not found")
            target = _DIST_DIR / full_path
            if target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(_DIST_DIR / "index.html"))
    else:

        @app.get("/")
        def root_dev_hint() -> JSONResponse:
            return JSONResponse({
                "message": (
                    "React bundle not built yet. Run 'npm run dev' inside web/ "
                    "(http://localhost:5173) or 'npm run build' to generate web/dist."
                ),
                "dist_dir": str(_DIST_DIR),
            })

    # ── WebSocket ───────────────────────────────────────────────────

    @app.on_event("startup")
    async def _startup() -> None:
        hub.attach_loop(asyncio.get_running_loop())

    async def _broadcast_voice_owner_async(owner_id: str | None) -> None:
        await hub.broadcast_and_wait({"type": "voice_owner_changed", "owner_id": owner_id})

    async def _broadcast_audio_owner_async(owner_id: str | None) -> None:
        await hub.broadcast_and_wait({"type": "audio_owner_changed", "owner_id": owner_id})

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await ws.accept(subprotocol=ws.scope.get("aiko.paired_protocol"))
        import uuid as _uuid
        client_id = _uuid.uuid4().hex
        epoch = hub.add(ws, client_id, wait_for_hello=True)
        ws.client_id = client_id  # type: ignore[attr-defined]
        log.info(
            "ws client connected: client=%s clients=%d",
            client_id[:8], hub.client_count(),
        )

        # Tell the session a UI client is now attached. The diary worker
        # gates on this: it only writes "while you were away" entries when
        # no client is connected, deferring to the live ``[[diary:...]]``
        # tag while a window is open.
        try:
            session.set_connected_clients(hub.client_count())
        except Exception:
            log.debug("set_connected_clients on connect failed", exc_info=True)

        # Elect the audio owner now that this socket is registered, so
        # the hello below carries an accurate ``audio_owner_id`` and a
        # change (e.g. the first client connecting) is announced to all.
        audio_owner_changed, _audio_owner = hub.recompute_audio_owner()

        # On connect, prime the client with current state.
        try:
            await hub.send_json_text(ws, json.dumps({
                "type": "hello", "epoch": epoch, "presence": hub.presence_state(),
                "settings_revision": settings_revision(),
                "turn_in_progress": bool(getattr(session, "_turn_in_progress", False)),
                "client_id": client_id,
                "session": session.session_key,
                "model": session.effective_chat_model,
                "tts_enabled": bool(session.settings.tts.enabled),
                "voice_active": bool(live_session.is_active),
                "voice_owner_id": hub.voice_owner_id,
                "audio_owner_id": hub.audio_owner_id,
                "context_window": session.context_window_size,
                "context_source": session.context_window_source,
                "avatar": session.avatar_payload(),
                # K68: current body-energy + derived avatar amplitude
                # multiplier so the avatar starts at the right droop on
                # connect (e.g. sleepy at 2am) without waiting for a turn.
                "vitality": session.vitality_snapshot(),
                "sleep": session.sleep_snapshot(),
                "live_embodiment": session.live_embodiment_payload(),
                "identity": {
                    "user_display_name": (
                        session.settings.assistant.user_display_name or ""
                    ),
                    "needs_onboarding": bool(session.needs_onboarding),
                },
                # Non-empty when the main_chat route names a local model
                # that isn't installed. The onboarding flow offers to
                # pull it; without this the first turn would just 404.
                "missing_chat_model": session.missing_chat_model,
                # One-shot boot notices (I7): currently the destructive
                # LanceDB-rebuild warning. Consumed here so only the first
                # client to connect after boot gets the toast.
                "notices": session.consume_startup_notices(),
                # Persona-overlay banners (K31/K32) read these on connect so
                # they honour the master switch + duration instead of the
                # hardcoded defaults they used before (I5).
                "companion": {
                    "touch_enabled": bool(
                        getattr(session.settings.agent, "touch_enabled", True),
                    ),
                    "user_reactions_enabled": bool(
                        getattr(
                            session.settings.agent,
                            "user_reactions_enabled",
                            True,
                        ),
                    ),
                    "persona_touch_banner_enabled": bool(
                        getattr(
                            session.settings.agent,
                            "persona_touch_banner_enabled",
                            True,
                        ),
                    ),
                    "persona_touch_banner_duration_seconds": int(
                        getattr(
                            session.settings.agent,
                            "persona_touch_banner_duration_seconds",
                            20,
                        ),
                    ),
                    "persona_task_banner_enabled": bool(
                        getattr(
                            session.settings.agent,
                            "persona_task_banner_enabled",
                            True,
                        ),
                    ),
                    "behavior_posture": str(
                        getattr(
                            session.settings.agent,
                            "behavior_posture",
                            "turn_based",
                        )
                        or "turn_based",
                    ),
                    "live_quiet": bool(
                        getattr(session.settings.agent, "live_quiet", False),
                    ),
                    "live_unprompted_speech": bool(
                        getattr(
                            session.settings.agent,
                            "live_unprompted_speech",
                            True,
                        ),
                    ),
                    "live_mic_consented": bool(
                        getattr(
                            session.settings.agent,
                            "live_mic_consented",
                            False,
                        ),
                    ),
                },
            }, default=str), hello=True)
        except Exception:
            pass

        # If this connection changed who owns audio (e.g. it's the first
        # client, or it displaced a stale owner), tell everyone so the
        # client-side gate stays in sync with the server's targeted send.
        if audio_owner_changed:
            try:
                await _broadcast_audio_owner_async(hub.audio_owner_id)
            except Exception:
                log.debug("audio owner broadcast on connect failed", exc_info=True)

        active_turn: threading.Event | None = None
        cancel_turn: threading.Event | None = None

        # Connection liveness, for the "ws client gone" line in the
        # ``finally`` below. ``last_inbound`` is the useful half: uvicorn
        # is configured to hang up after ``ws_ping_timeout`` seconds
        # without a pong, so a socket that dies after a long silence was
        # most likely reaped by that timer rather than closed by the peer.
        connected_at = time.monotonic()
        last_inbound = connected_at
        close_code: int | None = None

        try:
            while True:
                # ``receive()`` returns the full ASGI envelope so we can
                # handle both text (JSON control messages) and bytes
                # (binary mic frames) without the framework guessing.
                envelope = await ws.receive()
                if envelope.get("type") != "websocket.receive":
                    # Disconnect / connect events surface here too; only
                    # ``receive`` carries payload data.
                    if envelope.get("type") == "websocket.disconnect":
                        raw_code = envelope.get("code")
                        close_code = (
                            int(raw_code) if isinstance(raw_code, int) else None
                        )
                        break
                    continue

                last_inbound = time.monotonic()

                if "bytes" in envelope and envelope["bytes"] is not None:
                    data: bytes = envelope["bytes"]
                    if not data:
                        continue
                    frame_type = data[0]
                    if frame_type == _frames.FRAME_MIC_START:
                        if hub.voice_owner_id != client_id:
                            # Stale frame from a non-owner; drop.
                            continue
                        parsed = _frames.parse_mic_start(data[1:])
                        if parsed is None:
                            continue
                        sample_rate, channels, dsp_flags = parsed
                        try:
                            session.feed_audio_start(sample_rate, channels, dsp_flags)
                        except Exception:
                            log.debug("feed_audio_start failed", exc_info=True)
                    elif frame_type == _frames.FRAME_MIC_PCM:
                        if hub.voice_owner_id != client_id:
                            continue
                        pcm = data[1:]
                        if not pcm:
                            continue
                        # We've already adopted sample_rate/channels via
                        # ``mic_start``; pass 0 to signal "use whatever
                        # the source last latched".
                        try:
                            session.feed_audio_frame(0, 0, pcm)
                        except Exception:
                            log.debug("feed_audio_frame failed", exc_info=True)
                    else:
                        log.debug("unknown binary frame: 0x%02x", frame_type)
                    continue

                raw = envelope.get("text")
                if raw is None:
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue

                msg_type = str(msg.get("type") or "").lower()

                if msg_type == "avatar_actions":
                    hub.set_avatar_actions(ws, msg)
                    continue

                if handle_live_ws_command(
                    session, msg_type, msg, client_id=client_id, hub=hub,
                ):
                    continue

                if msg_type == "chat":
                    text = str(msg.get("text") or "").strip()
                    # H25: a bare attachment is a complete message — the
                    # caption is optional, so only an empty message with
                    # nothing attached is a no-op.
                    if not text and not msg.get("attachments"):
                        continue
                    try:
                        attachments = _sanitize_attachment_refs(msg.get("attachments"))
                    except (TypeError, ValueError, OverflowError):
                        attachments = []
                    if not text and not attachments:
                        await hub.send_json_text(ws, json.dumps({
                            "type": "error", "scope": "request",
                            "message": "No valid attachment was received.",
                        }))
                        continue
                    busy = active_turn is not None and not active_turn.is_set()
                    client_send = None
                    if "client_send_id" in msg:
                        try:
                            client_send, saved = hub.chat_sends.reserve(session, msg, busy)
                        except ValueError as exc:
                            await hub.send_json_text(ws, json.dumps({
                                "type": "error", "scope": "request", "message": str(exc),
                            }))
                            continue
                        if client_send is None:
                            if saved:
                                await hub.send_json_text(ws, json.dumps(saved))
                            continue
                    if busy:
                        await hub.send_json_text(ws, json.dumps({
                            "type": "error",
                            "scope": "request",
                            "message": "A turn is already in progress; send 'stop' first.",
                        }))
                        continue
                    # D2 Part B — optional in-chat attachments. Each is a
                    # ``{id, filename, kind, rel_path, bytes}`` ref the
                    # client got back from ``POST /api/chat/attachments``.
                    # We only forward well-formed refs that point at the
                    # managed ``Attachments`` root (never trust a
                    # client-supplied path into another root).
                    active_turn = threading.Event()
                    cancel_turn = threading.Event()
                    try:
                        hub.note_chat_display(ws, active_turn)
                        _spawn_chat_turn(session, hub, text, active_turn, attachments,
                                         cancel_event=cancel_turn,
                                         **({"client_send": client_send} if client_send else {}))
                    except Exception:
                        if client_send:
                            hub.chat_sends.finish(client_send)
                        active_turn.set()
                        raise

                elif msg_type == "stop":
                    if cancel_turn is not None:
                        cancel_turn.set()
                    try:
                        session.request_turn_stop()
                        session.stop_tts()
                    except Exception:
                        log.debug("stop request failed", exc_info=True)

                elif msg_type == "switch_session":
                    sid = str(msg.get("session_id") or "").strip()
                    if sid:
                        if ":" in sid:
                            sid = sid.split(":", 1)[1]
                        session.switch_session(sid)
                        hub.broadcast({"type": "session_changed", "session": session.session_key})
                        _broadcast_context_window()

                elif msg_type == "new_session":
                    session.new_session()
                    hub.broadcast({"type": "session_changed", "session": session.session_key})
                    _broadcast_context_window()

                elif msg_type == "clear":
                    cleared = session.clear_conversation_memory()
                    hub.broadcast({"type": "history_cleared", "session": cleared})

                elif msg_type == "voice_start":
                    # Claim mic ownership for this client. The server
                    # only consumes mic frames from the owning client;
                    # the previous owner (if any) is notified via the
                    # broadcast below so its UI can flip back to idle.
                    _claimed, previous = hub.claim_voice(client_id)
                    if previous and previous != client_id:
                        try:
                            session.feed_audio_end()
                        except Exception:
                            log.debug("feed_audio_end on takeover failed", exc_info=True)
                    # P27: STT loads lazily, so this is where the load
                    # belongs -- boot no longer pays for a model a
                    # text-only session never uses. Non-blocking; the
                    # LiveSession below shares the same one-shot load.
                    try:
                        session.prewarm_stt()
                    except Exception:
                        log.debug("prewarm_stt failed", exc_info=True)
                    if not live_session.is_active:
                        live_session.start()
                    else:
                        hub.broadcast({"type": "voice_state", "state": "listening"})
                    await _broadcast_voice_owner_async(client_id)

                elif msg_type == "voice_stop":
                    released = hub.release_voice(client_id)
                    if released:
                        try:
                            session.feed_audio_end()
                        except Exception:
                            log.debug("feed_audio_end on release failed", exc_info=True)
                        await _broadcast_voice_owner_async(None)
                    if not hub.voice_owner_id:
                        # Only stop the LiveSession when nobody is
                        # holding the mic — another client may still
                        # be the owner after a takeover-then-release.
                        live_session.stop()

                elif msg_type == "ping":
                    await hub.send_json_text(ws, json.dumps({"type": "pong"}))

                elif msg_type == "set_presence_away":
                    away = msg.get("away")
                    if isinstance(away, bool):
                        hub.set_manual_away(away)
                        state = hub.presence_state()
                        session.set_user_present(state["present"])
                        hub.broadcast({"type": "presence_state", **state})

                elif msg_type == "presence":
                    # Tab visibility / window focus from the React client.
                    # Folded into a single boolean client-side (browser
                    # ``visibilitychange`` AND-gated with Tauri
                    # ``tauri://focus``/``blur``).
                    #
                    # We then fold ACROSS clients in the hub so a
                    # multi-window session (main + persona) reports
                    # "present" iff at least one window is visible. A
                    # naked ``set_user_present(visible)`` would let a
                    # newly-blurred client overwrite a still-visible
                    # sibling.
                    visible = bool(msg.get("visible", True))
                    previous_presence = hub.presence_state()
                    hub.set_client_presence(client_id, visible)
                    current_presence = hub.presence_state()
                    if current_presence != previous_presence:
                        hub.broadcast({"type": "presence_state", **current_presence})
                    try:
                        session.set_user_present(hub.any_client_visible())
                    except Exception:
                        log.debug("set_user_present failed", exc_info=True)
                    # A visibility change can move audio ownership (e.g.
                    # the main window became visible and should take over
                    # from a hidden persona, or vice-versa). Re-elect and
                    # announce only on an actual change.
                    try:
                        _changed, _owner = hub.recompute_audio_owner()
                        if _changed:
                            await _broadcast_audio_owner_async(_owner)
                    except Exception:
                        log.debug("audio owner recompute on presence failed", exc_info=True)

                elif msg_type == "audio_mute":
                    # Per-device mute toggle. A muted client is dropped
                    # from the audio-owner election (so another device can
                    # keep playing, or everything goes silent if every
                    # device is muted); unmuting marks this device active
                    # so it takes over playback.
                    muted = bool(msg.get("muted", False))
                    hub.set_client_audio_muted(client_id, muted)
                    try:
                        _changed, _owner = hub.recompute_audio_owner()
                        if _changed:
                            await _broadcast_audio_owner_async(_owner)
                    except Exception:
                        log.debug("audio owner recompute on mute failed", exc_info=True)

                elif msg_type == "user_activity":
                    # Desktop collector envelope, or the legacy
                    # ``{app}`` frame. Never touches
                    # ``_touch_user_activity``: coding-not-chatting
                    # must look idle to the scheduler. Server-side
                    # gate drops samples when the privacy toggle is
                    # off. Non-owner windows do not publish Live
                    # activity impulses; presence still updates.
                    if not client_owns_live_impulses(hub, client_id):
                        log.debug(
                            "live activity dropped: non-owner client=%s",
                            client_id[:8],
                        )
                        continue
                    envelope = msg.get("envelope")
                    if isinstance(envelope, dict):
                        try:
                            session.ingest_activity_envelope(envelope)
                        except Exception:
                            log.debug(
                                "ingest_activity_envelope failed",
                                exc_info=True,
                            )
                    else:
                        raw_app = msg.get("app")
                        app_name: str | None
                        if raw_app is None:
                            app_name = None
                        else:
                            app_name = str(raw_app)
                        try:
                            session.set_user_active_app(app_name)
                        except Exception:
                            log.debug(
                                "set_user_active_app failed", exc_info=True,
                            )

        except WebSocketDisconnect as exc:
            close_code = getattr(exc, "code", None)
        except Exception:
            log.exception("websocket loop crashed")
        finally:
            previous_presence = hub.presence_state()
            released_owner = hub.discard(ws)
            current_presence = hub.presence_state()
            if current_presence != previous_presence:
                hub.broadcast({"type": "presence_state", **current_presence})
            _gone_at = time.monotonic()
            log.info(
                "ws client gone: client=%s up=%.1fs silent=%.1fs code=%s "
                "remaining=%d",
                client_id[:8],
                _gone_at - connected_at,
                _gone_at - last_inbound,
                close_code if close_code is not None else "-",
                hub.client_count(),
            )
            # Re-fold presence after the disconnect: ``hub.discard``
            # has already removed this client's entry from
            # ``_visible_by_client``, so an empty hub now reports
            # ``False`` and the typed-proactive timer disarms. This
            # is the path that catches "user closed the last window"
            # cleanly even if the React side never managed to send a
            # final ``presence`` frame.
            try:
                session.set_user_present(hub.any_client_visible())
            except Exception:
                log.debug("set_user_present on disconnect failed", exc_info=True)
            # Update the connected-client count so the diary worker knows
            # whether anyone is still attached (closing the last window
            # flips this to 0 and re-enables the away-diary path).
            try:
                session.set_connected_clients(hub.client_count())
            except Exception:
                log.debug("set_connected_clients on disconnect failed", exc_info=True)
            # Re-elect the audio owner: if the client that just left was
            # the owner, hand playback to a remaining (preferably
            # visible) window so the next turn still has sound.
            try:
                _audio_changed, _audio_owner = hub.recompute_audio_owner()
                if _audio_changed:
                    await _broadcast_audio_owner_async(_audio_owner)
            except Exception:
                log.debug("audio owner recompute on disconnect failed", exc_info=True)
            if released_owner is not None:
                try:
                    session.feed_audio_end()
                except Exception:
                    log.debug("feed_audio_end on disconnect failed", exc_info=True)
                if not hub.voice_owner_id:
                    try:
                        live_session.stop()
                    except Exception:
                        log.debug("live_session.stop on disconnect failed", exc_info=True)
                # Broadcast inline so the message lands while the
                # remaining sockets' handlers are still active — a
                # background ``hub.broadcast`` race here can let the
                # disconnect side's cleanup finish before the task
                # fires, which the FastAPI test client hates.
                await _broadcast_voice_owner_async(hub.voice_owner_id)

    return app


def _sanitize_attachment_refs(raw: Any) -> list[dict]:
    """Validate client-supplied attachment refs from a ``chat`` command.

    Each ref must be a dict carrying a ``rel_path`` that targets the
    managed ``Attachments`` root (``Attachments:<name>``). Anything else
    — a path into another root, a missing rel_path, a non-dict — is
    dropped so a buggy/hostile client can't point Aiko at an arbitrary
    file via the attachment side-channel. Only the small allow-listed
    fields are kept.
    """
    from app.core.tasks.attachments import ATTACHMENTS_LABEL

    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    prefix = ATTACHMENTS_LABEL + ":"
    for item in raw:
        if not isinstance(item, dict):
            continue
        rel = str(item.get("rel_path") or "").strip()
        if not rel.startswith(prefix) or "/" in rel or "\\" in rel:
            continue
        kind = str(item.get("kind") or "").strip().lower()
        if kind not in ("image", "text"):
            continue
        out.append({
            "id": str(item.get("id") or "").strip(),
            "filename": str(item.get("filename") or "").strip(),
            "kind": kind,
            "rel_path": rel,
            "bytes": int(item.get("bytes") or 0),
        })
        if len(out) >= 8:
            break
    return out


_WEB_TURN_TIMEOUT = 180.0


def _spawn_chat_turn(
    session: "SessionController",
    hub: _Hub,
    text: str,
    done_event: threading.Event,
    attachments: list[dict] | None = None,
    *,
    retry_message_id: int | None = None,
    cancel_event: threading.Event | None = None,
    client_send: tuple[str, str] | None = None,
) -> None:
    """Run a chat turn on a worker thread, streaming tokens via the hub.

    Chunk 8 of the brain-orchestration refactor: this routes through
    :meth:`SessionController.enqueue_user_message` rather than calling
    :meth:`SessionController.chat_once_streaming` directly. The
    worker thread blocks on the queue's reply future, but the actual
    turn (LLM stream, TTS dispatch, post-turn jobs) runs on the
    brain-loop thread. This is the contract the design doc calls
    "the queue is the single consumer for chat" — two WS clients
    typing at the same time can no longer race a turn against each
    other. Whichever message lands on the queue first wins; the
    second waits its turn.

    The streaming callbacks (per-token broadcast, generation-status
    progress, user-side stop button via ``done_event``) ride the new
    ``on_token`` / ``on_generation_status`` / ``stop_requested``
    kwargs which the mixin bundles into a
    :class:`ProducerCallbacks` and stashes on the queued event. The
    handler unbundles them on the brain-loop thread and threads
    them straight into ``chat_once_streaming`` — the hub broadcast
    is already thread-safe so this works without further locking.
    """

    turn_session = client_send[0] if client_send else session.session_key
    cancelled = cancel_event or threading.Event()
    stream_lock = threading.Lock()

    def _run() -> None:
        try:
            hub.broadcast({"type": "turn_started", "session": turn_session})
            if client_send:
                session.notify_user_message("You", text, send_info={
                    "session": turn_session, "client_send_id": client_send[1],
                    "attachments": attachments or [],
                })
            elif retry_message_id is None:
                session.notify_user_message("You", text)
            # D2 Part B: the user bubble is created from the
            # ``notify_user_message`` broadcast above (which has no
            # attachment channel); follow it with a dedicated event so
            # the live bubble renders the chips/thumbnails. History
            # reloads pick the same data off ``messages.attachments``.
            if attachments and not client_send:
                hub.broadcast({
                    "type": "user_attachments",
                    "attachments": attachments,
                })

            def on_token(chunk: str) -> None:
                with stream_lock:
                    if chunk and not cancelled.is_set() and not done_event.is_set():
                        hub.broadcast({"type": "token", "chunk": chunk, "session": turn_session})

            def on_status(status: str) -> None:
                with stream_lock:
                    if not cancelled.is_set() and not done_event.is_set():
                        hub.broadcast({"type": "status", "message": status, "session": turn_session})

            def wait_timed_out() -> None:
                with stream_lock:
                    cancelled.set()
                    hub.broadcast({"type": "status", "session": turn_session,
                                   "message": "Reply timed out. Waiting for the turn to stop."})

            retry_kwargs = (
                {"retry_message_id": retry_message_id} if retry_message_id is not None else {}
            )
            if client_send:
                retry_kwargs["client_send"] = client_send
            reply = session.enqueue_user_message(
                text=text,
                mode="typed",
                wait_for_reply=True,
                # Generous: post-turn workers can push to a minute or
                # so on slow boxes. The WS client doesn't have a
                # tighter expectation than the legacy direct call did.
                timeout=_WEB_TURN_TIMEOUT,
                on_wait_timeout=wait_timed_out,
                on_token=on_token,
                on_generation_status=on_status,
                stop_requested=cancelled.is_set,
                attachments=attachments,
                **retry_kwargs,
            )
            session.notify_user_message("Assistant", reply or "")
            hub.broadcast(turn_done_event(session, hub, session.get_last_metrics(),
                                          session_key=turn_session))
        except Exception as exc:
            log.exception("chat turn failed")
            hub.broadcast({"type": "error", "message": str(exc), "session": turn_session})
        finally:
            if client_send:
                hub.chat_sends.finish(client_send)
            if retry_message_id is not None:
                session.finish_chat_retry(retry_message_id)
            done_event.set()

    threading.Thread(target=_run, daemon=True, name="web-chat-turn").start()
