"""Model-agnostic AI providers.

Embeddings: gemini | openai (any OpenAI-compatible endpoint, e.g. Azure, Ollama, vLLM) | local
LLM (JSON output): gemini | openai | anthropic | none

Pick with OVERLAP_EMBED_PROVIDER and LLM_PROVIDER, models with *_MODEL env vars.
Gemini is the default whenever GEMINI_API_KEY is set."""
from __future__ import annotations

import json
import math
import re
from typing import Protocol

import httpx

from .config import Settings

TIMEOUT = httpx.Timeout(60.0)


class ProviderError(RuntimeError):
    pass


def _normalise(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


# ---------------------------------------------------------------- embeddings
class Embedder(Protocol):
    name: str
    model: str

    def embed_many(self, texts: list[str]) -> list[list[float]]: ...


class GeminiEmbedder:
    name = "gemini"

    def __init__(self, s: Settings):
        if not s.gemini_api_key:
            raise ProviderError("GEMINI_API_KEY is not set")
        self.key, self.model = s.gemini_api_key, s.gemini_embed_model

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:batchEmbedContents"
        out: list[list[float]] = []
        for i in range(0, len(texts), 100):  # API batch limit
            body = {"requests": [{
                "model": f"models/{self.model}",
                "content": {"parts": [{"text": t}]},
                "taskType": "SEMANTIC_SIMILARITY",
            } for t in texts[i:i + 100]]}
            r = httpx.post(url, json=body, headers={"x-goog-api-key": self.key}, timeout=TIMEOUT)
            if r.status_code >= 400:
                raise ProviderError(f"Gemini embeddings failed: {r.status_code} {r.text[:300]}")
            out += [_normalise(e["values"]) for e in r.json()["embeddings"]]
        return out


class OpenAIEmbedder:
    name = "openai"

    def __init__(self, s: Settings):
        if not s.openai_api_key:
            raise ProviderError("OPENAI_API_KEY is not set")
        self.s, self.model = s, s.openai_embed_model

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        r = httpx.post(f"{self.s.openai_base_url.rstrip('/')}/embeddings",
                       json={"model": self.model, "input": texts},
                       headers={"Authorization": f"Bearer {self.s.openai_api_key}"}, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise ProviderError(f"OpenAI embeddings failed: {r.status_code} {r.text[:300]}")
        data = sorted(r.json()["data"], key=lambda d: d["index"])
        return [_normalise(d["embedding"]) for d in data]


def get_embedder(s: Settings) -> Embedder | None:
    """Returns None for the local TF-IDF mode (handled in service.py because it
    needs the whole corpus)."""
    p = s.resolved_embed_provider()
    if p == "gemini":
        return GeminiEmbedder(s)
    if p == "openai":
        return OpenAIEmbedder(s)
    if p == "local":
        return None
    raise ProviderError(f"Unknown OVERLAP_EMBED_PROVIDER '{p}'")


# ---------------------------------------------------------------- LLM (JSON)
def _extract_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ProviderError("LLM did not return JSON")
    return json.loads(m.group(0))


def llm_json(s: Settings, system: str, user: str) -> dict | None:
    """Ask the configured LLM for a JSON object. Returns None when no LLM is
    configured, so callers can fall back to heuristics."""
    p = s.resolved_llm_provider()
    if p == "none":
        return None
    if p == "gemini":
        if not s.gemini_api_key:
            raise ProviderError("GEMINI_API_KEY is not set")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
        }
        r = httpx.post(url, json=body, headers={"x-goog-api-key": s.gemini_api_key}, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise ProviderError(f"Gemini failed: {r.status_code} {r.text[:300]}")
        parts = r.json()["candidates"][0]["content"]["parts"]
        return _extract_json("".join(pt.get("text", "") for pt in parts))
    if p == "openai":
        r = httpx.post(f"{s.openai_base_url.rstrip('/')}/chat/completions", json={
            "model": s.openai_model, "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }, headers={"Authorization": f"Bearer {s.openai_api_key}"}, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise ProviderError(f"OpenAI failed: {r.status_code} {r.text[:300]}")
        return _extract_json(r.json()["choices"][0]["message"]["content"])
    if p == "anthropic":
        r = httpx.post("https://api.anthropic.com/v1/messages", json={
            "model": s.anthropic_model, "max_tokens": 2000, "system": system,
            "messages": [{"role": "user", "content": user + "\n\nRespond with one JSON object only."}],
        }, headers={"x-api-key": s.anthropic_api_key, "anthropic-version": "2023-06-01"}, timeout=TIMEOUT)
        if r.status_code >= 400:
            raise ProviderError(f"Anthropic failed: {r.status_code} {r.text[:300]}")
        return _extract_json("".join(b.get("text", "") for b in r.json()["content"]))
    raise ProviderError(f"Unknown LLM_PROVIDER '{p}'")
