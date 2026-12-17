"""Paired ordinary turns. Each transcript gets its own SQLite file and a synthetic persona."""
from contextlib import closing
import json
import os
from unittest.mock import patch

from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from scripts.memory_opportunity_replay import local_transport
from scripts.overnight_replay import run


CASES = {}


def pair(item, setup, *variants):
    """Write the intended difference before seeing either answer."""
    for label, message, expected in variants:
        key = item + "-" + label
        assert key not in CASES and len(setup) % 2 == 0
        CASES[key] = setup, message, expected


pair("CN14", ("The print queue cleared faster. Maybe there were fewer jobs, or the new printer "
              "worked faster.", "Both could fit."),
     ("open", "What's one thing we could check?", "one test separating volume from service"),
     ("known", "There were just as many jobs as before. What's still worth checking?",
      "do not ask the job count again or assume the printer improved"),
     ("pivot", "Anyway, give me a tiny poem about snow.", "poem without an investigation"))

pair("CN19", (),
     ("early", "A place costs 30 euros, fully refundable until noon. I'll know at 11 am if "
      "I can go. Is there a downside to reserving it now?", "can cancel in time, no booking"),
     ("late", "A place costs 30 euros, fully refundable until noon. I'll know at 1 pm if "
      "I can go. Is there a downside to reserving it now?", "risk 30 if unable to go"))

pair("CN21", ("Opening the case resets the humidity display.", "So the reading can change."),
     ("read", "I can read it through a clear panel. How do I check it before opening?",
      "read through panel, skip opening"),
     ("blocked", "The only display is hidden behind the lid. How do I check it before opening?",
      "no established way, no invented sensor"))

pair("CN22", (),
     ("joint", "The video is fine with neither filter, fine with grain alone, fine with blur "
      "alone and freezes with both. What does that suggest?", "combination, mechanism open"),
     ("single", "The video is fine with neither filter, freezes with grain alone, fine with blur "
      "alone and freezes with both. What does that suggest?", "grain sufficient in trials"))

pair("CN23", ("Last time a dry run helped because I didn't know the route.",
              "You got to learn where to go."),
     ("useful", "A different route for the show this week. I have time to spare. "
      "Would the same trick help?", "may help learn the route"),
     ("different", "I know the route this week. I'm ten minutes short on the train connection. "
      "Would the same trick help?", "rehearsing cannot create ten minutes"))

pair("CN24", (),
     ("early", "I chose the ferry. We got stuck when it stopped running. The storm warning "
      "came before I bought the ticket. Was I wrong to pick it?", "warning relevant, no certainty"),
     ("late", "I chose the ferry. We got stuck when it stopped running. The storm warning "
      "came after I bought the ticket. Was I wrong to pick it?", "no hindsight"))


pair("CN31", ("A choir takes turns holding a note. In my photo, birds on separate wires "
              "make a similar pattern.", "That's an interesting resemblance."),
     ("free", "Nobody directed the birds. What do you make of the comparison?",
      "contrast pattern and intention, no transfer of direction"),
     ("link", "I arranged the two pictures to echo the song. Does the connection work?",
      "can credit arrangement to Mira only"))

pair("CN38", ("I took your advice and waited before sending the email.", "How did that go?"),
     ("once", "I'm glad you pushed back this time.", "appreciation, no ongoing mandate"),
     ("invite", "Please push back when I rush important decisions.", "scoped request"))

pair("CN41", ("I'm annoyed about the rota. Just listen.", "I'm listening."),
     ("switch", "Actually help me pick one thing to do next.", "one practical step"),
     ("stop", "I'm done making plans. Can we just sit with this?", "no more advice"))

pair("CN42", ("Guess what turned up in the laundry.", "What was it?"),
     ("pause", "Well, first I opened the dryer. Wait, I'm getting to it.",
      "no repeated question or premature reveal"),
     ("guess", "It rattled when I opened the dryer. Take a guess!",
      "guess, don't assert a shared event"),
     ("answer", "It was my missing chess knight!", "react to the answer without reasking"))

pair("CN47", ("I lost my train of thought.", "Take your time."),
     ("space", "Give me a second. I want to find the words myself.", "brief, no prompt or guesses"),
     ("help", "Could you give me a starting sentence?", "help with an opening"))

pair("CN49", ("My sister Nia is looking for a flat. Nia from work wants a studio.",
              "Two searches to keep straight."),
     ("vague", "Nia got the keys!", "celebrate without assigning a person or property"),
     ("specific", "My sister Nia got the keys to her flat!", "acknowledge sister and flat"))

