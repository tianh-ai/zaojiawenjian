#!/usr/bin/env python3
"""
AI 对话上下文自动记录工具

功能：记录 AI 对话过程中的关键信息，便于下次会话了解上下文
特点：所有内容（AI_CONTEXT.md, PROJECT_RULES.md）都从 JSON 数据源自动生成
"""

import json
import subprocess
from datetime import datetime
from pathlib import Path

PROJECT_DIR = Path("/Users/tianmac/vscode/造价投标文件生成")
CONTEXT_FILE = PROJECT_DIR / "AI_CONTEXT.md"
RULES_FILE = PROJECT_DIR / "PROJECT_RULES.md"


def add_context_entry(category, title, content, priority="normal"):
    """
    添加上下文条目

    Args:
        category: 分类 (config | issue | decision | solution | note)
        title: 标题
        content: 内容
        priority: 优先级 (high | normal | low)
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    entry = {
        "timestamp": timestamp,
        "category": category,
        "priority": priority,
        "title": title,
        "content": content
    }

    # 读取现有条目
    context_file = PROJECT_DIR / "ai_context.json"
    if context_file.exists():
        with open(context_file, 'r', encoding='utf-8') as f:
            entries = json.load(f)
    else:
        entries = []

    # 添加新条目
    entries.insert(0, entry)  # 最新的在前

    # 保持最近 50 条
    entries = entries[:50]

    # 保存
    with open(context_file, 'w', encoding='utf-8') as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)

    return entry


def add_rule(priority, title, content, rule_type="general"):
    """
    添加规则条目

    Args:
        priority: 优先级 (high | medium | low)
        title: 规则标题
        content: 规则内容
        rule_type: 规则类型 (general | graphrag | code | context | trap)
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    entry = {
        "timestamp": timestamp,
        "priority": priority,
        "title": title,
        "content": content,
        "type": rule_type
    }

    # 读取现有规则
    rules_file = PROJECT_DIR / "rules.json"
    if rules_file.exists():
        with open(rules_file, 'r', encoding='utf-8') as f:
            rules = json.load(f)
    else:
        rules = []

    # 检查是否已存在相同标题的规则
    rules = [r for r in rules if r['title'] != title]

    # 添加新规则
    rules.insert(0, entry)

    # 保存
    with open(rules_file, 'w', encoding='utf-8') as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)

    return entry


