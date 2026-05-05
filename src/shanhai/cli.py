"""Shanhai Memory CLI"""

import sys
import json


def main():
    if len(sys.argv) < 2:
        print("🧠 Shanhai Memory — AI Agent Memory Layer")
        print()
        print("Usage:")
        print("  shanhai search <query>          语义搜索记忆")
        print("  shanhai write <content>         写入记忆")
        print("  shanhai status                  查看记忆状态")
        print("  shanhai dream                   触发记忆巩固")
        print("  shanhai export                  导出记忆")
        print()
        print("Options:")
        print("  --tags <tag1,tag2>              标签（用于 write）")
        print("  --confidence <high|medium|low>  置信度")
        print("  --source <source>               来源")
        print("  --max-results <n>               最大返回数")
        print("  --min-score <f>                 最低分数")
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

    # 延迟导入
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
        print(f"✅ 已写入记忆")
        print(f"   内容: {entry.content}")
        if tags:
            print(f"   标签: {', '.join(tags)}")
        if entry.conflict:
            print(f"   ⚠️ 检测到与已有记忆冲突")

    elif cmd == "status":
        stats = mem.status()
        print("🧠 Shanhai Memory 状态")
        print(f"   数据目录: {stats['data_dir']}")
        print(f"   总条目数: {stats['total_entries']}")
        print(f"   活跃条目: {stats['active_entries']}")
        print(f"   长期文件: {stats['longterm_files']}")
        print(f"   每日文件: {stats['daily_files']}")
        print(f"   Embedding: {stats['embedding_provider']}")

    elif cmd == "dream":
        print("🌙 开始记忆巩固...")
        report = mem.dream()
        print(report.summary())

    elif cmd == "export":
        data = mem.export_data(format="json")
        print(data)

    else:
        print(f"❌ 未知命令: {cmd}")
        print("   运行 shanhai 查看帮助")


if __name__ == "__main__":
    main()
