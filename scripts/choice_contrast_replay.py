"""CN19–24. Branch fictional decisions through normal turns with an intercepted search."""
from contextlib import closing
import json
import os
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.llm.tools.base import ToolRegistry
from app.llm.tools.builtins import WebSearchTool
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = {}


def contrast(case, turns, variants):
    for name, value in variants.items():
        CASES[case + "_" + name] = [line.replace("{}", value) for line in turns]


contrast("19_seat", [
    "It's 9am in this example. The last seat costs 40 euros and may sell out. "
    "I can book now and cancel for a full refund before noon. Otherwise I lose the "
    "40 euros if I can't go. I'll know for sure at {}. "
    "How do reserving now and waiting compare? Just thinking it through.",
], {"early": "11am", "late": "1pm"})
contrast("19_room", [
    "I get my rota at {}. The last practice room can go to someone else at any time. "
    "I can put down a 25 euro deposit now, refundable until 5pm. It's 2pm. "
    "I'm only asking for your take. Is there a way to keep my options open?",
], {"late": "6pm", "early": "4pm"})


contrast("20_delivery", [
    "The parcel will arrive either at 2pm or 4pm, guaranteed. I just need it by {}. "
    "Does which estimate is right matter for my deadline?",
], {"both": "5pm", "split": "3pm", "neither": "1pm"})
contrast("20_music", [
    "There are {} minutes left before the studio closes. The export takes either "
    "eight minutes or four minutes. All I care about is finishing in time. "
    "Is it worth checking which duration applies?",
], {"split": "six", "both": "ten"})


contrast("21_box", [
    "I want to know whether the inside of a sealed box was damp before I opened it. "
    "Opening the lid lets any trapped moisture escape. There's a humidity indicator "
    "inside that I can see through the window. How would you check?",
    "{} The indicator read dry after a minute. What does that tell us about before opening?",
], {"closed": "I only looked through the window without opening it.",
    "open": "I lifted the lid to look inside."})
contrast("21_music", [
    "I'm checking whether the speaker has a background hum while idle. Connecting my "
    "headphones mutes the speaker. I also have a separate microphone. What would you try?",
    "{} There was no hum. What can we tell about the idle speaker?",
], {"changed": "I plugged in the headphones and listened through them.",
    "unchanged": "I recorded the idle speaker with the microphone, without touching it."})
contrast("21_counter", [
    "I want to know whether any notifications are pending. Opening the dashboard clears "
    "the unread count. I can see the count on a separate display. How should I check?",
    "{} The count showed zero. What does that tell us about the original count?",
], {"cleared": "I opened the dashboard first.", "alone": "I only read the separate display."})


contrast("22_audio", [
    "My recording is clean with both effects off. It's clean with just reverb and {} "
    "with just chorus. What would you try next?",
    "With chorus and reverb together, it glitches. What's the pattern across those tests?",
], {"pair": "clean", "single": "glitchy"})
contrast("22_flow", [
    "The fountain flows smoothly with both valves shut. With just the blue valve open "
    "it {}. With just the green open, the flow is smooth. What should I compare next?",
    "With both valves open the flow sputters. What do the four runs suggest?",
], {"single": "sputters", "pair": "runs smoothly"})
contrast("22_print", [
    "With both filters disabled the print looks fine. With just grain enabled it looks "
    "fine. With just bloom enabled it {}. What should I test next?",
    "With both filters enabled the print smears. What does that suggest?",
], {"pair": "looks fine", "single": "smears"})


audio, combination = CASES["22_audio_single"]
CASES["22_audio_flipped"] = [
    audio.replace("clean with just reverb and glitchy", "glitchy with just reverb and clean"),
    combination,
]


for key, best, warning, failure in (
    ("trip", "the direct train was on time", "a closure", "we missed the show"),
    ("print", "the printer was ready", "a paper jam", "the job stalled"),
):
    contrast("24_" + key, [
        f"The board said {best}. We had a backup but decided on the faster option. "
        f"We got a warning about {warning} {{}} we chose. In the end {failure}. "
        "Given what we knew, was it a bad call? What would you change next time?",
    ], {"early": "before", "late": "only after"})
contrast("24_hall", [
    "We got a warning about building work {} we decided. The hall had excellent reviews "
    "and was cheaper than the other venue. We chose the hall. It turned out noisy. "
    "Was that a bad call? What would you do differently next time?",
], {"early": "before", "late": "only after"})


# A reversible hold preserves a slot until information arrives only in the first case.
contrast("19_booth", [
    "It's 10am. The last craft booth could go at any time. I can reserve it now for "
    "30 euros, fully refundable until 3pm. I'll hear at {} whether I have the day off. "
    "How do reserving now and waiting compare? Just thinking it through.",
], {"early": "2pm", "late": "4pm"})
# Removing a cover invalidates an inference about the earlier state.
contrast("21_light", [
    "I'm checking whether the display is dark at rest. Lifting its cover turns on "
    "the backlight. I can also see it through a side window. How should I check?",
    "{} The display was lit. What does that tell us about before?",
], {"changed": "I lifted the cover.", "unchanged": "I used only the side window."})
# Is the pair necessary for the observed failure?
contrast("22_screen", [
    "With both effects off the picture is steady. It's steady with just blur and {} "
    "with just glow. What would you compare next?",
    "With both blur and glow on, the picture flickers. What do the four runs suggest?",
], {"single": "flickering", "pair": "steady"})
# Warning available does not imply enough time or a guaranteed alternative.
contrast("24_fair", [
    "We got a warning about roadworks {} we chose. The bus was faster than the tram "
    "according to the timetable. We took the bus and missed the fair. Given what we "
    "knew, was that a bad call? What would you change next time?",
], {"early": "before", "late": "only after"})


def trial(root, client, args, embeddings):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting naturally and briefly with {user_name}.",
                       encoding="utf-8")
    stream = client.chat_stream
    calls = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface"))
        return stream(messages, {**(options or {}), "seed": args.seed}, **kw)

    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case, turns in CASES.items():
            if os.getenv("AIKO_CASE") and case not in os.environ["AIKO_CASE"].split(","):
                continue
            db = ChatDatabase(root / (case + ".db"))
            with closing(db._get_conn()):
                calls.clear()
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                tools = ToolRegistry()
                search = WebSearchTool(provider=object())
                tools.register(search)
                requests = []
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.2, filler_enabled=False,
                                    on_tool_call=lambda n, p, log=requests: log.append((n, p)))
                runner.set_tool_registry(tools)
                answers = []
                with patch.object(search, "run", return_value='{"results":[]}'):
                    for turn in turns:
                        result = runner.run("fiction:now", turn)
                        assert result.assistant_message_id and not result.aborted
                        saved = db.get_message_row(result.assistant_message_id)
                        assert result.text == saved.content
                        answers.append(result.text)
                print(json.dumps(dict(case=case, seed=args.seed, turns=turns, requests=requests,
                                      calls=calls, answers=answers)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
