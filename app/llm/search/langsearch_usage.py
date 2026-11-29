"""Observed account usage and provider-directed backoff shared by all search lanes."""
from __future__ import annotations

import json
import logging
import threading
import time
from email.utils import parsedate_to_datetime


class SearchLimited(RuntimeError):
    def __init__(self, reason: str, until: float):
        self.reason = reason
        self.retry_at = until
        super().__init__(f"LangSearch {reason}; retry after {time.ctime(until)}")


class LangSearchUsage:
    def __init__(self, database=None):
        self.database = database
        self.lock = threading.Lock()
        self.until = 0.0
        self.reason = ""
        self.day = -1
        self.tokens = 0
        self.requests = 0

        if database is not None:
            try:
                state = json.loads(database.kv_get("langsearch.account_usage") or "{}")
                self.day = int(state.get("day", -1))
                self.tokens = int(state.get("tokens", 0))
                self.requests = int(state.get("requests", 0))
                self.until = float(state.get("until", 0))
                self.reason = str(state.get("reason", ""))
            except (ValueError, TypeError, AttributeError):
                logging.getLogger(__name__).warning("Invalid saved LangSearch usage state")

    def _save(self):
        if self.database is not None:
            state = {k: getattr(self, k) for k in ("day", "tokens", "requests", "until", "reason")}
            try:
                self.database.kv_set("langsearch.account_usage", json.dumps(state))
            except Exception:
                logging.getLogger(__name__).warning("Could not save LangSearch usage state")

    def _roll_day(self, now):
        day = int(now // 86400)
        if self.day != day:
            self.day = day
            self.tokens = self.requests = 0

    def check(self):
        with self.lock:
            if time.time() < self.until:
                raise SearchLimited(self.reason, self.until)

    def success(self, usage):
        with self.lock:
            self._roll_day(time.time())
            self.requests += 1
            if isinstance(usage, dict):
                self.tokens += sum(
                    value for key in ("input_tokens", "output_tokens")
                    if type(value := usage.get(key)) is int and value > 0
                )

            self._save()

    def limited(self, message, retry_after):
        now = time.time()
        daily = any(term in message.lower() for term in ("daily", "per day", "tpd"))
        # The generic documentation example names both causes. It cannot
        # establish that the daily budget actually ran out.
        daily = daily and " or " not in message.lower()
        until = (int(now // 86400) + 1) * 86400 if daily else now + 60
        if retry_after:
            try:
                deadline = now + max(1, int(retry_after))
            except (ValueError, TypeError):
                try:
                    deadline = parsedate_to_datetime(str(retry_after)).timestamp()
                except (TypeError, ValueError, OverflowError):
                    deadline = until
            until = max(until if daily else now + 1, deadline)
        with self.lock:
            if until >= self.until:
                self.until = until
                self.reason = "daily token limit" if daily else "rate limit"
            self._save()
            return SearchLimited(self.reason, self.until)

    def snapshot(self):
        with self.lock:
            now = time.time()
            self._roll_day(now)
            return {"observed_tokens": self.tokens, "successful_requests": self.requests,
                    "retry_at": self.until if self.until > now else None,
                    "limit_reason": self.reason if self.until > now else ""}


def search_deferred(tool):
    """An enabled fallback can still do work when the primary is cooling down."""
    provider = getattr(tool, "_provider", None)
    usage = getattr(provider, "usage", None)
    return isinstance(usage, LangSearchUsage) and bool(usage.snapshot()["retry_at"])


account_usage = LangSearchUsage()
