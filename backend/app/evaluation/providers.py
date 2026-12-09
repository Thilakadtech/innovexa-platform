"""Model-agnostic AI providers.

Every provider takes the same idea revision fields and returns the same AIReport, using the
same prompt, so a manager can switch models per evaluation and compare results.
To add a provider: subclass Provider, implement _evaluate, and add it to PROVIDERS.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Optional

from ..config import AI_MAX_RETRIES, AI_TIMEOUT_SECONDS
from .prompt import system_prompt, user_prompt
from .schema import AIReport, AssessmentV5

# Low-variance generation (assessment engine v2). Exact determinism across provider or model versions is not
# possible; temperature 0, a fixed seed where accepted, and schema-constrained output keep repeated runs close.
TEMPERATURE = 0.0
SEED = 7


def extract_json(text: str) -> str:
    """The JSON object in a model reply. Some models (e.g. Qwen) prepend <think>...</think> reasoning or wrap the
    answer in a ``` fence; those are removed. Anything else is left for schema validation to reject."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S | re.I).strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, flags=re.S)
    if m:
        t = m.group(1).strip()
    if not t.startswith("{") and "{" in t:
        t = t[t.index("{"): t.rindex("}") + 1]
    return t


def parse_output(text: str, schema):
    if not text:
        raise ProviderError("Model returned an empty response")
    return schema.model_validate_json(extract_json(text))


class ProviderError(RuntimeError):
    pass


@dataclass
class Provider:
    name: str
    label: str
    key_env: Optional[str]
    model_env: str
    default_model: str
    suggested_models: list[str] = field(default_factory=list)
    custom: bool = False  # an admin-added model entry rather than a built-in provider

    def api_key(self) -> Optional[str]:
        """The current company's own key (Admin > AI model) first, then the server's environment key."""
        if not self.key_env:
            return None
        from ..secrets_store import current
        return current(self.name).get("api_key") or os.getenv(self.key_env)

    def key_source(self) -> Optional[str]:
        if not self.key_env:
            return None
        from ..secrets_store import current
        if current(self.name).get("api_key"):
            return "company"
        return "server" if os.getenv(self.key_env) else None

    def configured(self) -> bool:
        return self.key_env is None or bool(self.api_key())

    def model(self, override: Optional[str] = None) -> str:
        return override or os.getenv(self.model_env) or self.default_model

    def evaluate(self, idea: dict, model: Optional[str] = None, settings: Optional[dict] = None) -> AIReport:
        """`settings`, if given, is filled with the generation settings actually used (for the audit trail).
        It is a per-call dict, so concurrent evaluations never share it."""
        if not self.configured():
            raise ProviderError(f"{self.label} is not configured: set {self.key_env}")
        m = self.model(model)
        if not m:
            raise ProviderError(f"No model set for {self.label}: set {self.model_env} or choose one")
        return self._evaluate(idea, m, settings if settings is not None else {})

    def _evaluate(self, idea: dict, model: str, settings: dict) -> AIReport:
        return self._generate(system_prompt(idea.get("_profile")), user_prompt(idea), AssessmentV5, model, settings)

    def generate(self, system: str, user: str, schema, model: Optional[str] = None):
        """Structured output for any pydantic schema (used for document summaries)."""
        if not self.configured():
            raise ProviderError(f"{self.label} is not configured")
        m = self.model(model)
        if not m:
            raise ProviderError(f"No model set for {self.label}")
        return self._generate(system, user, schema, m, {})

    def _generate(self, system: str, user: str, schema, model: str, settings: dict):  # pragma: no cover
        raise NotImplementedError

    def info(self) -> dict:
        return {
            "name": self.name, "label": self.label, "configured": self.configured(),
            "key_env": self.key_env, "default_model": self.model(), "key_source": self.key_source(),
            "suggested_models": self.suggested_models, "custom": self.custom,
        }


class GeminiProvider(Provider):
    def _generate(self, system: str, user: str, schema, model: str, settings: dict):
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key(),
                              http_options=types.HttpOptions(timeout=int(AI_TIMEOUT_SECONDS * 1000)))
        last: Exception | None = None
        for _attempt in range(AI_MAX_RETRIES + 1):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=user,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_json_schema=schema.model_json_schema(),
                        temperature=TEMPERATURE,
                        seed=SEED,
                    ),
                )
                break
            except Exception as exc:  # network, quota or server error: retry, then give up
                last = exc
        else:
            raise ProviderError(f"Gemini call failed after {AI_MAX_RETRIES + 1} attempts: {last}")
        settings.update(temperature=TEMPERATURE, seed=SEED, output="json_schema")
        if not resp.text:
            raise ProviderError("Gemini returned an empty response")
        return parse_output(resp.text, schema)


class AnthropicProvider(Provider):
    def _generate(self, system: str, user: str, schema, model: str, settings: dict):
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key(), timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
        kwargs = dict(model=model, max_tokens=16000, system=system,
                      messages=[{"role": "user", "content": user}], output_format=schema)
        if model.startswith(("claude-opus-5", "claude-fable-5", "claude-sonnet-5-5")):
            # Server-side fallback on a policy decline (re-runs on a fallback model).
            resp = client.beta.messages.parse(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            resp = client.messages.parse(**kwargs)
        # Current Claude models reject sampling parameters (temperature/top_p), so none are sent; structured
        # output (schema-constrained) is what keeps the shape stable.
        settings.update(temperature="provider default (not accepted by current Claude models)", output="structured")
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise ProviderError(f"Claude did not return a result (stop_reason={resp.stop_reason})")
        return resp.parsed_output


class OpenAICompatibleProvider(Provider):
    """OpenAI or any OpenAI-compatible server (Azure, OpenRouter, Groq, Ollama, vLLM...).
    The base URL comes from the company's AI settings or OPENAI_BASE_URL."""

    def base_url(self) -> Optional[str]:
        from ..secrets_store import current
        return current(self.name).get("base_url") or os.getenv("OPENAI_BASE_URL") or None

    def _generate(self, system: str, user: str, schema, model: str, settings: dict):
        import openai

        client = openai.OpenAI(api_key=self.api_key(), base_url=self.base_url(),
                               timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
        messages = [
            {"role": "system", "content": system + "\n\nReturn JSON matching this JSON Schema:\n"
             + json.dumps(schema.model_json_schema())},
            {"role": "user", "content": user},
        ]
        # Most constrained first. OpenAI-compatible servers differ (Groq, OpenRouter, Ollama, vLLM...): a server
        # that rejects a parameter gets the next, looser request. What was used is recorded in `settings`.
        ladder = [
            ("json_schema", {"temperature": TEMPERATURE, "seed": SEED, "response_format": {
                "type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()}}}),
            ("json_object", {"temperature": TEMPERATURE, "seed": SEED, "response_format": {"type": "json_object"}}),
            ("json_object", {"temperature": TEMPERATURE, "response_format": {"type": "json_object"}}),
            ("prompt_only", {"temperature": TEMPERATURE}),
            ("prompt_only", {}),
        ]
        last: Exception | None = None
        for mode, extra in ladder:
            try:
                resp = client.chat.completions.create(model=model, messages=messages, **extra)
            except openai.BadRequestError as exc:  # parameter not supported by this server or model
                last = exc
                continue
            settings.update(output=mode, temperature=extra.get("temperature", "provider default"),
                            seed=extra.get("seed"))
            return parse_output(resp.choices[0].message.content, schema)
        raise ProviderError(f"The model rejected every request format: {last}")


class OfflineProvider(Provider):
    def _evaluate(self, idea: dict, model: str, settings: dict) -> AIReport:
        from .offline import evaluate_offline
        settings.update(deterministic=True, output="rules")
        return evaluate_offline(idea)


PROVIDERS: dict[str, Provider] = {
    p.name: p
    for p in [
        GeminiProvider("gemini", "Google Gemini", "GEMINI_API_KEY", "GEMINI_MODEL", "gemini-3.8-flash",
                       ["gemini-3.8-flash", "gemini-4-argon", "gemini-3.5-flash-lite"]),
        AnthropicProvider("anthropic", "Anthropic Claude", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "claude-opus-5-5",
                          ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]),
        OpenAICompatibleProvider("openai", "OpenAI-compatible", "OPENAI_API_KEY", "OPENAI_MODEL", "", []),
        OfflineProvider("offline", "Offline rubric (no AI)", None, "OFFLINE_MODEL", "rules-v4", ["rules-v4"]),
    ]
}


KINDS = {"openai": OpenAICompatibleProvider, "gemini": GeminiProvider, "anthropic": AnthropicProvider}
LOCAL_PREFIXES = ("http://localhost", "http://127.0.0.1")


def from_entry(e: dict) -> Provider:
    """A Provider for an admin-added model entry (Groq, xAI Grok, DeepSeek, Mistral, a local server...).
    Its key, endpoint and model come from the entry, never from the environment."""
    base = KINDS[e.get("kind") or "openai"]

    def api_key(self):
        if e.get("api_key"):
            return e["api_key"]
        return "local" if (e.get("base_url") or "").startswith(LOCAL_PREFIXES) else None  # local servers need none

    def key_source(self):
        return e.get("scope") if e.get("api_key") else None

    cls = type(f"Custom{base.__name__}", (base,), {
        "api_key": api_key,
        "key_source": key_source,
        "base_url": lambda self: e.get("base_url") or None,
        "model": lambda self, override=None: override or e.get("model") or "",
    })
    p = cls(e["id"], e.get("label") or e["id"], "entry", "", e.get("model") or "", [e["model"]] if e.get("model") else [])
    p.custom = True
    p.base_url_value = e.get("base_url")
    return p


def entry_providers() -> list[Provider]:
    from ..secrets_store import current_models
    return [from_entry(e) for e in current_models().values() if (e.get("kind") or "openai") in KINDS]


def find(name: str) -> Optional[Provider]:
    if name in PROVIDERS:
        return PROVIDERS[name]
    return next((p for p in entry_providers() if p.name == name), None)


def resolve(name: Optional[str]) -> Provider:
    """'auto' (or empty) picks the first configured live provider, else offline. Model entries the company
    (or the platform) added are looked up inside company_credentials()."""
    if name and name != "auto":
        p = find(name)
        if not p:
            raise ProviderError(f"Unknown or removed model '{name}'")
        return p
    for p in [*entry_providers(), *PROVIDERS.values()]:
        if p.name != "offline" and p.configured() and p.model():
            return p
    return PROVIDERS["offline"]
