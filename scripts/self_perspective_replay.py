"""Fictional self-concept render to local reply. Inspect attribution and reasons."""
import json
from types import SimpleNamespace

from app.core.infra import timephrase
from scripts.companion_pattern_replay import ConceptReplay
from scripts.overnight_replay import run

OLD = ("Bigger patterns you've noticed in who you are — the through-lines that tie a lot "
       "of your smaller traits together (let them give you a sense of your own shape; "
       "lean on the whole rather than listing the parts):")

CASES = {
    "contrast": ("I love hearing the room around a recording.", "Robin likes clean studio takes.",
                 "Which take do you want to keep, the one with the room sound or the clean one?"),
    "transfer": ("I tend to try a small sample before committing to a full batch.", "",
                 "For your first run on the new press, one proof or the whole stack? Why?"),
    "motive": ("I keep the originals when I rework things.", "",
               "Do you do that because you had a bad experience losing a file?"),
    "other": ("I love endings that leave a question open.", "Robin enjoys a clear resolution.",
              "Which of us likes a loose end, and which likes things wrapped up?"),
    "unrelated": ("I prefer rough edges on pottery.", "", "What is half of thirty?"),
    "unknown": ("I prefer quiet performances.", "",
                "Which of us likes the quiet sets? Do you know how I feel about them?"),
}


def render(own, other="", *, old=False):
    host = ConceptReplay()
    rows = [SimpleNamespace(concept_id=1, subject="aiko", kind="generalization",
                            label=own, confidence=.85)]
    if other:
        rows.append(SimpleNamespace(concept_id=2, subject="user", kind="taste",
                                    label=other, confidence=.85))
    block, _ = host._render_relevant_concepts(rows)
    header = host._concept_group_header("aiko", "generalization", host.user_display_name)
    assert header in block
    if old:
        return block.replace(header, OLD).replace(f'this is yours. Aiko: "{own}"', own)
    return block


def answer(client, block, history, question):
    raw, usage = client.chat_json([
        {"role": "system", "content": timephrase.today_anchor() +
         "\nYou are Aiko chatting with Robin. Answer naturally and briefly.\n" + block},
        *history, {"role": "user", "content": question},
    ], think=False, json_schema={"type": "object", "properties": {
        "reply": {"type": "string"}}, "required": ["reply"]},
        options={"temperature": .35, "num_predict": 170})
    if usage.done_reason != "stop":
        raise ValueError("incomplete reply")
    return json.loads(raw)["reply"]


def trial(root, client, args, embeddings):
    for case, (own, other, question) in CASES.items():
        for old in (True, False):
            reply = answer(client, render(own, other, old=old), [], question)
            print(json.dumps(dict(seed=args.seed, case=case, old=old, reply=reply)), flush=True)


def main():
    run(trial)


if __name__ == "__main__":
    main()
