"""Settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(__file__).resolve().parent / "data"
WEB_DIR = ROOT / "web"

DEFAULT_MODELS = "openai/gpt-oss-120b,qwen/qwen3.6-27b,openai/gpt-oss-20b"


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _load_dotenv() -> None:
    """Tiny .env reader for local runs, so python-dotenv isn't needed."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    api_key: str = ""
    base_url: str = "https://api.groq.com/openai/v1"
    models: list[str] = field(default_factory=list)
    reasoning_effort: str = "low"
    llm_timeout: float = 25.0
    use_embeddings: bool = True
    chat_rate_per_minute: int = 15
    cors_origins: list[str] = field(default_factory=list)

    @property
    def llm_enabled(self) -> bool:
        return bool(self.api_key)


def get_settings() -> Settings:
    _load_dotenv()
    models = [m.strip() for m in os.getenv("LLM_MODELS", DEFAULT_MODELS).split(",") if m.strip()]
    return Settings(
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        base_url=(os.getenv("OPENAI_BASE_URL", "").strip() or "https://api.groq.com/openai/v1").rstrip("/"),
        models=models,
        reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "low").strip(),
        llm_timeout=float(os.getenv("LLM_TIMEOUT", "25")),
        use_embeddings=_bool("USE_EMBEDDINGS", True),
        chat_rate_per_minute=int(os.getenv("CHAT_RATE_PER_MINUTE", "15")),
        cors_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()],
    )
