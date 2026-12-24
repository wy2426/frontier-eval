from __future__ import annotations

import json

import httpx
import pytest

from frontiereval.providers import (
    AnthropicProvider,
    CompletionRequest,
    OpenAICompatibleProvider,
    ProviderError,
    ScriptedProvider,
)


def test_openai_provider_reads_real_protocol_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["Authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == "demo-model"
        assert body["messages"][-1]["content"] == "What is 2+2?"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "4"}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 1},
            },
        )

    provider = OpenAICompatibleProvider(
        base_url="https://example.test/v1",
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    )
    result = provider.complete(CompletionRequest(prompt="What is 2+2?", model_id="demo-model"))
    assert result.text == "4"
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 1
    assert "authorization" not in json.dumps(result.raw).lower()


def test_openai_provider_requires_key():
    provider = OpenAICompatibleProvider(base_url="https://example.test/v1", api_key=None)
    with pytest.raises(ProviderError, match="API key is missing"):
        provider.complete(CompletionRequest(prompt="hi", model_id="demo"))


def test_openai_provider_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid_api_key"})

    provider = OpenAICompatibleProvider(
        base_url="https://example.test/v1",
        api_key="bad",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ProviderError, match="HTTP 401"):
        provider.complete(CompletionRequest(prompt="hi", model_id="demo"))


def test_anthropic_provider_reads_protocol_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/v1/messages")
        assert request.headers["x-api-key"] == "anth-key"
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "Paris"}],
                "usage": {"input_tokens": 8, "output_tokens": 1},
            },
        )

    provider = AnthropicProvider(
        base_url="https://example.test",
        api_key="anth-key",
        transport=httpx.MockTransport(handler),
    )
    result = provider.complete(CompletionRequest(prompt="Capital of France?", model_id="claude-test"))
    assert result.text == "Paris"
    assert result.prompt_tokens == 8


def test_scripted_provider_is_explicit_fixture():
    provider = ScriptedProvider(answers={"ping": "pong"})
    result = provider.complete(CompletionRequest(prompt="ping", model_id="fixture"))
    assert result.text == "pong"
    assert result.raw["scripted"] is True
