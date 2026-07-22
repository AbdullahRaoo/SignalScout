"""Central configuration, loaded from the environment / .env.

Everything the app needs to know about providers, models, the runtime profile,
and the polite-scraping identity lives here. No secrets are hard-coded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the project root (two levels up from this file: src/signalscout/).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DATA_DIR = PROJECT_ROOT / "data"
LOGS_DIR = PROJECT_ROOT / "logs"


def _groq_key() -> str:
    """Read the Groq key, tolerating the common `GRQQ_API_KEY` misspelling."""
    return os.getenv("GROQ_API_KEY") or os.getenv("GRQQ_API_KEY") or ""


@dataclass(frozen=True)
class Settings:
    # Provider keys
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    groq_api_key: str = field(default_factory=_groq_key)
    cerebras_api_key: str = field(default_factory=lambda: os.getenv("CEREBRAS_API_KEY", ""))

    # Models
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-flash-latest"))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    cerebras_model: str = field(default_factory=lambda: os.getenv("CEREBRAS_MODEL", "llama-3.3-70b"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "phi4-mini"))
    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))

    # Runtime profile: "laptop" (local Ollama for extraction) | "cloud" (Gemini for extraction)
    runtime_profile: str = field(default_factory=lambda: os.getenv("RUNTIME_PROFILE", "laptop").lower())

    # Polite scraping identity
    contact_email: str = field(default_factory=lambda: os.getenv("CONTACT_EMAIL", "signalscout@example.com"))
    user_agent: str = field(
        default_factory=lambda: os.getenv(
            "USER_AGENT",
            "SignalScout/0.1 (+https://github.com/signalscout/signalscout; signalscout@example.com)",
        )
    )

    def has(self, provider: str) -> bool:
        return {
            "gemini": bool(self.gemini_api_key),
            "groq": bool(self.groq_api_key),
            "cerebras": bool(self.cerebras_api_key),
            "ollama": True,  # reachability is checked at call time, not by key
        }.get(provider, False)


settings = Settings()