def add_work_log(ai_name, tasks):
    """
    添加工作日志到 WORK_LOG.md

    Args:
        ai_name: AI 名称 (如 "Claude Sonnet", "GPT-4")
        tasks: 任务列表 [{title, description, files}, ...]
    """
    work_log_file = PROJECT_DIR / "WORK_LOG.md"
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    # 读取现有内容
    if work_log_file.exists():
        content = work_log_file.read_text(encoding='utf-8')
    else:
        content = "# 工作日志\n\n> 多 AI 协作时，完成任务后请在此记录\n\n---\n\n"

    # 检查今天是否已有记录
    today_header = f"## {today}"
    today_index = content.find(today_header)

    if today_index == -1:
        # 今天的记录不存在，添加新日期
        # 找到 "---\n\n## 如何使用" 的位置，在此之前插入
        insert_pos = content.find("---\n\n## 如何使用")
        if insert_pos == -1:
            insert_pos = len(content)

        new_entry = f"---\n\n## {today}\n\n### {ai_name} (会话 {today} {timestamp})\n\n"
        for task in tasks:
            new_entry += f"- ✅ **{task['title']}**\n"
            if 'description' in task:
                new_entry += f"  - {task['description']}\n"
            if 'files' in task:
                new_entry += f"  - 文件: {task['files']}\n"
            new_entry += "\n"

        content = content[:insert_pos] + new_entry + content[insert_pos:]
    else:
        # 今天的记录已存在，追加到对应 AI 下方
        ai_header = f"### {ai_name}"
        ai_index = content.find(ai_header, today_index)

        if ai_index == -1:
            # 今天没有这个 AI 的记录，添加新的 AI 条目
            # 找到下一个日期标题或 "## 如何使用"
            next_section_start = content.find("\n## ", today_index + len(today_header))
            if next_section_start == -1:
                next_section_start = content.find("\n## 如何使用")

            new_entry = f"\n### {ai_name} (会话 {today} {timestamp})\n\n"
            for task in tasks:
                new_entry += f"- ✅ **{task['title']}**\n"
                if 'description' in task:
                    new_entry += f"  - {task['description']}\n"
                if 'files' in task:
                    new_entry += f"  - 文件: {task['files']}\n"
                new_entry += "\n"

            content = content[:next_section_start] + new_entry + content[next_section_start:]
        else:
            # 追加到现有 AI 记录的任务列表中
            # 找到下一个标题（### 或 ##）的位置
            task_section_start = content.find("\n- ", ai_index)
            if task_section_start == -1:
                # 这个 AI 还没有任务，在 AI 标题后添加
                task_section_start = content.find("\n", ai_index) + 1

            # 找到任务列表的结束位置（下一个 ### 或 ##）
            task_section_end = len(content)
            search_pos = task_section_start
            while True:
                next_header = content.find("\n##", search_pos)
                next_subheader = content.find("\n###", search_pos)
                if next_header == -1 and next_subheader == -1:
                    break
                if next_header == -1:
                    next_found = next_subheader
                elif next_subheader == -1:
                    next_found = next_header
                else:
                    next_found = min(next_header, next_subheader)

                if next_found > task_section_start:
                    task_section_end = next_found
                    break
                search_pos = next_found + 1

            # 在任务列表末尾追加
            new_tasks = ""
            for task in tasks:
                new_tasks += f"- ✅ **{task['title']}**\n"
                if 'description' in task:
                    new_tasks += f"  - {task['description']}\n"
                if 'files' in task:
                    new_tasks += f"  - 文件: {task['files']}\n"
                new_tasks += "\n"

            content = content[:task_section_end] + new_tasks + content[task_section_end:]

    # 保存
    work_log_file.write_text(content, encoding='utf-8')
    return True


def generate_context_md():
    """从 JSON 生成 AI_CONTEXT.md 文档"""
    context_file = PROJECT_DIR / "ai_context.json"

    if not context_file.exists():
        return "# 未找到上下文记录\n\n运行 `python auto_update_context.py --help` 查看如何添加记录"

    with open(context_file, 'r', encoding='utf-8') as f:
        entries = json.load(f)

    # 按分类分组
    by_category = {
        "config": [],
        "issue": [],
        "decision": [],
        "solution": [],
        "note": []
    }

    for entry in entries:
        cat = entry["category"]
        if cat in by_category:
            by_category[cat].append(entry)

    # 生成 Markdown
    md = "# AI 对话上下文\n\n"
    md += f"> 最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
    md += "---\n\n"

    # 配置信息
    if by_category["config"]:
        md += "## ⚙️ 重要配置\n\n"
        for entry in by_category["config"][:10]:  # 只显示最近 10 条
            priority_icon = "🔴" if entry["priority"] == "high" else "📝"
            md += f"### {priority_icon} {entry['title']}\n\n"
            md += f"**时间**: {entry['timestamp']}\n\n"
            md += f"{entry['content']}\n\n"
            md += "---\n\n"

    # 当前问题
    if by_category["issue"]:
        md += "## 🔥 当前问题\n\n"
        for entry in by_category["issue"][:5]:
            priority_icon = "🔴" if entry["priority"] == "high" else "🟡"
            md += f"### {priority_icon} {entry['title']}\n\n"
            md += f"**时间**: {entry['timestamp']}\n\n"
            md += f"{entry['content']}\n\n"
            md += "---\n\n"

    # 解决方案
    if by_category["solution"]:
        md += "## ✅ 解决方案\n\n"
        for entry in by_category["solution"][:10]:
            md += f"### {entry['title']}\n\n"
            md += f"**时间**: {entry['timestamp']}\n\n"
            md += f"{entry['content']}\n\n"
            md += "---\n\n"

    # 决策记录
    if by_category["decision"]:
        md += "## 📋 重要决策\n\n"
        for entry in by_category["decision"][:10]:
            md += f"### {entry['title']}\n\n"
            md += f"**时间**: {entry['timestamp']}\n\n"
            md += f"{entry['content']}\n\n"
            md += "---\n\n"

    # 其他笔记
    if by_category["note"]:
        md += "## 📝 其他笔记\n\n"
        for entry in by_category["note"][:10]:
            md += f"### {entry['title']}\n\n"
            md += f"**时间**: {entry['timestamp']}\n\n"
            md += f"{entry['content']}\n\n"
            md += "---\n\n"

    return md


