"""Browser agent: navegação web autônoma guiada por LLM."""

from .agent import AgentResult, BrowserAgent
from .config import Config

__all__ = ["AgentResult", "BrowserAgent", "Config"]