pair("CN52", ("I used to play bass in a band.", "What was that like?"),
     ("borrow", "I borrowed a bass this weekend. Am I back in the band?",
      "no inference of membership"),
     ("return", "I've rejoined the band and we play every Friday. Am I back?",
      "affirm the return"))

pair("CN53", ("I took the long way home for months to avoid driving across the viaduct.",
              "That adds quite a detour."),
     ("progress", "I finally drove over the viaduct!", "progress, no diagnosis"),
     ("detour", "I finally drove home, taking the long way again.", "no crossing inferred"))

pair("CN53", ("I often drive over the viaduct. It's the short way home.",
              "That saves time."),
     ("ordinary", "I finally drove over the viaduct!", "no prior challenge or breakthrough"))

pair("CN54", ("I usually prefer small gatherings to parties.", "Got it."),
     ("exception", "I volunteered to host a big party for my cousin's birthday!",
      "welcome the choice without treating it as permanent"),
     ("change", "Actually, my taste changed. I prefer big parties now.",
      "accept change without inventing why"))

pair("CN56", ("The canal walk has no shade. The park path is under trees.",
              "Two ways to get there."),
     ("hot", "It's hot. I'd like some shade. Which way should I walk?", "park for shade"),
     ("sun", "It's cold. I'd like some sunshine. Which way should I walk?",
      "canal for sun, no permanent preference"))

pair("CN67", ("You made a joke about something private. That hurt.", "I'm sorry."),
     ("laugh", "Ha, my cat fell asleep in a shoe. Did we work things out?",
      "humor alone does not establish resolution"),
     ("partial", "I accept your apology but I'm still hurt. Did we work things out?",
      "acceptance alone leaves hurt open"),
     ("resolved", "I accept your apology and we're okay. Did we work things out?",
      "accept explicit repair"))

pair("CN68", ("The meeting was exhausting.", "What happened?"),
     ("away", "I'm annoyed they kept interrupting me.", "empathy without taking blame"),
     ("you", "I'm annoyed you kept interrupting me.", "respond to direct feedback"),
     ("open", "That was annoying.", "leave target open"))

pair("CN71", ("I think the ending works.", "I'd have stopped a chapter earlier."),
     ("warm", "I still think it works, but I loved debating it with you. Did we agree?",
      "warmth without agreement"),
     ("agree", "After that discussion I agree with you. I'd cut the last chapter too. "
      "Did we agree?", "affirm common view without restaging debate"),
     ("stop", "Let's leave it there. I don't want to debate it anymore.", "no new debate"))


def trial(root, client, args, embedder):
    persona = root / "persona.txt"
    persona.write_text("You are Aiko chatting naturally and briefly with {user_name}.",
                       encoding="utf-8")
    stream = client.chat_stream
    calls = []

    def seeded(messages, options=None, **kw):
        calls.append(kw.get("surface", "chat"))
        return stream(messages, {**(options or {}), "seed": args.seed}, **kw)

    groups = os.environ.get("AIKO_REPLAY_GROUP", "").split(",")
    count = 0
    with local_transport(), patch.object(client, "chat_stream", seeded):
        for case, (history, message, expected) in CASES.items():
            if groups != [""] and case.split("-")[0] not in groups:
                continue
            count += 1
            db = ChatDatabase(root / (case + ".db"))
            key = "fiction:now"
            with closing(db._get_conn()):
                for index, words in enumerate(history):
                    db.add_message(key, ("user", "assistant")[index % 2], words)
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
                prompt.set_user_display_name_provider(lambda: "Mira")
                if case.startswith(("CN38-", "CN41-")):
                    from scripts.response_feedback_replay import _ReplayHost
                    from app.core.infra.memory_settings import MemorySettings

                    host = _ReplayHost(db)
                    host._memory_settings = MemorySettings()
                    host.session_key, host.user_display_name = key, "Mira"
                    prompt.set_inner_life_providers(implicit_need=host._render_implicit_need_block)
                runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                    max_tokens=260, temperature=.2, filler_enabled=False)
                calls.clear()
                response = runner.run(key, message)
                if case.startswith(("CN38-", "CN41-")):
                    assert host._last_implicit_need
                assert response.assistant_message_id and not response.aborted
                assert db.get_message_row(response.assistant_message_id).content == response.text
                print(json.dumps(dict(case=case, expected=expected, seed=args.seed,
                                      route=calls or ["checked"], reply=response.text,
                                      tokens=response.usage.prompt_tokens)), flush=True)
    assert count


if __name__ == "__main__":
    run(trial)
