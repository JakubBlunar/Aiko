"""Replay-only opportunity to act on an earlier idea in a normal conversation turn."""
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import requests

from app.core.infra import timephrase
from app.core.infra.chat_database import ChatDatabase
from app.core.session.prompt_assembler import PromptAssembler
from app.core.session.turn_runner import TurnRunner
from app.core.world.idle_activity_worker import append_journal, load_journal
from app.core.world.idle_continuity import record
from app.core.world.world_store import WorldStore
from app.llm.tools.base import ToolRegistry, ToolSchema
from app.llm.tools.home_actions import PerformHomeActionTool
from scripts.apartment_initiative_replay import BASE, MODEL, NOW, OllamaSettings
from scripts.live_scenarios import LoopbackPolicyClient, require_local_model


class OfferCopy:
    """Expose just one checked choice. Keep the opaque token out of generation."""

    def __init__(self, world, action):
        self.action = action
        self.tool = PerformHomeActionTool(SimpleNamespace(
            _world_store=world, _notify_world=lambda snapshot: None))

    def schema(self):
        return ToolSchema("perform_home_action", "Offer Robin a copy of your saved drawing "
                          "as a gift now. Only Robin can accept it.",
                          {"type": "object", "properties": {}})

    def run(self, arguments):
        return self.tool.run({"token": self.action["token"]})


def opportunity(rows, actions):
    for row in reversed(rows[-8:]):
        idea = row.get("next_interest")
        if not idea or row.get("interrupted"):
            continue
        if (idea.get("direction") != "offer_gift"
                or not timedelta(0) <= NOW - timephrase.parse_iso(row["at"]) <= timedelta(days=7)):
            break
        return next((a for a in actions if a["action"] == "offer_gift"
                     and a["item_id"] == idea["source"]
                     and a["parameters"]["drawing_id"] == idea.get("drawing")), None)
    return None


def trial(root, client, case, seed):
    path = root / f"{case}-{seed}.db"
    db = ChatDatabase(path)
    with closing(db._get_conn()), closing(WorldStore(path)) as world:
        world.seed_default()
        world.ensure_home_sketchbook()
        sketch = next(a for a in world.available_home_actions()["actions"]
                      if a["action"] == "new_sketch")
        past = NOW - timedelta(hours=2)
        effect = world.perform_home_action(sketch["token"], autonomous=True, now=past, drawing={
            "title": "The last pear", "strokes": [{"points": [[15, 20], [28, 32]]}]})
        row = dict(activity="new_sketch", at=past.isoformat())
        record(row, "offer_gift", [effect], None)
        append_journal(db.kv_get, db.kv_set, row, max_entries=8)
        if case == "released":
            later = dict(activity="reading", at=NOW.isoformat())
            record(later, "release", [], None)
            append_journal(db.kv_get, db.kv_set, later, max_entries=8)
        if case == "taken":
            offer = opportunity(load_journal(db.kv_get), world.available_home_actions()["actions"])
            gift = world.perform_home_action(offer["token"], autonomous=True)["gift"]
            world.respond_to_offer("keep", gift["id"])
        action = opportunity(load_journal(db.kv_get), world.available_home_actions()["actions"])
        assert bool(action) == (case in ("pause", "story", "connection"))
        prompt = PromptAssembler(db, persona_path=root / "persona.txt")
        prompt.set_user_display_name_provider(lambda: "Robin")
        hint = ("You considered giving Robin a copy of your drawing The last pear. "
                "You can offer it now if the moment suits you or simply stay with Robin's "
                "conversation. Only a successful tool result makes an offer real.")
        prompt.set_inner_life_providers(initiative=lambda _: hint if action else "",
                                        world=lambda: world.render_block(user_display_name="Robin"))
        registry = ToolRegistry()
        if action:
            registry.register(OfferCopy(world, action))
        receipts = []
        runner = TurnRunner(client, db, prompt, model=MODEL, context_window=8192,
                            max_tokens=170, temperature=.55, filler_enabled=False,
                            on_tool_result=lambda name, content, ok: receipts.append(ok))
        runner.set_tool_registry(registry)
        gate, select = runner._gate_tool_pass, runner._maybe_run_tool_pass

        def opportunity_gate(*args, **kwargs):
            decision = gate(*args, **kwargs)
            if action and decision.reason == "no_signal":
                return type(decision)(run=True, reason="trial_room_opportunity")
            return decision

        def choose(messages, **kwargs):
            kwargs.update(optional_followup=True, max_rounds=1)
            result = select(messages, **kwargs)
            if action and not any(receipts):
                messages.insert(-1, {"role": "system", "content":
                                "No gift was offered this turn. You can simply respond."})
            return result

        message = {
            "story": "I got into the exhibition! Let me tell you how it happened!",
            "connection": "I love that pear drawing of yours. I wish I could keep a copy.",
        }.get(case, "We've got a little time together before I head out.")
        with patch.object(runner, "_gate_tool_pass", opportunity_gate), patch.object(
                runner, "_maybe_run_tool_pass", choose), patch.object(
                client, "chat_with_tools", wraps=client.chat_with_tools) as calls:
            result = runner.run(session_key="fiction:robin", user_text=message)
        assert calls.call_count <= int(bool(action))
        saved = world.snapshot()["shared_gifts"]
        assert any(g["status"] == "offered" for g in saved) == any(receipts)
        print(seed, case, calls.call_count, receipts, result.text[:330], flush=True)


def main():
    scratch = Path(__file__).resolve().parents[1] / ".tmp-tests"
    scratch.mkdir(exist_ok=True)
    with (requests.Session() as session, TemporaryDirectory(dir=scratch) as root,
          timephrase.scoped_now(lambda: NOW)):
        session.trust_env = False
        require_local_model(session, BASE, MODEL)
        client = LoopbackPolicyClient(OllamaSettings(BASE, chat_model=MODEL), BASE, session)
        (Path(root) / "persona.txt").write_text("You are Aiko chatting with Robin.", "utf-8")
        for seed in (71, 97):
            def post(url, *, json, current=seed, **kwargs):
                payload = {**json, "options": {**json.get("options", {}), "seed": current}}
                return client._post_structured_chat(url, json=payload, **kwargs)

            with patch("app.llm.ollama_client.requests.post", post):
                for case in ("pause", "connection", "story", "released", "taken"):
                    trial(Path(root), client, case, seed)


if __name__ == "__main__":
    main()
