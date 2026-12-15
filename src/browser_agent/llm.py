"""Clientes de LLM: Ollama local (padrão), API compatível com OpenAI e mock.

Todos expõem a mesma interface mínima: chat(messages) -> str.
Uso urllib da biblioteca padrão para o projeto não depender de SDK nenhum;
a única dependência externa de verdade é o Playwright.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Protocol

from .config import Config


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    def chat(self, messages: list[dict[str, str]]) -> str: ...


def _post_json(url: str, payload: dict, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise LLMError(f"falha ao chamar {url}: {exc}") from exc


class OllamaClient:
    """Modelo rodando na própria máquina via Ollama (sem custo, sem chave)."""

    def __init__(self, config: Config) -> None:
        self.url = config.ollama_url.rstrip("/")
        self.model = config.ollama_model

    def chat(self, messages: list[dict[str, str]]) -> str:
        data = _post_json(
            f"{self.url}/api/chat",
            {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "format": "json",  # força saída JSON, essencial para o parser
                "options": {"temperature": 0.2},
            },
        )
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError(f"resposta inesperada do Ollama: {data!r:.300}") from exc


class OpenAICompatibleClient:
    """Qualquer API no formato da OpenAI (OpenAI, Groq, OpenRouter etc.)."""

    def __init__(self, config: Config) -> None:
        if not config.openai_api_key:
            raise LLMError("OPENAI_API_KEY não definida no .env")
        self.base_url = config.openai_base_url.rstrip("/")
        self.model = config.openai_model
        self.api_key = config.openai_api_key

    def chat(self, messages: list[dict[str, str]]) -> str:
        data = _post_json(
            f"{self.base_url}/chat/completions",
            {
                "model": self.model,
                "messages": messages,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"resposta inesperada da API: {data!r:.300}") from exc


class MockLLMClient:
    """LLM falso com respostas roteirizadas, para testes e demo offline."""

    def __init__(self, scripted_responses: list[str]) -> None:
        self._responses = list(scripted_responses)
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages: list[dict[str, str]]) -> str:
        self.calls.append(messages)
        if not self._responses:
            raise LLMError("mock sem respostas roteirizadas restantes")
        return self._responses.pop(0)


def build_llm(config: Config) -> LLMClient:
    if config.llm_provider == "ollama":
        return OllamaClient(config)
    if config.llm_provider == "openai":
        return OpenAICompatibleClient(config)
    raise LLMError(
        f"LLM_PROVIDER desconhecido: {config.llm_provider!r} (use 'ollama' ou 'openai')"
    )
