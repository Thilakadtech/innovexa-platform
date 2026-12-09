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
from .prompt import fit_documents, system_prompt, user_prompt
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
    """A provider failure whose message is already plain language for the person reading it."""


class InputTooLarge(ProviderError):
    def __init__(self, message: str, limit: Optional[int] = None, requested: Optional[int] = None):
        super().__init__(message)
        self.limit, self.requested = limit, requested


# Token budgets. Some plans (e.g. Groq's free tier, ~6-8K tokens per minute) reject a request larger than the
# per-minute limit. A model entry can set max_input_tokens; when a provider reports its limit, the budget is
# learned for the rest of the process so the next request is sized correctly first time.
CHARS_PER_TOKEN = 3.2  # conservative: English prose is ~4 characters per token, JSON less
_LEARNED_BUDGET: dict[tuple[str, str], int] = {}


def tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def _strip(o, keys):
    if isinstance(o, dict):
        return {k: _strip(v, keys) for k, v in o.items() if k not in keys}
    if isinstance(o, list):
        return [_strip(x, keys) for x in o]
    return o


def schema_text(schema, detail: str = "full") -> str:
    """The JSON Schema as compact text for prompts: titles dropped; descriptions too when detail="minimal"."""
    keys = {"title"} if detail == "full" else {"title", "description"}
    return json.dumps(_strip(schema.model_json_schema(), keys), separators=(",", ":"), ensure_ascii=False)


