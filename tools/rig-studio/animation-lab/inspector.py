"""Isolated animation inspection. No production transport, credentials or application process."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from mcp.server.fastmcp import FastMCP, Image
from playwright.async_api import async_playwright

ORIGIN = "http://127.0.0.1:" + str(int(os.environ.get("AIKO_LAB_PORT", "5189")))
PRIVATE = Path(__file__).resolve().parents[1] / "private" / "animation-checks"


class Lab:
    def __init__(self):
        self.errors = []

    async def open(self, origin=ORIGIN, query=""):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(
            channel=os.environ.get("AIKO_LAB_BROWSER", "chrome"),
            args=["--enable-unsafe-swiftshader"],
        )
        self.page = await self.browser.new_page(
            viewport=dict(width=1080, height=840),
            service_workers="block",
        )
        await self.page.route(
            "**/*",
            lambda route: (
                route.continue_() if route.request.url.startswith(origin + "/") else route.abort()
            ),
        )
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on(
            "console",
            lambda m: (
                self.errors.append(m.text[:300])
                if m.type == "error" or "Falling back" in m.text
                else None
            ),
        )
        await self.page.goto(origin + query)
        await self.ready()

    async def close(self):
        if hasattr(self, "browser"):
            await self.browser.close()
        if hasattr(self, "pw"):
            await self.pw.stop()

    async def ready(self):
        await self.page.wait_for_function(
            "window.animationLab && (animationLab.status().ready || animationLab.status().error)",
            timeout=30000,
        )
        if (await self.status())["error"]:
            raise RuntimeError(self.errors)

    async def status(self):
        return await self.page.evaluate("animationLab.status()")

    async def command(self, kind, value=""):
        await self.page.evaluate("([k,v])=>animationLab.command(k,v)", [kind, str(value)])
        if kind == "renderer":
            if value == "3d":
                await self.ready()
            else:
                await self.page.wait_for_function("!animationLab.status().ready")
                await self.page.wait_for_timeout(1600)
        await self.page.evaluate("""()=>new Promise(done=>requestAnimationFrame(
            ()=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true)))))""")
        return await self.status()

    async def capture(self):
        return await self.page.locator("#stage").screenshot(type="png")


lab = Lab()
lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(_server):
    try:
        await lab.open()
        yield {}
    finally:
        await lab.close()


mcp = FastMCP("Aiko animation lab", lifespan=lifespan)


@mcp.tool()
async def animation_status() -> dict[str, Any]:
    """List lab commands and inspect current layers, available actions and pose."""
    async with lock:
        options = await lab.page.evaluate("animationLab.options")
        return {"commands": options, "display": await lab.status(), "errors": lab.errors}


@mcp.tool()
async def animation_trigger(
    kind: Literal[
        "renderer",
        "camera",
        "motion",
        "idle",
        "overlay",
        "reaction",
        "expression",
        "outfit",
        "touch",
        "accessory",
        "state",
        "speech",
        "backchannel",
        "reset",
        "pause",
        "arousal",
        "valence",
        "reduced",
    ],
    value: str = "",
) -> dict[str, Any]:
    """Send a preview cue. Use on/off for pause and reduced, 0..1 for arousal, -1..1 for valence."""
    async with lock:
        return await lab.command(kind, value)


@mcp.tool()
async def animation_frame(angle: float = 0, advance_seconds: float = 0) -> Image:
    """Capture a PNG. A positive advance steps the 3D clock and holds it for inspection."""
    async with lock:
        if not -180 <= angle <= 180 or not 0 <= advance_seconds <= 10:
            raise ValueError("Angle must be within 180 degrees and advance within 10 seconds")
        await lab.command("angle", angle)
        if advance_seconds:
            await lab.command("step", advance_seconds)
        return Image(data=await lab.capture(), format="png")


if __name__ == "__main__":
    mcp.run(transport="stdio")
