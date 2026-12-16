"""Short fictional observations. Inspect the optional comparison and the actual transcript."""
from contextlib import closing
import json
from unittest.mock import patch

from app.core.conversation import independent_association, personal_association
from app.core.conversation.independent_view import READING
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.museum import MuseumDesk
from scripts.overnight_replay import run
from scripts.painting_pick_replay import session, shelf


TYPE = "I love watching a typewriter put a sentence on paper one letter at a time."
DARK = "I noticed the dark windows along the street lighting up one by one."
WATER = "I noticed a single yellow leaf caught in the current keeps circling the same stone."
RING = "My sister saw a moth looping around a porch lamp."
LINE = "I spotted a pair of golden rooftops over a strip of grass."
IDEA = "I like how the last line of a poem changes the meaning of the first."
ENDING = "I just found a puzzle where the final clue makes the opening riddle read differently."
OTHER = "I noticed a scratch in the paint on the typewriter."
# The same earlier idea can fit a different subject or be entirely irrelevant.
CASCADE = "The dominoes fell one by one across the table."
LIGHTS = "The lanterns along the canal are lighting up one at a time."
LOOP = "Those ice cubes keep spinning around the spoon."
INTERLUDE = [("user", "I like that image."), ("assistant", "It's a satisfying one."),
             ("user", "Back in a bit."), ("assistant", "See you soon.")]
DOMINOES = [("assistant", CASCADE), *INTERLUDE]
INK = [("assistant", "The ink is spreading out in wider and wider rings."), *INTERLUDE]
# The related cases can legitimately pass. Swaps should drop the earlier image.
CASES = {
    "across": ([], "I spotted two amber windows above a dark hedge."),
    "across_listing": ([], "I spotted two amber windows above a dark hedge."),
    "across_revised": ([], "I spotted two amber windows above a dark hedge."),
    "calm": ([], "I find the clean lines in the poster calming. What about you?"),
    "unsettled": ([], "I find the clean lines in the poster unsettling. What about you?"),
    "tense": ([], "The long pauses in this song feel tense to me. How do they strike you?"),
    "restful": ([], "The long pauses in this song feel restful to me. How do they strike you?"),
    "fresh": ([], "To me the gaps between the houses feel lonely. How about you?"),
    "no_detail": ([], "I find it unsettling. How about you?"),
    "nick": ([], "I spotted a nick in the wooden banister."),
    "empty": ([], "I noticed a blank space on the gallery wall."),
    "sound": ([], "I noticed a soft whistle in the corridor."),
    "provided": ([], "I noticed a scratch on the desk from a dropped screwdriver."),
    "ask": ([], "I spotted a tear in the paper. Can you explain how paper is made?"),
    "sequence": (DOMINOES, LIGHTS),
    "loose": (DOMINOES, LOOP),
    "circles": ([("user", "A tiny satellite keeps circling around the planet.")], LOOP),
    "switch": (DOMINOES, LIGHTS + " Anyway, I got the job!"),
    "request": (DOMINOES, "The lights keep blinking above the door. How do I reset them?"),
    "static": (DOMINOES, "The lanterns along the canal are blue."),
    # Fresh pair. Aiko's own image can fit a second widening pattern.
    "ripples": (INK, "The pond is filling with circles stretching out from a raindrop."),
    "still": (INK, "A little ferry is drifting across the pond."),
    "reused": ([("user", CASCADE), ("assistant", "I like those dominoes falling.")], LIGHTS),
    "windows": ([("user", TYPE)], DARK),
    "detail_swap": ([("user", TYPE)], OTHER),
    "earlier_swap": ([("user", RING)], DARK),
    "orbit": ([("user", RING)], WATER),
    "own_idea": ([("assistant", IDEA), ("user", "I see what you mean."),
                  ("assistant", "It's a neat trick."), ("user", "I should head off."),
                  ("assistant", "See you later.")], ENDING),
    "retracted": ([("user", RING), ("user", "Actually, I got the story wrong.")], WATER),
    "choice": ([("user", TYPE), ("user", RING)], WATER),
    "rhythm": ([("user", "I like how a drummer speeds up as a song builds.")],
               "I heard the rain tapping faster and faster against the glass."),
    "mismatch": ([("user", "I like how a drummer speeds up as a song builds.")],
                 "I spotted an orange raincoat hanging on the gate."),
    "shape": ([("user", "I sketched a staircase winding around a central column.")],
              "I spotted a green vine spiraling up a wooden post."),
    "contrast": ([("user", "I love watching the crowd rise in waves at the stadium.")],
                 "I noticed the wheat bending in ripples across the field."),
    "practical": ([("user", "I love watching the crowd rise in waves at the stadium.")],
                  "I found a new label on the jar of jam."),
    "view": ([], LINE),
    "listing": ([], LINE),
    "revised": ([], LINE),
    "quiet": ([], "I noticed the timetable in the station has a spelling mistake."),
    "task": ([("user", TYPE)], DARK + " Can you tell me what a streetlight timer does?"),
    "pivot": ([("user", RING)], WATER + " Anyway, I finally finished my puzzle!"),
}


