import json

import httpx

from app.llm.ollama_client import OllamaClient


def test_ollama_client_sends_chat_payload_with_schema_format():
    seen_payloads = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_payloads.append(json.loads(request.content))
        assert str(request.url) == "http://ollama.local/api/chat"
        return httpx.Response(200, json={"message": {"content": '{"intent":"chat"}'}})

    client = OllamaClient(
        base_url="http://ollama.local",
        model="deepseek-r1:14b",
        fallback_model="deepseek-r1:32b",
        timeout_seconds=120,
        temperature=0.1,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    content = client.chat(
        messages=[{"role": "user", "content": "你好"}],
        format_schema={"type": "object"},
    )

    assert content == '{"intent":"chat"}'
    assert seen_payloads == [
        {
            "model": "deepseek-r1:14b",
            "messages": [{"role": "user", "content": "你好"}],
            "stream": False,
            "options": {"temperature": 0.1},
            "format": {"type": "object"},
        }
    ]


def test_ollama_client_uses_fallback_model_when_primary_fails():
    models = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        models.append(payload["model"])
        if payload["model"] == "deepseek-r1:14b":
            return httpx.Response(500, json={"error": "primary failed"})
        return httpx.Response(200, json={"message": {"content": "fallback ok"}})

    client = OllamaClient(
        base_url="http://ollama.local/",
        model="deepseek-r1:14b",
        fallback_model="deepseek-r1:32b",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    assert client.chat(messages=[{"role": "user", "content": "你好"}]) == "fallback ok"
    assert models == ["deepseek-r1:14b", "deepseek-r1:32b"]
