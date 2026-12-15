"""Camada de navegador: Playwright de verdade e uma versão fixture p/ testes.

As duas implementações expõem a mesma interface (goto/click/type/scroll/
snapshot), então o loop do agente não sabe — nem precisa saber — se está
navegando na web real ou em páginas locais de teste.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from .config import Config
from .extractor import PageContent, extract


class BrowserError(RuntimeError):
    pass


@dataclass
class Snapshot:
    url: str
    content: PageContent

    def render(self) -> str:
        """Observação em texto que vai para o LLM a cada passo."""
        links = "\n".join(f"- {link.text} -> {link.href}" for link in self.content.links)
        return (
            f"URL atual: {self.url}\n"
            f"Título: {self.content.title or '(sem título)'}\n\n"
            f"Texto da página:\n{self.content.text or '(página sem texto visível)'}\n\n"
            f"Links encontrados:\n{links or '(nenhum)'}"
        )


class Browser(Protocol):
    def goto(self, url: str) -> Snapshot: ...
    def click(self, selector: str) -> Snapshot: ...
    def type(self, selector: str, text: str) -> Snapshot: ...
    def scroll(self) -> Snapshot: ...
    def snapshot(self) -> Snapshot: ...
    def close(self) -> None: ...


class PlaywrightBrowser:
    """Navegador real (Chromium) controlado pelo Playwright."""

    def __init__(self, config: Config) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserError(
                "Playwright não instalado. Rode: pip install playwright && "
                "playwright install chromium"
            ) from exc
        self._config = config
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=config.headless)
        self._page = self._browser.new_page()
        self._page.set_default_timeout(config.nav_timeout_ms)

    def _snap(self) -> Snapshot:
        html = self._page.content()
        return Snapshot(
            url=self._page.url,
            content=extract(html, self._page.url, max_chars=self._config.max_page_chars),
        )

    def goto(self, url: str) -> Snapshot:
        try:
            self._page.goto(url, wait_until="domcontentloaded")
        except Exception as exc:  # timeout, DNS, bloqueio etc.
            raise BrowserError(f"não consegui abrir {url}: {exc}") from exc
        return self._snap()

    def click(self, selector: str) -> Snapshot:
        try:
            self._page.click(selector)
            self._page.wait_for_load_state("domcontentloaded")
        except Exception as exc:
            raise BrowserError(f"não consegui clicar em {selector!r}: {exc}") from exc
        return self._snap()

    def type(self, selector: str, text: str) -> Snapshot:
        try:
            self._page.fill(selector, text)
            self._page.press(selector, "Enter")
            self._page.wait_for_load_state("domcontentloaded")
        except Exception as exc:
            raise BrowserError(f"não consegui digitar em {selector!r}: {exc}") from exc
        return self._snap()

    def scroll(self) -> Snapshot:
        self._page.mouse.wheel(0, 1200)
        self._page.wait_for_timeout(500)
        return self._snap()

    def snapshot(self) -> Snapshot:
        return self._snap()

    def close(self) -> None:
        self._browser.close()
        self._playwright.stop()


class FixtureBrowser:
    """Navegador falso que serve páginas HTML locais (testes e demo offline).

    As URLs são mapeadas para arquivos em um diretório de fixtures:
    https://exemplo.test/precos -> <fixtures>/precos.html
    """

    def __init__(self, fixtures_dir: Path, max_page_chars: int = 6_000) -> None:
        self._dir = fixtures_dir
        self._max_chars = max_page_chars
        self._url = "about:blank"
        self._html = "<html><head><title>Em branco</title></head><body></body></html>"

    def _load(self, url: str) -> Snapshot:
        name = Path(urlparse(url).path).stem or "index"
        file = self._dir / f"{name}.html"
        if not file.is_file():
            raise BrowserError(f"fixture não encontrada para {url} ({file})")
        self._url = url
        self._html = file.read_text(encoding="utf-8")
        return self.snapshot()

    def goto(self, url: str) -> Snapshot:
        return self._load(url)

    def click(self, selector: str) -> Snapshot:
        # Nos fixtures, o "clique" é simulado seguindo o primeiro link cujo
        # texto contém o seletor (ex.: click "Ver preços").
        content = extract(self._html, self._url, max_chars=self._max_chars)
        needle = selector.strip("a:has-text(\"' )").lower()
        for link in content.links:
            if needle in link.text.lower():
                return self._load(link.href)
        raise BrowserError(f"nenhum link com texto contendo {selector!r} no fixture")

    def type(self, selector: str, text: str) -> Snapshot:
        raise BrowserError("type não é suportado no FixtureBrowser")

    def scroll(self) -> Snapshot:
        return self.snapshot()

    def snapshot(self) -> Snapshot:
        return Snapshot(
            url=self._url,
            content=extract(self._html, self._url, max_chars=self._max_chars),
        )

    def close(self) -> None:
        pass
