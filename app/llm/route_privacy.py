"""Describe the actual network destination without exposing credentials."""
from __future__ import annotations

from ipaddress import ip_address, ip_network
from urllib.parse import urlsplit
from contextlib import contextmanager
from contextvars import ContextVar

import requests


_PRIVATE_GENERATION = ContextVar("private_worker_generation", default=False)


@contextmanager
def worker_destination():
    handle = _PRIVATE_GENERATION.set(True)
    try:
        yield
    finally:
        _PRIVATE_GENERATION.reset(handle)


def model_post(url, **kwargs):
    if _PRIVATE_GENERATION.get():
        kwargs["allow_redirects"] = False
    return requests.post(url, **kwargs)


def origin(url):
    if not isinstance(url, str):
        return ""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
        if parts.scheme not in {"http", "https"} or not host or parts.username or parts.password:
            return ""
        host = f"[{host}]" if ":" in host else host
        port = parts.port
        suffix = f":{port}" if port and port != {"http": 80, "https": 443}[parts.scheme] else ""
        return f"{parts.scheme}://{host}{suffix}"
    except (AttributeError, TypeError, ValueError):
        return ""


def loopback(url):
    host = urlsplit(origin(url)).hostname or ""
    if host == "localhost":
        return True
    try:
        addr = ip_address(host)
        return (getattr(addr, "ipv4_mapped", None) or addr).is_loopback
    except ValueError:
        return False


def private_worker(url):
    if loopback(url):
        return True
    host = urlsplit(origin(url)).hostname or ""
    if host.endswith(".local"):
        return True
    try:
        addr = ip_address(host)
        return any(addr in ip_network(net) for net in (
            "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7",
        ))
    except ValueError:
        return False


def permits(role, url, approvals):
    target = origin(url)
    return bool(target and ((loopback(url) if role == "embedding" else private_worker(url))
                            or approvals.get(role) == target))
