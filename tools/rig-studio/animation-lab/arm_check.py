"""Review standing arms, clothing clearance and both hand-on-hip poses."""

import asyncio

from inspector import Lab, PRIVATE


async def run():
    lab = Lab()
    send = lab.command
    PRIVATE.mkdir(exist_ok=True)
    try:
        await lab.open()

        async def photo(name, *angles):
            for angle in (0, *angles):
                await send("angle", angle)
                (PRIVATE / f"arm-{name}-{angle}.png").write_bytes(await lab.capture())
            await send("angle", 0)

        await send("reset")
        await send("pause", "on")
        await photo("rest", 65, 150)
        for t in (8, 5.6):
            f = (await send("step", t))["frame"]
        assert 0.25 < f["handOnHip"] < 0.85, f["handOnHip"]
        await photo("lift")
        f = (await send("step", 1.3))["frame"]
        assert f["handOnHip"] == 1
        await photo("hip", 55, 130, 90)
        stage = await lab.page.locator("#stage").bounding_box()
        await lab.page.mouse.move(stage["x"] + stage["width"] * 0.95, stage["height"] * 0.31)
        f = (await send("step", 1.5))["frame"]
        assert f["handOnHip"] == 1 and f["head"][2] > 7
        await photo("look")
        await lab.page.mouse.move(stage["x"] + stage["width"] * 0.5, stage["height"] * 0.36)
        await send("step", 1.5)
        await send("outfit", "pajamas")
        await photo("night", 65)
        await send("step", 4)
        await photo("night-rest")
        await send("outfit", "day")
        for t in (10, 10, 10, 3):
            f = (await send("step", t))["frame"]
        assert f["handOnHip"] == -1
        await photo("other", -65)
        await send("motion", "wave")
        f = (await send("step", 1.8))["frame"]
        assert f["waveBlend"] == 1 and not f["handOnHip"]
        await photo("wave")
        assert not lab.errors, lab.errors
        print("Relaxed arms, both hand rests, pajamas and interruption passed")
    finally:
        await lab.close()


if __name__ == "__main__":
    asyncio.run(run())
