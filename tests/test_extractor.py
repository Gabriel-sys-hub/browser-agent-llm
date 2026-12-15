import unittest

from browser_agent.extractor import extract

HTML = """
<html><head><title>Minha Loja</title><style>.x{color:red}</style></head>
<body>
  <h1>Produtos</h1>
  <p>Console por R$ 1.899,00</p>
  <script>alert("não deve aparecer")</script>
  <a href="/precos">Ver preços</a>
  <a href="https://outro.site/pagina">Parceiro</a>
  <a href="/precos">Preços de novo</a>
</body></html>
"""


class TestExtractor(unittest.TestCase):
    def test_titulo_e_texto(self):
        content = extract(HTML, "https://loja.exemplo.test/index")
        self.assertEqual(content.title, "Minha Loja")
        self.assertIn("Console por R$ 1.899,00", content.text)
        self.assertNotIn("não deve aparecer", content.text)
        self.assertNotIn("color:red", content.text)

    def test_links_absolutos_e_sem_duplicar(self):
        content = extract(HTML, "https://loja.exemplo.test/index")
        hrefs = [link.href for link in content.links]
        self.assertEqual(
            hrefs,
            ["https://loja.exemplo.test/precos", "https://outro.site/pagina"],
        )

    def test_truncamento(self):
        content = extract("<p>" + "a" * 500 + "</p>", "https://x.test", max_chars=100)
        self.assertIn("truncada", content.text)


if __name__ == "__main__":
    unittest.main()
