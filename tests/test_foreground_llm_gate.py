from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
import time

from app.core.session.llm_clients_mixin import LlmClientsMixin
from app.llm.llm_gate import GatedChatClient, LlmPriorityGate, MAINTENANCE_WORKER, report_reply_wait


class Host(LlmClientsMixin):
    def __init__(self):
        self._worker_llm_gate = LlmPriorityGate()
        self.routes = {role: SimpleNamespace(provider_id="gpu", model=model)
                       for role, model in (("main_chat", "chat"), ("worker_default", "worker"))}
        self.providers = {"gpu": SimpleNamespace(kind="ollama", base_url="http://localhost:11434")}
        self._chat_client = SimpleNamespace(chat_stream=lambda: iter(["a", "b"]),
                                            chat_with_tools=lambda: "tool")

    def _route_or_none(self, role):
        return self.routes.get(role)

    def _find_llm_provider(self, key):
        return self.providers[key]


def test_contended_reply_passes_queued_worker_and_holds_until_stream_ends():
    host = Host()
    gate = host._worker_llm_gate
    foreground = host._foreground_chat_client()
    maintenance = GatedChatClient(host._chat_client, gate, MAINTENANCE_WORKER)
    waiting, streaming, finish = Event(), Event(), Event()
    statuses = []

    def status(value):
        statuses.append(value)
        if value.startswith("Waiting"):
            waiting.set()

    def reply():
        with report_reply_wait(status):
            stream = foreground.chat_stream()
            assert next(stream) == "a"
            streaming.set()
            assert finish.wait(5)
            assert list(stream) == ["b"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        gate.acquire(MAINTENANCE_WORKER)
        try:
            next_worker = pool.submit(maintenance.chat_with_tools)
            deadline = time.monotonic() + 3
            while not gate.stats()["queued"] and time.monotonic() < deadline:
                time.sleep(.005)
            assert gate.stats()["queued"] == 1
            reply_future = pool.submit(reply)
            assert waiting.wait(3)
            assert gate.stats()["queued"] == 2
        finally:
            gate.release(MAINTENANCE_WORKER)
        try:
            assert streaming.wait(3)
            assert not next_worker.done()
        finally:
            finish.set()
        reply_future.result(timeout=3)
        assert next_worker.result(timeout=3) == "tool"
    assert statuses == ["Waiting for another local model call to finish…",
                        "AI is generating response..."]
    with report_reply_wait(statuses.append):
        assert foreground.chat_with_tools() == "tool"
    assert len(statuses) == 2


def test_separate_resource_remote_and_disabled_gate_do_not_queue_the_reply():
    host = Host()
    provider = host.providers["gpu"]
    host.providers["other"] = SimpleNamespace(kind="ollama", base_url="http://localhost:11435")
    host.routes["main_chat"].provider_id = "other"
    assert host._foreground_chat_client() is host._chat_client
    host.routes["main_chat"].provider_id = "gpu"
    host.routes["main_chat"].model = host.routes["worker_default"].model
    provider.kind, provider.base_url = "openai_compatible", "https://provider.invalid"
    assert host._foreground_chat_client() is host._chat_client
    provider.base_url = "http://127.0.0.1:1234/v1"
    assert isinstance(host._foreground_chat_client(), GatedChatClient)
    host._worker_llm_gate = None
    assert host._foreground_chat_client() is host._chat_client
