"""Shanhai Memory 核心类"""

import os
from datetime import datetime
from typing import List, Optional, Dict

from shanhai.models import (
    MemoryEntry,
    SearchResult,
    DreamReport,
    Confidence,
    Source,
    MemoryType,
)
from shanhai.storage.file_store import Storage
from shanhai.search.engine import (
    SearchEngine,
    EmbeddingProvider,
    OpenAIProvider,
    LocalProvider,
    FallbackProvider,
)
from shanhai.consolidation.dream import DreamEngine


class Memory:
    """Shanhai Memory — AI Agent 记忆层

    Usage:
        mem = Memory()
        mem.write("用户喜欢简洁回复", tags=["preference"])
        results = mem.search("沟通风格")
    """

    def __init__(
        self,
        data_dir: str = "~/.shanhai-memory",
        embedding_provider: str = "fallback",
        embedding_model: Optional[str] = None,
    ):
        """初始化记忆系统

        Args:
            data_dir: 记忆数据存储目录
            embedding_provider: embedding 提供者 (openai | local | fallback)
            embedding_model: 可选的模型名称
        """
        self.storage = Storage(data_dir)
        self.storage.ensure_dirs()

        # 初始化 embedding provider
        provider = self._create_provider(embedding_provider, embedding_model)
        self.search_engine = SearchEngine(provider)
        self.dream_engine = DreamEngine(self.storage)

        # 加载索引
        self._entries = self._load_entries()

    def _create_provider(
        self,
        provider_name: str,
        model: Optional[str] = None,
    ) -> EmbeddingProvider:
        """创建 embedding provider"""
        if provider_name == "openai":
            return OpenAIProvider(model=model or "text-embedding-3-small")
        elif provider_name == "local":
            return LocalProvider(model_name=model or "all-MiniLM-L6-v2")
        else:
            return FallbackProvider()

    def _load_entries(self) -> List[MemoryEntry]:
        """从索引加载所有条目"""
        index = self.storage.read_index()
        entries = []
        for item in index.get("entries", []):
            try:
                entries.append(MemoryEntry.from_dict(item))
            except Exception:
                continue
        return entries

    def _save_entries(self):
        """保存所有条目到索引"""
        index = {"entries": [e.to_dict() for e in self._entries]}
        self.storage.write_index(index)

    def write(
        self,
        content: str,
        tags: Optional[List[str]] = None,
        confidence: str = "medium",
        source: str = "agent_reasoning",
    ) -> MemoryEntry:
        """写入记忆

        Args:
            content: 记忆内容
            tags: 类型标签
            confidence: 置信度 (high | medium | low)
            source: 来源 (user_explicit | user_implicit | agent_reasoning | ...)

        Returns:
            写入的记忆条目
        """
        # 防污染：检测矛盾
        conflict_with = None
        for existing in self._entries:
            if self._check_conflict(content, existing.content):
                conflict_with = existing.content[:100]
                break

        entry = MemoryEntry(
            content=content,
            tags=tags or [],
            confidence=Confidence(confidence),
            source=Source(source),
            conflict=conflict_with is not None,
            conflict_with=conflict_with,
        )

        self._entries.append(entry)
        self._save_entries()

        # 同时写入每日文件
        today = datetime.now().strftime("%Y-%m-%d")
        tag_str = " ".join(f"[{t}]" for t in (tags or []))
        daily_line = f"{tag_str} {content}"
        if conflict_with:
            daily_line += f"\n⚠️ [conflict] 与已有记忆冲突: {conflict_with}"
        self.storage.write_daily(date=today, content=daily_line)

        return entry

    def search(
        self,
        query: str,
        max_results: int = 10,
        min_score: float = 0.3,
    ) -> List[SearchResult]:
        """语义搜索记忆

        Args:
            query: 搜索查询
            max_results: 最大返回数
            min_score: 最低相似度阈值

        Returns:
            搜索结果列表
        """
        results = self.search_engine.search(
            query=query,
            entries=self._entries,
            max_results=max_results,
            min_score=min_score,
        )

        # 记录访问
        for r in results:
            r.entry.touch()
        self._save_entries()

        return results

    def search_by_tag(self, tag: str) -> List[MemoryEntry]:
        """按标签筛选记忆"""
        return self.search_engine.search_by_tags(
            tags=[tag],
            entries=self._entries,
        )

    def read(self, index: int) -> Optional[MemoryEntry]:
        """按索引读取记忆"""
        if 0 <= index < len(self._entries):
            entry = self._entries[index]
            entry.touch()
            self._save_entries()
            return entry
        return None

    def delete(self, index: int) -> bool:
        """删除记忆（实际是标记删除）"""
        if 0 <= index < len(self._entries):
            entry = self._entries[index]
            entry.tags.append("deleted")
            entry.updated_at = datetime.now().isoformat()
            self._save_entries()
            return True
        return False

    def dream(self) -> DreamReport:
        """触发记忆巩固

        执行 Light → Deep → REM 三阶段巩固流程。
        """
        # 过滤已删除的
        active = [e for e in self._entries if "deleted" not in e.tags]
        report = self.dream_engine.dream(active)

        # 更新缓存
        if report.promoted:
            cache = {}
            for entry in report.promoted:
                for tag in entry.tags:
                    if tag not in cache:
                        cache[tag] = []
                    cache[tag].append(entry.content[:200])
            self.storage.write_cache(cache)

        return report

    def status(self) -> Dict:
        """记忆系统状态"""
        stats = self.storage.stats()
        active = [e for e in self._entries if "deleted" not in e.tags]
        stats["active_entries"] = len(active)
        stats["total_entries"] = len(self._entries)
        stats["embedding_provider"] = self.search_engine.get_provider()
        return stats

    def resolve_conflict(self, index: int, keep: bool = True):
        """解决矛盾

        Args:
            index: 条目索引
            keep: True=保留这条, False=删除这条
        """
        if 0 <= index < len(self._entries):
            entry = self._entries[index]
            if keep:
                entry.conflict = False
                entry.conflict_with = None
            else:
                entry.tags.append("deleted")
            entry.updated_at = datetime.now().isoformat()
            self._save_entries()

    def _check_conflict(self, new_content: str, existing_content: str) -> bool:
        """简单的矛盾检测（基于否定词）"""
        negation_patterns = ["不", "没", "别", "不要", "不是", "取消", "放弃"]
        # 如果新记忆是旧记忆的否定
        for neg in negation_patterns:
            if new_content.startswith(neg) and existing_content in new_content:
                return True
        return False

    def export_data(self, format: str = "json") -> str:
        """导出记忆数据"""
        import json
        data = {
            "version": "0.1.0",
            "exported_at": datetime.now().isoformat(),
            "entries": [e.to_dict() for e in self._entries],
        }
        if format == "json":
            return json.dumps(data, ensure_ascii=False, indent=2)
        return str(data)

    def import_data(self, data: str):
        """导入记忆数据"""
        import json
        parsed = json.loads(data)
        for item in parsed.get("entries", []):
            entry = MemoryEntry.from_dict(item)
            self._entries.append(entry)
        self._save_entries()
