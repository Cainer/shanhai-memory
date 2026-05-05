"""存储层 — 文件系统持久化"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from shanhai.models import MemoryEntry, Confidence, Source


class Storage:
    """基于文件系统的记忆存储

    目录结构:
        data_dir/
        ├── longterm/          # 长期记忆（专题文件）
        │   ├── preferences.md
        │   ├── projects.md
        │   └── decisions.md
        ├── daily/             # 短期记忆（按日记录）
        │   ├── 2026-05-05.md
        │   └── 2026-05-04.md
        ├── cache.json         # 高频缓存
        └── index.json         # 记忆索引
    """

    def __init__(self, data_dir: str = "~/.shanhai-memory"):
        self.data_dir = Path(os.path.expanduser(data_dir))
        self.longterm_dir = self.data_dir / "longterm"
        self.daily_dir = self.data_dir / "daily"
        self.cache_file = self.data_dir / "cache.json"
        self.index_file = self.data_dir / "index.json"

    def ensure_dirs(self):
        """确保目录结构存在"""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.longterm_dir.mkdir(exist_ok=True)
        self.daily_dir.mkdir(exist_ok=True)

    # ── 长期记忆 ──

    def write_longterm(self, filename: str, content: str, append: bool = False):
        """写入长期记忆文件"""
        self.ensure_dirs()
        filepath = self.longterm_dir / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)

        if append and filepath.exists():
            existing = filepath.read_text(encoding="utf-8")
            content = existing + "\n\n" + content

        filepath.write_text(content, encoding="utf-8")

    def read_longterm(self, filename: str) -> Optional[str]:
        """读取长期记忆文件"""
        filepath = self.longterm_dir / filename
        if filepath.exists():
            return filepath.read_text(encoding="utf-8")
        return None

    def list_longterm(self) -> List[str]:
        """列出所有长期记忆文件"""
        self.ensure_dirs()
        return [f.name for f in self.longterm_dir.iterdir() if f.is_file()]

    # ── 短期记忆（每日） ──

    def write_daily(self, date: Optional[str] = None, content: str = ""):
        """写入每日记录"""
        self.ensure_dirs()
        date = date or datetime.now().strftime("%Y-%m-%d")
        filepath = self.daily_dir / f"{date}.md"

        if filepath.exists():
            existing = filepath.read_text(encoding="utf-8")
            content = existing + "\n\n" + content

        filepath.write_text(content, encoding="utf-8")

    def read_daily(self, date: str) -> Optional[str]:
        """读取指定日期的记录"""
        filepath = self.daily_dir / f"{date}.md"
        if filepath.exists():
            return filepath.read_text(encoding="utf-8")
        return None

    def list_daily(self, limit: int = 30) -> List[str]:
        """列出最近的每日记录"""
        self.ensure_dirs()
        files = sorted(self.daily_dir.glob("*.md"), reverse=True)
        return [f.stem for f in files[:limit]]

    # ── 缓存 ──

    def read_cache(self) -> Dict:
        """读取缓存"""
        if self.cache_file.exists():
            return json.loads(self.cache_file.read_text(encoding="utf-8"))
        return {}

    def write_cache(self, data: Dict):
        """写入缓存"""
        self.ensure_dirs()
        self.cache_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    # ── 索引 ──

    def read_index(self) -> Dict:
        """读取记忆索引"""
        if self.index_file.exists():
            return json.loads(self.index_file.read_text(encoding="utf-8"))
        return {"entries": []}

    def write_index(self, index: Dict):
        """写入记忆索引"""
        self.ensure_dirs()
        self.index_file.write_text(
            json.dumps(index, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def add_to_index(self, entry: MemoryEntry):
        """添加条目到索引"""
        index = self.read_index()
        index["entries"].append(entry.to_dict())
        self.write_index(index)

    def update_index_entry(self, file_path: str, updates: Dict):
        """更新索引中的条目"""
        index = self.read_index()
        for entry in index["entries"]:
            if entry.get("file_path") == file_path:
                entry.update(updates)
                break
        self.write_index(index)

    # ── 统计 ──

    def stats(self) -> Dict:
        """存储统计信息"""
        self.ensure_dirs()
        longterm_count = len(list(self.longterm_dir.glob("*")))
        daily_count = len(list(self.daily_dir.glob("*.md")))

        index = self.read_index()
        total_entries = len(index.get("entries", []))

        return {
            "longterm_files": longterm_count,
            "daily_files": daily_count,
            "total_indexed": total_entries,
            "data_dir": str(self.data_dir),
        }