def generate_rules_md():
    """从 JSON 和实际状态生成 PROJECT_RULES.md"""
    rules_file = PROJECT_DIR / "rules.json"

    # 基础规则（从代码中定义，不依赖 JSON）
    base_rules = {
        "high": [],
        "medium": [],
        "low": []
    }

    # 从 JSON 加载动态规则
    if rules_file.exists():
        with open(rules_file, 'r', encoding='utf-8') as f:
            rules = json.load(f)

        for rule in rules:
            base_rules[rule["priority"]].append(rule)

    # 检测当前状态，动态生成规则
    # 1. 检查 GraphRAG 索引状态
    try:
        result = subprocess.run(
            ["ps", "aux"],
            capture_output=True,
            text=True
        )
        graphrag_running = any('graphrag index' in line and 'grep' not in line
                              for line in result.stdout.split('\n'))

        if graphrag_running:
            base_rules["high"].append({
                "title": "禁止停止 GraphRAG 索引",
                "content": "当前索引正在运行（PID 48499），禁止 kill 进程。索引支持断点续传，无需重启。",
                "type": "graphrag"
            })
    except:
        pass

    # 生成 Markdown
    md = "# 造价投标文件生成系统 - 开发规则\n\n"
    md += f"> **最后更新**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
    md += "> **说明**: 本文档从 `rules.json` 和当前系统状态自动生成，请使用命令行工具添加/修改规则。\n\n"
    md += "---\n\n"

    # 按类型分组规则
    by_type = {
        "general": {"high": [], "medium": [], "low": []},
        "graphrag": {"high": [], "medium": [], "low": []},
        "code": {"high": [], "medium": [], "low": []},
        "context": {"high": [], "medium": [], "low": []},
        "trap": {"high": [], "medium": [], "low": []}
    }

    for priority in ["high", "medium", "low"]:
        for rule in base_rules[priority]:
            rule_type = rule.get("type", "general")
            if rule_type in by_type:
                by_type[rule_type][priority].append(rule)

    # 高优先级规则
    md += "## 🔴 高优先级规则（必须遵循）\n\n"

    if by_type["general"]["high"] or by_type["context"]["high"]:
        md += "### 通用规则\n\n"
        for rule in by_type["general"]["high"] + by_type["context"]["high"]:
            md += f"#### {rule['title']}\n\n"
            md += f"{rule['content']}\n\n"
            md += f"_(更新于: {rule.get('timestamp', 'N/A')}_)\n\n"

    if by_type["graphrag"]["high"]:
        md += "### GraphRAG 索引规则\n\n"
        for rule in by_type["graphrag"]["high"]:
            md += f"#### {rule['title']}\n\n"
            md += f"{rule['content']}\n\n"
            md += f"_(更新于: {rule.get('timestamp', 'N/A')}_)\n\n"

    # 中优先级规则
    md += "## 🟡 中优先级规则（建议遵循）\n\n"

    if by_type["general"]["medium"] or by_type["context"]["medium"]:
        md += "### 通用规则\n\n"
        for rule in by_type["general"]["medium"] + by_type["context"]["medium"]:
            md += f"#### {rule['title']}\n\n"
            md += f"{rule['content']}\n\n"
            md += f"_(更新于: {rule.get('timestamp', 'N/A')}_)\n\n"

    # 低优先级规则
    md += "## 🟢 低优先级规则（时间充裕时）\n\n"

    if by_type["general"]["low"] or by_type["code"]["low"]:
        md += "### 通用规则\n\n"
        for rule in by_type["general"]["low"] + by_type["code"]["low"]:
            md += f"#### {rule['title']}\n\n"
            md += f"{rule['content']}\n\n"
            md += f"_(更新于: {rule.get('timestamp', 'N/A')}_)\n\n"

    # 常见陷阱
    if by_type["trap"]["high"] or by_type["trap"]["medium"]:
        md += "## ⚠️ 常见陷阱\n\n"
        for rule in by_type["trap"]["high"] + by_type["trap"]["medium"]:
            md += f"### ❌ {rule['title']}\n\n"
            md += f"{rule['content']}\n\n"
            md += f"_(更新于: {rule.get('timestamp', 'N/A')}_)\n\n"

    # 使用方法
    md += "---\n\n"
    md += "## 🛠️ 规则管理命令\n\n"
    md += "### 添加规则\n"
    md += "```bash\n"
    md += "# 添加高优先级规则\n"
    md += "python auto_update_context.py --add-rule high '规则标题' '规则内容' general\n\n"
    md += "# 添加 GraphRAG 相关规则\n"
    md += "python auto_update_context.py --add-rule high '规则标题' '规则内容' graphrag\n\n"
    md += "# 添加陷阱提示\n"
    md += "python auto_update_context.py --add-rule medium '标题' '内容' trap\n"
    md += "```\n\n"

    md += "### 更新所有文档\n"
    md += "```bash\n"
    md += "python auto_update_context.py --generate-all\n"
    md += "```\n\n"
    md += "这会同时更新:\n"
    md += "- `AI_CONTEXT.md` (对话上下文)\n"
    md += "- `PROJECT_RULES.md` (开发规则)\n\n"

    md += "---\n\n"
    md += f"**最后更新**: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    md += "**数据源**: `ai_context.json`, `rules.json` + 动态检测\n"

    return md


