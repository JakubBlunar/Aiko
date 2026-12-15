"""Bounded catalogue transport. Only provider modules choose endpoints and headers."""
import time

import requests


class SlowDown(Exception):
    pass


def fetch_bytes(url, params, mime, limit, cancelled, *, headers):
    if cancelled():
        raise ValueError("Request cancelled")
    started = time.monotonic()
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, params=params, timeout=(3, 5), stream=True, allow_redirects=False,
                         headers=headers) as response:
            if response.status_code in (429, 503):
                delay = response.headers.get("Retry-After", "")
                raise SlowDown(int(delay) if delay.isdecimal() and len(delay) <= 8 else 3600)
            if (response.status_code != 200
                    or response.headers.get("Content-Type", "").split(";")[0] != mime):
                raise ValueError("Catalogue request unavailable")
            body = bytearray()
            for chunk in response.iter_content(32768):
                if cancelled() or time.monotonic() - started > 10 or len(body) + len(chunk) > limit:
                    raise ValueError("Catalogue response interrupted or too large")
                body.extend(chunk)
            return bytes(body)
