"""语义搜索层"""

import hashlib
import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from shanhai.models import MemoryEntry, SearchResult


class EmbeddingProvider:
    """Embedding 提供者基类"""

    def embed(self, text: str) -> List[float]:
        raise NotImplementedError

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        return [self.embed(t) for t in texts]


class LocalProvider(EmbeddingProvider):
    """本地 embedding（sentence-transformers）"""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None

    def embed(self, text: str) -> List[float]:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name)
            except ImportError:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Run: pip install shanhai-memory[local]"
                )
        embedding = self._model.encode(text)
        return embedding.tolist()


class OpenAIProvider(EmbeddingProvider):
    """OpenAI embedding"""

    def __init__(self, model: str = "text-embedding-3-small"):
        self.model = model
        self._client = None

    def embed(self, text: str) -> List[float]:
        if self._client is None:
            try:
                from openai import OpenAI
                self._client = OpenAI()  # reads OPENAI_API_KEY from env
            except ImportError:
                raise ImportError(
                    "openai not installed. "
                    "Run: pip install shanhai-memory[openai]"
                )
        response = self._client.embeddings.create(
            input=text,
            model=self.model,
        )
        return response.data[0].embedding

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI()
        response = self._client.embeddings.create(
            input=texts,
            model=self.model,
        )
        return [d.embedding for d in response.data]


class FallbackProvider(EmbeddingProvider):
    """降级方案：简单的词袋向量（无依赖）"""

    def __init__(self, vocab_size: int = 10000):
        self.vocab_size = vocab_size

    def _hash_token(self, token: str) -> int:
        return int(hashlib.md5(token.encode()).hexdigest(), 16) % self.vocab_size

    def embed(self, text: str) -> List[float]:
        """简单的 TF 向量作为降级方案"""
        tokens = text.lower().split()
        vec = [0.0] * min(self.vocab_size, 512)  # 限制维度
        if not tokens:
            return vec
        for token in tokens:
            idx = self._hash_token(token) % len(vec)
            vec[idx] += 1.0
        # 归一化
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec


def cosine_similarity(a: List[float], b: List[float]) -> float:
    """计算余弦相似度"""
    if len(a) != len(b):
        # 对齐维度
        min_len = min(len(a), len(b))
        a, b = a[:min_len], b[:min_len]

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (norm_a * norm_b)


class SearchEngine:
    """语义搜索引擎"""

    def __init__(self, provider: Optional[EmbeddingProvider] = None):
        self.provider = provider or FallbackProvider()
        self._cache: Dict[str, List[float]] = {}

    def get_provider(self) -> str:
        """返回当前 provider 名称"""
        if isinstance(self.provider, OpenAIProvider):
            return "openai"
        elif isinstance(self.provider, LocalProvider):
            return "local"
        else:
            return "fallback"

    def _embed(self, text: str) -> List[float]:
        """带缓存的 embedding"""
        # 简单的缓存 key
        cache_key = hashlib.md5(text.encode()).hexdigest()
        if cache_key not in self._cache:
            self._cache[cache_key] = self.provider.embed(text)
        return self._cache[cache_key]

    def search(
        self,
        query: str,
        entries: List[MemoryEntry],
        max_results: int = 10,
        min_score: float = 0.3,
    ) -> List[SearchResult]:
        """语义搜索"""
        query_embedding = self._embed(query)

        results = []
        for entry in entries:
            entry_embedding = self._embed(entry.content)
            score = cosine_similarity(query_embedding, entry_embedding)

            if score >= min_score:
                results.append(SearchResult(
                    entry=entry,
                    score=score,
                    query=query,
                ))

        # 按分数降序排列
        results.sort(key=lambda r: r.score, reverse=True)
        return results[:max_results]

    def search_by_tags(
        self,
        tags: List[str],
        entries: List[MemoryEntry],
        match_all: bool = False,
    ) -> List[MemoryEntry]:
        """按标签筛选"""
        results = []
        for entry in entries:
            if match_all:
                if all(t in entry.tags for t in tags):
                    results.append(entry)
            else:
                if any(t in entry.tags for t in tags):
                    results.append(entry)
        return results
