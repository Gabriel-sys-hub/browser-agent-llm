import json
import unittest
from pathlib import Path

from browser_agent.agent import BrowserAgent
from browser_agent.browser import FixtureBrowser
from browser_agent.config import Config
from browser_agent.llm import MockLLMClient

FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "fixtures"


def agente(respostas, **config_kwargs):
    config = Config(**config_kwargs)
    return BrowserAgent(MockLLMClient(respostas), FixtureBrowser(FIXTURES), config)


class TestAgentLoop(unittest.TestCase):
    def test_fluxo_completo_ate_finish(self):
        respostas = [
            json.dumps({"action": "goto", "url": "https://loja.exemplo.test/index",
                        "thought": "começar pela home"}),
            json.dumps({"action": "click", "selector": "a:has-text('Ver preços')",
                        "thought": "seguir o link de preços"}),
            json.dumps({"action": "finish",
                        "answer": "R$ 1.899,00. Fonte: https://loja.exemplo.test/precos"}),
        ]
        result = agente(respostas).run("Qual o preço do Console Retrô X?")
        self.assertTrue(result.finished)
        self.assertIn("1.899", result.answer)
        self.assertEqual(len(result.steps), 3)
        self.assertIn("https://loja.exemplo.test/precos", result.sources)

    def test_json_quebrado_tenta_de_novo(self):
        respostas = [
            "desculpe, não entendi",
            json.dumps({"action": "finish", "answer": "pronto"}),
        ]
        result = agente(respostas).run("objetivo qualquer")
        self.assertTrue(result.finished)
        self.assertEqual(result.answer, "pronto")

    def test_limite_de_passos(self):
        respostas = [
            json.dumps({"action": "goto", "url": "https://loja.exemplo.test/index"})
        ] * 5
        result = agente(respostas, max_steps=3).run("nunca termina")
        self.assertFalse(result.finished)
        self.assertIn("limite de 3 passos", result.answer)

    def test_erro_de_navegacao_vira_observacao(self):
        respostas = [
            json.dumps({"action": "goto", "url": "https://loja.exemplo.test/nao-existe"}),
            json.dumps({"action": "finish", "answer": "não achei a página"}),
        ]
        result = agente(respostas).run("abrir página inexistente")
        self.assertTrue(result.finished)
        self.assertIn("erro:", result.steps[0].note)


if __name__ == "__main__":
    unittest.main()
