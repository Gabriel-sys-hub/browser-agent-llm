"""Configuração do agente, lida de variáveis de ambiente (e de um .env simples)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Carrega um .env bem simples (CHAVE=valor), sem sobrescrever o ambiente."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Config:
    # LLM: "ollama" (padrão, local), "openai" (qualquer API compatível) ou "mock".
    llm_provider: str = "ollama"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Navegador
    headless: bool = True
    nav_timeout_ms: int = 30_000

    # Limites do loop do agente
    max_steps: int = 12
    run_timeout_s: int = 300
    max_page_chars: int = 6_000

    @classmethod
    def from_env(cls) -> "Config":
        _load_dotenv()
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "ollama").lower(),
            ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
            ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1"),
            openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            headless=os.getenv("HEADLESS", "true").lower() not in ("0", "false", "nao", "não"),
            nav_timeout_ms=int(os.getenv("NAV_TIMEOUT_MS", "30000")),
            max_steps=int(os.getenv("MAX_STEPS", "12")),
            run_timeout_s=int(os.getenv("RUN_TIMEOUT_S", "300")),
            max_page_chars=int(os.getenv("MAX_PAGE_CHARS", "6000")),
        )
