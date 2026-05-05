"""记忆巩固引擎（Dreaming）

模拟人脑睡眠巩固机制：
- Light Phase: 排序 + 暂存最近记忆
- Deep Phase: 评分 + 提升重要记忆到长期存储
- REM Phase: 反思 + 提取模式
"""

import math
from datetime import datetime
from typing import List, Dict, Tuple

from shanhai.models import MemoryEntry, DreamReport, Confidence
from shanhai.storage.file_store import Storage


# Dreaming 评分权重
WEIGHTS = {
    "frequency": 0.24,       # 被检索频率
    "relevance": 0.30,       # 核心相关度
    "query_diversity": 0.15, # 被多少不同查询命中
    "time_decay": 0.20,      # 时间衰减
    "manual": 0.11,          # 手动标记重要
}

# 提升门槛
PROMOTION_THRESHOLD = 0.6


def time_decay(entry: MemoryEntry, half_life_days: float = 30.0) -> float:
    """时间衰减函数

    Args:
        entry: 记忆条目
        half_life_days: 半衰期（天），默认30天

    Returns:
        衰减系数 0-1
    """
    created = datetime.fromisoformat(entry.created_at)
    now = datetime.now()
    days_old = (now - created).total_seconds() / 86400

    # 指数衰减
    decay = math.exp(-0.693 * days_old / half_life_days)

    # 重要记忆衰减慢
    if entry.confidence == Confidence.HIGH:
        decay = min(1.0, decay * 1.5)
    elif entry.confidence == Confidence.LOW:
        decay *= 0.7

    return decay


def frequency_score(entry: MemoryEntry, max_access: int = 50) -> float:
    """访问频率评分"""
    if max_access == 0:
        return 0.0
    return min(1.0, entry.access_count / max_access)


def relevance_score(entry: MemoryEntry) -> float:
    """核心相关度评分（基于来源和类型）"""
    base = 0.5

    # 用户明确说的 > Agent推理
    source = entry.source if isinstance(entry.source, str) else entry.source.value
    if source == "user_explicit":
        base += 0.3
    elif source == "user_implicit":
        base += 0.2
    elif source == "agent_reasoning":
        base += 0.1

    # 置信度
    confidence = entry.confidence if isinstance(entry.confidence, str) else entry.confidence.value
    if confidence == "high":
        base += 0.15
    elif confidence == "low":
        base -= 0.15

    # 标记了冲突的降低
    if entry.conflict:
        base -= 0.2

    return max(0.0, min(1.0, base))


def calculate_dream_score(entry: MemoryEntry) -> float:
    """计算 Dreaming 综合评分"""
    freq = frequency_score(entry)
    rel = relevance_score(entry)
    decay = time_decay(entry)

    # 简化的 query diversity（用 access_count 近似）
    diversity = min(1.0, entry.access_count / 20.0)

    # 手动标记（用户说"记住这个"时 confidence=high 且 source=user_explicit）
    manual = 1.0 if (entry.confidence == Confidence.HIGH and
                     (entry.source == "user_explicit" if isinstance(entry.source, str)
                      else entry.source.value == "user_explicit")) else 0.0

    score = (
        WEIGHTS["frequency"] * freq +
        WEIGHTS["relevance"] * rel +
        WEIGHTS["query_diversity"] * diversity +
        WEIGHTS["time_decay"] * decay +
        WEIGHTS["manual"] * manual
    )

    return score


def detect_conflicts(entries: List[MemoryEntry]) -> List[str]:
    """检测记忆间的矛盾（基于内容相似但置信度冲突）"""
    conflicts = []
    for i, e1 in enumerate(entries):
        for e2 in entries[i+1:]:
            # 检查是否有相同标签但冲突标记
            if e1.conflict or e2.conflict:
                continue
            shared_tags = set(e1.tags) & set(e2.tags)
            if shared_tags and e1.content != e2.content:
                # 简单的矛盾检测：同标签不同内容
                # 实际生产中会用语义相似度来判断
                pass
    return conflicts


class DreamEngine:
    """记忆巩固引擎"""

    def __init__(self, storage: Storage):
        self.storage = storage

    def light_phase(self, entries: List[MemoryEntry]) -> DreamReport:
        """Light Phase: 排序 + 暂存

        按时间和访问频率排序，标记近期活跃记忆。
        """
        # 按创建时间倒序
        sorted_entries = sorted(
            entries,
            key=lambda e: e.created_at,
            reverse=True
        )

        # 按访问频率排序
        frequent = sorted(
            entries,
            key=lambda e: e.access_count,
            reverse=True
        )

        # 交集 = 近期且频繁 = 值得巩固
        recent_set = {e.content for e in sorted_entries[:20]}
        frequent_set = {e.content for e in frequent[:20]}
        promoted_contents = recent_set & frequent_set

        promoted = [
            e for e in entries
            if e.content in promoted_contents
        ]

        return DreamReport(
            phase="light",
            promoted=promoted,
        )

    def deep_phase(self, entries: List[MemoryEntry]) -> DreamReport:
        """Deep Phase: 评分 + 提升

        对每条记忆评分，超过阈值的提升到长期存储。
        """
        scored: List[Tuple[float, MemoryEntry]] = []

        for entry in entries:
            score = calculate_dream_score(entry)
            scored.append((score, entry))

        scored.sort(key=lambda x: x[0], reverse=True)

        promoted = [
            entry for score, entry in scored
            if score >= PROMOTION_THRESHOLD
        ]

        # 写入长期存储
        for entry in promoted:
            filename = self._get_longterm_filename(entry)
            self.storage.write_longterm(
                filename,
                entry.content,
                append=True
            )

        return DreamReport(
            phase="deep",
            promoted=promoted,
        )

    def rem_phase(self, entries: List[MemoryEntry]) -> DreamReport:
        """REM Phase: 反思 + 模式提取

        分析记忆中的重复模式和关联。
        """
        patterns = []

        # 按标签分组，找出频繁出现的主题
        tag_groups: Dict[str, List[MemoryEntry]] = {}
        for entry in entries:
            for tag in entry.tags:
                if tag not in tag_groups:
                    tag_groups[tag] = []
                tag_groups[tag].append(entry)

        # 重复出现 >= 3 次的主题 = 模式
        for tag, group in tag_groups.items():
            if len(group) >= 3:
                pattern = f"'{tag}' 相关记忆出现 {len(group)} 次，可能是一个重要主题"
                patterns.append(pattern)

        # 检测矛盾
        conflicts = detect_conflicts(entries)

        return DreamReport(
            phase="rem",
            patterns=patterns,
            conflicts=conflicts,
        )

    def dream(self, entries: List[MemoryEntry]) -> DreamReport:
        """执行完整的记忆巩固流程"""
        # 按顺序执行三阶段
        light_report = self.light_phase(entries)
        deep_report = self.deep_phase(entries)
        rem_report = self.rem_phase(entries)

        # 合并报告
        return DreamReport(
            phase="complete",
            promoted=deep_report.promoted,
            consolidated=light_report.promoted,
            patterns=rem_report.patterns,
            conflicts=rem_report.conflicts,
        )

    def _get_longterm_filename(self, entry: MemoryEntry) -> str:
        """根据标签决定长期记忆的文件名"""
        tag_to_file = {
            "preference": "preferences.md",
            "identity": "identity.md",
            "goal": "goals.md",
            "project": "projects.md",
            "decision": "decisions.md",
            "lesson": "lessons.md",
            "relationship": "contacts.md",
            "habit": "habits.md",
        }

        for tag in entry.tags:
            if tag in tag_to_file:
                return tag_to_file[tag]

        return "general.md"
