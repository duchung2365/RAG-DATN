"""Configuration shared by CLI, application and evaluation; no network on import."""

from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    database: Path
    runtime: Path
    model: str = "gpt-4o-mini"
    context_tokens: int = 4000
    top_k: int = 5
    generation_provider: str = "openai"
    judge_model: str = "gpt-4o-mini"
    # Evaluation-only long-context baseline; below a 128k window minus prompt and answer.
    long_context_tokens: int = 110000

    @classmethod
    def from_env(cls, provider=None):
        runtime = Path(os.environ.get("RAG_RUNTIME", str(ROOT / "runtime"))).resolve()
        provider = (provider or os.environ.get("RAG_GENERATION_PROVIDER", "openai")).strip().lower()
        if provider == "deepseek":
            model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
        else:
            provider = "openai"
            model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        return cls(
            Path(os.environ.get("RAG_DATABASE", str(runtime / "app.sqlite3"))).resolve(),
            runtime,
            model,
            int(os.environ.get("RAG_CONTEXT_TOKENS", "4000")),
            int(os.environ.get("RAG_TOP_K", "5")),
            provider,
            os.environ.get("RAG_JUDGE_MODEL", "gpt-4o-mini"),
            int(os.environ.get("RAG_LONG_CONTEXT_TOKENS", "110000")),
        )


def has_key(service):
    return bool(os.environ.get(f"{service.upper()}_API_KEY", "").strip())
