"""O loop do agente: observar -> pensar -> agir, até concluir ou bater no limite.

Proteções embutidas de propósito:
- limite de passos e timeout total da execução;
- o agente NÃO faz login, NÃO resolve CAPTCHA e NÃO tenta burlar bloqueio:
  se a página parecer uma tela de login/CAPTCHA, ele para e explica;
- toda ação fica registrada num trace legível (passo, pensamento, ação, URL).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .actions import Action, ActionParseError, parse_action
from .browser import Browser, BrowserError, Snapshot
from .config import Config
from .llm import LLMClient

SYSTEM_PROMPT = """Você é um agente que navega na web para cumprir um objetivo.
A cada passo você recebe a observação da página atual e responde com UM JSON:

{"thought": "seu raciocínio curto", "action": "goto|click|type|scroll|finish",
 "url": "https://... (só para goto)",
 "selector": "seletor CSS (só para click/type)",
 "text": "texto a digitar (só para type)",
 "answer": "resposta final com as fontes/URLs usadas (só para finish)"}

Regras:
- Responda somente com o JSON, sem texto fora dele.
- Comece com goto para uma página relevante (buscador ou site conhecido).
- Use os links da observação para navegar; prefira goto com a URL do link.
- Nunca tente fazer login, resolver CAPTCHA ou contornar paywall/bloqueio.
  Se só houver esse caminho, use finish explicando a limitação.
- Quando tiver informação suficiente, use finish citando as URLs consultadas.
- Não invente dados: responda só com o que viu nas páginas."""

_BLOCKED_HINTS = (
    "captcha",
    "não sou um robô",
    "nao sou um robo",
    "verifique que você é humano",
    "acesso negado",
    "access denied",
    "403 forbidden",
)


@dataclass
class Step:
    number: int
    thought: str
    action: str
    url: str
    note: str = ""

    def render(self) -> str:
        line = f"[{self.number}] {self.action}  ({self.url})"
        if self.thought:
            line += f"\n     pensamento: {self.thought}"
        if self.note:
            line += f"\n     nota: {self.note}"
        return line


@dataclass
class AgentResult:
    goal: str
    answer: str
    finished: bool
    steps: list[Step] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)

    def render_trace(self) -> str:
        return "\n".join(step.render() for step in self.steps)


class BrowserAgent:
    def __init__(self, llm: LLMClient, browser: Browser, config: Config) -> None:
        self.llm = llm
        self.browser = browser
        self.config = config

    def run(self, goal: str, start_url: str | None = None) -> AgentResult:
        steps: list[Step] = []
        sources: list[str] = []
        deadline = time.monotonic() + self.config.run_timeout_s

        snapshot = self.browser.goto(start_url) if start_url else self.browser.snapshot()
        observation = snapshot.render()
        history: list[str] = []

        for number in range(1, self.config.max_steps + 1):
            if time.monotonic() > deadline:
                return AgentResult(
                    goal=goal,
                    answer=f"Parei por timeout ({self.config.run_timeout_s}s) sem concluir.",
                    finished=False,
                    steps=steps,
                    sources=sources,
                )

            blocked = self._looks_blocked(snapshot)
            if blocked and number > 1:
                steps.append(Step(number, "", "parada de segurança", snapshot.url, blocked))
                return AgentResult(
                    goal=goal,
                    answer=(
                        "A página apresentou uma barreira que eu não contorno "
                        f"({blocked}). Fontes consultadas até aqui: "
                        + (", ".join(sources) or "nenhuma")
                    ),
                    finished=False,
                    steps=steps,
                    sources=sources,
                )

            action = self._decide(goal, observation, history)
            if action is None:
                return AgentResult(
                    goal=goal,
                    answer="O modelo não conseguiu responder no formato esperado.",
                    finished=False,
                    steps=steps,
                    sources=sources,
                )

            if action.kind == "finish":
                steps.append(Step(number, action.thought, "finish", snapshot.url))
                return AgentResult(
                    goal=goal, answer=action.answer, finished=True,
                    steps=steps, sources=sources,
                )

            try:
                snapshot = self._execute(action)
                note = ""
            except BrowserError as exc:
                note = f"erro: {exc}"
                snapshot = self.browser.snapshot()

            if snapshot.url.startswith("http") and snapshot.url not in sources:
                sources.append(snapshot.url)
            steps.append(Step(number, action.thought, action.describe(), snapshot.url, note))
            history.append(f"Passo {number}: {action.describe()}" + (f" ({note})" if note else ""))
            observation = snapshot.render()
            if note:
                observation += f"\n\nA ação anterior falhou: {note}. Tente outro caminho."

        return AgentResult(
            goal=goal,
            answer=(
                f"Cheguei ao limite de {self.config.max_steps} passos sem concluir. "
                "Fontes consultadas: " + (", ".join(sources) or "nenhuma")
            ),
            finished=False,
            steps=steps,
            sources=sources,
        )

    # -- internos -----------------------------------------------------------

    def _looks_blocked(self, snapshot: Snapshot) -> str:
        text = (snapshot.content.title + " " + snapshot.content.text[:800]).lower()
        for hint in _BLOCKED_HINTS:
            if hint in text:
                return f"sinal de bloqueio/CAPTCHA detectado ({hint!r})"
        return ""

    def _decide(self, goal: str, observation: str, history: list[str]) -> Action | None:
        """Pede a próxima ação ao LLM; se o JSON vier quebrado, tenta de novo."""
        user = (
            f"Objetivo: {goal}\n\n"
            f"Histórico:\n" + ("\n".join(history) or "(nenhum passo ainda)") + "\n\n"
            f"Observação atual:\n{observation}\n\n"
            "Qual é a próxima ação? Responda só com o JSON."
        )
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ]
        for _ in range(3):
            raw = self.llm.chat(messages)
            try:
                return parse_action(raw)
            except ActionParseError as exc:
                messages.append({"role": "assistant", "content": raw})
                messages.append(
                    {
                        "role": "user",
                        "content": f"Sua resposta foi inválida: {exc}. Responda de novo, só o JSON.",
                    }
                )
        return None

    def _execute(self, action: Action) -> Snapshot:
        if action.kind == "goto":
            return self.browser.goto(action.url)
        if action.kind == "click":
            return self.browser.click(action.selector)
        if action.kind == "type":
            return self.browser.type(action.selector, action.text)
        return self.browser.scroll()
