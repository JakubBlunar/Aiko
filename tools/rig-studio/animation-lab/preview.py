import asyncio
from inspector import Lab, PRIVATE


async def run():
    lab = Lab()
    PRIVATE.mkdir(exist_ok=True)

    async def photo(name):
        (PRIVATE / (name + ".png")).write_bytes(await lab.capture())

    try:
        await lab.open()
        print(await lab.status())
        await photo("standing")
        await lab.command("pause", "on")
        for cmd, arg, t, name in [
            ("motion", "wave", 2, "wave"),
            ("motion", "sit", 2.4, "seat"),
            ("motion", "rest_chin", 1, "chin"),
            ("angle", 56, 0.25, "chin-side"),
            ("motion", "sit_crossed", 3.3, "crossed"),
            ("angle", 0, 0, "front"),
            ("renderer", "2d", 0, "live"),
            ("renderer", "3d", 0, "back"),
        ]:
            await lab.command(cmd, arg)
            await lab.command("step", t)
            await photo(name)
        print("PASS")
    finally:
        print(lab.errors[:6])
        await lab.close()


asyncio.run(run())
