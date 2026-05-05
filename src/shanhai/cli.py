"""Shanhai Memory CLI"""

import sys
import json


def main():
    if len(sys.argv) < 2:
        print("🧠 Shanhai Memory — AI Agent Memory Layer v0.2.0")
        print()
        print("Usage:")
        print("  shanhai search <query>              语义搜索记忆")
        print("  shanhai write <content>             写入记忆")
        print("  shanhai read <index>                读取记忆")
        print("  shanhai update <index> <content>    更新记忆")
        print("  shanhai delete <index>              删除记忆")
        print("  shanhai status                      查看记忆状态")
        print("  shanhai dream                       触发记忆巩固")
        print("  shanhai expire [--max-age <days>]   清理过期记忆")
        print("  shanhai history <index>             查看版本历史")
        print("  shanhai revert <index> [version]    回退到历史版本")
        print("  shanhai relations [index] [type]    查看记忆关联")
        print("  shanhai related <index>             获取关联记忆")
        print("  shanhai graph                       关联图摘要")
        print("  shanhai export                      导出记忆")
        print()
        print("Options:")
        print("  --tags <tag1,tag2>              标签（用于 write）")
        print("  --confidence <high|medium|low>  置信度")
        print("  --source <source>               来源")
        print("  --provider <openai|local|fallback>  Embedding provider")
        print("  --data-dir <path>               数据目录")
        return

    cmd = sys.argv[1]
    args = sys.argv[2:]

    # 解析选项
    opts = {}
    positional = []
    i = 0
    while i < len(args):
        if args[i].startswith("--"):
            key = args[i][2:].replace("-", "_")
            if i + 1 < len(args) and not args[i + 1].startswith("--"):
                opts[key] = args[i + 1]
                i += 2
            else:
                opts[key] = True
                i += 1
        else:
            positional.append(args[i])
            i += 1

    from shanhai.memory import Memory

    provider = opts.get("provider", "fallback")
    data_dir = opts.get("data_dir", "~/.shanhai-memory")
    mem = Memory(data_dir=data_dir, embedding_provider=provider)

    if cmd == "search":
        query = " ".join(positional)
        if not query:
            print("❌ 请提供搜索查询")
            sys.exit(1)
        max_results = int(opts.get("max_results", 10))
        min_score = float(opts.get("min_score", 0.3))

        results = mem.search(query, max_results=max_results, min_score=min_score)
        if not results:
            print("🔍 没有找到匹配的记忆")
        else:
            print(f"🔍 找到 {len(results)} 条相关记忆：\n")
            for i, r in enumerate(results):
                print(f"  {i}. {r}")

    elif cmd == "write":
        content = " ".join(positional)
        if not content:
            print("❌ 请提供记忆内容")
            sys.exit(1)
        tags = opts.get("tags", "").split(",") if opts.get("tags") else []
        tags = [t.strip() for t in tags if t.strip()]
        confidence = opts.get("confidence", "medium")
        source = opts.get("source", "agent_reasoning")

        entry = mem.write(content, tags=tags, confidence=confidence, source=source)
        print(f"✅ 已写入记忆 [#{len(mem._entries)-1}]")
        print(f"   内容: {entry.content}")
        if tags:
            print(f"   标签: {', '.join(tags)}")
        if entry.conflict:
            print(f"   ⚠️ 检测到与已有记忆冲突")

    elif cmd == "read":
        if not positional:
            print("❌ 请提供记忆索引")
            sys.exit(1)
        index = int(positional[0])
        entry = mem.read(index)
        if entry:
            print(f"📝 记忆 #{index}")
            print(f"   内容: {entry.content}")
            print(f"   标签: {', '.join(entry.tags) if entry.tags else 'none'}")
            print(f"   置信度: {entry.confidence}")
            print(f"   来源: {entry.source}")
            print(f"   访问: {entry.access_count}次")
        else:
            print(f"❌ 未找到索引 {index}")

    elif cmd == "update":
        if len(positional) < 2:
            print("❌ 用法: shanhai update <index> <new_content>")
            sys.exit(1)
        index = int(positional[0])
        content = " ".join(positional[1:])
        new_tags = [t.strip() for t in opts.get("tags", "").split(",") if t.strip()] if opts.get("tags") else None
        if mem.update(index, content=content, tags=new_tags):
            print(f"✅ 已更新记忆 #{index}")
            print(f"   使用 'shanhai revert {index}' 回退")
        else:
            print(f"❌ 未找到索引 {index}")

    elif cmd == "delete":
        if not positional:
            print("❌ 请提供记忆索引")
            sys.exit(1)
        index = int(positional[0])
        if mem.delete(index):
            print(f"✅ 已删除记忆 #{index}")
            print(f"   使用 'shanhai revert {index}' 恢复")
        else:
            print(f"❌ 未找到索引 {index}")

    elif cmd == "status":
        stats = mem.status()
        print("🧠 Shanhai Memory 状态")
        print(f"   数据目录: {stats['data_dir']}")
        print(f"   总条目数: {stats['total_entries']}")
        print(f"   活跃条目: {stats['active_entries']}")
        print(f"   长期文件: {stats['longterm_files']}")
        print(f"   每日文件: {stats['daily_files']}")
        print(f"   Embedding: {stats['embedding_provider']}")
        print(f"   版本记录: {stats['version_count']}")
        print(f"   关联关系: {stats['relation_count']}")

    elif cmd == "dream":
        print("🌙 开始记忆巩固...")
        report = mem.dream()
        print(report.summary())

    elif cmd == "expire":
        max_age = int(opts.get("max_age", 90))
        print(f"🧹 清理超过 {max_age} 天的低频记忆...")
        report = mem.expire(max_age_days=max_age)
        print(report.summary())
        if report.preserved:
            print(f"\n   保留的记忆：")
            for p in report.preserved[:10]:
                print(f"      {p}")
        if report.expired:
            print(f"\n   过期的记忆：")
            for e in report.expired[:10]:
                print(f"      ❌ {e.content[:50]}")

    elif cmd == "history":
        if not positional:
            print("❌ 请提供记忆索引")
            sys.exit(1)
        index = int(positional[0])
        versions = mem.history(index)
        if not versions:
            print(f"📋 记忆 #{index} 没有版本历史")
        else:
            print(f"📜 记忆 #{index} 版本历史：\n")
            for v in versions:
                print(f"   v{v.version} [{v.operation}] {v.timestamp}")
                print(f"      {v.content[:60]}")
                print()

    elif cmd == "revert":
        if not positional:
            print("❌ 用法: shanhai revert <index> [version]")
            sys.exit(1)
        index = int(positional[0])
        version = int(positional[1]) if len(positional) > 1 else None
        if mem.revert(index, version=version):
            entry = mem.read(index)
            ver_str = f"v{version}" if version else "上一版本"
            print(f"✅ 已回退记忆 #{index} 到 {ver_str}")
            print(f"   当前内容: {entry.content[:60]}")
        else:
            print(f"❌ 回退失败（无历史版本或索引无效）")

    elif cmd == "relations":
        index = int(positional[0]) if positional else None
        rel_type = positional[1] if len(positional) > 1 else opts.get("type")
        rels = mem.relations(index=index, relation_type=rel_type)
        if not rels:
            print("📋 没有关联关系")
        else:
            print(f"🔗 找到 {len(rels)} 条关联：\n")
            for r in rels:
                src_content = mem._entries[r.source_index].content[:30] if r.source_index < len(mem._entries) else "?"
                tgt_content = mem._entries[r.target_index].content[:30] if r.target_index < len(mem._entries) else "?"
                print(f"   #{r.source_index} --[{r.relation_type}]--> #{r.target_index}")
                print(f"      {src_content} → {tgt_content}")
                print()

    elif cmd == "related":
        if not positional:
            print("❌ 请提供记忆索引")
            sys.exit(1)
        index = int(positional[0])
        related = mem.related(index)
        if not related:
            print(f"📋 记忆 #{index} 没有关联记忆")
        else:
            print(f"🔗 记忆 #{index} 的关联记忆：\n")
            for r in related:
                tags = ", ".join(r.tags) if r.tags else "untagged"
                print(f"   [{tags}] {r.content}")

    elif cmd == "graph":
        graph = mem.relation_graph()
        print("🕸️ 记忆关联图摘要")
        print(f"   节点数: {graph['nodes']}")
        print(f"   关联数: {graph['edges']}")
        print(f"   类型分布:")
        for t, c in graph["types"].items():
            print(f"      {t}: {c}")
        if graph["hubs"]:
            print(f"   核心记忆 (hub):")
            for h in graph["hubs"]:
                print(f"      #{h['index']} ({h['connections']}个关联) {h['content']}")

    elif cmd == "export":
        data = mem.export_data(format="json")
        print(data)

    else:
        print(f"❌ 未知命令: {cmd}")
        print("   运行 shanhai 查看帮助")


if __name__ == "__main__":
    main()
