"""
Shanhai Memory — AI Agent Memory Layer
让 LLM Agent 拥有持久记忆
"""

__version__ = "0.1.0"

from shanhai.memory import Memory
from shanhai.models import MemoryEntry, SearchResult, DreamReport

__all__ = ["Memory", "MemoryEntry", "SearchResult", "DreamReport"]
