"""Provider-independent LLM layer: OpenAI / Gemini / Ollama selected via LLM_PROVIDER + LLM_MODEL."""
import json
from abc import ABC, abstractmethod
from contextvars import ContextVar
from dataclasses import dataclass
from typing import AsyncIterator

import httpx

from app.core.config import settings
from app.utils.retry import async_retry


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    model: str = ""


# Per-request token accumulator (set by the graph runner).
token_usage: ContextVar[dict | None] = ContextVar("token_usage", default=None)


def _record(res: LLMResult) -> None:
    acc = token_usage.get()
    if acc is not None:
        acc["tokens"] = acc.get("tokens", 0) + res.prompt_tokens + res.completion_tokens
        acc["calls"] = acc.get("calls", 0) + 1


class LLMProvider(ABC):
    name = "base"

    def __init__(self, model: str):
        self.model = model

    @abstractmethod
    async def _complete(self, messages: list[dict], temperature: float, json_mode: bool) -> LLMResult: ...

    @abstractmethod
    def _stream(self, messages: list[dict], temperature: float) -> AsyncIterator[str]: ...

    @async_retry(attempts=3, base_delay=1.0, exceptions=(httpx.HTTPError, LLMError))
    async def complete(self, messages: list[dict], temperature: float = 0.0, json_mode: bool = False) -> LLMResult:
        res = await self._complete(messages, temperature, json_mode)
        _record(res)
        return res

    async def stream(self, messages: list[dict], temperature: float = 0.0) -> AsyncIterator[str]:
        async for piece in self._stream(messages, temperature):
            yield piece


class OpenAIProvider(LLMProvider):
    name = "openai"
    URL = "https://api.openai.com/v1/chat/completions"

    def _headers(self):
        if not settings.OPENAI_API_KEY:
            raise LLMError("OPENAI_API_KEY is not set")
        return {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}

    async def _complete(self, messages, temperature, json_mode):
        body = {"model": self.model, "messages": messages, "temperature": temperature}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            r = await c.post(self.URL, headers=self._headers(), json=body)
            if r.status_code >= 400:
                raise LLMError(f"OpenAI {r.status_code}: {r.text[:300]}")
            d = r.json()
        u = d.get("usage", {})
        return LLMResult(d["choices"][0]["message"]["content"] or "", u.get("prompt_tokens", 0), u.get("completion_tokens", 0), self.model)

    async def _stream(self, messages, temperature):
        body = {"model": self.model, "messages": messages, "temperature": temperature, "stream": True}
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            async with c.stream("POST", self.URL, headers=self._headers(), json=body) as r:
                if r.status_code >= 400:
                    raise LLMError(f"OpenAI {r.status_code}")
                async for line in r.aiter_lines():
                    if line.startswith("data: ") and line != "data: [DONE]":
                        delta = json.loads(line[6:])["choices"][0].get("delta", {}).get("content")
                        if delta:
                            yield delta


class GeminiProvider(LLMProvider):
    name = "gemini"

    def _url(self, method: str) -> str:
        if not settings.GEMINI_API_KEY:
            raise LLMError("GEMINI_API_KEY is not set")
        return f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:{method}"

    def _body(self, messages, temperature, json_mode=False):
        system = "\n".join(m["content"] for m in messages if m["role"] == "system")
        contents = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in messages
            if m["role"] != "system"
        ]
        body = {"contents": contents, "generationConfig": {"temperature": temperature}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        return body

    async def _complete(self, messages, temperature, json_mode):
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            r = await c.post(self._url("generateContent"), params={"key": settings.GEMINI_API_KEY}, json=self._body(messages, temperature, json_mode))
            if r.status_code >= 400:
                raise LLMError(f"Gemini {r.status_code}: {r.text[:300]}")
            d = r.json()
        try:
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as e:
            raise LLMError("Gemini returned no candidates") from e
        u = d.get("usageMetadata", {})
        return LLMResult(text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0), self.model)

    async def _stream(self, messages, temperature):
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            async with c.stream("POST", self._url("streamGenerateContent"), params={"key": settings.GEMINI_API_KEY, "alt": "sse"}, json=self._body(messages, temperature)) as r:
                if r.status_code >= 400:
                    raise LLMError(f"Gemini {r.status_code}")
                async for line in r.aiter_lines():
                    if line.startswith("data: "):
                        try:
                            parts = json.loads(line[6:])["candidates"][0]["content"]["parts"]
                        except (KeyError, IndexError, json.JSONDecodeError):
                            continue
                        for p in parts:
                            if p.get("text"):
                                yield p["text"]


class OllamaProvider(LLMProvider):
    name = "ollama"

    async def _complete(self, messages, temperature, json_mode):
        body = {"model": self.model, "messages": messages, "stream": False, "options": {"temperature": temperature}}
        if json_mode:
            body["format"] = "json"
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            r = await c.post(f"{settings.OLLAMA_BASE_URL}/api/chat", json=body)
            if r.status_code >= 400:
                raise LLMError(f"Ollama {r.status_code}: {r.text[:300]}")
            d = r.json()
        return LLMResult(d["message"]["content"], d.get("prompt_eval_count", 0), d.get("eval_count", 0), self.model)

    async def _stream(self, messages, temperature):
        body = {"model": self.model, "messages": messages, "stream": True, "options": {"temperature": temperature}}
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SECONDS) as c:
            async with c.stream("POST", f"{settings.OLLAMA_BASE_URL}/api/chat", json=body) as r:
                if r.status_code >= 400:
                    raise LLMError(f"Ollama {r.status_code}")
                async for line in r.aiter_lines():
                    if line:
                        piece = json.loads(line).get("message", {}).get("content")
                        if piece:
                            yield piece


PROVIDERS = {"openai": OpenAIProvider, "gemini": GeminiProvider, "ollama": OllamaProvider}
_cache: LLMProvider | None = None


def get_llm() -> LLMProvider:
    global _cache
    if _cache is None:
        cls = PROVIDERS.get(settings.LLM_PROVIDER.lower())
        if not cls:
            raise LLMError(f"Unknown LLM_PROVIDER {settings.LLM_PROVIDER!r}; use one of {list(PROVIDERS)}")
        _cache = cls(settings.LLM_MODEL)
    return _cache


def set_llm(llm: LLMProvider | None) -> None:
    """Test hook."""
    global _cache
    _cache = llm