def _limit_from(msg: str) -> tuple[Optional[int], Optional[int]]:
    m = re.search(r"Limit\s*:?\s*(\d+)[^0-9]+Requested\s*:?\s*(\d+)", msg or "", flags=re.I)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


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

    schema_in_prompt = False  # True where the JSON Schema is sent as prompt text (OpenAI-compatible servers)

    def schema_copies(self, model: str) -> int:
        """How many times the schema counts towards the request size (prompt text, plus response_format)."""
        return 1 if self.schema_in_prompt else 0

    def configured_max_input_tokens(self) -> Optional[int]:
        v = os.getenv(f"{self.name.upper()}_MAX_INPUT_TOKENS")
        return int(v) if v and v.isdigit() else None

    def input_budget(self, model: str) -> Optional[int]:
        """Input token budget: the smaller of the configured value and one learned from a provider's error."""
        vals = [v for v in (self.configured_max_input_tokens(), _LEARNED_BUDGET.get((self.name, model))) if v]
        return min(vals) if vals else None

    def _learn(self, model: str, exc: InputTooLarge, used: int) -> bool:
        """After a too-large rejection: lower the budget. False if it cannot get smaller in a useful way."""
        if exc.limit and exc.requested:
            # The provider counted `requested` tokens for what we estimated as `used`: calibrate to its tokenizer.
            new = int(used * exc.limit / exc.requested * 0.85)
        else:
            new = int(min(exc.limit * 0.8 if exc.limit else used * 0.7, used * 0.8))
        if new < 1500:
            return False
        _LEARNED_BUDGET[(self.name, model)] = new
        return True

    def build_assessment_prompts(self, idea: dict, budget: Optional[int], settings: dict) -> tuple[str, str]:
        """System and user prompts, sized to the budget: the schema text gets shorter first, then the attached
        documents and company evidence are shortened. Source ids are kept so references stay valid."""
        system = system_prompt(idea.get("_profile"))
        detail = "full"
        copies = self.schema_copies(idea.get("_model") or "")
        base_user = user_prompt({**idea, "_documents": [{**d, "text": ""} for d in idea.get("_documents") or []],
                                 "_company_evidence": [{**d, "text": ""} for d in idea.get("_company_evidence") or []]})
        if budget:
            def fixed(det):
                return tokens(system) + tokens(base_user) + tokens(schema_text(AssessmentV5, det)) * copies
            if fixed("full") > budget * 0.6:
                detail = "minimal"
            room = max(0, int((budget - fixed(detail) - 50) * CHARS_PER_TOKEN))
            idea, trimmed = fit_documents(idea, room)
            settings.update(input_budget_tokens=budget, schema_detail=detail)
            if trimmed:
                settings["shortened_sources"] = trimmed
        settings["schema_detail"] = detail
        user = user_prompt(idea)
        settings["estimated_input_tokens"] = tokens(system) + tokens(user) + tokens(schema_text(AssessmentV5, detail)) * copies
        return system, user

    def _evaluate(self, idea: dict, model: str, settings: dict) -> AIReport:
        for _ in range(3):
            system, user = self.build_assessment_prompts({**idea, "_model": model}, self.input_budget(model), settings)
            try:
                return self._generate(system, user, AssessmentV5, model, settings)
            except InputTooLarge as exc:
                settings.setdefault("rejections", []).append(
                    {"limit": exc.limit, "requested": exc.requested, "estimated": settings["estimated_input_tokens"]})
                if not self._learn(model, exc, settings["estimated_input_tokens"]):
                    raise
        r = settings["rejections"][-1]
        nums = f" (last request about {r['requested']:,} tokens; limit {r['limit']:,})" if r["limit"] and r["requested"] else ""
        raise InputTooLarge(f"{self.label} kept rejecting the request as too large{nums}, even after shortening "
                            "the attached documents. Its limit is too small for a full assessment: choose a model "
                            "with a higher limit or upgrade the plan.")

    def generate(self, system: str, user: str, schema, model: Optional[str] = None):
        """Structured output for any pydantic schema (used for document summaries). Long input text is cut to
        the model's input budget, if one is known."""
        if not self.configured():
            raise ProviderError(f"{self.label} is not configured")
        m = self.model(model)
        if not m:
            raise ProviderError(f"No model set for {self.label}")
        for _ in range(3):
            settings: dict = {"schema_detail": "full"}
            budget = self.input_budget(m)
            u = user
            if budget:
                extra = tokens(schema_text(schema)) * self.schema_copies(m)
                room = int((budget - tokens(system) - extra - 50) * CHARS_PER_TOKEN)
                if len(u) > room:
                    u = u[:max(0, room)] + "\n[... shortened to fit this AI model's input limit]"
            settings["estimated_input_tokens"] = tokens(system) + tokens(u)
            try:
                return self._generate(system, u, schema, m, settings)
            except InputTooLarge as exc:
                if not self._learn(m, exc, settings["estimated_input_tokens"]):
                    raise
        raise InputTooLarge(f"{self.label} kept rejecting the request as too large. Choose a model with a "
                            "higher limit or upgrade the plan.")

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

    schema_in_prompt = True

    def _generate(self, system: str, user: str, schema, model: str, settings: dict):
        import openai

        client = openai.OpenAI(api_key=self.api_key(), base_url=self.base_url(),
                               timeout=AI_TIMEOUT_SECONDS, max_retries=AI_MAX_RETRIES)
        detail = settings.get("schema_detail", "full")
        with_schema = system + "\n\nReturn JSON matching this JSON Schema:\n" + schema_text(schema, detail)
        # Most constrained first. OpenAI-compatible servers differ (Groq, OpenRouter, Ollama, vLLM...): a server
        # that rejects a parameter gets the next, looser request. What was used is recorded in `settings`.
        # The schema is always in the prompt: some servers accept json_schema but do not enforce it (Groq's
        # open models returned 2 of 18 fields when the schema was only in response_format). On those servers
        # json_object (valid JSON guaranteed) plus the schema in the prompt is used instead.
        ladder = [
            ("json_schema", with_schema, {"temperature": TEMPERATURE, "seed": SEED, "response_format": {
                "type": "json_schema", "json_schema": {"name": schema.__name__, "schema": json.loads(schema_text(schema, detail))}}}),
            ("json_object", with_schema, {"temperature": TEMPERATURE, "seed": SEED, "response_format": {"type": "json_object"}}),
            ("json_object", with_schema, {"temperature": TEMPERATURE, "response_format": {"type": "json_object"}}),
            ("prompt_only", with_schema, {"temperature": TEMPERATURE}),
            ("prompt_only", with_schema, {}),
        ]
        if not self.enforces_json_schema(model):
            ladder = ladder[1:]
        last: Exception | None = None
        hints = self.reasoning_hints(model)
        for mode, sys_text, extra in ladder:
            messages = [{"role": "system", "content": sys_text}, {"role": "user", "content": user}]
            while True:
                try:
                    resp = client.chat.completions.create(model=model, messages=messages, **extra, **hints)
                    break
                except openai.APIStatusError as exc:
                    self._raise_if_limit(exc, model)
                    if isinstance(exc, openai.BadRequestError):  # parameter not supported by this server or model
                        last = exc
                        if hints:  # first drop the reasoning hints, then loosen the format
                            hints = {}
                            continue
                        resp = None
                        break
                    raise
            if resp is None:
                continue
            settings.update(output=mode, temperature=extra.get("temperature", "provider default"),
                            seed=extra.get("seed"), **({"reasoning": hints} if hints else {}))
            return parse_output(resp.choices[0].message.content, schema)
        raise ProviderError(f"The model rejected every request format: {last}")

    def schema_copies(self, model: str) -> int:
        return 2 if self.enforces_json_schema(model) else 1

    def enforces_json_schema(self, model: str) -> bool:
        """Groq enforces json_schema only for a few models and treats it as best effort otherwise, so it is
        skipped there (it would also add the schema to the input a second time)."""
        return "groq.com" not in (self.base_url() or "").lower()

    def reasoning_hints(self, model: str) -> dict:
        """Reasoning models spend output (and, on Groq, per-minute) tokens on hidden thinking before the JSON.
        For an assessment the schema already structures the reasoning, so thinking is turned off or kept low
        where the server documents it. A server that rejects the hint gets the request without it."""
        host = (self.base_url() or "").lower()
        m = model.lower()
        if "groq.com" in host:
            if "qwen" in m:
                return {"reasoning_effort": "none"}
            if "gpt-oss" in m:
                return {"reasoning_effort": "low"}
        return {}

    def _raise_if_limit(self, exc, model: str) -> None:
        """Turn size and rate-limit rejections into plain messages (never echoing org ids from the provider)."""
        msg = str(getattr(exc, "message", "") or exc)
        low = msg.lower()
        limit, requested = _limit_from(msg)
        too_large = (exc.status_code == 413 or "request too large" in low or "context_length_exceeded" in low
                     or "maximum context length" in low or "reduce the length" in low)
        if too_large:
            size = (f" (this request was about {requested:,} tokens; the limit is {limit:,})"
                    if limit and requested else "")
            raise InputTooLarge(f"The request is larger than {self.label} ({model}) accepts on your plan{size}. "
                                "Innovexa shortens attached documents to fit; if this persists, set a lower "
                                "'Max input tokens' for this model, choose a model with a higher limit, or "
                                "upgrade the plan.", limit, requested) from exc
        if exc.status_code == 429:
            raise ProviderError(f"{self.label} ({model}) rate limit reached: your plan allows only a limited number "
                                "of tokens or requests per minute (or per day). Wait a minute and re-evaluate, "
                                "or choose a model with a higher limit.") from exc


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
        "configured_max_input_tokens": lambda self: e.get("max_input_tokens") or None,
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
