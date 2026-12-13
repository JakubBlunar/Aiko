from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Generator
import json
from typing import Any

import requests

from app.llm.tool_arguments import parse_tool_arguments

from app.llm.route_privacy import model_post
from app.core.infra.settings import OllamaSettings
from app.llm.chat_client import (
    ChatResponse,
    ChatToolCall,
    ChatUsage,
    content_looks_complete as _content_looks_complete,
    strip_thinking_blocks_with_signal as _strip_thinking_blocks_with_signal,
)
from app.llm.token_utils import estimate_tokens


log = logging.getLogger("app.llm.ollama_client")

# One-shot per-base-url connection notices (INFO at most once per process).
_announced_base_urls: set[str] = set()


# Legacy aliases — pre-rename code (every worker module, lots of tests)
# imports ``OllamaToolCall`` / ``OllamaChatResponse`` / ``OllamaUsage``
# from here. They're identical to the provider-neutral
# ``ChatToolCall`` / ``ChatResponse`` / ``ChatUsage`` types defined in
# :mod:`app.llm.chat_client`; keeping the old names alive avoids a
# 30-file rename for no observable benefit. New code should prefer the
# generic names.
OllamaToolCall = ChatToolCall
OllamaChatResponse = ChatResponse
OllamaUsage = ChatUsage


def _extract_done_reason(payload: object) -> str | None:
    """Return ``payload['done_reason']`` as a string, or ``None``.

    The non-streaming `/api/chat` body and the final streaming chunk
    both carry this field at the top level; older Ollama servers may
    omit it. We coerce defensively because the type isn't guaranteed
    across versions (it has historically been a plain string but we
    don't want a future int/null to raise here).
    """
    if not isinstance(payload, dict):
        return None
    value = payload.get("done_reason")
    if value is None:
        return None
    text = str(value).strip()
    return text or None


# Some surfaces are *intentionally* truncation-prone: the cap is short
# by design and the response body is discarded. Warning on every call
# would just be noise. The clearest example is ``tool_pass`` — the
# pre-streaming tool-selection round caps ``num_predict`` to 256
# because tool calls are tiny structured payloads and any prose is
# thrown away (the streaming pass produces the user-facing reply).
# Add a surface here only when truncation is harmless by design.
_BENIGN_TRUNCATION_SURFACES: frozenset[str] = frozenset({"tool_pass"})


def _preview_answer(text: str, *, head: int = 400, tail: int = 400) -> str:
    """One-line, length-bounded preview of generated text for truncation logs.

    Shows the head and (crucially) the *tail* — the tail is what reveals
    whether the answer was actually cut mid-sentence vs. a clean end. All
    whitespace runs (incl. newlines) are flattened so the preview stays on
    the single WARNING line. Returns ``"<empty>"`` for an empty answer (a
    strong signal the whole budget went to the thinking trace).
    """
    flat = " ".join(text.split())
    if not flat:
        return "<empty>"
    if len(flat) <= head + tail:
        return flat
    omitted = len(flat) - head - tail
    return f"{flat[:head]} …[{omitted} chars omitted]… {flat[-tail:]}"


def _warn_if_truncated(
    usage: "OllamaUsage", *, model: str, surface: str,
    benign: bool = False,
    answer_tokens: int | None = None,
    thinking_tokens: int | None = None,
    answer_preview: str | None = None,
) -> None:
    """Emit a single WARNING when the *answer* hit ``num_predict``.

    The surface tag (e.g. ``"chat_stream"``) helps distinguish which
    code path produced the truncated response in the log; everything
    else lives on ``OllamaUsage`` so this stays a thin observability
    hook. Only ``"length"`` triggers — ``"stop"`` is the clean exit
    and any unknown values stay silent rather than fire a noisy
    catch-all. Surfaces in :data:`_BENIGN_TRUNCATION_SURFACES` are
    suppressed because their truncation is intentional.

    With a reasoning model, ``completion_tokens`` (Ollama's ``eval_count``)
    counts the thinking trace AND the answer, but the only thing we parse
    and act on is the answer. So:

    * ``benign=True`` — the *answer* (``message.content``) is complete and
      it was only the reasoning trace that pushed the total past
      ``num_predict``. That's a tuning hint, logged at DEBUG, not an alarm.
    * otherwise — the answer itself was cut. Real problem; WARN.

    ``answer_tokens`` / ``thinking_tokens`` are estimates (the API reports
    only the combined ``eval_count``) used purely to show *where the
    budget went* in the log line — so "raise num_predict" advice is
    actionable: a large ``thinking_tokens`` with a complete answer means
    the trace needs room, not the answer.
    """
    if usage.done_reason != "length":
        return
    if surface in _BENIGN_TRUNCATION_SURFACES:
        return
    # "answer~=A thinking~=T of total=N" suffix, omitted when we have no
    # split estimate (e.g. the streaming path that doesn't separate them).
    split = ""
    if answer_tokens is not None or thinking_tokens is not None:
        split = " answer_tokens~=%s thinking_tokens~=%s" % (
            "?" if answer_tokens is None else int(answer_tokens),
            "?" if thinking_tokens is None else int(thinking_tokens),
        )
    # The actual generated answer (head+tail) so a human can judge whether
    # the response was really cut or is a benign trace overrun.
    preview = ""
    if answer_preview is not None:
        preview = " answer=%r" % _preview_answer(answer_preview)
    if benign:
        log.debug(
            "ollama length-capped after a complete answer: surface=%s "
            "model=%s completion_tokens=%d%s%s (the reasoning trace used the "
            "remaining budget; the parsed answer is intact)",
            surface, model, int(usage.completion_tokens), split, preview,
        )
        return
    log.warning(
        "ollama answer truncated: surface=%s model=%s completion_tokens=%d%s%s "
        "(the parsed answer hit the num_predict cap; raise num_predict for "
        "this surface if frequent)",
        surface, model, int(usage.completion_tokens), split, preview,
    )


