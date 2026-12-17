"""Fictional transports and policy replies only."""

import threading
from types import SimpleNamespace

import pytest

from app.core.live.controller import LivePolicyController
from app.core.live.proposal import LIVE_POLICY_JSON_SCHEMA, sanitize_arguments
from app.core.persona.avatar_actions import chat_actions
from app.core.services.response_text_service import extract_motion_commands, strip_all_meta_tags
from app.core.session.avatar_mixin import AvatarMixin
from app.core.session.inner_life_part1 import InnerLifePart1Mixin
from app.web.server import _Hub
from test_live_mode_pass7 import _FakePolicyClient, _frame, _route
from test_web_server_presence_activity import _build_client


def test_websocket_negotiation_and_fallback():
    client, session = _build_client()
    menu = session.bind_avatar_actions.call_args.args[0]
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "presence", "visible": True})

        def send(renderer, revision):
            ws.send_json({
                "type": "avatar_actions", "renderer": renderer, "version": 1,
                "revision": revision, "actions": ["wave", "unknown"],
            })
            ws.send_json({"type": "ping"})
            while ws.receive_json()["type"] != "pong":
                pass
            return menu()

        assert send("3d", 3) == ("wave",)
        assert not send("2d", 4)
        assert not send("3d", 3)
        assert send("3d", 5)
    assert not menu()


def test_only_the_active_display_offers_moves():
    hub = _Hub()
    pc, phone = object(), object()
    hub.add(pc, "pc")
    hub.add(phone, "phone")
    report = {"version": 1, "revision": 0}
    hub.set_avatar_actions(pc, {**report,
        "renderer": "3d", "actions": ["wave", "wave", "invent", "rest_chin", ["sit"]],
    })
    assert not hub.avatar_actions()
    hub.set_client_presence("pc", True)
    assert hub.avatar_actions() == ("wave", "rest_chin")
    hub.set_client_presence("phone", True)
    assert not hub.avatar_actions()
    done = threading.Event()
    hub.note_chat_display(pc, done)
    hub.claim_voice("phone")
    assert hub.avatar_actions()
    done.set()
    assert not hub.avatar_actions()
    hub.set_client_presence("phone", False)
    assert hub.avatar_actions()
    hub.set_avatar_actions(pc, {**report, "renderer": "2d", "actions": ["wave"]})
    assert not hub.avatar_actions()
    hub.discard(pc)
    hub.set_avatar_actions(pc, {**report, "renderer": "3d", "actions": ["wave"]})
    assert not hub.avatar_actions()


@pytest.mark.parametrize("entry", ["Alexia.model3.json", ""])
def test_inline_discovery_speech_stripping_and_dispatch_recheck(entry):
    host = AvatarMixin()
    host._avatar = SimpleNamespace(
        entry_filename=entry, capabilities={}, motions={},
    )
    events = []
    host._avatar_motion_listeners = [events.append]
    flags = InnerLifePart1Mixin._avatar_capabilities
    assert not chat_actions(flags(host))
    host.bind_avatar_actions(lambda: ("sit_crossed", "outside", "rest_chin"))
    menu = chat_actions(flags(host))
    assert "rest_chin" in menu and "outside" not in menu and "wave" not in menu
    text = "Hmm. [[motion:rest_chin]]"
    assert strip_all_meta_tags(text).strip() == "Hmm."
    for name, _ in extract_motion_commands(text):
        host._emit_avatar_motion(name)
    host._emit_avatar_motion("wave")
    host.bind_avatar_actions(lambda: ())
    host._emit_avatar_motion("rest_chin")
    assert events == [{"name": "rest_chin", "group": "native", "index": 0}]


@pytest.mark.parametrize("movement", [
    "rub_eyes", "hold_book", "stretch", "sip_tea", "giggle",
    "bashful", "skeptical", "pout", "beam", "awestruck", "smirk", "relieved",
    "playful_wink", "side_eye", "oops", "all_ears", "sympathy",
    "aha", "little_shrug", "cheer_on",
    "grateful", "gentle_no", "peace_sign", "pinky_promise",
])
def test_native_actions_require_a_current_offer(movement):
    host = AvatarMixin()
    host._avatar = SimpleNamespace(entry_filename="", capabilities={}, motions={})
    events = []
    host._avatar_motion_listeners = [events.append]
    host.bind_avatar_actions(lambda: (movement,))
    tag = "[[motion:" + movement + "]]"
    assert tag in chat_actions(InnerLifePart1Mixin._avatar_capabilities(host))
    assert strip_all_meta_tags("Oh! " + tag).strip() == "Oh!"
    assert sanitize_arguments("react_affectively", {"movement": movement})["movement"] == movement
    for name, _ in extract_motion_commands(tag):
        host._emit_avatar_motion(name)
    host.bind_avatar_actions(lambda: ())
    host._emit_avatar_motion(movement)
    assert events == [{"name": movement, "group": "native", "index": 0}]


@pytest.mark.parametrize("mode", ["play", "switched", "2d", "stale", "blocked"])
@pytest.mark.parametrize("movement", ["wave", "beam", "little_shrug", "pinky_promise"])
def test_real_live_policy_path_with_fake_model(mode, movement):
    frame = _frame()
    client = _FakePolicyClient({
        "snapshot_generation": frame.generation,
        "selected_urge_id": None,
        "intent": "wait" if mode == "blocked" else "react_affectively",
        "arguments": {"movement": movement},
        "reason_code": "hello", "context_refs": [],
    })
    events = []

    def moves():
        return () if mode == "2d" or (mode == "switched" and client.calls) else (movement,)

    controller = LivePolicyController(
        route_provider=_route,
        generation_provider=lambda: int(mode == "stale" and bool(client.calls)),
        movements=moves, on_movement=events.append,
    )
    controller._infer(
        frame, trigger_kind="silence.wake", prompt_input={}, user_intent=False,
        started_generation=0, cancel=threading.Event(), client=client,
    )
    call = client.calls[0]
    props = call["json_schema"]["properties"]["arguments"]["properties"]
    assert ("arguments.movement" in str(call["messages"])) == (mode != "2d")
    assert ("movement" in props) == (mode != "2d")
    if mode != "2d":
        assert props["movement"]["enum"] == [movement]
    assert "movement" not in LIVE_POLICY_JSON_SCHEMA["properties"]["arguments"]["properties"]
    assert events == ([movement] if mode == "play" else []), controller.last_proposal
    assert not sanitize_arguments("react_affectively", {"movement": "invent"})
