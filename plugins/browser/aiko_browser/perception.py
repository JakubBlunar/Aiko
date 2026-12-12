"""BrowserPerception — the server-agnostic snapshot middleware.

Sits over an MCP browser server's accessibility-snapshot tool: parse via
the configured adapter, then dedup -> heading-context -> form-group ->
rank -> diff-vs-previous -> render. A failed parse yields no projection.
The raw page tree is excluded from durable job evidence even on this path.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from typing import Any

from .accessibility import A11yNode
from .adapters import get_adapter, parse_json_tree
from .grouping import dedup_nodes, group_forms, heading_context
from .page_state import PageStateMemory
from .ranking import RankingWeights, rank_elements
from .rendering import render_page


log = logging.getLogger("aiko_browser.perception")


@dataclass(frozen=True, slots=True)
class PerceptionResult:
    content: str
    summary: str
    element_count: int
    planner_context: dict[str, Any] | None = None


_PAGE_KEY_ARGS = ("url", "tab", "tab_id", "tabId", "target")


class BrowserPerception:
    """Reshapes a browser snapshot result for the workflow planner."""

    def __init__(
        self,
        *,
        enabled: bool,
        server_id: str,
        snapshot_tools: tuple[str, ...],
        adapter: str,
        max_ranked_elements: int,
        weights: RankingWeights,
        state_memory_pages: int,
    ) -> None:
        self._enabled = bool(enabled)
        self._server_id = server_id
        self._snapshot_tools = frozenset(snapshot_tools)
        self._adapter_name = adapter
        self._adapter = get_adapter(adapter)
        self._max_ranked = max(1, int(max_ranked_elements))
        self._weights = weights
        self._memory = PageStateMemory(max_pages=state_memory_pages)
        self._lock = threading.Lock()
        self._last_summary: str = ""
        self._transform_count = 0

    @classmethod
    def from_config(
        cls, cfg: dict[str, Any], *, server_id: str
    ) -> "BrowserPerception":
        """Build from a plugin config dict (``plugins/browser/config``)."""
        return cls(
            enabled=bool(cfg.get("enabled", True)),
            server_id=server_id,
            snapshot_tools=tuple(cfg.get("snapshot_tools") or ["browser_snapshot"]),
            adapter=str(cfg.get("adapter") or "real_browser"),
            max_ranked_elements=int(cfg.get("max_ranked_elements", 40)),
            weights=RankingWeights(
                role=float(cfg.get("weight_role", 1.0)),
                visibility=float(cfg.get("weight_visibility", 1.0)),
                position=float(cfg.get("weight_position", 1.0)),
                text=float(cfg.get("weight_text", 1.0)),
                context=float(cfg.get("weight_context", 1.0)),
            ),
            state_memory_pages=int(cfg.get("state_memory_pages", 8)),
        )

    # ── public API ───────────────────────────────────────────────────

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def server_id(self) -> str:
        return self._server_id

    @property
    def snapshot_tools(self) -> tuple[str, ...]:
        return tuple(sorted(self._snapshot_tools))

    def retain_raw_result(self, server_id: str, tool_name: str, text: str) -> bool:
        if server_id != self._server_id:
            return True
        if tool_name in self._snapshot_tools or tool_name == "browser_snapshot":
            return False
        # Some operations append a page snapshot to their acknowledgement.
        if re.search(r"(?im)^\s*(?:#+\s*)?(?:page )?snapshot\s*:?\s*$|"
                     r"^\s*-\s+[\w-]+[^\n]*\[ref[=:]", text):
            return False
        return not (text.lstrip().startswith(("{", "[")) and parse_json_tree(text))

    def claims(self, server_id: str, tool_name: str) -> bool:
        """True when this result should be reshaped by the perception layer."""
        return (
            self._enabled
            and server_id == self._server_id
            and tool_name in self._snapshot_tools
        )

    def transform(
        self,
        server_id: str,
        tool_name: str,
        raw_text: str,
        tool_args: dict[str, Any] | None = None,
    ) -> PerceptionResult | None:
        """Reshape a snapshot. Returns ``None`` on any failure / non-claim."""
        if not self.claims(server_id, tool_name):
            return None
        try:
            nodes = self._adapter.parse(raw_text)
        except Exception:
            log.debug("perception: adapter raised", exc_info=True)
            return None
        if nodes is None:
            log.debug("perception: adapter could not parse, raw passthrough")
            return None
        try:
            return self._build(nodes, tool_args or {})
        except Exception:
            log.exception("perception: pipeline failed, raw passthrough")
            return None

    # ── internals ────────────────────────────────────────────────────

    def _build(
        self, nodes: list[A11yNode], tool_args: dict[str, Any]
    ) -> PerceptionResult:
        deduped = dedup_nodes(nodes)
        context_map = heading_context(deduped)
        forms = group_forms(deduped, context_map)
        ranked = rank_elements(deduped, context_map, self._weights, self._max_ranked)

        title = self._page_title(deduped, tool_args)
        page_key = self._page_key(title, tool_args)
        with self._lock:
            diff = self._memory.update_and_diff(page_key, deduped)
            self._transform_count += 1

        content, summary = render_page(
            title, ranked, forms, diff, total_nodes=len(nodes)
        )
        with self._lock:
            self._last_summary = summary
        log.info(
            "browser-perception: nodes=%d deduped=%d ranked=%d forms=%d page=%r",
            len(nodes),
            len(deduped),
            len(ranked),
            len(forms),
            page_key[:60],
        )
        return PerceptionResult(
            content=content, summary=summary, element_count=len(ranked),
            planner_context={"kind": "current_page", "resource": page_key,
                             "content": content, "summary": summary},
        )

    @staticmethod
    def _page_title(nodes: list[A11yNode], tool_args: dict[str, Any]) -> str:
        url = str(tool_args.get("url", "") or "").strip()
        if url:
            return url
        for node in nodes:
            if node.is_heading and node.name.strip():
                return node.name.strip()
        return "active page"

    @staticmethod
    def _page_key(title: str, tool_args: dict[str, Any]) -> str:
        for key in _PAGE_KEY_ARGS:
            val = tool_args.get(key)
            if val not in (None, ""):
                return str(val)
        return title or "active"

    def debug_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "enabled": self._enabled,
                "server_id": self._server_id,
                "snapshot_tools": sorted(self._snapshot_tools),
                "adapter": self._adapter_name,
                "max_ranked_elements": self._max_ranked,
                "memory_pages": len(self._memory),
                "transform_count": self._transform_count,
                "last_summary": self._last_summary,
            }


__all__ = ["BrowserPerception", "PerceptionResult"]