def _usage_from_body(body: object) -> "OllamaUsage":
    """Build an :class:`OllamaUsage` from a non-streaming ``/api/chat`` body."""
    data = body if isinstance(body, dict) else {}
    return OllamaUsage(
        prompt_tokens=int(data.get("prompt_eval_count", 0) or 0),
        completion_tokens=int(data.get("eval_count", 0) or 0),
        total_duration_ms=float(data.get("total_duration", 0) or 0) / 1e6,
        eval_duration_ms=float(data.get("eval_duration", 0) or 0) / 1e6,
        prompt_eval_duration_ms=float(data.get("prompt_eval_duration", 0) or 0) / 1e6,
        done_reason=_extract_done_reason(data),
    )


def _thinking_starved(*, think: bool, content: str, usage: "OllamaUsage") -> bool:
    """True when the reasoning trace consumed the entire answer budget.

    The signature is exact: thinking was on, generation stopped because it
    hit ``num_predict`` (``done_reason == "length"``), and
    ``message.content`` — the only part any caller parses — is empty. The
    model spent every token it was given on the trace and never started
    the answer.

    Worth detecting explicitly because the failure is invisible
    downstream: an empty answer looks like a well-formed "nothing to
    report" to most parsers (no memories, no promises, no beliefs), so the
    feature reports success and does nothing, indefinitely. Measured at 96
    occurrences across 10 worker surfaces, including a promise extractor
    that had never once produced a promise. ``think_num_predict_headroom``
    is the primary defence; this is the backstop for the call that blows
    even the raised ceiling.
    """
    if not think:
        return False
    if usage.done_reason != "length":
        return False
    return not content.strip()


def _warn_thinking_starved(*, surface: str, model: str) -> None:
    """Log the one-line "trace ate the answer, retrying" warning."""
    log.warning(
        "ollama thinking starved the answer: surface=%s model=%s — the trace "
        "hit num_predict before any answer token; retrying once with "
        "think=false (raise llm.providers[].think_num_predict_headroom if "
        "this repeats)",
        surface, model,
    )


def _truncation_split(
    *, content: str, thinking: str, think: bool, completion_tokens: int,
) -> tuple[int, int | None]:
    """Estimate ``(answer_tokens, thinking_tokens)`` for a length-cap log.

    The API reports only the combined ``eval_count`` (here
    ``completion_tokens``), so we estimate the answer portion from the
    parsed ``content`` and derive the trace either from the separate
    ``message.thinking`` text (when present) or by subtracting the answer
    estimate from the total. ``thinking_tokens`` is ``None`` when thinking
    is off — there's no trace to attribute. Only worth calling on the
    truncation path; the estimate is character-based and cheap but not
    free.
    """
    answer = estimate_tokens(content)
    if not think:
        return answer, None
    if thinking:
        return answer, estimate_tokens(thinking)
    return answer, max(0, int(completion_tokens) - answer)


