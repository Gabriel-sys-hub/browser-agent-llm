import unittest

from browser_agent.actions import ActionParseError, parse_action


class TestParseAction(unittest.TestCase):
    def test_goto_valido(self):
        action = parse_action('{"thought": "abrir", "action": "goto", "url": "https://exemplo.com"}')
        self.assertEqual(action.kind, "goto")
        self.assertEqual(action.url, "https://exemplo.com")

    def test_json_cercado_por_markdown(self):
        raw = 'Claro!\n```json\n{"action": "scroll", "thought": "rolar"}\n```'
        self.assertEqual(parse_action(raw).kind, "scroll")

    def test_acao_desconhecida(self):
        with self.assertRaises(ActionParseError):
            parse_action('{"action": "comprar"}')

    def test_goto_sem_url_completa(self):
        with self.assertRaises(ActionParseError):
            parse_action('{"action": "goto", "url": "exemplo.com"}')

    def test_finish_sem_resposta(self):
        with self.assertRaises(ActionParseError):
            parse_action('{"action": "finish"}')

    def test_sem_json(self):
        with self.assertRaises(ActionParseError):
            parse_action("não sei o que fazer")


if __name__ == "__main__":
    unittest.main()
