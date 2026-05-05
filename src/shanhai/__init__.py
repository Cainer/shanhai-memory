"""
Shanhai Memory — AI Agent Memory Layer
让 LLM Agent 拥有持久记忆
"""

__version__ = "0.2.0"

from shanhai.memory import Memory
from shanhai.models import (
    MemoryEntry, SearchResult, DreamReport,
    VersionRecord, Relation, ExpiryReport,
)

__all__ = [
    "Memory", "MemoryEntry", "SearchResult", "DreamReport",
    "VersionRecord", "Relation", "ExpiryReport",
]
