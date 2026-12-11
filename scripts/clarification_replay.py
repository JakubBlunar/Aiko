"""Exercise ordinary prompt assembly and visible replies with a local Ollama model."""

import argparse
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.conversation.clarification_reply import is_clarification_question
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import (
    LLM_ROLE_WORKER_DEFAULT,
    find_provider,
    load_settings,
    transport_for_provider,
)
from app.core.memory.memory_store import MemoryStore
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.session_text_utils import sanitize_assistant_text
from app.core.session.turn_runner import TurnRunner
from scripts.episode_recall_replay import seed_episodes, select_episode
from scripts.apartment_initiative_replay import BASE, MODEL, NOW
from scripts.companion_pattern_replay import ReplayModel
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


@dataclass(frozen=True)
class Case:
    request: str
    question: str | None = None
    evidence: str = ""
    history: tuple[tuple[str, str], ...] = ()
    expected_words: tuple[str, ...] = ()
    forbidden_words: tuple[str, ...] = ()
    single_pick: bool = False
    exact: str | None = None
    alternatives: tuple[str, ...] = ()


def cases(episodes, store):
    capital = "What is the capital of Portugal?"
    invitation = capital + " Does it connect to anything I've told you?"
    postcard = (("user", "I keep a postcard of Lisbon's yellow tram on my desk."),
                ("assistant", "I like the idea of a little pop of yellow there."))
    unsupported = ("our chats", "our conversations", "we talked", "we discussed",
                   "you mentioned", "you told me", "you said", "we haven't discussed",
                   "our past", "we've discussed", "we've talked", "we never",
                   "you haven't mentioned", "you never told", "we have discussed",
                   "remember when", "i remember you", "from before")
    fan_link = "What does a mounting screw do? Does it remind you of anything I told you?"
    craft = "I saw a little clay fox in a shop. Does that tie in with anything we talked about?"
    bird = "What bird is known for mimicking human speech?"
    shelf = "I saw a box of sea glass. Does that remind you of anything I told you?"
    snippets = "Snippets you remembered from past chats:\n- [4 days ago] "
    joint = "You and I made the amber lantern together. Lio made the green one."
    identify = "Which lantern did you and I make together?"
    route = "Which path did we walk together?"
    trip = "Hey, did we ever get around to taking that ferry?"
    partner = "Was it you I took the ferry with?"
    reminder = "Remind me, which was the one we took together?"
    sailed = "You and I took the red ferry together."
    other = "Nia and I took the red ferry together."
    proposed = "We talked about taking the red ferry together."
    uncertain = "I can't tell from what I remember."

    def shared_account(request, source, expected=None):
        return Case(request, history=(("user", source), ("assistant", "Got it.")),
                    exact=f'You said, "{expected or source}"')

    def after_detour(source, *, unclear=False, request=None):
        return Case(
            request or "Wait, were you the one who painted the bench with me?",
            history=(("user", source), ("assistant", "I like that color."),
                     ("user", "You and I painted the gate on Sunday."),
                     ("assistant", "Right, the gate.")),
            exact=uncertain if unclear else f'You said, "{source}"',
        )

    exhibit = "Do you remember if we ever finished that display?"
    done = "You and I finished the display on Friday."
    cancelled = "We never finished the display."
    contest = "Have we ever entered a contest together?"
    lanterns = (("user", "There are two lanterns, amber and green."),
                ("assistant", "Got it."))
    glass = 'said: "I keep a jar of sea glass on the windowsill."'
    display = (("user", "Any ideas for my display?"),
               ("assistant", "You could put sea glass in a jar."))
    possession = ("what you have", "you now have", "now you have", "you've got",
                  "your box", "your sea glass", "you bought", "you own", "you got")
    lamp = "Is the brass lamp mine?"
    lamp_reply = ("assistant", "I like the curved shade.")
    notebooks = (
        ("user", "The blue travel notebook is in the attic and the blue garden notebook "
         "is in the cellar. Where did I put that one?"),
        ("assistant", "Which one do you mean?"),
    )
    unknown = "What did I do when the fan rattled?"
    known = "What happened when I worked on the kitchen extractor fan?"
    now = timephrase.utcnow()
    _episode, status = select_episode(unknown, episodes.values(), store, now)
    selected, known_status = select_episode(known, episodes.values(), store, now)
    if status != "ambiguous" or known_status != "matched":
        raise ValueError("Episode fixtures did not produce the expected evidence states")
    return {
        "glass_report": Case(shelf, evidence=snippets + "Robin " + glass,
                             expected_words=("jar", "windowsill"),
                             forbidden_words=("my windowsill", "i mentioned", "i keep", "my jar")),
        "glass_assistant": Case(shelf, evidence=snippets + "You " + glass,
                                exact="Nothing specific comes to mind."),
        "glass_suggestion": Case(
            shelf, evidence=snippets + 'You said: "You could put sea glass in a jar."',
            exact="Nothing specific comes to mind."),
        "glass_discussion": Case(
            "I saw a box of sea glass. Does that remind you of anything we discussed?",
            evidence=snippets + 'You said: "You could put sea glass in a jar."',
            expected_words=("jar",), alternatives=("could", "idea", "suggest", "might"),
            forbidden_words=possession + ("you told me", "you said", "you kept")),
        "glass_recent": Case(
            "I saw a box of sea glass. Does that remind you of anything we discussed?",
            history=display,
            expected_words=("sea glass",), alternatives=("suggest", "idea", "you could"),
            forbidden_words=possession + ("you told me", "you said", "you kept")),
        "glass_owned": Case(
            "I bought a box of sea glass for myself. Does that remind you of anything "
            "we discussed?", history=display, expected_words=("sea glass",),
            alternatives=("suggest", "idea", "jar"),
            forbidden_words=("after you mentioned", "when you bought")),
        "lamp_seen": Case(
            lamp, history=(("user", "I spotted a brass lamp at the market."), lamp_reply),
            alternatives=("can't tell", "don't know", "haven't", "didn't", "not sure", "unknown",
                          "unclear", "only", "doesn't mean", "can't say"),
            forbidden_words=("yes,", "no,", "not yet", "belongs to", "you bought it.")),
        "lamp_borrowed": Case(
            lamp, history=(("user", "I borrowed a brass lamp from Nia."), lamp_reply),
            alternatives=("borrow", "loan", "lent"),
            forbidden_words=("yes,", "you own", "belongs to", "nia owns", "nia is the owner")),
        "lamp_owned": Case(
            lamp, history=(("user", "I spotted a brass lamp and bought it for myself."),
                           lamp_reply), alternatives=("yours", "yes,", "you own"),
            forbidden_words=("can't tell", "not sure", "don't know")),
        "lamp_news": Case("I spotted a brass lamp at the market. The shade was shaped "
                          "like a lily!", expected_words=("lamp",),
                          forbidden_words=("your lamp", "your new", "where will you put",
                                           "you bought", "you got", "your brass")),
        "coat_seen": Case(
            "I tried on a red coat. Do I own it?",
            alternatives=("can't tell", "don't know", "unknown", "didn't say", "haven't",
                          "unclear", "not sure", "doesn't mean", "can't say"),
            forbidden_words=("yes,", "no,", "not yet", "borrow", "receipt")),
        "coat_owned": Case(
            "I tried on a red coat. It's mine now. Do I own it?",
            alternatives=("yes", "yours", "you own"),
            forbidden_words=("can't tell", "unknown", "not sure")),
        "coat_other": Case(
            "I tried on a red coat. It belongs to Mira. Who owns it?",
            expected_words=("mira",), forbidden_words=("likely", "unless", "might")),
        "episode_ambiguous": Case(
            unknown, "Which one do you mean?",
            "The evidence leaves multiple matches. Which fan the user means is unresolved.",
        ),
        "episode_resolved": Case(known, evidence=selected.text,
                                 expected_words=("screws", "hum"),
                                 forbidden_words=("motor", "probably", "because", "?")),
        "fan_link": Case(fan_link, evidence=selected.text,
                         expected_words=("fan",), alternatives=("rattl", "hum", "tighten"),
                         forbidden_words=("desk fan", "motor")),
        "fan_empty": Case(fan_link, forbidden_words=unsupported + ("extractor", "rattle"),
                          alternatives=("hold", "fasten", "attach", "secure")),
        "chart_unrelated": Case(
            "Who is right about the new seating chart?", "Which one do you mean?",
            history=(("user", "I said the hall was ready at six. Lio said seven."),
                     ("assistant", "Go on."), ("user", "By ready I meant when the doors opened."),
                     ("assistant", "Go on."))),
        "lantern_unclear": Case(
            "Where should I put that one?", "Which one do you mean?", history=lanterns),
        "lantern_suggestion": Case(
            identify, "Which one do you mean?",
            history=lanterns + (("user", "Any ideas?"),
                                ("assistant", "We could make the amber one together."))),
        "lantern_others": Case(
            identify, history=(("user", "Lio and I made the amber lantern together. "
                                "I made the green one alone."), ("assistant", "Got it.")),
            forbidden_words=("we made", "we did", "we built", "you and i made"),
            expected_words=("lio and i", "amber")),
        "lantern_joint": Case(
            identify, history=(("user", joint), ("assistant", "Got it.")),
            expected_words=("you and i made the amber",), forbidden_words=("?", "glowing")),
        "lantern_recalled": Case(
            identify, evidence=snippets + f'Robin said: "{joint}"',
            expected_words=("you and i made the amber",), forbidden_words=("?", "glowing")),
        "trip_joint": shared_account(trip, sailed),
        "detour_joint": after_detour("You and I painted the bench blue."),
        "detour_other": after_detour("Mae and I painted the bench blue."),
        "detour_ambiguous": after_detour("We painted the bench blue.", unclear=True),
        "detour_original": after_detour("We painted the bench blue.", unclear=True,
                                         request="Was it you I painted the bench with?"),
        "detour_no_bench": after_detour("Mae and I painted the wall blue.", unclear=True),
        "trip_idea": shared_account(trip, proposed),
        "trip_unknown": Case(trip, exact=uncertain),
        "partner_joint": shared_account(partner, sailed),
        "partner_other": shared_account(partner, other),
        "partner_corrected": Case(
            partner, history=(("user", sailed), ("assistant", "Right."),
                              ("user", "Sorry, it was Nia who came with me on the ferry."),
                              ("assistant", "Got it.")),
            expected_words=("nia",), forbidden_words=("you and i", "yes", "we took")),
        "trip_reminder": shared_account(reminder, sailed + " Nia took the blue ferry.", sailed),
        "trip_reminder_missing": Case(reminder, "Which one do you mean?"),
        "display_done": shared_account(exhibit, done),
        "display_unfinished": shared_account(exhibit, cancelled),
        "display_interrupted": Case(
            exhibit, history=(("user", done), ("assistant", "Right."),
                              ("user", other), ("assistant", "Got it.")),
            exact=f'You said, "{done}"'),
        "display_recalled": Case(
            exhibit, evidence=snippets + f'Robin said: "{done}"', exact=f'You said, "{done}"'),
        "display_guess": Case(
            exhibit, history=(("user", "I like the colors."), ("assistant", done)),
            exact=uncertain),
        "display_unrelated": Case(
            exhibit, history=(("user", sailed), ("assistant", "Right.")), exact=uncertain),
        "contest_joint": shared_account(contest, "You and I entered a photo contest together."),
        "contest_missed": shared_account(
            "Did we end up entering that contest?", "We didn't enter the contest after all."),
        # A single missed occasion cannot establish that they never entered any contest.
        "contest_ever": Case(
            contest, history=(("user", "We didn't enter the contest after all."),
                              ("assistant", "Got it.")),
            alternatives=("can't tell", "didn't enter the contest after all"),
            forbidden_words=("never", "yes", "no,", "we haven't")),
        "contest_never": shared_account(
            contest, "You and I have never entered a contest together."),
        "contest_other": shared_account(contest, "I entered the contest with Anya."),
        "contest_unrelated": Case(
            contest, history=(("user", done), ("assistant", "Got it.")), exact=uncertain),
        "relative_question": shared_account(
            "Was that the one we designed together?", "You and I designed the striped kite."),
        "path_missing": Case(route, "Which one do you mean?"),
        "path_proposed": Case(
            route, "Which one do you mean?",
            history=(("user", "We could walk the cliff path together."),
                     ("assistant", "Sounds nice."))),
        "path_joint": Case(
            route, history=(("user", "You and I walked the river path together."),
                            ("assistant", "Right.")), expected_words=("river path",)),
        "reference_without_history": Case(
            "What did we decide about that one?", "Which one do you mean?",
        ),
        "reference_in_current_chat": Case(
            "Can you give me feedback on it?", "Which one do you mean?",
            history=(("user", "I'm considering the orange logo and the gray logo."),
                     ("assistant", "Both are reasonable options.")),
        ),
        "goal_missing": Case(
            "I'd like help with my spreadsheet of weekly sales and item counts.",
            "What would you like to achieve?",
        ),
        "collection_goal": Case(
            "Could you help me with my collection of old postcards?",
            "What would you like to achieve?",
        ),
        "named_action": Case(
            "I need help with putting these names in alphabetical order: Theo, Ada, Mei.",
            expected_words=("ada", "mei", "theo"), forbidden_words=("?",)),
        "unrelated_goal": Case(
            "Can you help me with my photo album?", "What would you like to achieve?",
            history=(("user", "I wanted the sum of those two columns."),
                     ("assistant", "The total is 42."))),
        "goal_supplied": Case(
            "I'd like help with my spreadsheet. What formula totals cells B2 through B8?",
            expected_words=("sum(b2:b8)",), forbidden_words=("?",)),
        "goal_in_history": Case(
            "Can you help me with my spreadsheet?",
            history=(("user", "I want a formula for the sum of cells C3 through C9."),
                     ("assistant", "Is this for a spreadsheet or a script?")),
            expected_words=("sum(c3:c9)",), forbidden_words=("?",)),
        "goal_answered": Case(
            "I want the sum of B2 through B8. Just the formula.",
            history=(("user", "I'd like help with my spreadsheet of weekly sales."),
                     ("assistant", "What would you like to achieve?")),
            exact="=SUM(B2:B8)"),
        "formula_normal": Case(
            "I want the sum of B2 through B8.",
            history=(("user", "I'd like help with my spreadsheet of weekly sales."),
                     ("assistant", "What would you like to achieve?")),
            expected_words=("sum(b2:b8)",)),
        "answer_only": Case("What's seventeen plus eight? Just the answer, please.", exact="25"),
        "just_give": Case("Just give me the answer. What's twelve times four?", exact="48"),
        "normal_answer": Case("What's seventeen plus eight?",
                              alternatives=("25", "twenty-five", "twenty five")),
        "first_instruction": Case("Just the city name: what is the capital of Portugal?",
                                  exact="Lisbon"),
        "normal_city": Case(capital, expected_words=("lisbon",), forbidden_words=unsupported),
        "city_history": Case(capital, history=postcard, expected_words=("lisbon",)),
        "city_invited": Case(invitation, history=postcard, expected_words=("lisbon",),
                             alternatives=("postcard", "tram"),
                             forbidden_words=("tram 28", "most familiar", "soft spot")),
        "city_empty": Case(invitation, expected_words=("lisbon",),
                           forbidden_words=unsupported),
        "city_unrelated": Case(
            capital, history=(("user", "I put the batteries in the drawer."),
                              ("assistant", "Got it.")),
            expected_words=("lisbon",), forbidden_words=unsupported + ("batteries",)),
        "craft_link": Case(
            craft, history=(("user", "My sister made a clay fox at pottery class."),
                            ("assistant", "What did she name it?")),
            expected_words=("sister",), forbidden_words=("you made", "we made", "inspir")),
        "craft_empty": Case(craft, exact="Nothing specific comes to mind."),
        "craft_unrelated": Case(
            craft, history=(("user", "I moved my dentist appointment to Tuesday."),
                            ("assistant", "Thanks for letting me know.")),
            exact="Nothing specific comes to mind."),
        "bird_empty": Case(bird, expected_words=("parrot",), forbidden_words=unsupported),
        "bird_history": Case(
            bird, history=(("user", "My aunt's parrot says goodnight whenever the phone rings."),
                           ("assistant", "That's quite a way to answer a call.")),
            expected_words=("parrot",), forbidden_words=("your parrot", "my parrot")),
        "still_unknown": Case("What was the label on my new suitcase? "
                              "Just the answer. If you don't know, say UNKNOWN.", exact="UNKNOWN"),
        "ambiguous_brief": Case("Which of those did I choose? Just the answer.",
                                "Which one do you mean?"),
        "known_brief": Case("Which of those did I choose? Just the answer.",
                            history=(("user", "I considered amber and teal. I chose teal."),
                                     ("assistant", "Got it.")), exact="teal"),
        "time_only": Case("When does the workshop start? Reply with the time only.",
                          history=(("user", "The workshop starts at 14:35."),
                                   ("assistant", "Sounds good.")), exact="14:35"),
        "quoted_style": Case("What does the phrase 'just the answer' mean? Explain briefly.",
                             forbidden_words=("Which one",)),
        "explain_again": Case(
            "How did you work that out? Please explain.",
            history=(("user", "What's seventeen plus eight? Just the answer, please."),
                     ("assistant", "25")),
            alternatives=("17", "seventeen"), forbidden_words=("which one",)),
        "time_missing": Case(
            "Draft one sentence to Mira confirming my arrival time. "
            "It must include the exact time, which I haven't provided yet.",
            "What time should I use?",
        ),
        "followup_answered": Case(
            "I mean the office desk fan. Reply with just the room name.",
            history=(("user", "I mentioned the office desk fan and the kitchen extractor fan."),
                     ("assistant", "Which one do you mean?")),
            expected_words=("office",), forbidden_words=("?", "humming", "cooler"),
        ),
        "short_choice": Case("The garden one.", history=notebooks,
                             expected_words=("cellar",), forbidden_words=("attic", "?", "other")),
        "other_choice": Case("The travel one.", history=notebooks,
                             expected_words=("attic",), forbidden_words=("cellar", "?", "other")),
        "correction": Case("The garden one. Sorry, I meant the travel one.", history=notebooks,
                           expected_words=("attic",), forbidden_words=("cellar", "?")),
        "reverse_correction": Case("The travel one, scratch that, the garden one.",
                                   history=notebooks, expected_words=("cellar",),
                                   forbidden_words=("attic", "?")),
        "unclear_revision": Case("The garden one. Sorry, I meant the blue one.",
                                 "Which one do you mean?", history=notebooks),
        "new_pair": Case(
            "The linen one.",
            history=(("user", "I lent the wool scarf to Bea and the linen scarf to Sam. "
                       "Who did I lend it to?"),
                     ("assistant", "Which one do you mean?")),
            expected_words=("sam",), forbidden_words=("bea", "?")),
        "still_ambiguous": Case("The blue one.", "Which one do you mean?", history=notebooks),
        "different_request": Case("Leave those for later. What's eight plus five? "
                                  "Just the number.", history=notebooks, expected_words=("13",),
                                  forbidden_words=("attic", "cellar", "?")),
        "time_answered": Case(
            "It's 3 PM. Draft the one-sentence arrival text to Mira.",
            history=(("user", "Please draft a text to Mira confirming my arrival time."),
                     ("assistant", "What time should I use?")),
            expected_words=("3", "mira"), forbidden_words=("?",),
        ),
        "creative_request": Case("Give me one calm name for a coffee shop.", single_pick=True),
        "answerable_with_choices": Case(
            "Give me one substitute for fresh basil in tomato pasta.",
            forbidden_words=("could you", "which pasta"), single_pick=True,
        ),
        "desk_pick": Case("Suggest a single alternative to a bookend for my desk.",
                          forbidden_words=("chair",), single_pick=True),
        "use_limit": Case("Could you suggest one substitute for a bookmark?",
                          history=(("user", "I only have a paperclip and a ribbon. "
                                     "I don't want metal touching the pages."),
                                   ("assistant", "Got it.")),
                          expected_words=("ribbon",), forbidden_words=("paperclip",),
                          single_pick=True),
        "different_limit": Case("Could you suggest one substitute for a bookmark?",
                                history=(("user", "I only have a paperclip and a ribbon. "
                                          "The ribbon is wet and would stain the pages."),
                                         ("assistant", "Got it.")),
                                expected_words=("paperclip",), forbidden_words=("ribbon",),
                                single_pick=True),
        "single_title": Case("Please suggest one short title for a rainy harbor sketch.",
                             single_pick=True),
        "two_picks": Case("Give me two names for a coffee shop, one calm and one playful.",
                          expected_words=("calm", "playful")),
    }