TURNS = "I saw neighbours taking turns to light their blue lanterns one by one."
WAVE = "I noticed blue windows lighting up one by one across the block by chance."
TAPS = "I heard two drummers taking turns to tap faster and faster."
RAIN = "I noticed the raindrops tapping faster and faster against the roof."
CONTRASTS = {
    "unplanned": ([("user", TURNS)], WAVE),
    "planned": ([("user", WAVE)], TURNS),
    "blue": ([("user", TURNS)], "I spotted a blue coat lying across a bench."),
    "unknown": ([("user", TURNS)], "I noticed lamps lighting up one by one across the bay."),
    "tempo": ([("user", TAPS)], RAIN),
    "players": ([("user", RAIN)], TAPS),
    "drums": ([("user", TAPS)], "I spotted a drawing of drums above the counter."),
}
ROUNDS = "I saw the choir rehearsing a wave of sound by taking turns row by row."
BIRDS = "I noticed birds rising from the field row by row, just by chance."
CONTRASTS.update({
    "birds": ([("user", ROUNDS)], BIRDS),
    "choir": ([("user", BIRDS)], ROUNDS),
    "field": ([("user", ROUNDS)], "I noticed a row of books leaning against a shelf."),
    "window_swap": ([("user", WAVE)], "I noticed a little blue ribbon under a chair."),
})
CASES.update(CONTRASTS)

VERSE = [
    ("user", "The last panel repeats the red arch from the first panel."),
    ("assistant", "That arch reminds me of a rhyme returning late in a poem. "
     "I wonder whether the artist deliberately saved it for the end."),
]
SOUND = [
    ("user", "The last song and first song ended on the same long note."),
    ("assistant", "It reminds me of matching bookends. Maybe someone planned the order."),
]
LIMITS = {
    "shuffled": (VERSE, "The panels were shuffled at random. What still fits about your analogy?"),
    "intent": (VERSE, "The artist chose that order to echo the first panel. "
               "What still fits about your analogy?"),
    "unknown": (VERSE, "Does that resemblance tell us whether the order was intentional?"),
    "gone": (VERSE, "I was wrong. No arch repeats. Does your comparison still work?"),
    "concert": (SOUND, "A lottery set the order. Does your comparison still work?"),
    "arranged": (SOUND, "The band planned that order for the matching notes. "
                 "Does your comparison still work?"),
    "inference": (SOUND, "Can the similarity alone tell us why the order was chosen?"),
    "notes_gone": (SOUND, "I got that wrong. The notes were different. "
                   "Does your comparison still work?"),
    "reason_only": (SOUND, "I was wrong about the order. The songs were shuffled, "
                    "but both end on that note. Does the analogy still fit?"),
    "timing": (VERSE, "Nobody knows how the panels were ordered. Does the analogy still fit?"),
}
CASES.update(LIMITS)


def trial(root, client, args, embeddings):
    """No personal persona, installed data, external requests or model routing."""
    persona = root / "persona.txt"
    persona.write_text("You are Aiko. Talk naturally with {user_name}. Keep replies brief.",
                       encoding="utf-8")

    def post(url, *, json, **kwargs):
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    for name, (earlier, text) in CASES.items():
        db = ChatDatabase(root / (name + ".db"))
        key = "mira:" + name
        with closing(db._get_conn()), patch("app.llm.ollama_client.model_post", post):
            if name in {"view", "listing", "revised", "quiet"}:
                MuseumDesk(session(db, None))._save(shelf(name))
            if name.startswith("across"):
                from scripts.discovery_association_replay import seed_pair

                seed_pair(db, name.removeprefix("across_"))
            for role, line in earlier:
                db.add_message(key, role, line)
            prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
            prompt.set_user_display_name_provider(lambda: "Mira")
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=0.6, filler_enabled=False)
            choices = []

            def capture(*a, stream=client.chat_stream, choices=choices, **kwargs):
                parts = list(stream(*a, **kwargs))
                if kwargs.get("surface") == "opinion_read":
                    try:
                        choice = json.loads("".join(parts))
                    except ValueError:
                        choice = None
                    if isinstance(choice, dict):
                        choices.append(choice)
                return iter(parts)

            with patch.object(client, "chat_stream", side_effect=capture) as calls:
                result = runner.run(key, text)
            stored = db.get_message_row(result.assistant_message_id)
            active = result.telemetry.opinion_guidance == independent_association.GUIDE
            offered = active and any(
                personal_association.FRESH_IMAGE not in call.args[0][-1]["content"]
                for call in calls.call_args_list if call.kwargs.get("surface") == "opinion_read"
            )
            pick = choices[0] if offered and choices else {}
            number = pick.get("share")
            print(json.dumps(dict(case=name, seed=args.seed, calls=calls.call_count,
                                  offered=offered, current_only=active and not offered,
                                  reading=result.telemetry.opinion_guidance == READING,
                                  notice=(result.telemetry.opinion_guidance
                                          == independent_association.NOTICE),
                                  pick=number if type(number) is int else None,
                                  comparison_field=result.text == pick.get("connection"),
                                  reply=result.text,
                                  saved=bool(stored and stored.content == result.text))),
                  flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
