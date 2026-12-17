"""Start the inspector as a real MCP subprocess and request a rendered frame."""

import asyncio
import base64
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("inspector.py"))],
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = await client.list_tools()
        names = {t.name for t in tools.tools}
        assert names == {"animation_status", "animation_trigger", "animation_frame"}
        for kind, value in (("pause", "on"), ("motion", "wave"), ("overlay", "blush")):
            result = await client.call_tool("animation_trigger", {"kind": kind, "value": value})
            assert not result.isError, result
        image = await client.call_tool("animation_frame", {"angle": 25, "advance_seconds": 1.1})
        assert not image.isError and base64.b64decode(image.content[0].data).startswith(b"\x89PNG")
        status = await client.call_tool("animation_status", {})
        assert not status.isError, status
        frame = status.structuredContent["display"]["frame"]
        assert frame["arm"] == "wave" and "blush" in frame["active"]
        print("PASS", sorted(names), frame["arm"], frame["active"])


if __name__ == "__main__":
    asyncio.run(run())
