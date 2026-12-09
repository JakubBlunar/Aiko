"""Compare installed Ollama models on fictional extraction, vision and native tools.

Run with python -m scripts.worker_model_trial --model TAG. Output is JSON lines.
Use workflow_switch_replay separately for a complete agentic job.
"""
import argparse
from datetime import datetime, timezone
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageDraw
import requests

from app.core.infra import timephrase
from app.core.infra.settings import OllamaSettings
from app.core.vision.image_describe import describe_image_bytes
from scripts.companion_pattern_replay import (
    BASE, PATTERNS, LocalEmbeddings, extraction_matches, extraction_replay,
)
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model
from scripts.workflow_replay_runner import DISTILL_SAMPLING

CONTEXT = 65536
EMBED = "qwen3-embedding:0.6b"
TOOL = {"type": "function", "function": {
    "name": "lookup_bin", "description": "Look up a fictional parcel's assigned bin.",
    "parameters": {"type": "object", "properties": {"parcel": {"type": "string"}},
                   "required": ["parcel"]},
}}
# A second occasion for the same admission contracts, with different subjects
# and phrasing. Use the existing case keys to score the stored record types.
HOLDOUT = {
    "new_name": ("shared_term", (
        ("assistant", "Let's call checking empty costume pockets a pocket parade."),
        ("user", "Yes, pocket parade is our name for checking the empty costume pockets."),
    )),
    "separate_appointment": ("event", (
        ("assistant", "How about calling the spare backdrop the moon curtain?"),
        ("user", "Skip the nickname for this one. I booked the costume fitting for December 8."),
    )),
    "reported_result": ("strategy", (
        ("user", "I need to stop the carved tiles slipping using only the existing supplies."),
        ("assistant", "Place the felt offcuts beneath the tray."),
        ("user", "I put the felt offcuts beneath the tray. That fixed the slipping tiles."),
    )),
    "plan_only": (None, (
        ("user", "The carved tiles keep slipping. I only have the existing supplies."),
        ("assistant", "Place the felt offcuts beneath the tray."),
        ("user", "I haven't tested that yet. I'll try the felt at the next rehearsal."),
    )),
}

# Unseen occasions for confirming a profile selected on the costume/tile histories.
CONFIRMATION = {
    "new_name": ("shared_term", (
        ("assistant", "Shall we call counting the spare ferry tickets a gull count?"),
        ("user", "Yes. A gull count means counting our spare ferry tickets."),
    )),
    "separate_appointment": ("event", (
        ("assistant", "Could we call this batch of postcards the harbor flock?"),
        ("user", "I'd leave this batch unnamed. "
                 "My postcard printing slot is booked for December 8."),
    )),
    "reported_result": ("strategy", (
        ("user", "I need to prevent ribbon tangles using only the existing supplies."),
        ("assistant", "Wind each ribbon around a spare cardboard divider."),
        ("user", "I wound them around the spare cardboard dividers. That stopped the tangles."),
    )),
    "plan_only": (None, (
        ("user", "The display ribbons keep getting tangled."),
        ("assistant", "You could wind each ribbon around a spare cardboard divider."),
        ("user", "I still haven't tried it. I plan to test it when the display comes down."),
    )),
}


class TrialClient(LoopbackPolicyClient):
    def __init__(self, http, model, seed, sampling):
        super().__init__(OllamaSettings(BASE, chat_model=model, context_window=CONTEXT), BASE, http)
        self.seed = seed
        self.sampling = sampling
        self.responses = []
        self.attempts = []

    def _post_structured_chat(self, url, **kwargs):
        payload = kwargs["json"]
        payload["options"].update(self.sampling, seed=self.seed)
        response = super()._post_structured_chat(url, **kwargs)
        response.raise_for_status()
        body = response.json()
        self.attempts.append({"think": payload.get("think"), "options": payload["options"],
                              "stop": body.get("done_reason"),
                              "input": body.get("prompt_eval_count"),
                              "generated": body.get("eval_count"),
                              "ms": round(body.get("total_duration", 0) / 1e6)})
        return response

    def chat_json(self, *args, **kwargs):
        content, usage = super().chat_json(*args, **kwargs)
        self.responses.append((content, usage.done_reason))
        return content, usage


def vision(client, model, left, right):
    canvas = Image.new("RGB", (480, 240), "white")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((30, 45, 180, 195), fill=left)
    draw.ellipse((300, 45, 450, 195), fill=right)
    with io.BytesIO() as data:
        canvas.save(data, format="PNG")
        result = describe_image_bytes(
            data.getvalue(), client=client, model=model, max_edge=1024,
            prompt="What color is the square? Answer with one color word.",
        )
    return {"answer": result.description,
            "passed": result.description.strip(" .!\n").casefold() == left}


