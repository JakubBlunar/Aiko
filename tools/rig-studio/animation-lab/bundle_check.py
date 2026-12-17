"""Test the real packaged bytes on the isolated lab origin, without a running assistant."""

import asyncio
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from inspector import PRIVATE, Lab
from starlette.middleware.trustedhost import TrustedHostMiddleware

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from app.core.persona import bundled_avatar  # noqa: E402
from app.web.rest.tasks_files_routes import register  # noqa: E402


async def run():
    lab = Lab()
    profile = bundled_avatar.native_profile().to_dict()
    profile.update(rig_revision=bundled_avatar.REVISION, loaded=True)
    requested = []
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        path = request.url.path
        allowed = {"/api/avatar", "/api/avatar/rig", "/api/avatar/rig/license"}
        if request.method != "GET" or (path.startswith("/api") and path not in allowed):
            return Response(status_code=404)
        if path == "/api/avatar/rig":
            requested.append(request.query_params.get("v"))
        return await call_next(request)

    register(app, SimpleNamespace(avatar_payload=lambda: profile), None, None, None)
    app.mount("/", StaticFiles(directory=PRIVATE.parent / "animation-lab", html=True))
    server = uvicorn.Server(uvicorn.Config(
        app, log_level="error", lifespan="off", timeout_graceful_shutdown=5,
    ))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
    # On Windows, Playwright needs a proactor for its subprocess. Use a
    # selector for HTTP so Chrome cancelling a request during navigation
    # cannot strand a proactor connection in uvicorn's shutdown queue.
    def serve():
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve(sockets=[sock]))

    task = asyncio.create_task(asyncio.to_thread(serve))
    try:
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("Could not start isolated avatar routes")
            await asyncio.sleep(0.01)
        await lab.open(origin, "/?bundled")
        page = lab.page
        assert requested == [bundled_avatar.REVISION]
        assert await page.get_by_role("button", name="Live2D", exact=True).is_disabled()
        assert (await lab.status())["available"] == [
            "wave", "rub_eyes", "hold_book", "stretch", "sip_tea", "giggle", "sit", "sit_crossed",
            "bashful", "skeptical", "pout", "beam", "awestruck", "smirk", "relieved",
            "playful_wink", "side_eye", "oops", "all_ears", "sympathy",
            "aha", "little_shrug", "cheer_on",
            "grateful", "gentle_no", "peace_sign", "pinky_promise",
        ]
        await page.locator("summary").click()
        await page.get_by_text("Keep the original creator", exact=False).wait_for()
        (PRIVATE / "bundled.png").write_bytes(await lab.capture())
        await lab.command("pause", "on")
        await lab.command("motion", "sit_crossed")
        await lab.command("step", 8)
        for outfit, angle in [("day", 90), ("pajamas", 135), ("pajamas_hooded", -90)]:
            await lab.command("outfit", outfit)
            frame = (await lab.command("angle", angle))["frame"]
            assert frame["current"] == "sit_crossed" and frame["outfit"] == outfit
            (PRIVATE / f"bundled-crossed-{outfit}.png").write_bytes(await lab.capture())
        await lab.command("angle", 0)
        await lab.command("speech", "thanks")
        speaking = (await lab.command("step", 0.8))["frame"]
        assert speaking["gesture"]["kind"] == "heart" and speaking["face"]["Speak"] > 0
        await lab.command("speech", "stop")
        assert not (await lab.command("step", 1))["frame"].get("gesture")
        await page.wait_for_load_state("networkidle")
        profile["entry_filename"] = "Alexia.model3.json"
        profile["cubism_version"] = 3
        await page.reload()
        await lab.ready()
        assert len(requested) == 2
        await page.get_by_role("button", name="Live2D", exact=True).click()
        await page.wait_for_selector("#stage canvas")
        await page.wait_for_load_state("networkidle")
        await page.reload()
        await page.wait_for_selector("#stage canvas")
        await page.wait_for_load_state("networkidle")
        assert not (await lab.status())["ready"] and len(requested) == 2
        await page.get_by_role("button", name="3D", exact=True).click()
        await lab.ready()
        assert len(requested) == 3 and not lab.errors, lab.errors
        print("Bundled default, model license, optional Live2D, reload and return to 3D passed")
    finally:
        if lab.errors:
            print(lab.errors[:3])
        server.should_exit = True
        try:
            await asyncio.wait_for(lab.close(), timeout=12)
        finally:
            try:
                await asyncio.wait_for(task, timeout=12)
            finally:
                sock.close()


if __name__ == "__main__":
    asyncio.run(run())
