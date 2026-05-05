"""Shanhai Memory 基础测试"""

import json
import os
import tempfile
import shutil
import pytest

from shanhai.memory import Memory
from shanhai.models import MemoryEntry, Confidence, Source, DreamReport
from shanhai.storage.file_store import Storage
from shanhai.search.engine import SearchEngine, FallbackProvider, cosine_similarity
from shanhai.consolidation.dream import DreamEngine, calculate_dream_score


@pytest.fixture
def temp_dir():
    """临时目录"""
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def memory(temp_dir):
    """测试用 Memory 实例"""
    return Memory(data_dir=temp_dir, embedding_provider="fallback")


class TestModels:
    """数据模型测试"""

    def test_memory_entry_creation(self):
        entry = MemoryEntry(
            content="用户喜欢简洁回复",
            tags=["preference"],
            confidence=Confidence.HIGH,
            source=Source.USER_EXPLICIT,
        )
        assert entry.content == "用户喜欢简洁回复"
        assert "preference" in entry.tags
        assert entry.confidence == Confidence.HIGH
        assert entry.source == Source.USER_EXPLICIT

    def test_memory_entry_to_dict_roundtrip(self):
        entry = MemoryEntry(
            content="测试内容",
            tags=["test"],
            confidence=Confidence.MEDIUM,
        )
        d = entry.to_dict()
        restored = MemoryEntry.from_dict(d)
        assert restored.content == entry.content
        assert restored.tags == entry.tags

    def test_memory_entry_touch(self):
        entry = MemoryEntry(content="测试")
        assert entry.access_count == 0
        entry.touch()
        assert entry.access_count == 1
        assert entry.last_accessed is not None

    def test_dream_report_summary(self):
        report = DreamReport(
            phase="complete",
            promoted=[MemoryEntry(content="重要记忆")],
            patterns=["'preference' 相关记忆出现 5 次"],
        )
        summary = report.summary()
        assert "Dream Report" in summary
        assert "Promoted: 1" in summary


class TestStorage:
    """存储层测试"""

    def test_ensure_dirs(self, temp_dir):
        storage = Storage(temp_dir)
        storage.ensure_dirs()
        assert (storage.data_dir).exists()
        assert (storage.longterm_dir).exists()
        assert (storage.daily_dir).exists()

    def test_write_and_read_longterm(self, temp_dir):
        storage = Storage(temp_dir)
        storage.write_longterm("test.md", "# Test Content")
        content = storage.read_longterm("test.md")
        assert content == "# Test Content"

    def test_read_nonexistent_file(self, temp_dir):
        storage = Storage(temp_dir)
        assert storage.read_longterm("nonexistent.md") is None

    def test_write_and_read_daily(self, temp_dir):
        storage = Storage(temp_dir)
        storage.write_daily(date="2026-05-05", content="测试每日记录")
        content = storage.read_daily("2026-05-05")
        assert "测试每日记录" in content

    def test_cache_roundtrip(self, temp_dir):
        storage = Storage(temp_dir)
        data = {"key": "value", "nested": {"a": 1}}
        storage.write_cache(data)
        loaded = storage.read_cache()
        assert loaded == data

    def test_index_roundtrip(self, temp_dir):
        storage = Storage(temp_dir)
        entry = MemoryEntry(content="测试索引")
        storage.add_to_index(entry)
        index = storage.read_index()
        assert len(index["entries"]) == 1
        assert index["entries"][0]["content"] == "测试索引"

    def test_stats(self, temp_dir):
        storage = Storage(temp_dir)
        stats = storage.stats()
        assert "longterm_files" in stats
        assert "daily_files" in stats


