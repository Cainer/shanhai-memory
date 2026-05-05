"""Shanhai Memory 核心类"""

import json
import os
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Set, Tuple

from shanhai.models import (
    MemoryEntry,
    SearchResult,
    DreamReport,
    Confidence,
    Source,
    MemoryType,
    VersionRecord,
    Relation,
    ExpiryReport,
)
from shanhai.storage.file_store import Storage
from shanhai.search.engine import (
    SearchEngine,
    EmbeddingProvider,
    OpenAIProvider,
    LocalProvider,
    FallbackProvider,
    cosine_similarity,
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
        max_age_days: int = 90,
    ):
        """初始化记忆系统

        Args:
            data_dir: 记忆数据存储目录
            embedding_provider: embedding 提供者 (openai | local | fallback)
            embedding_model: 可选的模型名称
            max_age_days: 低频记忆过期天数（默认90天）
        """
        self.storage = Storage(data_dir)
        self.storage.ensure_dirs()
        self.max_age_days = max_age_days

        # 初始化 embedding provider
        provider = self._create_provider(embedding_provider, embedding_model)
        self.search_engine = SearchEngine(provider)
        self.dream_engine = DreamEngine(self.storage)

        # 加载索引
        self._entries = self._load_entries()
        # 加载版本历史
        self._versions = self._load_versions()
        # 加载关联关系
        self._relations = self._load_relations()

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

    def _load_versions(self) -> Dict[int, List[VersionRecord]]:
        """加载版本历史"""
        versions_file = self.storage.data_dir / "versions.json"
        if versions_file.exists():
            data = json.loads(versions_file.read_text(encoding="utf-8"))
            result = {}
            for k, v_list in data.items():
                result[int(k)] = [VersionRecord.from_dict(v) for v in v_list]
            return result
        return {}

    def _save_versions(self):
        """保存版本历史"""
        versions_file = self.storage.data_dir / "versions.json"
        data = {}
        for k, v_list in self._versions.items():
            data[str(k)] = [v.to_dict() for v in v_list]
        versions_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _load_relations(self) -> List[Relation]:
        """加载关联关系"""
        relations_file = self.storage.data_dir / "relations.json"
        if relations_file.exists():
            data = json.loads(relations_file.read_text(encoding="utf-8"))
            return [Relation.from_dict(r) for r in data.get("relations", [])]
        return []

    def _save_relations(self):
        """保存关联关系"""
        relations_file = self.storage.data_dir / "relations.json"
        data = {"relations": [r.to_dict() for r in self._relations]}
        relations_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _record_version(self, index: int, operation: str):
        """记录版本"""
        if 0 <= index < len(self._entries):
            entry = self._entries[index]
            if index not in self._versions:
                self._versions[index] = []

            version_num = len(self._versions[index]) + 1
            record = VersionRecord(
                version=version_num,
                content=entry.content,
                tags=list(entry.tags),
                timestamp=datetime.now().isoformat(),
                operation=operation,
            )
            self._versions[index].append(record)
            self._save_versions()

    def _discover_relations(self, new_index: int):
        """自动发现新记忆与已有记忆的关联"""
        if new_index >= len(self._entries):
            return

        new_entry = self._entries[new_index]
        new_embedding = self.search_engine._embed(new_entry.content)

        # 检查已有的关联，避免重复
        existing_pairs: Set[Tuple[int, int]] = set()
        for r in self._relations:
            existing_pairs.add((r.source_index, r.target_index))
            existing_pairs.add((r.target_index, r.source_index))

        for i, existing in enumerate(self._entries):
            if i == new_index:
                continue
            if ("deleted" in existing.tags) or ("deleted" in new_entry.tags):
                continue

            # 同标签 → same_topic
            shared_tags = set(new_entry.tags) & set(existing.tags)
            if shared_tags and (new_index, i) not in existing_pairs:
                self._relations.append(Relation(
                    source_index=new_index,
                    target_index=i,
                    relation_type="same_topic",
                    strength=len(shared_tags) / max(len(new_entry.tags), 1),
                ))

            # 语义相似 → related
            existing_embedding = self.search_engine._embed(existing.content)
            similarity = cosine_similarity(new_embedding, existing_embedding)
            if similarity > 0.7 and (new_index, i) not in existing_pairs and not shared_tags:
                self._relations.append(Relation(
                    source_index=new_index,
                    target_index=i,
                    relation_type="related",
                    strength=similarity,
                ))

        self._save_relations()

    # ── 核心操作 ──

    def write(
        self,
        content: str,
        tags: Optional[List[str]] = None,
        confidence: str = "medium",
        source: str = "agent_reasoning",
    ) -> MemoryEntry:
        """写入记忆"""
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

        # 记录版本
        new_index = len(self._entries) - 1
        self._record_version(new_index, "write")

        # 发现关联
        self._discover_relations(new_index)

        # 写入每日文件
        today = datetime.now().strftime("%Y-%m-%d")
        tag_str = " ".join(f"[{t}]" for t in (tags or []))
        daily_line = f"{tag_str} {content}"
        if conflict_with:
            daily_line += f"\n⚠️ [conflict] with: {conflict_with}"
        self.storage.write_daily(date=today, content=daily_line)

        return entry

    def search(
        self,
        query: str,
        max_results: int = 10,
        min_score: float = 0.3,
    ) -> List[SearchResult]:
        """语义搜索记忆"""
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
        """删除记忆（标记删除，保留版本历史）"""
        if 0 <= index < len(self._entries):
            self._record_version(index, "delete")
            entry = self._entries[index]
            entry.tags.append("deleted")
            entry.updated_at = datetime.now().isoformat()
            self._save_entries()
            return True
        return False

    def update(self, index: int, content: Optional[str] = None, tags: Optional[List[str]] = None) -> bool:
        """更新记忆（保留版本历史）"""
        if 0 <= index < len(self._entries):
            self._record_version(index, "update")
            entry = self._entries[index]
            if content is not None:
                entry.content = content
            if tags is not None:
                entry.tags = tags
            entry.updated_at = datetime.now().isoformat()
            self._save_entries()

            # 重新发现关联
            self._discover_relations(index)
            return True
        return False

    def dream(self) -> DreamReport:
        """触发记忆巩固"""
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
        stats["version_count"] = sum(len(v) for v in self._versions.values())
        stats["relation_count"] = len(self._relations)
        return stats

    # ── Feature A: 记忆过期清理 ──

    def expire(self, max_age_days: Optional[int] = None) -> ExpiryReport:
        """清理过期的低频记忆

        高置信度 + 用户明确说的记忆永久保留。
        低频 + 低置信度的记忆超过 max_age_days 天后标记过期。

        Args:
            max_age_days: 过期天数，默认使用初始化时的值

        Returns:
            ExpiryReport: 清理报告
        """
        max_age = max_age_days or self.max_age_days
        now = datetime.now()
        expired = []
        preserved_reasons = []

        for entry in self._entries:
            if "deleted" in entry.tags:
                continue

            # 保留条件
            confidence = entry.confidence if isinstance(entry.confidence, str) else entry.confidence.value
            source = entry.source if isinstance(entry.source, str) else entry.source.value

            # 永久保留：高置信度 + 用户明确说的
            if confidence == "high" and source == "user_explicit":
                preserved_reasons.append(f"[永久保留] {entry.content[:50]}")
                continue

            # 永久保留：高访问频率
            if entry.access_count >= 5:
                preserved_reasons.append(f"[高频访问:{entry.access_count}] {entry.content[:50]}")
                continue

            # 永久保留：有冲突的（需要裁决）
            if entry.conflict:
                preserved_reasons.append(f"[冲突待决] {entry.content[:50]}")
                continue

            # 计算年龄
            try:
                created = datetime.fromisoformat(entry.created_at)
                age_days = (now - created).days
            except Exception:
                continue

            if age_days > max_age:
                # 低频 + 老记忆 → 过期
                if entry.access_count <= 1:
                    entry.tags.append("expired")
                    entry.updated_at = now.isoformat()
                    expired.append(entry)
                else:
                    preserved_reasons.append(f"[低频但偶尔访问] {entry.content[:50]}")

        self._save_entries()

        return ExpiryReport(
            expired=expired,
            preserved=preserved_reasons,
        )

    # ── Feature B: 版本控制（时光机） ──

    def history(self, index: int) -> List[VersionRecord]:
        """查看某条记忆的版本历史

        Args:
            index: 记忆索引

        Returns:
            版本记录列表
        """
        return self._versions.get(index, [])

    def revert(self, index: int, version: Optional[int] = None) -> bool:
        """回退记忆到指定版本

        Args:
            index: 记忆索引
            version: 目标版本号（None=上一个版本）

        Returns:
            是否成功
        """
        versions = self._versions.get(index, [])
        if not versions:
            return False

        if not (0 <= index < len(self._entries)):
            return False

        # 记录当前版本
        self._record_version(index, "revert")

        if version is None:
            # 回退到上一个版本
            target = versions[-1]
        else:
            target_versions = [v for v in versions if v.version == version]
            if not target_versions:
                return False
            target = target_versions[0]

        entry = self._entries[index]
        entry.content = target.content
        entry.tags = target.tags
        entry.updated_at = datetime.now().isoformat()
        self._save_entries()

        return True

    # ── Feature C: 记忆关联图 ──

    def relations(self, index: Optional[int] = None, relation_type: Optional[str] = None) -> List[Relation]:
        """查询记忆关联

        Args:
            index: 指定记忆索引（None=所有关联）
            relation_type: 关联类型过滤 (same_topic, related, causes, contradicts)

        Returns:
            关联列表
        """
        result = self._relations

        if index is not None:
            result = [r for r in result if r.source_index == index or r.target_index == index]

        if relation_type is not None:
            result = [r for r in result if r.relation_type == relation_type]

        return result

    def related(self, index: int) -> List[MemoryEntry]:
        """获取与指定记忆关联的所有记忆

        Args:
            index: 记忆索引

        Returns:
            关联的记忆列表
        """
        related_indices: Set[int] = set()
        for r in self._relations:
            if r.source_index == index:
                related_indices.add(r.target_index)
            elif r.target_index == index:
                related_indices.add(r.source_index)

        result = []
        for i in related_indices:
            if 0 <= i < len(self._entries) and "deleted" not in self._entries[i].tags:
                self._entries[i].touch()
                result.append(self._entries[i])
        self._save_entries()
        return result

    def relation_graph(self) -> Dict:
        """生成关联图的摘要

        Returns:
            图摘要，包含节点数、边数、各类型统计
        """
        active_indices = set()
        for r in self._relations:
            active_indices.add(r.source_index)
            active_indices.add(r.target_index)

        type_counts: Dict[str, int] = {}
        for r in self._relations:
            type_counts[r.relation_type] = type_counts.get(r.relation_type, 0) + 1

        # 找到关联最多的记忆（hub）
        connection_counts: Dict[int, int] = {}
        for r in self._relations:
            connection_counts[r.source_index] = connection_counts.get(r.source_index, 0) + 1
            connection_counts[r.target_index] = connection_counts.get(r.target_index, 0) + 1

        hubs = sorted(connection_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        hub_info = []
        for idx, count in hubs:
            if 0 <= idx < len(self._entries):
                hub_info.append({
                    "index": idx,
                    "content": self._entries[idx].content[:50],
                    "connections": count,
                })

        return {
            "nodes": len(active_indices),
            "edges": len(self._relations),
            "types": type_counts,
            "hubs": hub_info,
        }

    # ── 工具方法 ──

    def resolve_conflict(self, index: int, keep: bool = True):
        """解决矛盾"""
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
        """简单的矛盾检测"""
        negation_patterns = ["不", "没", "别", "不要", "不是", "取消", "放弃"]
        for neg in negation_patterns:
            if new_content.startswith(neg) and existing_content in new_content:
                return True
        return False

    def export_data(self, format: str = "json") -> str:
        """导出记忆数据（含版本历史和关联）"""
        data = {
            "version": "0.2.0",
            "exported_at": datetime.now().isoformat(),
            "entries": [e.to_dict() for e in self._entries],
            "versions": {str(k): [v.to_dict() for v in vs] for k, vs in self._versions.items()},
            "relations": [r.to_dict() for r in self._relations],
        }
        if format == "json":
            return json.dumps(data, ensure_ascii=False, indent=2)
        return str(data)

    def import_data(self, data: str):
        """导入记忆数据"""
        parsed = json.loads(data)
        for item in parsed.get("entries", []):
            entry = MemoryEntry.from_dict(item)
            self._entries.append(entry)
        self._save_entries()
