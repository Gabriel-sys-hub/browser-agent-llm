"""Ações que o agente pode tomar e o parser da resposta do LLM.

O LLM responde sempre com um JSON no formato:
    {"thought": "...", "action": "goto|click|type|scroll|finish",
     "url": "...", "selector": "...", "text": "...", "answer": "..."}

Este módulo valida esse JSON e transforma em uma Action tipada.
Se o modelo responder fora do formato, levantamos ActionParseError e o
loop pede uma nova tentativa mostrando o erro (com limite de retries).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Literal

ActionKind = Literal["goto", "click", "type", "scroll", "finish"]
VALID_ACTIONS: tuple[str, ...] = ("goto", "click", "type", "scroll", "finish")


class ActionParseError(ValueError):
    pass


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    thought: str = ""
    url: str = ""
    selector: str = ""
    text: str = ""
    answer: str = ""

    def describe(self) -> str:
        if self.kind == "goto":
            return f"goto {self.url}"
        if self.kind == "click":
            return f"click {self.selector!r}"
        if self.kind == "type":
            return f"type {self.text!r} em {self.selector!r}"
        if self.kind == "scroll":
            return "scroll"
        return "finish"


def _extract_json(raw: str) -> dict:
    """Aceita JSON puro ou cercado por texto/markdown, comum em modelo local."""
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    candidate = fence.group(1) if fence else raw
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end <= start:
        raise ActionParseError(f"nenhum JSON encontrado na resposta: {raw[:200]!r}")
    try:
        data = json.loads(candidate[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ActionParseError(f"JSON inválido ({exc}): {raw[:200]!r}") from exc
    if not isinstance(data, dict):
        raise ActionParseError("a resposta precisa ser um objeto JSON")
    return data


def parse_action(raw: str) -> Action:
    data = _extract_json(raw)
    kind = str(data.get("action", "")).strip().lower()
    if kind not in VALID_ACTIONS:
        raise ActionParseError(
            f"ação desconhecida: {kind!r}. Use uma de: {', '.join(VALID_ACTIONS)}"
        )
    action = Action(
        kind=kind,  # type: ignore[arg-type]
        thought=str(data.get("thought", "")).strip(),
        url=str(data.get("url", "")).strip(),
        selector=str(data.get("selector", "")).strip(),
        text=str(data.get("text", "")),
        answer=str(data.get("answer", "")).strip(),
    )
    if kind == "goto" and not action.url.startswith(("http://", "https://")):
        raise ActionParseError("goto precisa de uma url http(s) completa")
    if kind in ("click", "type") and not action.selector:
        raise ActionParseError(f"{kind} precisa de um seletor CSS")
    if kind == "finish" and not action.answer:
        raise ActionParseError("finish precisa do campo answer com a resposta final")
    return action
