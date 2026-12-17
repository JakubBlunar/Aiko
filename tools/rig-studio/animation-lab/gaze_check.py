"""Compare gaze silhouettes using real window pointer events on the isolated stage."""

import asyncio

from inspector import Lab, PRIVATE


async def run():
    lab = Lab()
    send = lab.command
    PRIVATE.mkdir(exist_ok=True)
    try:
        await lab.open()
        stage = await lab.page.locator("#stage").bounding_box()

        async def point(x, y):
            await lab.page.mouse.move(
                stage["x"] + stage["width"] * x, stage["y"] + stage["height"] * y
            )

        async def save(name):
            (PRIVATE / f"follow-{name}.png").write_bytes(await lab.capture())

        await send("pause", "on")
        for pose in ("stand", "sit", "sit_crossed"):
            if pose != "stand":
                await send("motion", pose)
                await send("step", 4)
            for x, name in [(0.01, "left"), (0.99, "right"), (0.5, "center")]:
                await point(x, 0.36)
                # Same 12-second idle phase at each sample.
                for _ in range(6):
                    f = (await send("step", 2))["frame"]
                assert f["current"] == pose
                expected = 2 * x - 1
                assert abs(f["head"][2] - 10 * expected) < 0.1
                assert abs(f["balance"][0] - (expected if pose == "stand" else 0)) < 0.01
                assert abs(f["spine"][2] - 3.4 * expected * (1 if pose == "stand" else 0.42)) < 0.1
                await save(pose + "-" + name)
            for y, name in [(0.01, "up"), (0.95, "down")]:
                await point(0.5, y)
                f = (await send("step", 2))["frame"]
                assert f["head"][0] * f["spine"][0] > 0
                assert (f["head"][0] > 0) == (name == "down")
                await save(pose + "-" + name)
            if pose == "stand":
                await point(0.97, 0.3)
                await send("motion", "wave")
                f = (await send("step", 2))["frame"]
                assert f["wave"] and f["balance"][0] > 0.85
                await save("wave")
                await send("step", 4)
            print(pose, "pointer sweep passed")
        assert not lab.errors, lab.errors
    finally:
        await lab.close()


if __name__ == "__main__":
    asyncio.run(run())
