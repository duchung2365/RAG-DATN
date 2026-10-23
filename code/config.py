"""Configuration shared by CLI, application and evaluation; no network on import."""

from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Settings:
    database: Path
    runtime: Path
    model: str = "deepseek-flash"
    context_tokens: int = 4000
    top_k: int = 5

    @classmethod
    def from_env(cls):
        runtime = Path(os.environ.get("RAG_RUNTIME", str(ROOT / "runtime"))).resolve()
        return cls(
            Path(os.environ.get("RAG_DATABASE", str(runtime / "app.sqlite3"))).resolve(),
            runtime,
            os.environ.get("DEEPSEEK_MODEL", "deepseek-flash"),
            int(os.environ.get("RAG_CONTEXT_TOKENS", "4000")),
            int(os.environ.get("RAG_TOP_K", "5")),
        )


def has_key(service):
    return bool(os.environ.get(f"{service.upper()}_API_KEY", "").strip())
