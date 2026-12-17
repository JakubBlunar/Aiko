"""Check speech, tiredness and reading on the local motion lab's synthetic clock."""

import asyncio
import subprocess
import sys
from contextlib import contextmanager

from inspector import PRIVATE, Lab


@contextmanager
def recording(enabled):
    if not enabled:
        yield None
        return
    with subprocess.Popen([
        "ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "24",
        "-vcodec", "png", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "16", "-movflags", "+faststart", str(PRIVATE / "Aiko-activities.mp4"),
    ], stdin=subprocess.PIPE) as encoder:
        try:
            yield encoder.stdin
        finally:
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Could not encode the activity preview")


async def run(film=False):
    lab = Lab()
    send = lab.command
    PRIVATE.mkdir(parents=True, exist_ok=True)
    try:
        await lab.open()
        await lab.page.set_viewport_size(dict(width=1488, height=1400))
        await send("pause", "on")

        async def picture():
            return await lab.page.screenshot(clip=dict(x=138, y=32, width=864, height=936))

        async def advance(seconds, name="", angle=0):
            count = round(seconds * 24) if output else 1
            start = (await lab.status())["angle"]
            for index in range(count):
                if angle != start:
                    t = (index + 1) / count
                    await lab.page.evaluate(
                        'a=>animationLab.command("angle", a)', start + (angle-start)*t*t*(3-2*t)
                    )
                frame = (await send("step", seconds / count))["frame"]
                if output:
                    output.write(await picture())
            if name:
                (PRIVATE / ("activity-" + name + ".png")).write_bytes(await picture())
            return frame

        with recording(film) as output:
            await send("reaction", "amused")
            await send("step", 0.04)
            assert (await advance(1, "grin"))["face"]["Grin"] > 0.5
            await send("state", "talk")
            f = await advance(1.75, "speech")
            assert f["face"]["Speak"] > 0 and not f["face"]["Grin"]
            await send("state", "awake")
            assert not (await advance(0.5, "quiet"))["face"]["Grin"]
            assert (await advance(0.875))["face"]["Grin"] > 0.5
            await send("reaction", "neutral")
            await send("state", "tired")
            # Start the quiet interval and skip the wait for the first spontaneous rub.
            await send("step", 0.125)
            await send("step", 3.5)
            f = await advance(1.75, "rub")
            assert min(f["rub"]) > 0.98 and min(f["blink"]) > 0.98
            assert "wave" not in f["available"]
            await advance(1.0, "rub-side", 32)
            f = await advance(1.75)
            assert max(f["rub"]) == 0 and "hold_book" in f["available"]
            await send("state", "awake")
            await send("motion", "sit")
            await send("step", 3)
            await send("state", "reading")
            f = await advance(1.5, "book")
            assert f["book"] == 1 and f["pageFocus"] > 0.9 and "wave" not in f["available"]
            end = await advance(1.5, "line")
            back = await advance(0.75, "return")
            assert end["eyes"][0] < f["eyes"][0] and back["eyes"][0] > end["eyes"][0]
            assert back["eyes"][1] < f["eyes"][1]
            await advance(2.5, "book-side", 58)
            await advance(2.5)
            await send("state", "awake")
            await advance(1)
            await send("motion", "sit_crossed")
            await send("step", 8)
            await send("outfit", "pajamas")
            await send("motion", "hold_book")
            assert (await advance(1.75, "crossed"))["book"] == 1
            await send("state", "listening")
            f = await advance(1, "glance")
            assert f["book"] == 1 and f["pageFocus"] < 0.05
            await send("state", "awake")
            await advance(1.5)
            assert not lab.errors, lab.errors
            print("Speech buffer, tired rub, book grip, line sweep and glance passed")
    finally:
        await lab.close()


if __name__ == "__main__":
    asyncio.run(run("--film" in sys.argv))
