"""IM9: a fictional spelling lesson, normal streamed replies and offline voice audio."""
from contextlib import closing
import gc
from io import BytesIO
import os
from threading import Event
from types import SimpleNamespace
import wave

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings import TtsSettings
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.voice.name_pronunciations import NamePronunciations
from app.core.voice.tts_queue import TtsQueue
from app.web.rest import pronunciation_routes


def _play(engine, chunks):
    drained, pcm = Event(), bytearray()
    engine.set_pcm_listener(lambda rate, channels, block: pcm.extend(block))
    queue = TtsQueue(engine, state_listener=lambda event, _: (
        drained.set() if event == "end" else None))
    try:
        for chunk in chunks:
            queue.enqueue(chunk)
        assert drained.wait(60) and any(pcm)
    finally:
        queue.stop()
    return len(pcm)


def replay_names(root, client, route, persona):
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from app.tts.pocket_tts_service import PocketTtsService

    torch.manual_seed(71)
    voice = TtsSettings(provider="pocket-tts", voice="alba", enabled=True)
    engine = PocketTtsService(voice)
    assert engine.warmup_sync(), engine.get_status()
    path = root / "names.db"
    sentence = "Saoirse took the train to Saoirseville."
    entry = {"name": "Saoirse", "spoken": "Sur sha"}
    expected = sentence.replace("Saoirse ", "Sur sha ")
    report = {}
    saved_reply = None
    for saved in (True, False):
        db = ChatDatabase(path)
        with closing(db._get_conn()):
            names = NamePronunciations(db, "fictional-reader")
            session = SimpleNamespace(name_pronunciations=names, _tts_engine=engine,
                                      _settings=SimpleNamespace(tts=voice))
            app = FastAPI()
            pronunciation_routes.register(app, session)
            url = "/api/voice/pronunciations"
            with TestClient(app) as http:
                if saved:
                    preview = http.post(url + "/preview", json={**entry, "sentence": sentence})
                    assert preview.status_code == 200 and http.get(url).json() == {}
                    with wave.open(BytesIO(preview.content)) as wav:
                        assert wav.getnframes() > 0 and any(wav.readframes(wav.getnframes()))
                        report["preview"] = {"passes": True, "frames": wav.getnframes()}
                    assert http.put(url, json=entry).status_code == 200
                else:
                    assert http.get(url).json() == {"Saoirse": "Sur sha"}
                    assert db.get_messages("lesson")[-1].content == saved_reply
                    assert http.delete(url, params={"name": "Saoirse"}).json() == {}

            prompt = PromptAssembler(db, persona_path=persona, continuity_max_messages=0)
            runner = TurnRunner(client, db, prompt, model=route.model, temperature=0,
                                context_window=8192, max_tokens=192, filler_enabled=False,
                                prepare_speech=names.prepare)
            chunks = []
            turn = runner.run("lesson" if saved else "after-removal",
                              "Read this sentence back verbatim: " + sentence,
                              on_tts_chunk=lambda words, mood, out=chunks: out.append(words))
            reply = db.get_message_row(turn.assistant_message_id).content
            assert sentence in reply and "Sur sha" not in reply, reply
            assert (expected if saved else sentence) in " ".join(chunks), chunks
            if saved:
                saved_reply = reply
            report["saved" if saved else "removed"] = {
                "passes": True, "reply": reply, "spoken": chunks,
                "pcm_bytes": _play(engine, chunks),
            }
    # sqlite connections released by the TestClient worker thread can retain
    # cursor cycles. Finalize them before the harness removes its directory.
    gc.collect()
    return report