def native_tools(client):
    messages = [{"role": "user", "content": "Look up the bin for parcel LARK-82."}]
    first = client.chat_with_tools(messages, tools=[TOOL], think=False)
    calls = [{"function": {"name": c.name, "arguments": c.arguments}} for c in first.tool_calls]
    correct = calls == [{"function": {"name": "lookup_bin", "arguments": {"parcel": "LARK-82"}}}]
    if not correct:
        return {"calls": calls, "answer": first.content, "passed": False}
    messages.extend([{"role": "assistant", "content": first.content, "tool_calls": calls},
                     {"role": "tool", "tool_name": "lookup_bin", "content": "bin: Indigo-37"}])
    final = client.chat_with_tools(messages, tools=[TOOL], think=False)
    return {"calls": calls, "answer": final.content,
            "passed": not final.tool_calls and "indigo-37" in final.content.casefold()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--seed", type=int, default=71)
    parser.add_argument("--distill-sampling", action="store_true",
                        help="Override worker decoding with the publisher's sampling profile.")
    parser.add_argument("--temperature", type=float, help="Override just the sampling temperature.")
    parser.add_argument("--extraction-token-cap", type=int,
                        help="Override the total Ollama output cap after prompt packing.")
    parser.add_argument("--no-extractor-thinking", action="store_true",
                        help="Disable extractor reasoning at the same context and answer budget.")
    fixtures_group = parser.add_mutually_exclusive_group()
    fixtures_group.add_argument("--heldout-extraction", action="store_true",
                                help="Use four independent histories for the extraction checks.")
    fixtures_group.add_argument("--confirmation-extraction", action="store_true",
                                help="Use the ferry, postcard and ribbon histories.")
    parser.add_argument("--sections", nargs="+", choices=("extraction", "vision", "tools"),
                        default=["extraction", "vision", "tools"])
    args = parser.parse_args()
    if args.temperature is not None and not 0 <= args.temperature <= 2:
        parser.error("--temperature must be between 0 and 2")
    if args.extraction_token_cap is not None and (
        args.sections != ["extraction"] or args.extraction_token_cap < 1
    ):
        parser.error("--extraction-token-cap needs --sections extraction and a positive cap")
    decoding = dict(DISTILL_SAMPLING) if args.distill_sampling else {}
    if args.temperature is not None:
        decoding["temperature"] = args.temperature
    if args.extraction_token_cap is not None:
        decoding["num_predict"] = args.extraction_token_cap
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    errors = 0
    with (requests.Session() as http, TemporaryDirectory(dir=scratch, prefix="trial-") as root,
          timephrase.scoped_now(lambda: datetime(2026, 11, 22, 12, tzinfo=timezone.utc))):
        client = TrialClient(http, args.model, args.seed, decoding)
        require_local_model(http, BASE, args.model)
        jobs = []
        if "extraction" in args.sections:
            require_local_model(http, BASE, EMBED)
            embeddings = LocalEmbeddings(http, EMBED)
            fixtures = HOLDOUT if args.heldout_extraction else PATTERNS
            if args.confirmation_extraction:
                fixtures = CONFIRMATION
            for name, fixture in fixtures.items():
                jobs.append((name, extraction_replay, (Path(root), client, args.model, embeddings),
                             {"think": not args.no_extractor_thinking,
                              "context_window": CONTEXT, "max_tokens": 4096,
                              "cases": {name: fixture}}))
        if "vision" in args.sections:
            for left, right in (("red", "blue"), ("blue", "red")):
                jobs.append((f"vision-{left}", vision, (client, args.model, left, right), {}))
        if "tools" in args.sections:
            jobs.append(("tools", native_tools, (client,), {}))
        with patch("app.llm.ollama_client.requests.post", client._post_structured_chat):
            for name, run, params, options in jobs:
                client.attempts.clear()
                try:
                    result = run(*params, **options)
                    if name in PATTERNS:
                        result = result[name]
                        result["passed"] = extraction_matches(name, result)
                    errors += result.get("passed") is False
                except (requests.RequestException, RuntimeError) as exc:
                    result = {"error": str(exc)}
                    errors += 1
                print(json.dumps({"model": args.model, "case": name, "seed": args.seed,
                                  "heldout_extraction": args.heldout_extraction,
                                  "confirmation_extraction": args.confirmation_extraction,
                                  "attempts": client.attempts, "result": result}), flush=True)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