class OllamaClient:
    # Ollama accepts a partially constrained grammar with an open object for
    # ordinary memories. OpenAI-compatible strict schemas cannot express this.
    supports_open_object_schema = True
    supports_stream_schema = True

    def __init__(
        self,
        settings: OllamaSettings,
        timeout_seconds: int | None = None,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        extra_headers: dict[str, str] | None = None,
        keep_alive: str | None = None,
        json_temperature: float = 0.0,
    ) -> None:
        self._settings = settings
        self._json_temperature = json_temperature
        self._timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.timeout
        self._base_url = (base_url or "").strip() or settings.base_url
        headers: dict[str, str] = {}
        if extra_headers:
            for key, value in extra_headers.items():
                if key and value:
                    headers[str(key).strip()] = str(value).strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        self._headers: dict[str, str] = headers
        self.last_usage: OllamaUsage = OllamaUsage()
        # Default ``keep_alive`` for chat requests. Ollama unloads models
        # 5m after the last request by default; bumping this keeps the
        # chat model warm across the typical idle gap between turns so
        # we don't pay model-load latency on first token. Per-call
        # ``keep_alive`` arguments override this default.
        self._default_keep_alive: str = (
            (keep_alive or "").strip() or "30m"
        )
        # Extra num_predict budget added on think=True calls so the
        # reasoning trace doesn't eat the answer budget the caller asked
        # for. See ``OllamaSettings.think_num_predict_headroom``.
        self._think_headroom: int = max(
            0, int(getattr(settings, "think_num_predict_headroom", 8192)),
        )

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def request_context_window(self) -> int | None:
        """Configured default num_ctx, without loading/probing a model."""
        return self._settings.context_window

    def _request_headers(self) -> dict[str, str] | None:
        return dict(self._headers) if self._headers else None

    def _apply_think_headroom(
        self, options: dict[str, object], think: bool, *, surface: str,
    ) -> None:
        """Add the thinking headroom to ``num_predict`` in place.

        A no-op unless ``think`` is on, a positive ``num_predict`` is set,
        and the configured headroom is > 0. Workers pass ``num_predict``
        sized for the ANSWER they parse; on a reasoning model the hidden
        trace shares that budget, so we extend the cap by the headroom to
        keep the answer from being starved. Logged at DEBUG so the
        effective cap is visible without guessing.
        """
        if not think or self._think_headroom <= 0:
            return
        current = options.get("num_predict")
        if not isinstance(current, int) or current <= 0:
            return
        from app.llm.call_scope import current_call_scope

        scope = current_call_scope()
        headroom = self._think_headroom
        if scope is not None and scope.reasoning_tokens is not None:
            headroom = min(headroom, max(0, scope.reasoning_tokens))
        bumped = current + headroom
        options["num_predict"] = bumped
        log.debug(
            "think headroom: surface=%s num_predict %d -> %d (+%d for trace)",
            surface, current, bumped, headroom,
        )

    def _retry_body_without_think(
        self,
        payload: dict[str, Any],
        *,
        timeout: float,
        model: str,
        surface: str,
        label: str,
    ) -> dict[str, Any] | None:
        """Re-issue a non-streaming call with ``think`` off; body or ``None``.

        Only called when :func:`_thinking_starved` says the first attempt
        produced no answer at all, so there is nothing to lose by spending
        a second call — and measurement says the retry is both far cheaper
        and no worse: the same extraction that took 40 s with the trace and
        returned nothing took 2.5 s without it and returned the right
        answer. Failures here are swallowed on purpose; the caller keeps
        the (empty) first result and its existing error path.
        """
        from app.llm.call_scope import current_call_scope

        scope = current_call_scope()
        if scope is not None and scope.reasoning_required:
            return None
        if scope is not None:
            if scope.cancelled():
                return None
            timeout = scope.remaining_timeout(timeout)
            if timeout <= 0:
                return None
        retry = dict(payload)
        retry["think"] = False
        _warn_thinking_starved(surface=surface, model=model)
        try:
            response = model_post(
                f"{self._base_url}/api/chat",
                json=retry,
                timeout=timeout,
                headers=self._request_headers(),
            )
        except requests.RequestException as exc:
            log.warning(
                "ollama %s no-think retry transport error: model=%s exc=%r",
                label, model, exc,
            )
            return None
        if not response.ok:
            log.warning(
                "ollama %s no-think retry failed: model=%s status=%s",
                label, model, response.status_code,
            )
            return None
        try:
            body = response.json()
        except ValueError:
            log.warning(
                "ollama %s no-think retry returned non-JSON: model=%s",
                label, model,
            )
            return None
        return body if isinstance(body, dict) else None

    def _default_options(self, default_temperature: float) -> dict[str, object]:
        """Assemble the default ``options`` dict for an Ollama call.

        Callers (chat / chat_with_tools / chat_stream / chat_json) all
        start from this dict and then ``.update()`` the caller-supplied
        options on top so caller values win. The defaults are:

        * ``temperature`` — sourced from ``OllamaSettings.temperature``
          for chat-style calls. Structured calls default to zero unless
          the local workflow route specifies its own temperature.
        * ``num_ctx`` — sourced from ``OllamaSettings.context_window``
          when set. Critical because Ollama loads the model with the
          context size of the *first* call after a cold start. Without
          this default, big models like ``qwen3-coder:30b`` load with
          their built-in default (often 256k tokens) and spill from
          VRAM to RAM — the load reports as a CPU/GPU split and tokens
          per second drop ~10x. Injecting the user's configured
          ``context_window`` keeps the kv-cache the right size from
          the first call onward. When ``context_window`` is ``None``
          (the documented "auto-detect" sentinel) we omit the field
          entirely so behaviour stays identical to the pre-fix code.

        Any future model-host knobs (``num_gpu`` for layer split,
        ``num_thread``, etc.) belong in this helper, not scattered
        across the three call paths.
        """
        defaults: dict[str, object] = {"temperature": default_temperature}
        ctx_value = self._settings.context_window
        if isinstance(ctx_value, int) and ctx_value > 0:
            defaults["num_ctx"] = int(ctx_value)
        return defaults

    def _announce_connection(self, model: str) -> None:
        """Log one INFO line the first time we successfully reach this server."""
        key = self._base_url
        if key in _announced_base_urls:
            return
        _announced_base_urls.add(key)
        log.info(
            "ollama connected: base_url=%s default_model=%s",
            self._base_url, model,
        )

    def _log_http_error(
        self,
        endpoint: str,
        response: "requests.Response",
        *,
        elapsed_ms: float,
    ) -> None:
        try:
            snippet = response.text or ""
        except Exception:
            snippet = ""
        if len(snippet) > 240:
            snippet = snippet[:240] + "…"
        log.error(
            "ollama %s failed: status=%d reason=%s elapsed_ms=%.0f body=%s",
            endpoint, response.status_code, response.reason, elapsed_ms,
            snippet.replace("\n", " ") or "-",
        )

    def chat(
        self,
        messages: list[dict[str, Any]],
        options: dict[str, object] | None = None,
        model: str | None = None,
        think: bool = False,
        *,
        surface: str = "chat",
    ) -> str:
        return self.chat_with_tools(
            messages, options=options, model=model, think=think, surface=surface,
        ).content

    def chat_with_tools(
        self,
        messages: list[dict[str, Any]],
        *,
        options: dict[str, object] | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: "str | dict[str, Any] | None" = None,
        model: str | None = None,
        think: bool = False,
        keep_alive: str | None = None,
        surface: str = "chat_with_tools",
    ) -> OllamaChatResponse:
        merged_options = self._default_options(self._settings.temperature)
        if options:
            merged_options.update(options)
        # ``prompt_cache_key`` is an OpenAI/xAI Responses-surface caching
        # hint injected by the turn runner; it's meaningless to Ollama and
        # must not leak into the ``options`` map sent to the local server.
        merged_options.pop("prompt_cache_key", None)
        self._apply_think_headroom(merged_options, think, surface=surface)
        use_model = (model or "").strip() or self._settings.chat_model
        payload: dict[str, Any] = {
            "model": use_model,
            "messages": messages,
            "stream": False,
            "options": merged_options,
        }
        effective_keep_alive = (
            (keep_alive or "").strip() or self._default_keep_alive
        )
        if effective_keep_alive:
            payload["keep_alive"] = effective_keep_alive
        if tools:
            payload["tools"] = tools
        # Forwarded for parity; Ollama's Go server ignores unknown
        # top-level fields, so this is a no-op on versions that don't
        # support tool_choice and an honoured hint on versions that do.
        if tools and tool_choice is not None:
            payload["tool_choice"] = tool_choice
        # Always forward the think decision (matches chat_stream / chat_json):
        # sending think:false is what actually disables the trace on a
        # reasoning model like qwen3. Omitting it let the model think anyway
        # and burn a small num_predict budget on the trace -> empty answer.
        payload["think"] = bool(think)
        t0 = time.monotonic()
        try:
            response = model_post(
                f"{self._base_url}/api/chat",
                json=payload,
                timeout=self._timeout_seconds,
                headers=self._request_headers(),
            )
        except requests.RequestException as exc:
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            log.error(
                "ollama chat transport error: model=%s msgs=%d tools=%d "
                "elapsed_ms=%.0f exc=%r",
                use_model, len(messages), len(tools or []), elapsed_ms, exc,
            )
            raise
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        if not response.ok:
            self._log_http_error("chat", response, elapsed_ms=elapsed_ms)
            try:
                err_body = response.text
                if err_body and len(err_body) > 500:
                    err_body = err_body[:500] + "..."
            except Exception:
                err_body = ""
            msg = f"{response.status_code} {response.reason}"
            if err_body:
                msg += f" — {err_body}"
            raise requests.HTTPError(msg, response=response)
        body = response.json()
        message = body.get("message", {}) if isinstance(body, dict) else {}
        content = str(message.get("content", "") or "")
        thinking = str(message.get("thinking", "") or "")
        had_thinking = False
        if not think:
            content, had_thinking = _strip_thinking_blocks_with_signal(content)
        self.last_usage = _usage_from_body(body)
        if _thinking_starved(think=think, content=content, usage=self.last_usage):
            retry_body = self._retry_body_without_think(
                payload,
                timeout=self._timeout_seconds,
                model=use_model,
                surface=surface,
                label="chat",
            )
            if retry_body is not None:
                body = retry_body
                message = body.get("message", {})
                if not isinstance(message, dict):
                    message = {}
                content = str(message.get("content", "") or "")
                thinking = ""
                had_thinking = False
                self.last_usage = _usage_from_body(body)
        # Judge truncation on the ANSWER we parse, not the thinking+answer
        # total: with think on, a complete answer followed by a long trace
        # legitimately hits the cap and is benign. Estimate the split only
        # when we're actually about to log a length cap.
        ans_tok = think_tok = None
        if (
            self.last_usage.done_reason == "length"
            and surface not in _BENIGN_TRUNCATION_SURFACES
        ):
            ans_tok, think_tok = _truncation_split(
                content=content, thinking=thinking, think=think,
                completion_tokens=self.last_usage.completion_tokens,
            )
        _warn_if_truncated(
            self.last_usage,
            model=use_model,
            surface=surface,
            benign=(had_thinking or think) and _content_looks_complete(content),
            answer_tokens=ans_tok,
            thinking_tokens=think_tok,
            answer_preview=content,
        )
        self._announce_connection(use_model)
        tool_calls = self._parse_tool_calls(message.get("tool_calls", []))
        log.debug(
            "ollama chat: model=%s msgs=%d tools=%d stream=0 elapsed_ms=%.0f "
            "prompt_tokens=%d completion_tokens=%d tool_calls=%d",
            use_model, len(messages), len(tools or []), elapsed_ms,
            self.last_usage.prompt_tokens, self.last_usage.completion_tokens,
            len(tool_calls),
        )
        # When think=True, Ollama may also return message.thinking (reasoning trace);
        # we use content (final answer) for the response.
        return OllamaChatResponse(
            content=content,
            tool_calls=tool_calls,
        )

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        options: dict[str, object] | None = None,
        *,
        model: str | None = None,
        keep_alive: str | None = None,
        stop_event: threading.Event | None = None,
        format_json: bool = False,
        json_schema: dict[str, Any] | None = None,
        think: bool = False,
        surface: str = "chat_stream",
    ) -> Generator[str, None, None]:
        """Stream content tokens from Ollama /api/chat.

        After iteration completes (or the caller stops consuming) the last
        chunk's usage telemetry is exposed via :attr:`last_usage`. Pass
        ``stop_event`` to abort streaming cleanly: the underlying socket is
        closed which signals Ollama to cancel generation.

        ``think`` defaults to ``False`` so reasoning models (qwen3.x, deepseek-r1,
        gpt-oss…) skip their internal chain-of-thought and stream the actual
        answer immediately. Pass ``think=True`` if you want the reasoning trace
        in ``message.thinking`` (we still only yield ``message.content`` here).

        When ``think=True`` and the trace burns the whole ``num_predict``
        budget without producing a single answer token, the stream is
        retried once with thinking off. Retrying is only safe because
        *nothing was yielded* on the starved attempt, so no consumer has
        seen a partial answer.
        """
        merged_options = self._default_options(self._settings.temperature)
        if options:
            merged_options.update(options)
        # ``prompt_cache_key`` is an OpenAI/xAI Responses-surface caching
        # hint injected by the turn runner; it's meaningless to Ollama and
        # must not leak into the ``options`` map sent to the local server.
        merged_options.pop("prompt_cache_key", None)
        self._apply_think_headroom(merged_options, think, surface=surface)
        use_model = (model or "").strip() or self._settings.chat_model
        payload: dict[str, Any] = {
            "model": use_model,
            "messages": messages,
            "stream": True,
            "think": bool(think),
            "options": merged_options,
        }
        effective_keep_alive = (
            (keep_alive or "").strip() if keep_alive is not None else self._default_keep_alive
        )
        if effective_keep_alive:
            payload["keep_alive"] = effective_keep_alive
        if json_schema:
            payload["format"] = json_schema
        elif format_json:
            payload["format"] = "json"
        answer_parts: list[str] = []
        yield from self._stream_once(
            payload,
            model=use_model,
            surface=surface,
            stop_event=stop_event,
            sink=answer_parts,
        )
        stopped = stop_event is not None and stop_event.is_set()
        starved = (
            not stopped
            # Nothing was yielded, so no consumer has seen a partial answer
            # and a second attempt cannot duplicate output.
            and not answer_parts
            and _thinking_starved(
                think=think,
                content="".join(answer_parts),
                usage=self.last_usage,
            )
        )
        if starved:
            _warn_thinking_starved(surface=surface, model=use_model)
            retry_payload = dict(payload)
            retry_payload["think"] = False
            retry_parts: list[str] = []
            yield from self._stream_once(
                retry_payload,
                model=use_model,
                surface=surface,
                stop_event=stop_event,
                sink=retry_parts,
            )
            answer_parts = retry_parts
        _warn_if_truncated(
            self.last_usage,
            model=use_model,
            surface=surface,
            answer_preview="".join(answer_parts),
        )

    def _stream_once(
        self,
        payload: dict[str, Any],
        *,
        model: str,
        surface: str,
        stop_event: threading.Event | None,
        sink: list[str],
    ) -> Generator[str, None, None]:
        """Run one streaming ``/api/chat`` request, yielding content tokens.

        Sets :attr:`last_usage` from the final chunk and appends every
        yielded token to ``sink`` so the caller can tell an empty answer
        from a real one (and preview it in a truncation log). Split out of
        :meth:`chat_stream` purely so the no-think retry can re-run the
        request without duplicating the parse loop; the truncation warning
        deliberately stays with the caller, which knows whether a retry is
        about to happen.
        """
        usage = OllamaUsage()
        t0 = time.monotonic()
        first_token_ms: float | None = None
        thinking_chars: int | None = None
        try:
            with model_post(
                f"{self._base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=self._timeout_seconds,
                headers=self._request_headers(),
            ) as response:
                if not response.ok:
                    elapsed_ms = (time.monotonic() - t0) * 1000.0
                    self._log_http_error("chat_stream", response, elapsed_ms=elapsed_ms)
                response.raise_for_status()
                for line in response.iter_lines(decode_unicode=True):
                    if stop_event is not None and stop_event.is_set():
                        response.close()
                        break
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(chunk, dict):
                        continue
                    if chunk.get("done"):
                        usage.prompt_tokens = int(chunk.get("prompt_eval_count", 0) or 0)
                        usage.completion_tokens = int(chunk.get("eval_count", 0) or 0)
                        usage.total_duration_ms = float(chunk.get("total_duration", 0) or 0) / 1e6
                        usage.eval_duration_ms = float(chunk.get("eval_duration", 0) or 0) / 1e6
                        usage.prompt_eval_duration_ms = (
                            float(chunk.get("prompt_eval_duration", 0) or 0) / 1e6
                        )
                        usage.done_reason = _extract_done_reason(chunk)
                    message = chunk.get("message", {})
                    thinking = message.get("thinking")
                    if isinstance(thinking, str):
                        thinking_chars = (thinking_chars or 0) + len(thinking)
                    token = message.get("content", "")
                    if token:
                        if first_token_ms is None:
                            first_token_ms = (time.monotonic() - t0) * 1000.0
                        sink.append(token)
                        yield token
        except requests.RequestException as exc:
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            log.error(
                "ollama chat_stream transport error: model=%s elapsed_ms=%.0f exc=%r",
                model, elapsed_ms, exc,
            )
            raise
        self.last_usage = usage
        self._announce_connection(model)
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        capped = usage.done_reason == "length" and surface not in _BENIGN_TRUNCATION_SURFACES
        level = logging.INFO if capped else logging.DEBUG
        if not log.isEnabledFor(level):
            return
        log.log(
            level,
            "ollama chat_stream done: model=%s surface=%s elapsed_ms=%.0f "
            "first_token_ms=%s prompt_tokens=%d completion_tokens=%d "
            "think=%s stopped=%s num_predict=%s finish=%s answer_chars=%d thinking_chars=%s",
            model, surface, elapsed_ms,
            f"{first_token_ms:.0f}" if first_token_ms is not None else "-",
            usage.prompt_tokens, usage.completion_tokens,
            "1" if payload.get("think") else "0",
            "1" if (stop_event is not None and stop_event.is_set()) else "0",
            payload["options"].get("num_predict", "unknown"), usage.done_reason or "unknown",
            sum(map(len, sink)), thinking_chars if thinking_chars is not None else "unknown",
        )

    def _post_structured_chat(self, url: str, **kwargs: Any) -> requests.Response:
        return model_post(url, **kwargs)

    def chat_json(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        options: dict[str, object] | None = None,
        timeout_seconds: float | None = None,
        format_json: bool = True,
        json_schema: dict[str, Any] | None = None,
        think: bool = False,
        keep_alive: str | None = None,
        surface: str = "chat_json",
    ) -> tuple[str, OllamaUsage]:
        """One-shot non-streaming call (defaults to ``format=json``).

        Used by background workers (summary, learner profile) that need a
        bounded response and don't want to manage a stream. Returns
        ``(raw_content, usage)``. Pass ``format_json=False`` for plain text
        responses (e.g. summarisation). ``think`` is False by default so
        reasoning models don't burn the response budget on chain-of-thought.
        ``json_schema`` becomes Ollama's structured-output ``format``
        object and takes precedence over ``format_json``.
        """
        merged_options = self._default_options(self._json_temperature)
        if options:
            merged_options.update(options)
        # ``prompt_cache_key`` is an OpenAI/xAI Responses-surface caching
        # hint injected by the turn runner; it's meaningless to Ollama and
        # must not leak into the ``options`` map sent to the local server.
        merged_options.pop("prompt_cache_key", None)
        self._apply_think_headroom(merged_options, think, surface=surface)
        use_model = (model or "").strip() or self._settings.chat_model
        effective_keep_alive = (
            (keep_alive or "").strip() if keep_alive is not None else self._default_keep_alive
        )
        payload: dict[str, Any] = {
            "model": use_model,
            "messages": messages,
            "stream": False,
            "think": bool(think),
            "options": merged_options,
        }
        if effective_keep_alive:
            payload["keep_alive"] = effective_keep_alive
        if json_schema:
            payload["format"] = json_schema
        elif format_json:
            payload["format"] = "json"
        t0 = time.monotonic()
        try:
            response = self._post_structured_chat(
                f"{self._base_url}/api/chat",
                json=payload,
                timeout=timeout_seconds if timeout_seconds is not None else self._timeout_seconds,
                headers=self._request_headers(),
            )
        except requests.RequestException as exc:
            elapsed_ms = (time.monotonic() - t0) * 1000.0
            log.error(
                "ollama chat_json transport error: model=%s elapsed_ms=%.0f exc=%r",
                use_model, elapsed_ms, exc,
            )
            raise
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        if not response.ok:
            self._log_http_error("chat_json", response, elapsed_ms=elapsed_ms)
        response.raise_for_status()
        body = response.json()
        message = body.get("message", {}) if isinstance(body, dict) else {}
        content = str(message.get("content", "") or "")
        thinking = str(message.get("thinking", "") or "")
        had_thinking = False
        if not think:
            content, had_thinking = _strip_thinking_blocks_with_signal(content)
        usage = _usage_from_body(body)
        if _thinking_starved(think=think, content=content, usage=usage):
            retry_body = self._retry_body_without_think(
                payload,
                timeout=(
                    timeout_seconds
                    if timeout_seconds is not None
                    else self._timeout_seconds
                ),
                model=use_model,
                surface=surface,
                label="chat_json",
            )
            if retry_body is not None:
                from app.llm.call_scope import record_call_usage

                record_call_usage(usage)  # charge the reported failed attempt as well
                body = retry_body
                message = body.get("message", {})
                if not isinstance(message, dict):
                    message = {}
                content = str(message.get("content", "") or "")
                thinking = ""
                had_thinking = False
                usage = _usage_from_body(body)
        # Truncation is judged on the parsed answer, not the combined
        # thinking+answer token total (see ``_warn_if_truncated``).
        ans_tok = think_tok = None
        if (
            usage.done_reason == "length"
            and surface not in _BENIGN_TRUNCATION_SURFACES
        ):
            ans_tok, think_tok = _truncation_split(
                content=content, thinking=thinking, think=think,
                completion_tokens=usage.completion_tokens,
            )
        _warn_if_truncated(
            usage,
            model=use_model,
            surface=surface,
            benign=(had_thinking or think) and _content_looks_complete(content),
            answer_tokens=ans_tok,
            thinking_tokens=think_tok,
            answer_preview=content,
        )
        self._announce_connection(use_model)
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "ollama chat_json: surface=%s model=%s msgs=%d elapsed_ms=%.0f "
                "prompt_tokens=%d completion_tokens=%d thinking_tokens~=%s "
                "think=%s format_json=%s schema=%s",
                surface, use_model, len(messages), elapsed_ms,
                usage.prompt_tokens, usage.completion_tokens,
                estimate_tokens(thinking) if thinking else None, think,
                "1" if format_json else "0",
                "1" if json_schema else "0",
            )
        return content, usage

    def set_model_keep_alive(
        self,
        model: str,
        keep_alive: str | int,
    ) -> None:
        """Load or unload ``model`` without a real generation.

        Ollama honours ``keep_alive=0`` as unload. Used by Live policy so
        the 4B does not sit in VRAM after Live posture turns off.
        """
        use_model = (model or "").strip() or self._settings.chat_model
        payload: dict[str, Any] = {
            "model": use_model,
            "prompt": "",
            "stream": False,
            "keep_alive": keep_alive,
        }
        try:
            model_post(
                f"{self._base_url}/api/generate",
                json=payload,
                timeout=min(30, int(self._timeout_seconds) or 30),
                headers=self._request_headers(),
            )
        except requests.RequestException:
            log.debug(
                "ollama set_model_keep_alive failed: model=%s keep_alive=%r",
                use_model, keep_alive, exc_info=True,
            )

    @staticmethod
    def _parse_tool_calls(raw_tool_calls: object) -> list[OllamaToolCall]:
        if not isinstance(raw_tool_calls, list):
            return []
        parsed: list[OllamaToolCall] = []
        for item in raw_tool_calls:
            if not isinstance(item, dict):
                continue
            function = item.get("function", {})
            if not isinstance(function, dict):
                continue
            name = str(function.get("name", "") or "").strip()
            if not name:
                continue
            call_id = str(item.get("id", "") or "").strip()
            raw_args = function.get("arguments", {})
            args, error = parse_tool_arguments(raw_args)
            parsed.append(OllamaToolCall(
                name=name, arguments=args, call_id=call_id, argument_error=error,
            ))
        return parsed

    def list_models(self) -> list[str]:
        response = requests.get(
            f"{self._base_url}/api/tags",
            timeout=self._timeout_seconds,
            headers=self._request_headers(),
        )
        response.raise_for_status()
        body = response.json()
        models = body.get("models", [])
        output: list[str] = []
        for item in models:
            name = str(item.get("name", "")).strip()
            if name:
                output.append(name)
        return output

    def pull_model(
        self,
        model: str,
        *,
        on_progress: Callable[[str, int, int], None] | None = None,
        should_cancel: Callable[[], bool] | None = None,
    ) -> None:
        """Download ``model`` via ``POST /api/pull``, reporting progress.

        Ollama answers with a stream of NDJSON objects — a ``status``
        line per phase plus ``completed`` / ``total`` byte counts while
        layers download. ``on_progress`` is invoked with
        ``(status, completed, total)`` for each line so a caller can
        drive a progress bar; the byte counts are ``0`` for phases that
        don't report them (manifest fetch, verification).

        Runs to completion synchronously — a multi-GB pull takes
        minutes, so callers should drive this from a worker thread. No
        timeout is applied to the body: the connect timeout still
        guards an unreachable host, but a slow layer must not abort a
        download that is making progress. Raises on transport failure
        or on an ``error`` line from the server.
        """
        name = (model or "").strip()
        if not name:
            raise ValueError("pull_model needs a non-empty model name")
        log.info("pulling model %s from %s", name, self._base_url)
        with model_post(
            f"{self._base_url}/api/pull",
            json={"model": name, "stream": True},
            stream=True,
            # (connect, read): no read deadline, see docstring.
            timeout=(10.0, None),
            headers=self._request_headers(),
        ) as response:
            response.raise_for_status()
            for raw_line in response.iter_lines(decode_unicode=True):
                if should_cancel is not None and should_cancel():
                    log.info("pull of %s cancelled by caller", name)
                    return
                if not raw_line:
                    continue
                try:
                    event = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                error = str(event.get("error", "") or "").strip()
                if error:
                    raise RuntimeError(error)
                if on_progress is not None:
                    on_progress(
                        str(event.get("status", "") or ""),
                        int(event.get("completed", 0) or 0),
                        int(event.get("total", 0) or 0),
                    )
        log.info("pull of %s finished", name)

    # ── Model metadata ───────────────────────────────────────────────

    _show_cache: dict[tuple[str, str], dict[str, Any]] = {}

    def show(self, model: str, *, refresh: bool = False) -> dict[str, Any]:
        """Fetch model metadata from /api/show.

        Cached per ``(base_url, model)`` for the process lifetime — Ollama's
        model metadata is static once a model is pulled, and we call this on
        every model switch. Returns ``{}`` on failure (network, 404, parse).
        """
        key = (self._base_url, model)
        if not refresh and key in self._show_cache:
            return self._show_cache[key]
        try:
            response = model_post(
                f"{self._base_url}/api/show",
                json={"model": model, "verbose": False},
                timeout=min(5.0, float(self._timeout_seconds)),
                headers=self._request_headers(),
            )
            response.raise_for_status()
            body = response.json()
            data = body if isinstance(body, dict) else {}
        except Exception:
            data = {}
        self._show_cache[key] = data
        return data

    def get_context_length(self, model: str) -> int | None:
        """Return the model's max context length in tokens, or ``None``.

        Walks ``model_info`` for any key ending in ``.context_length`` (Qwen,
        Llama, Mistral, etc. all expose it under their architecture prefix,
        e.g. ``qwen2.context_length``, ``llama.context_length``).
        """
        info = self.show(model)
        model_info = info.get("model_info") if isinstance(info, dict) else None
        if not isinstance(model_info, dict):
            return None
        for key, value in model_info.items():
            if not isinstance(key, str):
                continue
            if key.endswith(".context_length"):
                try:
                    parsed = int(value)
                except (TypeError, ValueError):
                    continue
                if parsed > 0:
                    return parsed
        return None