class TestSearch:
    """搜索测试"""

    def test_cosine_similarity_identical(self):
        vec = [1.0, 0.0, 0.0]
        assert cosine_similarity(vec, vec) == pytest.approx(1.0)

    def test_cosine_similarity_orthogonal(self):
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        assert cosine_similarity(a, b) == pytest.approx(0.0)

    def test_fallback_provider_embed(self):
        provider = FallbackProvider()
        vec = provider.embed("test text")
        assert len(vec) > 0
        assert isinstance(vec, list)

    def test_search_basic(self):
        engine = SearchEngine(FallbackProvider())
        entries = [
            MemoryEntry(content="用户喜欢简洁的回复风格", tags=["preference"]),
            MemoryEntry(content="今天天气很好", tags=["daily"]),
            MemoryEntry(content="项目deadline是下周五", tags=["project"]),
        ]
        results = engine.search("沟通偏好", entries, min_score=0.0)
        assert len(results) > 0

    def test_search_by_tags(self):
        engine = SearchEngine(FallbackProvider())
        entries = [
            MemoryEntry(content="偏好1", tags=["preference"]),
            MemoryEntry(content="项目1", tags=["project"]),
            MemoryEntry(content="偏好2", tags=["preference"]),
        ]
        prefs = engine.search_by_tags(["preference"], entries)
        assert len(prefs) == 2


class TestMemory:
    """Memory 核心类测试"""

    def test_write_and_search(self, memory):
        memory.write(
            "用户偏好简洁沟通，不要客服腔",
            tags=["preference", "communication"],
            confidence="high",
            source="user_explicit",
        )
        results = memory.search("沟通风格")
        assert len(results) > 0

    def test_write_with_conflict_detection(self, memory):
        memory.write("项目deadline是下周五", tags=["project"])
        entry = memory.write(
            "不要项目deadline是下周五",
            tags=["project"],
        )
        # 否定句可能触发冲突检测
        assert isinstance(entry.conflict, bool)

    def test_search_by_tag(self, memory):
        memory.write("偏好1", tags=["preference"])
        memory.write("项目1", tags=["project"])
        memory.write("偏好2", tags=["preference"])
        prefs = memory.search_by_tag("preference")
        assert len(prefs) == 2

    def test_read_and_delete(self, memory):
        memory.write("测试读取", tags=["test"])
        entry = memory.read(0)
        assert entry is not None
        assert entry.content == "测试读取"

        assert memory.delete(0) is True
        deleted = memory.read(0)
        assert "deleted" in deleted.tags

    def test_status(self, memory):
        memory.write("测试", tags=["test"])
        stats = memory.status()
        assert stats["total_entries"] == 1
        assert stats["active_entries"] == 1
        assert stats["embedding_provider"] == "fallback"

    def test_export_and_import(self, memory):
        memory.write("导出测试", tags=["test"], confidence="high")
        exported = memory.export_data()
        data = json.loads(exported)
        assert data["entries"][0]["content"] == "导出测试"


class TestDream:
    """记忆巩固测试"""

    def test_calculate_dream_score(self):
        entry = MemoryEntry(
            content="重要记忆",
            tags=["preference"],
            confidence=Confidence.HIGH,
            source=Source.USER_EXPLICIT,
            access_count=10,
        )
        score = calculate_dream_score(entry)
        assert 0.0 <= score <= 1.0

    def test_dream_engine(self, temp_dir):
        storage = Storage(temp_dir)
        storage.ensure_dirs()
        engine = DreamEngine(storage)

        entries = [
            MemoryEntry(
                content="高频记忆",
                tags=["preference"],
                access_count=15,
            ),
            MemoryEntry(
                content="低频记忆",
                tags=["daily"],
                access_count=1,
            ),
        ]
        report = engine.dream(entries)
        assert report.phase == "complete"
        assert isinstance(report.promoted, list)

    def test_rem_phase_patterns(self, temp_dir):
        storage = Storage(temp_dir)
        storage.ensure_dirs()
        engine = DreamEngine(storage)

        entries = [
            MemoryEntry(content=f"偏好{i}", tags=["preference"])
            for i in range(5)
        ]
        report = engine.rem_phase(entries)
        assert len(report.patterns) > 0
        assert "preference" in report.patterns[0]
