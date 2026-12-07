"""Local voice spelling preferences and a private, non-broadcast preview."""
from io import BytesIO
import wave

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field


class Spelling(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    spoken: str = Field(min_length=1, max_length=80)


class Preview(Spelling):
    sentence: str = Field(min_length=1, max_length=600)


def register(app, session):
    @app.get("/api/voice/pronunciations")
    def entries():
        return session.name_pronunciations.entries()

    @app.put("/api/voice/pronunciations")
    def save(entry: Spelling):
        try:
            return session.name_pronunciations.change(entry.name, entry.spoken)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.delete("/api/voice/pronunciations")
    def remove(name: str):
        try:
            return session.name_pronunciations.change(name, None)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/api/voice/pronunciations/preview")
    def preview(entry: Preview):
        try:
            text = session.name_pronunciations.preview(entry.sentence, entry.name, entry.spoken)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        generate = getattr(session._tts_engine, "generate_audio", None)
        if not session._settings.tts.enabled or not callable(generate):
            raise HTTPException(409, "Enable a voice to hear a preview.")
        clip = generate(text)
        if clip is None:
            raise HTTPException(503, "The selected voice could not generate a preview.")
        import numpy as np

        samples, rate = clip
        audio = BytesIO()
        with wave.open(audio, "wb") as stream:
            stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            stream.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
        return Response(audio.getvalue(), media_type="audio/wav",
                        headers={"Cache-Control": "no-store"})
