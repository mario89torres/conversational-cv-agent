"""Streaming real, tope diario e interfaz web. Sin red: Gemini se simula con httpx.MockTransport."""
import json
import os

os.environ["MOCK_LLM"] = "1"
os.environ.pop("API_KEY", None)

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402

client = TestClient(main.app)
_RealAsyncClient = httpx.AsyncClient


def sse_events(text):
    out = []
    for block in text.strip().split("\n\n"):
        data = [line[5:].strip() for line in block.split("\n") if line.startswith("data:")]
        if data:
            out.append(json.loads(data[0]))
    return out


def fake_gemini(monkeypatch, handler):
    """Routes every httpx.AsyncClient created by the app through `handler`."""
    monkeypatch.setattr(main, "MOCK_LLM", False)
    monkeypatch.setattr(main, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(main, "MODELS", ["model-a", "model-b"])
    monkeypatch.setattr(main.httpx, "AsyncClient",
                        lambda **kw: _RealAsyncClient(transport=httpx.MockTransport(handler), **kw))


def test_chat_ui_is_served_at_root():
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/v1/responses" in r.text and "stream: true" in r.text


def test_agent_card_only_advertises_auth_when_required(monkeypatch):
    assert "security" not in client.get("/.well-known/agent-card.json").json()
    monkeypatch.setattr(main, "API_KEY", "secret")
    assert "security" in client.get("/.well-known/agent-card.json").json()


def test_mock_stream_sends_several_deltas_then_completed():
    r = client.post("/v1/responses", json={"input": "Tell me about his RAG work please", "stream": True})
    ev = sse_events(r.text)
    deltas = [e for e in ev if e["type"] == "response.output_text.delta"]
    assert len(deltas) > 1
    assert ev[-1]["type"] == "response.completed"
    assert ev[-1]["response"]["output"][0]["content"][0]["text"] == "".join(d["delta"] for d in deltas)


def test_real_gemini_stream_is_forwarded_chunk_by_chunk(monkeypatch):
    seen = []

    def handler(request):
        seen.append(str(request.url))
        body = (
            'data: {"candidates":[{"content":{"parts":[{"text":"Mario led "}]}}]}\n\n'
            'data: {"candidates":[{"content":{"parts":[{"text":"12 engineers."}]}}],'
            '"usageMetadata":{"promptTokenCount":900,"candidatesTokenCount":6}}\n\n'
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    fake_gemini(monkeypatch, handler)
    r = client.post("/v1/responses", json={"input": "Has he led teams?", "stream": True})
    ev = sse_events(r.text)
    assert [e["delta"] for e in ev if e["type"] == "response.output_text.delta"] == ["Mario led ", "12 engineers."]
    final = ev[-1]["response"]
    assert ev[-1]["type"] == "response.completed"
    assert final["usage"] == {**final["usage"], "input_tokens": 900, "output_tokens": 6, "total_tokens": 906}
    assert "streamGenerateContent" in seen[0] and "alt=sse" in seen[0]


def test_falls_back_to_second_model_when_first_fails(monkeypatch):
    def handler(request):
        if "model-a" in str(request.url):
            return httpx.Response(404, text="not found")
        return httpx.Response(200, text='data: {"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}\n\n')

    fake_gemini(monkeypatch, handler)
    ev = sse_events(client.post("/v1/responses", json={"input": "hi", "stream": True}).text)
    assert ev[-1]["type"] == "response.completed"
    assert ev[-1]["response"]["output"][0]["content"][0]["text"] == "ok"


def test_upstream_down_returns_500_before_opening_the_stream(monkeypatch):
    fake_gemini(monkeypatch, lambda request: httpx.Response(503, text="unavailable"))
    r = client.post("/v1/responses", json={"input": "hi", "stream": True})
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "upstream_unavailable"


def test_daily_cap_protects_the_quota(monkeypatch):
    monkeypatch.setattr(main, "DAILY_REQUEST_CAP", 2)
    monkeypatch.setattr(main, "_daily", {"day": "", "count": 0})
    codes = [client.post("/v1/responses", json={"input": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.post("/v1/responses", json={"input": "hi"}).json()["error"]["code"] == "daily_limit"
