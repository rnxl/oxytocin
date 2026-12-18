"""Native Oxytocin conversation and human-input behavior with an isolated Hermes home."""

import pytest

from integrations.freefall.desktop.runtime import Runtime


def test_chat_reuses_agent_and_persists_conversation():
    events = []
    created = []

    class Agent:
        def __init__(self, **kwargs):
            self.stream_delta_callback = kwargs["stream_delta_callback"]
            self.options = kwargs
            created.append(self)

        def run_conversation(self, text, conversation_history):
            self.stream_delta_callback(None)
            self.stream_delta_callback("A streamed reply")
            return {"final_response": "Finished", "messages": [*conversation_history, {"role": "user", "content": text}]}

        def interrupt(self, **kwargs):
            return True

    runtime = Runtime(lambda event, data: events.append((event, data)), agent_factory=Agent)
    runtime.selected = {"name": "fixture-vlm", "endpoint": "http://127.0.0.1:1234/v1", "server": "ollama", "context_length": 8192}
    chat_id = runtime.new_chat()["chat"]["id"]
    runtime.send(chat_id, "First task")
    runtime.send(chat_id, "Continue")
    assert len(created) == 1
    assert created[0].options["max_tokens"] == 2048
    assert created[0].options["request_overrides"]["reasoning_effort"] == "none"
    assert len(runtime.chats[chat_id]["history"]) == 2
    restored = Runtime(lambda *_: None)
    assert restored.chats[chat_id]["messages"][0]["text"] == "First task"
    assert not any(event == "delta" for event, _ in events)
    assert restored.chats[chat_id]["messages"][-1]["text"] == "Finished"
    runtime.pool.shutdown(wait=True)
    restored.pool.shutdown(wait=True)


def test_native_question_roundtrip_and_stop(monkeypatch):
    events = []
    runtime = None

    def emit(event, data):
        events.append(event)
        if event == "question":
            runtime.answer(data["id"], {"outcome": "submitted", "answers": {"q0": "Yes"}})

    runtime = Runtime(emit)
    calls = []
    monkeypatch.setattr(runtime, "call_desktop", lambda name: calls.append(name))
    reply = runtime.ask([{"qid": "q0", "question": "Allow this action?", "choices": ["Yes", "No"]}])
    assert reply["answers"]["q0"] == "Yes"
    assert [event for event in events if event.startswith("question")] == ["question", "question_closed"]
    runtime.stop()
    assert runtime.stopped and calls == ["desktop_stop"]
    with pytest.raises(ValueError, match="expired"):
        runtime.answer("old-confirmation", {})
    runtime.pool.shutdown(wait=True)


def test_missing_model_refuses_a_task_without_changing_chat():
    runtime = Runtime(lambda *_: None)
    chat_id = runtime.new_chat()["chat"]["id"]
    with pytest.raises(ValueError, match="Connect a local vision model"):
        runtime.send(chat_id, "Do something")
    assert runtime.chats[chat_id]["messages"] == []
    runtime.pool.shutdown(wait=True)
