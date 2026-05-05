"""数据模型"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class Confidence(str, Enum):
    """置信度"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Source(str, Enum):
    """记忆来源"""
    USER_EXPLICIT = "user_explicit"      # 用户明确说的
    USER_IMPLICIT = "user_implicit"      # 从用户行为推断
    AGENT_REASONING = "agent_reasoning"  # Agent推理结论
    WEB_SEARCH = "web_search"            # 网络搜索
    FILE_READ = "file_read"              # 文件读取
    TOOL_OUTPUT = "tool_output"          # 工具输出


class MemoryType(str, Enum):
    """记忆类型标签"""
    IDENTITY = "identity"
    PREFERENCE = "preference"
    GOAL = "goal"
    PROJECT = "project"
    HABIT = "habit"
    DECISION = "decision"
    CONSTRAINT = "constraint"
    RELATIONSHIP = "relationship"
    EPISODE = "episode"
    REFLECTION = "reflection"


@dataclass
class MemoryEntry:
    """一条记忆"""
    content: str
    tags: List[str] = field(default_factory=list)
    confidence: Confidence = Confidence.MEDIUM
    source: Source = Source.AGENT_REASONING
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    access_count: int = 0
    last_accessed: Optional[str] = None
    conflict: bool = False
    conflict_with: Optional[str] = None
    file_path: Optional[str] = None

    def touch(self):
        """记录访问"""
        self.access_count += 1
        self.last_accessed = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return {
            "content": self.content,
            "tags": self.tags,
            "confidence": self.confidence.value if isinstance(self.confidence, Confidence) else self.confidence,
            "source": self.source.value if isinstance(self.source, Source) else self.source,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "access_count": self.access_count,
            "last_accessed": self.last_accessed,
            "conflict": self.conflict,
            "conflict_with": self.conflict_with,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MemoryEntry":
        return cls(
            content=data["content"],
            tags=data.get("tags", []),
            confidence=data.get("confidence", Confidence.MEDIUM),
            source=data.get("source", Source.AGENT_REASONING),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat()),
            access_count=data.get("access_count", 0),
            last_accessed=data.get("last_accessed"),
            conflict=data.get("conflict", False),
            conflict_with=data.get("conflict_with"),
            file_path=data.get("file_path"),
        )


@dataclass
class SearchResult:
    """搜索结果"""
    entry: MemoryEntry
    score: float
    query: str

    def __str__(self):
        tag_str = ", ".join(self.entry.tags) if self.entry.tags else "untagged"
        conflict_flag = " ⚠️[conflict]" if self.entry.conflict else ""
        return f"[{self.score:.2f}] ({tag_str}) {self.entry.content}{conflict_flag}"


@dataclass
class VersionRecord:
    """记忆版本记录"""
    version: int
    content: str
    tags: List[str]
    timestamp: str
    operation: str  # write, update, delete

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "content": self.content,
            "tags": self.tags,
            "timestamp": self.timestamp,
            "operation": self.operation,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VersionRecord":
        return cls(
            version=data["version"],
            content=data["content"],
            tags=data.get("tags", []),
            timestamp=data["timestamp"],
            operation=data["operation"],
        )


@dataclass
class Relation:
    """记忆关联"""
    source_index: int
    target_index: int
    relation_type: str  # same_topic, causes, contradicts, related
    strength: float = 1.0
    discovered_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> dict:
        return {
            "source_index": self.source_index,
            "target_index": self.target_index,
            "relation_type": self.relation_type,
            "strength": self.strength,
            "discovered_at": self.discovered_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Relation":
        return cls(
            source_index=data["source_index"],
            target_index=data["target_index"],
            relation_type=data["relation_type"],
            strength=data.get("strength", 1.0),
            discovered_at=data.get("discovered_at", datetime.now().isoformat()),
        )


@dataclass
class ExpiryReport:
    """清理报告"""
    expired: List[MemoryEntry] = field(default_factory=list)
    preserved: List[str] = field(default_factory=list)  # 保留原因
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def summary(self) -> str:
        lines = [f"🧹 Expiry Report — {self.timestamp}"]
        lines.append(f"   Expired: {len(self.expired)} memories")
        lines.append(f"   Preserved: {len(self.preserved)} memories")
        return "\n".join(lines)


@dataclass
class DreamReport:
    """记忆巩固报告"""
    phase: str  # light, deep, rem
    promoted: List[MemoryEntry] = field(default_factory=list)
    consolidated: List[MemoryEntry] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def summary(self) -> str:
        lines = [f"🌙 Dream Report ({self.phase} phase) — {self.timestamp}"]
        lines.append(f"   Promoted: {len(self.promoted)} memories")
        lines.append(f"   Consolidated: {len(self.consolidated)} memories")
        lines.append(f"   Patterns found: {len(self.patterns)}")
        if self.conflicts:
            lines.append(f"   ⚠️ Conflicts detected: {len(self.conflicts)}")
            for c in self.conflicts:
                lines.append(f"      - {c}")
        return "\n".join(lines)
