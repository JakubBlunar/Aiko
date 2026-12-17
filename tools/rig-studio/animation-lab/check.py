"""Exercise the actual store, canvas, and settings on a disposable Chrome origin."""

import asyncio

from PIL import Image, ImageChops

from inspector import Lab, ORIGIN, PRIVATE


async def run():
    lab = Lab()
    send = lab.command
    PRIVATE.mkdir(exist_ok=True)

    async def photo(name):
        (PRIVATE / (name + ".png")).write_bytes(await lab.capture())

    try:
        await lab.open()
        page = lab.page
        # Some drivers decline MSAA even when explicitly requested. Compare with
        # a tiny reference canvas on those browsers instead of requiring 4x.
        samples = await page.locator("#stage canvas").evaluate("""canvas => {
            const gl = canvas.getContext("webgl2");
            const attrs = gl.getContextAttributes();
            if (!attrs.alpha || !attrs.premultipliedAlpha)
                throw Error("Expected premultiplied 3D canvas edges");
            const count = gl.getParameter(gl.SAMPLES);
            if (!count) {
                const probe = document.createElement("canvas").getContext(
                    "webgl2", {antialias: true}
                );
                if (probe?.getParameter(probe.SAMPLES))
                    throw Error("Available MSAA missing from the 3D canvas");
                probe?.getExtension("WEBGL_lose_context")?.loseContext();
            }
            return count;
        }""")
        print("3D canvas samples per pixel", samples)
        options = await page.evaluate("animationLab.options")
        assert (await lab.status())["available"] == [
            "wave", "rub_eyes", "hold_book", "stretch", "sip_tea", "giggle", "sit", "sit_crossed",
            "bashful", "skeptical", "pout", "beam", "awestruck", "smirk", "relieved",
            "playful_wink", "side_eye", "oops", "all_ears", "sympathy",
            "aha", "little_shrug", "cheer_on",
            "grateful", "gentle_no", "peace_sign", "pinky_promise",
        ]
        await send("pause", "on")
        await photo("casual")
        await page.get_by_role("slider", name="Arousal").fill("0.95")
        await send("valence", 0.85)
        await send("reaction", "excited")
        happy = await send("step", 1.2)
        assert happy["mood"]["arousal"] == 0.95 and happy["mood"]["valence"] == 0.85
        assert max(ear["bend"] for ear in happy["frame"]["ears"]) < -10
        assert len(happy["frame"]["tail"]) == 6
        await send("valence", -0.85)
        await send("reaction", "frustrated")
        tense = (await send("step", 1.2))["frame"]
        assert min(ear["bend"] for ear in tense["ears"]) > 7
        await send("overlay", "tail_wag_fast")
        await send("step", 0.6)
        await send("overlay", "tail_flick")
        assert "tail_wag_fast" not in (await lab.status())["frame"]["active"]
        await send("reduced", "on")
        assert not any(any(offset) for offset in (await send("step", 0.4))["frame"]["tail"])
        await send("reset")
        await send("pause", "on")
        await send("step", 0.01)
        assert (await send("step", 9))["frame"]["moment"]["name"] == "slow_blink"
        await send("state", "stretching")
        f = (await send("step", 2))["frame"]
        assert f["arm"] == "stretch" and min(f["stretch"]) == 1
        await photo("stretch")
        assert not (await send("step", 6))["frame"].get("arm")
        await send("state", "making_tea")
        sip = (await send("step", 4))["frame"]
        assert sip["interaction"]["tip"] == 1 and "wave" not in sip["available"]
        await photo("tea")
        await send("state", "listening")
        assert (await send("step", 0.22))["frame"]["interaction"]["perk"][0] > 0.9
        assert not (await send("step", 1))["frame"]["interaction"]["cup"]
        await send("state", "awake")
        await send("reaction", "amused")
        await send("step", 0.8)
        assert (await send("step", 1))["frame"]["interaction"]["giggle"] == 1
        await photo("giggle")
        for habit in ("brush_hair", "hold_wrist", "tiptoe_peek", "rub_shoulder"):
            await send("reset")
            await send("pause", "on")
            await send("step", 1)
            await send("idle", habit)
            f = (await send("step", 2))["frame"]
            assert f["moment"]["name"] == habit and f["current"] == "stand"
            assert not f["handOnHip"]
            await photo(habit)
            await send("state", "talk")
            f = (await send("step", 1.5))["frame"]
            assert f["face"]["Speak"] > 0 and not f["moment"].get("upright")
        print("Standing idle previews and speech interruptions passed")
        for seat in ("sit", "sit_crossed"):
            await send("reset")
            await send("pause", "on")
            await send("motion", seat)
            await send("step", 7)
            for habit in ("check_nails", "lap_rhythm", "settle_in", "cheek_rest"):
                assert (await lab.status())["frame"]["moment"]["canPreview"]
                await send("idle", habit)
                f = (await send("step", 1 if habit == "lap_rhythm" else 2.6))["frame"]
                assert f["moment"]["name"] == habit and f["current"] == seat
                await photo(f"{seat}-{habit}")
                if habit == "cheek_rest":
                    await send("state", "talk")
                    f = (await send("step", 1.2))["frame"]
                    assert f["face"]["Speak"] > 0 and not f["moment"].get("lap")
                else:
                    await send("step", 4)
        print("Seated idle previews and speech interruptions passed")
        await send("reset")
        await send("pause", "on")
        await send("state", "listening")
        assert (await send("step", 1))["frame"]["turn"]["tilt"] == 0
        await send("state", "hearing")
        assert (await send("step", 1.1))["frame"]["turn"]["tilt"] > 5
        await send("state", "pause_in_speech")
        await send("step", 0.22)
        assert (await send("step", 0.32))["frame"]["turn"]["pitch"] > 1
        await send("backchannel", "concern")
        assert (await send("step", 0.62))["frame"]["turn"]["brow"] < -0.8
        await send("state", "thinking")
        assert (await send("step", 0.75))["frame"]["eyes"][0] > 0.4
        assert (await send("step", 1.6))["frame"]["turn"]["ponder"] == 1
        await photo("ponder")
        await send("state", "talk")
        answer = (await send("step", 0.4))["frame"]
        assert 0.45 < answer["turn"]["ponder"] < 0.55 and answer["face"]["Speak"] > 0
        assert (await send("step", 0.48))["frame"]["turn"]["ponder"] == 0
        await send("reset")
        await send("pause", "on")
        await page.get_by_role("button", name="Face close-up").click()
        assert (await lab.status())["camera"] == "portrait"
        for value in (
            "bashful", "skeptical", "pout", "beam", "awestruck", "smirk", "relieved",
            "playful_wink", "side_eye", "oops", "all_ears", "sympathy",
            "aha", "little_shrug", "cheer_on",
            "grateful", "gentle_no", "peace_sign", "pinky_promise",
        ):
            assert value in options["motion"]
            await send("motion", value)
            f = (await send("step", 0.9))["frame"]
            assert f["expression"] == value and f["facial"]["weight"] == 1
            if value == "beam":
                assert min(f["blink"]) == 1 and f["face"]["Arc"] == 1
            if value == "awestruck":
                assert f["face"]["Speak"] > 0.4 and f["face"]["Stars"] > 0.4
            if value == "playful_wink":
                assert f["blink"] == [1, 0]
            if value in (
                "aha", "little_shrug", "cheer_on",
                "grateful", "gentle_no", "peace_sign", "pinky_promise",
            ):
                assert f["handAccent"] > 0.95
            await photo("face-" + value)
            assert not (await send("step", 3))["frame"].get("facial")
        assert (await send("reset"))["camera"] == "full"
        await send("pause", "on")
        for value in options["expression"][1:]:
            await send("expression", value)
            f = (await send("step", 0.6))["frame"]
            assert f["expression"] != "neutral", value
            if value in ("zs1", "yf", "xxy"):
                await photo(value)
        await send("expression", "neutral")
        await send("step", 1)
        for value in options["overlay"]:
            await send("overlay", value)
            assert value in (await send("step", 0.22))["frame"]["active"], value
            assert value not in (await send("step", 1.7))["frame"]["active"], value
        for value in options["reaction"]:
            await send("reaction", value)
            f = (await send("step", 0.8))["frame"]
            assert f and f["expression"], value
            if value == "excited":
                await photo(value)
        await send("reaction", "amused")
        await send("state", "talk")
        f = (await send("step", 0.1))["frame"]
        assert f["face"]["Speak"] > 0 and not f["face"]["Grin"]
        await send("state", "sleep")
        f = (await send("step", 2))["frame"]
        assert not f["available"] and min(f["blink"]) > 0.95
        await send("state", "awake")
        await send("reaction", "neutral")
        for name in ("nod", "shake", "bow", "dh"):
            assert (await send("motion", name))["frame"]["motion"] == name
        await send("motion", "wave")
        await send("step", 2)
        await photo("wave")
        await send("step", 4)
        for name in ("sit", "sit_crossed", "stand", "sit_crossed", "sit", "stand"):
            await send("motion", name)
            f = (await send("step", 0.8))["frame"]
            assert f["route"] and "wave" not in f["available"]
            f = (await send("step", 6))["frame"]
            assert not f["route"] and f["current"] == name
            await photo(name)
        await send("motion", "sit")
        await send("step", 3)
        await send("motion", "rest_chin")
        f = (await send("step", 1.6))["frame"]
        assert f["chin"] > 0.98
        await photo("chin")
        await send("angle", 60)
        await photo("chin-side")
        await send("state", "reading")
        f = (await send("step", 1))["frame"]
        assert not f["arm"] and "wave" not in f["available"]
        await send("angle", 0)
        frozen = (await lab.status())["frame"]
        await photo("casual-before")
        await send("outfit", "pajamas")
        await photo("reading")
        await send("outfit", "pajamas_hooded")
        await photo("hooded")
        await send("outfit", "day")
        await photo("casual-again")
        assert (await lab.status())["frame"] == frozen
        # Even with no wardrobe change, repeated MSAA resolves can vary at
        # isolated edges. Beyond normal dithering allow less than one pixel
        # of total contrast and no individual change at the outfit threshold.
        with (
            Image.open(PRIVATE / "casual-before.png") as original,
            Image.open(PRIVATE / "casual-again.png") as restored,
        ):
            delta = ImageChops.difference(original.convert("RGB"), restored.convert("RGB"))
            r, g, b = delta.split()
            worst = ImageChops.lighter(r, ImageChops.lighter(g, b))
            excess = sum((i - 3) * n for i, n in enumerate(worst.histogram()) if i > 3)
            assert worst.getextrema()[1] < 40
            assert excess < (255 if samples else 1), excess
            for variant in ("reading", "hooded"):
                with Image.open(PRIVATE / (variant + ".png")) as changed:
                    diff = ImageChops.difference(original.convert("RGB"), changed.convert("RGB"))
                    assert sum(diff.convert("L").histogram()[40:]) > 1000, variant
        await send("reset")
        await send("pause", "on")
        await send("touch", "wave")
        await send("step", 1.8)
        await send("reaction", "cheerful")
        await send("step", 0.25)
        await page.screenshot(path=PRIVATE / "lab.png")
        await send("covered", "on")
        assert not (await lab.status())["available"]
        await send("overlay", "blush")
        await send("covered", "off")
        assert not (await lab.status())["frame"]["active"]
        assert not (await lab.status())["frame"]["arm"]
        await send("motion", "sit")
        await send("step", 3)
        await send("state", "talk")
        await send("motion", "nod")
        await send("overlay", "wink_left")
        f = (await send("step", 0.2))["frame"]
        assert f["motion"] == "nod" and f["blink"][0] > 0.9 and f["face"]["Speak"] > 0
        await send("motion", "sit_crossed")
        assert (await send("step", 0.2))["frame"]["route"]
        assert not (await send("renderer", "2d"))["available"]
        await photo("live")
        f = (await send("renderer", "3d"))["frame"]
        assert f["face"]["Speak"] > 0 and not f["active"] and not f["motion"]
        assert f["expression"] == "grin"
        await send("pause", "off")
        await send("reset")
        assert await page.locator("#stage canvas").count() == 1
        await page.set_viewport_size({"width": 390, "height": 844})
        await send("state", "listening")
        await page.screenshot(path=PRIVATE / "mobile.png")
        assert not lab.errors, lab.errors
        print("Both renderers, 19 native reactions, legacy effects and all routes passed")
        await page.goto(ORIGIN + "/?settings")
        await page.wait_for_function("!!window.animationLab")
        await send("covered", "on")
        await page.locator("input[type=file]").set_input_files(
            PRIVATE.parent / "aiko-flow" / "preview.json"
        )
        await lab.ready()
        assert not (await lab.status())["available"]
        await send("covered", "off")
        await lab.ready()
        await page.reload()
        await lab.ready()
        await page.emulate_media(reduced_motion="reduce")
        await page.wait_for_function("animationLab.status().reduced")
        await page.get_by_label("Pose").select_option("sit")
        await page.wait_for_function("animationLab.status().frame.current === 'sit'")
        await send("state", "talk")
        await page.wait_for_function(
            "animationLab.status().frame.idleFrame === 0 && "
            "animationLab.status().frame.face.Speak > 0.1"
        )
        face = (await lab.status())["frame"]["faceFrame"]
        await page.wait_for_function(f"animationLab.status().frame.faceFrame !== {face}")
        await page.get_by_label("3D motion").select_option("full")
        await page.wait_for_function("!animationLab.status().reduced")
        # Use the actual frame clock, without a mouse move or lab time step.
        for mode in ("talk", "listening", "awake"):
            await send("state", mode)
            start = (await lab.status())["frame"]
            await page.wait_for_function(
                "f => { const a = animationLab.status().frame; "
                "return a.idleFrame !== f.idleFrame && "
                "Math.abs(a.spine[1] - f.spine[1]) > 0.1 }", arg=start, timeout=6000
            )
        await page.reload()
        await lab.ready()
        motion = page.get_by_label("3D motion")
        assert await motion.input_value() == "full" and not (await lab.status())["reduced"]
        await motion.select_option("system")
        await page.wait_for_function("animationLab.status().reduced")
        await page.emulate_media(reduced_motion="no-preference")
        await page.wait_for_function("!animationLab.status().reduced")
        await page.get_by_label("Pose").select_option("sit")
        # A capped mobile canvas can skip several browser animation frames.
        await page.wait_for_function(
            "() => !animationLab.status().available.includes('sit_crossed')", timeout=5000
        )
        assert "sit_crossed" not in (await send("step", 4))["available"]
        assert not lab.errors, lab.errors
        await page.locator("[aria-label='Aiko (3D)'] canvas").evaluate(
            "c=>c.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()"
        )
        await page.wait_for_function("animationLab.status().error.length > 0")
        await page.wait_for_timeout(2000)
        assert not (await lab.status())["available"]
        assert await page.locator("#stage canvas").count() == 1
        await photo("fallback")
        await page.get_by_role("button", name="Retry 3D").click()
        await lab.ready()
        await page.get_by_role("button", name="Live2D", exact=True).click()
        await page.reload()
        await page.wait_for_timeout(1800)
        assert not (await lab.status())["ready"]
        assert len(lab.errors) == 1 and "Falling back" in lab.errors[0], lab.errors
        print("File chooser, IndexedDB restore, context loss, retry and saved Live2D passed")
    finally:
        print("Browser diagnostics", lab.errors[:4])
        await lab.close()


if __name__ == "__main__":
    asyncio.run(run())
