"""Read-only view of the current chat transport, registry and active plugin resources."""
from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlsplit

from app.core.session.tool_pass_gate import families_for_tools


def chat_destination(base_url: str) -> dict:
    try:
        host = urlsplit(base_url).hostname
    except ValueError:
        host = None
    if not host:
        return {"host": None, "local": None}
    try:
        address = ip_address(host)
        local = (getattr(address, "ipv4_mapped", None) or address).is_loopback
    except ValueError:
        local = host.rstrip(".").lower() == "localhost"
    return {"host": host, "local": local}


def session_capabilities(session) -> dict:
    families, _ = families_for_tools(
        session.available_tool_names(), extra_families=getattr(session, "_plugin_tool_families", {}),
    )
    plugins = session.plugins
    snapshot = plugins.snapshot() if plugins is not None else None
    rows = snapshot["plugins"] if snapshot and snapshot["enabled"] else []
    ready = [row for row in rows if row["phase"] == "ready" and row["enabled"]]
    return {
        "families": sorted(families),
        "search_provider": getattr(getattr(session, "_brain_search_provider", None), "name", None)
        if "web" in families else None,
        "chat": chat_destination(getattr(session._chat_client, "base_url", "")),
        "plugins_known": snapshot is not None,
        "browser_connected": any(row["id"] == "browser" for row in ready),
        "folders": [resource for row in ready for resource in row["access"]],
    }
