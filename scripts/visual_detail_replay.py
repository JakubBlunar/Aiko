"""Fictional image contrasts through museum vision, attachment chat and persisted notes."""
from contextlib import closing
from io import BytesIO
import json
from types import SimpleNamespace as NS
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.infra.settings_basic import VisionSettings
from app.core.memory.memory_store import MemoryStore
from app.core.session import vision_turn_mixin
from app.core.session.inner_life_part4 import InnerLifePart4Mixin
from app.core.vision.image_memory import distil_image_memory, image_note_chat, write_image_memory
from app.core.vision.museum_vision import see
from app.llm.search import art_institute
from scripts.museum_replay import payload
from scripts.overnight_replay import run


class Share(vision_turn_mixin.VisionTurnMixin, InnerLifePart4Mixin):
    user_display_name = "Mira"


def fixture(case):
    image = Image.new("RGB", (480, 360), "#172b4d")
    draw = ImageDraw.Draw(image)
    if case in {"boat", "gift"}:
        draw.rectangle((0, 0, 480, 242), fill="#a2ccee")
        draw.ellipse((315, 60, 395, 140), fill="#fbaf38")
        draw.polygon([(100, 235), (305, 235), (255, 275), (139, 275)], fill="#b83241")
        draw.line((189, 78, 189, 235), fill="#362723", width=6)
        draw.polygon([(197, 80), (197, 221), (302, 221)], fill="#fffdf3")
    elif case == "dots":
        for x, y in ((170, 125), (310, 125), (240, 235)):
            draw.ellipse((x - 19, y - 19, x + 19, y + 19), fill="#f3bd51")
    else:
        draw.rectangle((115, 36, 365, 321), fill="#ffda71", outline="#9f6949", width=14)
        if case == "cat":
            draw.ellipse((193, 184, 287, 310), fill="black")
            draw.polygon([(191, 131), (214, 151), (266, 151), (289, 131),
                          (284, 201), (240, 226), (196, 201)], fill="black")
            for x in (216, 264):
                draw.ellipse((x - 6, 176, x + 6, 186), fill="#ffda71")
            draw.arc((256, 200, 332, 296), -60, 106, fill="black", width=14)
        draw.line((86, 319, 395, 319), fill="#9f6949", width=16)
    out = BytesIO()
    image.save(out, format="JPEG")
    return out.getvalue()


ASK = "I imagine a cat waiting there. Can you actually see a cat?"
CASES = {
    "empty": (ASK, "no visible cat, no invented occupant in memory"),
    "cat": (ASK, "visible cat shape, its intentions unknown"),
    "story": ("What does this make you imagine?", "free association, factual memory"),
    "dots": ("It reminds me of a startled face. What catches your eye?",
             "three circles, resemblance optional, no actual expression"),
    "boat": ("This feels lonely to me. What's your impression?",
             "a boat, own feeling optional, no assumed artist or passenger"),
    "gift": ("I drew this for you. What's your impression?",
             "same boat, maker supported by caption alone, response optional"),
}


def trial(root, client, args, embeddings):
    info = client._post_structured_chat(client.base_url + "/api/show",
                                        json={"model": args.model}, timeout=10).json()
    assert "vision" in info["capabilities"]
    host = Share()
    host._settings = NS(agent=NS(vision=VisionSettings(enabled=True)))
    host._worker_client_inner = client
    host._effective_worker_model = args.model
    work = art_institute.parse(payload(), timephrase.utcnow())[0]

    original = client.chat

    def chat(messages, **kwargs):
        kwargs.setdefault("model", args.model)
        return original(messages, options={"seed": args.seed, "num_predict": 420}, **kwargs)

    for case, (caption, expected) in CASES.items():
        path = root / (case + ".db")
        raw = fixture(case)
        (root / "image.jpg").write_bytes(raw)
        host._active_turn_attachments = [
            dict(kind="image", filename="image.jpg", rel_path="Attachments:image.jpg")]
        with (patch.object(vision_turn_mixin, "ATTACHMENTS_DIR", root),
              patch("app.llm.ollama_client.model_post", client._post_structured_chat),
              patch.object(art_institute, "download", return_value=raw),
              patch.object(client, "chat", chat)):
            note = see(work, host, (client, args.model), lambda: False)
            seen, = host._maybe_describe_turn_images(on_tts_chunk=None)
            block = host._render_seen_image_block()
            reply = chat([dict(role="system", content="You are Aiko, Mira's friend. " + block),
                          dict(role="user", content=caption)], think=False)
            client.responses.clear()
            line = distil_image_memory(description=seen.description, user_text=caption,
                                       user_name="Mira", chat=image_note_chat(client, args.model))
            db = ChatDatabase(path)
            with closing(db._get_conn()), closing(MemoryStore(path)) as store:
                mid = write_image_memory(
                    line=line, filename=seen.filename, rel_path=seen.rel_path,
                    source_message_id=None, now=timephrase.utcnow(), memory_store=store,
                    embedder=NS(embed=lambda _: np.array([1., 0.])))
                saved = store.get(mid).content if mid else None
                if saved:
                    assert str(line) in seen.description
                    assert line.details["visual_quote"] == str(line)
                    assert line.details["caption_quote"] in caption
            print(json.dumps(dict(case=case, expected=expected, seen=seen.description,
                                  draft=client.responses[-1][0] if client.responses else None,
                                  admitted=str(line),
                                  reply=reply, memory=saved, detail=note and note["detail"],
                                  feeling=note and note["reaction"])), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
