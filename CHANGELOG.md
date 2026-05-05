# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-05-05

### Added
- 记忆过期自动清理 (`expire()`, `shanhai expire`)
- 版本控制/时光机 (`history()`, `revert()`, `shanhai history/revert`)
- 记忆关联图 (`relations()`, `related()`, `relation_graph()`, `shanhai graph`)
- `update()` 方法（保留版本历史）
- 新数据模型: `VersionRecord`, `Relation`, `ExpiryReport`
- CLI 新命令: expire, history, revert, relations, related, graph, update, read, delete

### Fixed
- 修复 force push 导致文档文件丢失的问题

## [0.1.0] - 2026-05-05

### Added
- 三层记忆架构 (L0/L1/L2)
- 语义搜索引擎（支持 OpenAI / 本地 / 降级三种 provider）
- 记忆巩固引擎（Light → Deep → REM 三阶段）
- 防污染机制（来源验证、矛盾检测、置信标注）
- 文件系统持久化存储
- CLI 工具
- 记忆类型标签系统
- 导入/导出功能
- 完整测试覆盖

[0.2.0]: https://github.com/Cainer/shanhai-memory/releases/tag/v0.2.0
[0.1.0]: https://github.com/Cainer/shanhai-memory/releases/tag/v0.1.0
