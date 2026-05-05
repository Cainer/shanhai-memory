# 🧠 Shanhai Memory — AI Agent Memory Layer

> 让 LLM Agent 拥有持久记忆。不是 PPT，是每天在生产环境运行的系统。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)

## 为什么需要这个？

所有 AI Agent 都面临同一个问题：**session 结束就失忆。**

每次对话都从零开始，用户得重复交代偏好、上下文、历史决策。这不智能。

Shanhai Memory 提供一套**分层记忆架构**，让 Agent 能够：
- 🔍 **语义搜索**过去的对话和知识
- 🧠 **自动巩固**重要记忆，遗忘噪音
- 🛡️ **防污染**检测矛盾和低置信信息
- 💾 **持久化**跨 session 存储和检索

## 核心特性

| 特性 | 说明 |
|------|------|
| **三层记忆架构** | L0 元规则 / L1 索引缓存 / L2 按需检索 |
| **语义搜索** | 基于 embedding 的相似度检索，不只是关键词匹配 |
| **记忆巩固（Dreaming）** | Light → Deep → REM 三阶段自动提炼 |
| **防污染机制** | 来源验证、矛盾检测、置信标注 |
| **记忆类型系统** | 偏好/决策/项目/教训/关系 等结构化标签 |
| **Provider 无关** | 支持 OpenAI、本地 embedding、可扩展 |
| **零依赖启动** | 纯 Python，最小依赖，5 分钟跑起来 |

## 架构

```
┌─────────────────────────────────────────────┐
│                  Agent Layer                 │
│            (任何 LLM / Framework)             │
├─────────────────────────────────────────────┤
│              Shanhai Memory API              │
│  ┌─────────┬──────────┬──────────┬────────┐ │
│  │  write  │  search  │  read    │ dream  │ │
│  └────┬────┴─────┬────┴────┬─────┴───┬────┘ │
│       │          │         │         │       │
│  ┌────▼──────────▼─────────▼─────────▼────┐ │
│  │           Memory Storage Layer          │ │
│  │  ┌──────────┬───────────┬────────────┐  │ │
│  │  │ Longterm │   Daily   │   Cache    │  │ │
│  │  │ (专题文件) │  (按日记录)  │  (高频缓存) │  │ │
│  │  └──────────┴───────────┴────────────┘  │ │
│  ├─────────────────────────────────────────┤ │
│  │           Index Layer (Embeddings)       │ │
│  └─────────────────────────────────────────┘ │
└─────────────────────────────────────────────┘
```

## 快速开始

### 安装

```bash
pip install shanhai-memory
```

### 基础使用

```python
from shanhai import Memory

# 初始化（自动创建存储目录）
mem = Memory(data_dir="~/.shanhai-memory")

# 写入记忆
mem.write(
    content="用户喜欢简洁的回复风格，不喜欢客服腔",
    tags=["preference", "communication"],
    confidence="high",
    source="user_explicit"  # 用户明确说的
)

# 语义搜索
results = mem.search("用户的沟通偏好")
for r in results:
    print(f"[{r.score:.2f}] {r.content}")

# 按类型检索
prefs = mem.search_by_tag("preference")

# 记忆巩固（通常由定时任务触发）
mem.dream()
```

### 配置 Embedding Provider

```python
# 使用 OpenAI（默认）
mem = Memory(
    embedding_provider="openai",
    # api_key 从 OPENAI_API_KEY 环境变量读取
)

# 使用本地模型（无需 API）
mem = Memory(
    embedding_provider="local",
    model_name="all-MiniLM-L6-v2"  # sentence-transformers
)
```

## 记忆巩固（Dreaming）

这是 Shanhai 最独特的功能——不是简单存储，而是**像人脑一样在"睡眠"中整理记忆**。

```
Light Phase → 排序 + 暂存最近记忆
Deep Phase  → 评分 + 提升重要记忆到长期存储
REM Phase   → 反思 + 提取模式 + 发现关联
```

评分信号：
- **Frequency** (0.24) — 被检索的频率
- **Relevance** (0.30) — 与核心任务的相关度
- **Query Diversity** — 被多少不同的查询命中
- **Time Decay** — 时间衰减，但重要记忆衰减慢
- **Manual Reinforcement** — 用户明确说"记住这个"

```python
# 手动触发巩固
report = mem.dream()

# 查看巩固报告
print(report.promoted)    # 被提升的记忆
print(report.consolidated) # 被合并的记忆
print(report.patterns)    # 发现的模式
```

## 防污染机制

```python
# 写入时自动验证
mem.write(
    content="项目 deadline 是下周五",
    source="user_explicit",  # 来源标注
    confidence="high",       # 置信度
)

# 检测到矛盾时会标记
# 新记忆: "项目 deadline 是下周一"
# 旧记忆: "项目 deadline 是下周五"
# → 自动标记 [conflict]，不覆盖，等待裁决
```

## 记忆类型

| 类型 | 标签 | 说明 |
|------|------|------|
| 身份 | `[identity]` | 用户名、角色 |
| 偏好 | `[preference]` | 沟通风格、喜好 |
| 目标 | `[goal]` | 长期目标、计划 |
| 项目 | `[project]` | 项目状态、里程碑 |
| 决策 | `[decision]` | 重要决策及原因 |
| 教训 | `[lesson]` | 失败经验、prevention rules |
| 关系 | `[relationship]` | 联系人、团队 |
| 经历 | `[episode]` | 具体事件记录 |

## CLI 工具

```bash
# 搜索记忆
shanhai search "用户的饮食偏好"

# 写入记忆
shanhai write "用户每天07:30称体重" --tags habit,health

# 查看记忆状态
shanhai status

# 手动触发巩固
shanhai dream

# 导出记忆
shanhai export --format json -o backup.json
```

## 与 OpenClaw 集成

Shanhai Memory 是从 [OpenClaw](https://github.com/openclaw/openclaw) Agent 的生产记忆系统中提炼而来。如果你使用 OpenClaw，记忆层已经内置。

独立使用时，Shanhai 可以作为任何 Python 项目的记忆后端。

## API 参考

### `Memory(data_dir, embedding_provider, ...)`

| 方法 | 说明 |
|------|------|
| `write(content, tags, confidence, source)` | 写入记忆 |
| `search(query, max_results, min_score)` | 语义搜索 |
| `search_by_tag(tag)` | 按类型标签搜索 |
| `read(path)` | 读取指定记忆文件 |
| `delete(path)` | 删除记忆（标记删除） |
| `dream()` | 触发记忆巩固 |
| `status()` | 记忆统计信息 |
| `export(format)` | 导出记忆 |
| `import_data(data)` | 导入记忆 |

## 设计哲学

1. **写下来 > 脑记** — session 重启后只有文件还在
2. **先索引后内容** — 不预加载所有记忆，按需检索
3. **用户原话 > Agent 推理** — 冲突时以用户明确的为准
4. **宁可丢弃不失真** — 不确定的信息标注低置信度，不假装确定
5. **记忆有生命周期** — 写入 → 检索 → 巩固 → 提炼 → 归档

## License

MIT © 2026 Cainer

## 致谢

灵感来源：
- [OpenClaw](https://github.com/openclaw/openclaw) — Agent 运行时
- OpenViking 的 L0/L1/L2 分层架构
- EverCore 的粗到细检索策略
- Mercury Second Brain 的记忆类型系统
- 人脑睡眠巩固机制（Light/Deep/REM）
