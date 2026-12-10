"""Settings for overlap detection. Everything is read from environment variables
so the AI provider and model can be swapped without code changes."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _f(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Thresholds:
    duplicate: float
    overlapping: float
    related: float


# Cut-offs on the combined score (service.SimilarityIndex): half re-scaled embedding similarity,
# half the problem / solution / users / outcome comparison. Raw embedding cosines are no longer
# compared with these numbers (that is what made unrelated ideas look 80% similar).
# GUESS: local values tuned on the sample ideas plus the regression-test pairs in
# tests/test_overlap.py; gemini/openai values reasoned from typical score spreads and to be
# re-checked on real vectors (`python -m overlap.demo` with a key prints the matrix).
DEFAULT_THRESHOLDS = {
    "gemini": Thresholds(duplicate=0.60, overlapping=0.40, related=0.28),
    "openai": Thresholds(duplicate=0.60, overlapping=0.40, related=0.28),
    "local": Thresholds(duplicate=0.50, overlapping=0.25, related=0.17),
}


@dataclass(frozen=True)
class Settings:
    # Embedding provider: gemini | openai | local   (local = offline TF-IDF, no key needed)
    embed_provider: str = field(default_factory=lambda: (os.getenv("OVERLAP_EMBED_PROVIDER") or "").lower())
    # LLM provider used for overlap explanations and merge drafts:
    # gemini | openai | anthropic | offline | auto   (offline = deterministic heuristic text)
    llm_provider: str = field(default_factory=lambda: (os.getenv("LLM_PROVIDER") or "").lower())

    gemini_api_key: str = field(default_factory=lambda: (os.getenv("GEMINI_API_KEY") or ""))
    gemini_embed_model: str = field(default_factory=lambda: (os.getenv("GEMINI_EMBED_MODEL") or "gemini-embedding-001"))
    # Same default as the evaluation module. Override with GEMINI_MODEL.
    gemini_model: str = field(default_factory=lambda: (os.getenv("GEMINI_MODEL") or "gemini-3.8-flash"))

    openai_api_key: str = field(default_factory=lambda: (os.getenv("OPENAI_API_KEY") or ""))
    openai_base_url: str = field(default_factory=lambda: (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1"))
    openai_embed_model: str = field(default_factory=lambda: (os.getenv("OPENAI_EMBED_MODEL") or "text-embedding-3-small"))
    openai_model: str = field(default_factory=lambda: (os.getenv("OPENAI_MODEL") or "gpt-4o-mini"))

    anthropic_api_key: str = field(default_factory=lambda: (os.getenv("ANTHROPIC_API_KEY") or ""))
    anthropic_model: str = field(default_factory=lambda: (os.getenv("ANTHROPIC_MODEL") or "claude-sonnet-5-5"))

    max_matches: int = field(default_factory=lambda: int((os.getenv("OVERLAP_MAX_MATCHES") or "3")))

    def resolved_embed_provider(self) -> str:
        if self.embed_provider == "offline":
            return "local"
        if self.embed_provider and self.embed_provider != "auto":
            return self.embed_provider
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "local"

    def resolved_llm_provider(self) -> str:
        # Shared with the evaluation module: gemini | anthropic | openai | offline | auto
        if self.llm_provider in ("offline", "none"):
            return "none"
        if self.llm_provider and self.llm_provider != "auto":
            return self.llm_provider
        if self.gemini_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        if self.anthropic_api_key:
            return "anthropic"
        return "none"

    def thresholds(self) -> Thresholds:
        p = self.resolved_embed_provider()
        base = DEFAULT_THRESHOLDS.get(p, DEFAULT_THRESHOLDS["gemini"])
        return Thresholds(
            duplicate=_f("OVERLAP_DUPLICATE_THRESHOLD", base.duplicate),
            overlapping=_f("OVERLAP_OVERLAP_THRESHOLD", base.overlapping),
            related=_f("OVERLAP_RELATED_THRESHOLD", base.related),
        )


def get_settings() -> Settings:
    return Settings()
