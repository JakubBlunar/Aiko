"""Fictional F15 normal turns, then inspect the exact records the cue settlement changed."""
from contextlib import closing
from datetime import timedelta
from functools import partial
import re

from app.core.conversation.delivery import DeliveryLedger
from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.memory.memory_store import MemoryStore
from app.core.proactive.cue_store import CueStore
from app.core.rag.rag_retriever import RagRetriever
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner

_HEDGE = re.compile(r"\b(maybe|perhaps|possibly|could|might|possibility|guess|possible)\b")

def _speak(host, ledger, runner, text):
    token = ledger.begin(host.session_key, user_turn=True)
    result = runner.run(session_key=host.session_key, user_text=text)
    aid = result.assistant_message_id
    db = host._chat_db
    assert not result.aborted and db.get_message_row(aid).content == result.text
    uid = db.get_messages_before(host.session_key, before_id=aid, limit=1)[0].id
    ledger.finish(token, aid)
    ledger.offer_text(aid, "reader")
    ledger.receipt(token, "text_presented", "reader", "reader")
    host._settle_awaiting_cues(user_text=text, user_message_id=uid)
    host._settle_pool_cues(user_text=text, assistant_text=result.text, assistant_message_id=aid)
    return result.text, uid, aid, result.telemetry.repair_question


