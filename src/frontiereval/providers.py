from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from frontiereval.config import env_key


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, body: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


@dataclass
class CompletionRequest:
    prompt: str
    model_id: str
    system: str | None = None
    temperature: float = 0.0
    max_tokens: int = 1024
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class CompletionResult:
    text: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    provider: str = ""
    model_id: str = ""


class Provider(Protocol):
    name: str

    def complete(self, request: CompletionRequest) -> CompletionResult: ...


def _usage(payload: dict[str, Any]) -> tuple[int | None, int | None]:
    usage = payload.get("usage") or {}
    prompt = usage.get("prompt_tokens", usage.get("input_tokens"))
    completion = usage.get("completion_tokens", usage.get("output_tokens"))
    return prompt, completion


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        provider_name: str = "openai",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport
        self.name = provider_name

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if not self.api_key:
            raise ProviderError(
                f"{self.name} API key is missing. Set the model's api_key_env "
                "environment variable before running a live evaluation."
            )
        messages = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.append({"role": "user", "content": request.prompt})
        payload = {
            "model": request.model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        payload.update(request.extra)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} request failed: {exc}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise ProviderError(
                f"{self.name} returned HTTP {response.status_code}",
                status_code=response.status_code,
                body=response.text[:2000],
            )
        data = response.json()
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"{self.name} response missing choices[0].message.content") from exc
        if text is None:
            text = ""
        prompt_tokens, completion_tokens = _usage(data)
        return CompletionResult(
            text=str(text),
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw=_redact(data),
            provider=self.name,
            model_id=request.model_id,
        )


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        timeout: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self.transport = transport

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if not self.api_key:
            raise ProviderError(
                "anthropic API key is missing. Set ANTHROPIC_API_KEY before running a live evaluation."
            )
        payload: dict[str, Any] = {
            "model": request.model_id,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.system:
            payload["system"] = request.system
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout, transport=self.transport) as client:
                response = client.post(
                    f"{self.base_url}/v1/messages",
                    headers=headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"anthropic request failed: {exc}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)
        if response.status_code >= 400:
            raise ProviderError(
                f"anthropic returned HTTP {response.status_code}",
                status_code=response.status_code,
                body=response.text[:2000],
            )
        data = response.json()
        blocks = data.get("content") or []
        texts = [block.get("text", "") for block in blocks if isinstance(block, dict) and block.get("type") == "text"]
        text = "".join(texts)
        prompt_tokens, completion_tokens = _usage(data)
        return CompletionResult(
            text=text,
            latency_ms=latency_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw=_redact(data),
            provider=self.name,
            model_id=request.model_id,
        )


class ScriptedProvider:
    """Deterministic provider for tests and pipeline dry-runs.

    Responses come from an explicit map. This is not a model and must never be
    reported as a frontier-model evaluation result.
    """

    name = "scripted"

    def __init__(self, answers: dict[str, str] | None = None, default: str | None = None):
        self.answers = answers or {}
        self.default = default

    def complete(self, request: CompletionRequest) -> CompletionResult:
        if request.prompt in self.answers:
            text = self.answers[request.prompt]
        elif self.default is not None:
            text = self.default
        else:
            raise ProviderError(f"scripted provider has no answer for prompt: {request.prompt[:80]}")
        return CompletionResult(
            text=text,
            latency_ms=1,
            prompt_tokens=None,
            completion_tokens=None,
            raw={"scripted": True, "note": "pipeline fixture, not a model evaluation"},
            provider=self.name,
            model_id=request.model_id,
        )


def _redact(payload: dict[str, Any]) -> dict[str, Any]:
    blocked = {"api_key", "authorization", "x-api-key"}
    clean: dict[str, Any] = {}
    for key, value in payload.items():
        if key.lower() in blocked:
            clean[key] = "[redacted]"
        else:
            clean[key] = value
    return clean


DEFAULT_ENDPOINTS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY"),
    "xai": ("https://api.x.ai/v1", "XAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com", "ANTHROPIC_API_KEY"),
    "local": ("http://127.0.0.1:11434/v1", "LOCAL_API_KEY"),
}


def build_provider(
    provider: str,
    *,
    base_url: str | None = None,
    api_key_env: str | None = None,
    transport: httpx.BaseTransport | None = None,
    scripted_answers: dict[str, str] | None = None,
) -> Provider:
    kind = provider.strip().lower()
    if kind == "scripted":
        return ScriptedProvider(answers=scripted_answers, default=None)
    if kind == "anthropic":
        default_url, default_env = DEFAULT_ENDPOINTS["anthropic"]
        key_name = api_key_env or default_env
        return AnthropicProvider(
            base_url=base_url or default_url,
            api_key=env_key(key_name),
            transport=transport,
        )
    if kind in {"openai", "xai", "local", "openai_compatible"}:
        default_url, default_env = DEFAULT_ENDPOINTS.get(kind, DEFAULT_ENDPOINTS["openai"])
        key_name = api_key_env or default_env
        api_key = env_key(key_name)
        if kind == "local" and not api_key:
            api_key = "local"
        return OpenAICompatibleProvider(
            base_url=base_url or default_url,
            api_key=api_key,
            transport=transport,
            provider_name=kind,
        )
    raise ProviderError(f"unsupported provider: {provider}")
