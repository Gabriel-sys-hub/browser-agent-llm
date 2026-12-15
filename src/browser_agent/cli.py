"""Interface de linha de comando.

Exemplos:
    python -m browser_agent "qual o preço atual do Nintendo Switch 2 no Brasil?"
    python -m browser_agent "resuma as vagas remotas de IA desta página" --url https://...
    python -m browser_agent --demo   # roda offline com LLM mockado e fixtures
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import BrowserAgent
from .browser import FixtureBrowser, PlaywrightBrowser
from .config import Config
from .llm import MockLLMClient, build_llm

DEMO_SCRIPT = [
    json.dumps(
        {
            "thought": "Vou abrir a página inicial da loja de exemplo.",
            "action": "goto",
            "url": "https://loja.exemplo.test/index",
        }
    ),
    json.dumps(
        {
            "thought": "A página inicial tem link para a lista de preços.",
            "action": "click",
            "selector": "a:has-text('Ver preços')",
        }
    ),
    json.dumps(
        {
            "thought": "Encontrei o preço na página de preços.",
            "action": "finish",
            "answer": (
                "O Console Retrô X custa R$ 1.899,00 na loja de exemplo. "
                "Fonte: https://loja.exemplo.test/precos"
            ),
        }
    ),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agente que navega na web guiado por LLM.")
    parser.add_argument("goal", nargs="?", help="objetivo em linguagem natural")
    parser.add_argument("--url", help="página inicial (opcional)")
    parser.add_argument("--demo", action="store_true", help="demo offline com fixtures e LLM mockado")
    parser.add_argument("--headed", action="store_true", help="mostra o navegador (desliga o headless)")
    parser.add_argument("--max-steps", type=int, help="limite de passos do agente")
    args = parser.parse_args(argv)

    config = Config.from_env()
    if args.headed:
        config = Config(**{**config.__dict__, "headless": False})
    if args.max_steps:
        config = Config(**{**config.__dict__, "max_steps": args.max_steps})

    if args.demo:
        fixtures = Path(__file__).resolve().parents[2] / "examples" / "fixtures"
        goal = "Qual é o preço do Console Retrô X na loja de exemplo?"
        agent = BrowserAgent(MockLLMClient(DEMO_SCRIPT), FixtureBrowser(fixtures), config)
    else:
        if not args.goal:
            parser.error("informe o objetivo ou use --demo")
        goal = args.goal
        agent = BrowserAgent(build_llm(config), PlaywrightBrowser(config), config)

    print(f"Objetivo: {goal}\n")
    try:
        result = agent.run(goal, start_url=args.url)
    finally:
        agent.browser.close()

    print("Trace do agente:")
    print(result.render_trace())
    print(f"\nResposta:\n{result.answer}")
    if result.sources:
        print("\nFontes:")
        for source in result.sources:
            print(f"- {source}")
    return 0 if result.finished else 1


if __name__ == "__main__":
    sys.exit(main())