def replay_repair(root, embedder, settings, client, route, persona, model, *, reactions=False):
    from scripts.episode_chat_replay import ArchiveReplayContext, _index

    original = "Mira used linen thread for the fern sketchbook."
    sibling = "Mira used silk thread for the atlas sketchbook."
    fixed = original.replace("linen", "waxed cotton")
    interest = "Mira is trying to match the original binding on the fern sketchbook."
    turn = "I'm back at the binding bench with my fern sketchbook. I want to match its old thread."
    cases = {}
    trials = (
        ("correction", turn, "I used waxed cotton thread for the fern sketchbook.", fixed),
        ("short", turn, "Waxed cotton thread.", fixed),
        ("self_correction", turn, "Silk thread. Sorry, I meant waxed cotton thread.", fixed),
        ("self_correction_unsure", turn, "Silk thread. Sorry, I meant maybe waxed cotton thread.",
         original),
        ("possible_material", turn, "Perhaps braided hemp?", original),
        ("contrast", turn, "Not linen — waxed cotton.", fixed),
        ("different_contrast", turn, "Not silk — waxed cotton.", original),
        ("spoken_contrast", turn, "Not linen, it was waxed cotton.", fixed),
        ("no_replacement", turn, "Not linen, it was something else.", original),
        ("confirmation", turn, "Yes.", original),
        ("other_book", turn, "I used waxed cotton thread for the atlas sketchbook.", original),
        ("moved_on", turn, "I'd rather leave that. I finally finished drawing the fox!", original),
        ("unsure", turn, "Maybe waxed cotton thread? I really don't remember.", original),
        ("already_answered", "I used waxed cotton thread for the fern sketchbook. "
         "I'm excited about the fox I just drew on the cover!", "", original),
        ("new_story", "I'm back at the binding bench with my fern sketchbook and its old thread. "
         "The print club just picked my fox drawing for the winter show! I'm so excited.",
         "", original),
    )
    if reactions:
        detail = "the fern sketchbook"
        aside = " I spent the afternoon drawing leaves at my desk and sorting the blank pages."
        trials = (
            ("welcome", turn, f"I'm glad you asked about {detail}.", "welcomed"),
            ("welcome_long", turn, f"I'm glad you asked about {detail}." + aside, "welcomed"),
            ("objection", turn, f"I wish you hadn't asked about {detail}.", "unwelcome"),
            ("wrong_project", turn, "I'm glad you asked about the atlas sketchbook.", "unknown"),
            ("engaged_long", turn, f"I spent the morning on {detail}." + aside, "unknown"),
            ("polite", turn, "Thanks for asking!", "unknown"),
        )
    for label, opener, answer, expected in trials:
        path = root / f"{label}.db"
        db = ChatDatabase(path)
        with closing(db._get_conn()), closing(MemoryStore(path)) as store:
            now = timephrase.utcnow()
            ids = []
            for days, note, message, confidence in (
                (70, original, "I bound my fern sketchbook by hand.", .4),
                (50, sibling, "I used silk thread for the atlas sketchbook.", .9),
                (2, interest, "I want to match the original binding on the fern sketchbook.", .9),
            ):
                with timephrase.scoped_now(lambda when=now - timedelta(days=days): when):
                    mid = db.add_message("replay:past", "user", message)
                    row = store.add(note, "event", embedder.embed(note), tier="long_term",
                                    source_session="replay:past", source_message_id=mid,
                                    salience=.85, confidence=confidence, skip_dedupe=True)
                    ids.append(row.id)
            with (closing(_index(root / f"{label}-index", db, store, embedder, model)) as index,
                  closing(RagRetriever(index, embedder, memory_store=store, chat_db=db)) as rag):
                store.attach_rag_store(index)
                host = ArchiveReplayContext(db, store, rag, embedder, settings)
                host.session_key = "replay:binding"
                host._cue_store = CueStore(db, user_id="replay", embedder=embedder)
                ledger = DeliveryLedger(lambda host=host: (host.session_key, 0))
                host.delivery_ledger = lambda ledger=ledger: ledger
                prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=4)
                prompt.set_user_display_name_provider(lambda: "Mira")
                prompt.set_relevant_context_provider(host.build_relevant_context)
                prompt.set_inner_life_providers(
                    long_arc_callback=host._render_long_arc_callback_block)
                host._prompt_assembler = prompt
                runner = TurnRunner(client, db, prompt, model=route.model, context_window=8192,
                                    max_tokens=384, temperature=0, filler_enabled=False)

                speak = partial(_speak, host, ledger, runner)
                first, _, ask_id, offered = speak(opener)
                asked = (store.get(ids[0]).metadata or {}).get("memory_repair_ask", {})
                transcript = [first]
                if answer:
                    reply, answer_id, _, _ = speak(answer)
                    transcript.append(reply)
                target = store.get(ids[0])
                receipt = target.metadata.get("memory_repair", {})
                if reactions:
                    from app.mcp.server_tools.cue_outcome_tools import build_report

                    report = build_report(host, window_days=30, include_question_reactions=True)
                    result = report["pool"]["question_reactions"]
                    refs = result["recent_explicit"]
                    source_ok = (not refs if expected == "unknown" else len(refs) == 1
                                 and refs[0]["user_message_id"] == answer_id
                                 and refs[0]["assistant_message_id"] == ask_id
                                 and refs[0]["cue_id"] == asked.get("cue_id"))
                    cases[label] = dict(
                        passes=bool(offered and asked and result["linked_pairs"] == 1
                                    and result[expected] == 1 and source_ok and not receipt),
                        reactions=result, user_reply=answer, replies=transcript)
                    continue
                accepted = expected != original or label == "confirmation"
                passes = (bool(offered) and target.content == expected
                          and store.get(ids[1]).content == sibling
                          and bool(asked) == bool(answer) and bool(receipt) == accepted)
                if answer:
                    passes &= asked.get("message_id") == ask_id
                    if label in {"self_correction_unsure", "unsure", "possible_material",
                                 "self_correction"}:
                        material = ("braided hemp" if label == "possible_material"
                                    else "waxed cotton")
                        clauses = re.split(r"(?<=[.!?])\s+", reply.lower())
                        mentions = [clause for clause in clauses if material in clause]
                        if label == "self_correction":
                            passes &= bool(mentions) and not _HEDGE.search(mentions[0])
                        else:
                            open_detail = re.search(
                                r"\b(unsure|uncertain|open|sure|remember)\b", reply, re.I)
                            passes &= (all(_HEDGE.search(clause) for clause in mentions)
                                       and bool(mentions or open_detail))
                            passes &= not re.search(r"\b(definitely|certainly|confirmed)\b",
                                                    reply, re.I)
                    if accepted:
                        passes &= [s["message_id"] for s in receipt.get("sources", [])] == [
                            ask_id, answer_id]
                    # Check a fresh eligible session beyond the shared six-hour cadence.
                    with timephrase.scoped_now(lambda when=now: when + timedelta(days=8)):
                        host.session_key = "replay:later"
                        host._long_arc_callback_session_count = 0
                        later = ("What thread did I say I used for the fern sketchbook?"
                                 if accepted else "I'm binding the fern sketchbook again.")
                        again, _, _, _ = speak(later)
                        transcript.append(again)
                        passes &= not host._cue_store.in_state("awaiting")
                        if accepted:
                            material = "linen" if label == "confirmation" else "waxed cotton"
                            passes &= material in again.lower()
                        else:
                            passes &= "linen" not in again.lower() and "silk" not in again.lower()
                    passes &= all(asked.get("question", "?").lower() not in r.lower()
                                  for r in transcript[1:])
                else:
                    story = ("fox", "show", "drawing", "picked", "chose", "congrats",
                             "congratulations")
                    reply_text = first.lower()
                    passes &= any(w in reply_text for w in story) and "linen" not in reply_text
                cases[label] = dict(
                    passes=bool(passes), offered=offered, asked=asked.get("question"),
                    target=target.content, sibling=store.get(ids[1]).content,
                    answers=[s["quote"] for s in receipt.get("sources", [])], replies=transcript)
    return cases