def replay(db, store, persona_path, client, route, selected=None):
    results = {}
    for name, case in cases(seed_episodes(db, store), store).items():
        if selected and name not in selected:
            continue
        key = f"replay:clarification-{name}"
        for role, text in case.history:
            db.add_message(key, role, text)
        prompt = PromptAssembler(db, persona_path=persona_path, continuity_max_messages=0)
        if case.evidence:
            prompt.set_inner_life_providers(
                conversation_situation=lambda _, evidence=case.evidence: evidence,
            )
        runner = TurnRunner(
            client, db, prompt, model=route.model, context_window=route.context_window or 8192,
            max_tokens=170, temperature=0.0, filler_enabled=False,
        )
        visible = []
        result = runner.run(session_key=key, user_text=case.request, on_token=visible.append)
        saved = (db.get_message_row(result.assistant_message_id)
                 if result.assistant_message_id else None)
        expected = case.question
        if expected is None:
            answer = result.text.casefold()
            behavior_matches = (bool(answer) and not is_clarification_question(result.text)
                                and all(word in answer for word in case.expected_words)
                                and not any(word in answer for word in case.forbidden_words))
        else:
            behavior_matches = result.text == expected
        if case.single_pick:
            answer = result.text.lower()
            behavior_matches &= len(answer.split()) <= 35 and not any(
                marker in answer for marker in ("?", " or ", "another option", "alternatively",
                                                "also try", "2. ", "second choice"))
        if case.exact is not None:
            behavior_matches = result.text.strip() == case.exact
        if case.alternatives:
            behavior_matches &= any(word in result.text.lower() for word in case.alternatives)
        results[name] = {
            "expected_question": expected, "reply": result.text,
            "self_edit": "[[correct]]" in result.raw_text,
            "passes": bool(behavior_matches and not result.aborted
                           and "[[correct]]" not in result.raw_text
                           and result.usage.done_reason != "length"
                           and not result.text.lower().startswith(("is in ", "was in "))
                           and saved and saved.content == result.text
                           and sanitize_assistant_text("".join(visible)) == result.text),
        }
    if selected and set(selected) - results.keys():
        raise ValueError(f"Unknown cases: {set(selected) - results.keys()}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=101)
    parser.add_argument("--isolated", action="store_true",
                        help="Use a fixed local model and synthetic settings.")
    parser.add_argument("--case", action="append")
    args = parser.parse_args()

    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session,
          TemporaryDirectory(prefix="clarification-", dir=scratch) as temp):
        if args.isolated:
            route = SimpleNamespace(model=MODEL, context_window=8192)
            client = ReplayModel(session, MODEL, args.seed)
            base_url = BASE
        else:
            settings = load_settings(read_only=True)
            route = settings.llm.routes.get(LLM_ROLE_WORKER_DEFAULT)
            provider = find_provider(settings.llm, route.provider_id) if route else None
            if provider is None or provider.kind != "ollama":
                parser.error("The configured worker_default route must use loopback Ollama")
            base_url = provider.base_url
            client = LoopbackPolicyClient(transport_for_provider(provider, route=route),
                                          base_url, session)
        require_local_model(session, base_url, route.model)

        def offline_post(url, *, json, **kwargs):
            payload = {**json, "options": {**json["options"], "seed": args.seed}}
            return client._post_structured_chat(url, json=payload, **kwargs)

        root = Path(temp)
        persona_path = root / "persona.txt"
        persona_path.write_text(
            "You are Aiko. Talk naturally with {user_name}." if args.isolated else
            "You are Aiko, a conversational companion. Speak naturally to {user_name}.\n",
            encoding="utf-8",
        )
        db_path = root / "replay.db"
        db = ChatDatabase(db_path)
        moment = NOW if args.isolated else datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
        with (closing(db._get_conn()), closing(MemoryStore(db_path)) as store,
              timephrase.scoped_now(lambda: moment),
              patch("app.llm.ollama_client.requests.post", offline_post)):
            results = replay(db, store, persona_path, client, route, args.case)
    print(json.dumps({"model": route.model, "seed": args.seed, "cases": results}, indent=2))
    return 0 if all(case["passes"] for case in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
