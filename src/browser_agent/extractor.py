"""Extrai texto legível e links de uma página HTML.

Uso só a biblioteca padrão (html.parser) de propósito: o agente precisa de
uma "observação" enxuta da página para caber no contexto do LLM, não do
HTML inteiro. Scripts, estilos e navegação repetida ficam de fora.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

_SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe", "head"}
_BLOCK_TAGS = {"p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4", "br"}


@dataclass
class Link:
    text: str
    href: str


@dataclass
class PageContent:
    title: str = ""
    text: str = ""
    links: list[Link] = field(default_factory=list)


class _Extractor(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[Link] = []
        self._skip_depth = 0
        self._in_title = False
        self._link_href: str | None = None
        self._link_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag in _SKIP_TAGS:
            self._skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in _BLOCK_TAGS:
            self.text_parts.append("\n")
        if tag == "a" and attr.get("href"):
            self._link_href = urljoin(self.base_url, attr["href"] or "")
            self._link_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._link_href:
            text = " ".join("".join(self._link_text).split())
            if self._link_href.startswith(("http://", "https://")):
                self.links.append(Link(text=text or self._link_href, href=self._link_href))
            self._link_href = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._skip_depth:
            return
        self.text_parts.append(data)
        if self._link_href is not None:
            self._link_text.append(data)


def extract(html: str, base_url: str, max_chars: int = 6_000, max_links: int = 30) -> PageContent:
    parser = _Extractor(base_url)
    parser.feed(html)
    text = "".join(parser.text_parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n[... página truncada ...]"

    seen: set[str] = set()
    links: list[Link] = []
    for link in parser.links:
        if link.href in seen:
            continue
        seen.add(link.href)
        links.append(link)
        if len(links) >= max_links:
            break

    return PageContent(
        title=" ".join("".join(parser.title_parts).split()),
        text=text,
        links=links,
    )