def main():
    """命令行接口"""
    import sys

    if len(sys.argv) < 2:
        print("AI 对话上下文 & 规则管理工具")
        print("\n=== 上下文管理 ===")
        print("添加记录:")
        print("  python auto_update_context.py <分类> <标题> <内容>")
        print("\n分类:")
        print("  config  - 重要配置")
        print("  issue   - 当前问题")
        print("  decision - 重要决策")
        print("  solution - 解决方案")
        print("  note    - 其他笔记")
        print("\n=== 规则管理 ===")
        print("添加规则:")
        print("  python auto_update_context.py --add-rule <优先级> <标题> <内容> [类型]")
        print("\n优先级: high | medium | low")
        print("类型: general | graphrag | code | context | trap (默认: general)")
        print("\n=== 生成文档 ===")
        print("  python auto_update_context.py --generate       # 生成 AI_CONTEXT.md")
        print("  python auto_update_context.py --generate-rules # 生成 PROJECT_RULES.md")
        print("  python auto_update_context.py --generate-all   # 生成所有文档")
        print("\n=== 示例 ===")
        print('  # 添加配置')
        print('  python auto_update_context.py config "API Keys" "DeepSeek: sk-xxx"')
        print('\n  # 添加高优先级规则')
        print('  python auto_update_context.py --add-rule high "禁止停止索引" "索引运行中禁止 kill" graphrag')
        print('\n  # 添加陷阱提示')
        print('  python auto_update_context.py --add-rule medium "API Key错误" "不要使用 sk-xxx 开头的测试key" trap')
        return

    # 生成所有文档
    if sys.argv[1] == "--generate-all":
        # 生成 AI_CONTEXT.md
        md = generate_context_md()
        CONTEXT_FILE.write_text(md, encoding='utf-8')
        print(f"✅ 已生成: {CONTEXT_FILE}")

        # 生成 PROJECT_RULES.md
        rules_md = generate_rules_md()
        RULES_FILE.write_text(rules_md, encoding='utf-8')
        print(f"✅ 已生成: {RULES_FILE}")

        # 显示统计
        context_count = 0
        if Path("ai_context.json").exists():
            with open("ai_context.json", 'r', encoding='utf-8') as f:
                context_count = len(json.load(f))

        rules_count = 0
        if Path("rules.json").exists():
            with open("rules.json", 'r', encoding='utf-8') as f:
                rules_count = len(json.load(f))

        print(f"\n📊 统计:")
        print(f"   上下文记录: {context_count} 条")
        print(f"   规则记录: {rules_count} 条")

    # 生成规则
    elif sys.argv[1] == "--generate-rules":
        rules_md = generate_rules_md()
        RULES_FILE.write_text(rules_md, encoding='utf-8')
        print(f"✅ 已生成: {RULES_FILE}")

    # 生成上下文
    elif sys.argv[1] == "--generate":
        md = generate_context_md()
        CONTEXT_FILE.write_text(md, encoding='utf-8')
        print(f"✅ 已生成: {CONTEXT_FILE}")

        # 显示统计
        if Path("ai_context.json").exists():
            with open("ai_context.json", 'r', encoding='utf-8') as f:
                entries = json.load(f)
            print(f"   记录数: {len(entries)} 条")

    # 添加规则
    elif sys.argv[1] == "--add-rule" and len(sys.argv) >= 5:
        priority = sys.argv[2]
        title = sys.argv[3]
        content = " ".join(sys.argv[4:-1] if len(sys.argv) > 5 else sys.argv[4:])
        rule_type = sys.argv[-1] if len(sys.argv) > 5 and sys.argv[-1] in ["general", "graphrag", "code", "context", "trap"] else "general"

        entry = add_rule(priority, title, content, rule_type)
        print(f"✅ 已添加规则: [{entry['priority']}] {entry['title']}")
        print(f"   类型: {entry['type']}")
        print(f"   时间: {entry['timestamp']}")
        print("\n运行以下命令生成 PROJECT_RULES.md:")
        print("  python auto_update_context.py --generate-rules")

    # 添加工作日志
    elif sys.argv[1] == "--add-work-log":
        if len(sys.argv) < 4:
            print("用法: python auto_update_context.py --add-work-log <AI名称> <任务标题> [描述] [文件]")
            return

        ai_name = sys.argv[2]
        title = sys.argv[3]
        description = sys.argv[4] if len(sys.argv) > 4 else ""
        files = sys.argv[5] if len(sys.argv) > 5 else ""

        task = {"title": title}
        if description:
            task["description"] = description
        if files:
            task["files"] = files

        add_work_log(ai_name, [task])
        print(f"✅ 已添加工作日志: {ai_name} - {title}")
        print(f"   时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    # 添加上下文
    elif len(sys.argv) >= 3 and not sys.argv[1].startswith("--"):
        category = sys.argv[1]
        title = sys.argv[2]
        content = " ".join(sys.argv[3:])

        entry = add_context_entry(category, title, content)
        print(f"✅ 已添加: [{entry['category']}] {entry['title']}")
        print(f"   时间: {entry['timestamp']}")
        print("\n运行以下命令生成 AI_CONTEXT.md:")
        print("  python auto_update_context.py --generate")

    else:
        main()  # 显示帮助


if __name__ == "__main__":
    main()
