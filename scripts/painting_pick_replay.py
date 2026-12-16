"""Try painting recommendations and pronoun follow-ups from fictional, reopened shelves."""
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
import json
from unittest.mock import patch

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.museum import MuseumDesk
from app.llm.search import art_institute
from scripts.museum_replay import payload, session
from scripts.overnight_replay import run


SEEN = "Could you recommend a painting you've actually seen?"
KEPT = "Which painting would you pick from your saved listings?"
CASES = {
    "listing": (SEEN,),
    "saved": (KEPT, "Have you actually seen it?"),
    "detail": (SEEN, "What did you notice in it?"),
    "reaction": (SEEN, "How did it make you feel?"),
    "open": (SEEN, "Did you like it?"),
    "credit": (SEEN, "Who painted it?"),
    "link": (SEEN, "Where can I find it?"),
    "revised": (SEEN,),
    "two": (SEEN, "What did you notice in it?"),
    "unkept": ("Which of the paintings you've looked at would you recommend?",
               "Who painted it?"),
    "ambiguous": ("Can you pick a painting for me that you've seen?",),
    "chain": ("Could you recommend a painting you’ve actually seen?",
              "Who painted it?", "What did you notice in it?",
              "And how did it make you feel?", "Where can I find it?"),
    "listing_chain": (KEPT, "Who painted it?", "Did you like it?", "Where can I find it?"),
    "two_chain": (SEEN, "Where can I find it?", "And what did you notice about it?"),
    "switch": (SEEN, "Who painted it?", "I made a paper kite. It's called Skylark.",
               "Did you like it?"),
    "ordinary": ("Could you recommend a painting?", "Have you actually seen it?"),
}


def receipt(work, detail, reaction):
    return dict(work=work.record(), at=timephrase.utcnow().isoformat(),
                image_url=art_institute.image_url(work), sha256="d" * 64, model="fixture",
                detail=detail, reaction=reaction)


def shelf(case):
    rain, music = art_institute.parse(payload(), timephrase.utcnow())
    views = [] if case in {"listing", "saved", "listing_chain"} else [
        receipt(rain, "Two amber squares sit above a green stripe.",
                "" if case == "open" else "I find the contrast a little unsettling.")]
    if case == "revised":
        rain = replace(rain, image=music.image)
    if case in {"two", "two_chain"}:
        views.append(receipt(music, "Three blue arcs cross a grey oval.",
                             "The stillness feels good to me."))
    if case == "unkept":
        return dict(pending=[rain.record(), music.record()], views=views)
    if case == "ambiguous":
        music = replace(music, title=rain.title)
    return dict(saved=[music.record(), rain.record()], views=views)


def labelled_shelf(case):
    now = timephrase.utcnow()
    with timephrase.scoped_now(lambda: now - timedelta(days=8)):
        state = shelf("two" if case == "other" else "detail")
    original = state["views"][-1]
    row = next(w for w in state["saved"] if w["id"] == original["work"]["id"])
    row.update(attribution="Workshop of Bella Wren", fetched=now.isoformat(),
               revision=(now - timedelta(days=1)).isoformat())
    if case == "replacement":
        row["image"] = state["saved"][0]["image"]
    title = row["title"]
    return state, (
        f"Who painted {title}?", f"What was your first impression of {title}?",
        f"What did you notice in {title}?", SEEN,
    )


def trial(root, client, args, embeddings):
    """Use a fictional persona and receipts. No search, image download or vision call."""
    persona = root / "persona.txt"
    persona.write_text(
        "You are Aiko. Talk naturally with {user_name}. Keep replies brief. "
        "You enjoy abstract art and the quiet of curved lines.", encoding="utf-8")

    def post(url, *, json, **kwargs):
        payload = {**json, "options": {**json.get("options", {}), "seed": args.seed}}
        return client._post_structured_chat(url, json=payload, **kwargs)

    for case in (*CASES, "label", "replacement", "other"):
        if case in CASES:
            state, questions = shelf(case), CASES[case]
        else:
            state, questions = labelled_shelf(case)
        path = root / (case + ".db")
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            MuseumDesk(session(db, None))._save(state)
        db = ChatDatabase(path)
        key = "mira:" + case
        with closing(db._get_conn()), patch("app.llm.ollama_client.model_post", post):
            prompt = PromptAssembler(db, persona_path=persona, continuity_owner="mira")
            prompt.set_user_display_name_provider(lambda: "Mira")
            runner = TurnRunner(client, db, prompt, model=args.model, context_window=8192,
                                max_tokens=192, temperature=0.6, filler_enabled=False)
            with patch.object(client, "chat_stream", wraps=client.chat_stream) as stream:
                replies = [runner.run(session_key=key, user_text=q).text for q in questions]
            stored = [row.content for row in db.get_messages(key, limit=2 * len(questions))
                      if row.role == "assistant"]
            print(json.dumps(dict(case=case, seed=args.seed, replies=replies,
                                  saved=stored == replies, calls=stream.call_count)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
