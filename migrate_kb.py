#!/usr/bin/env python3
"""
知识库迁移工具
将知识库迁移到其他目录（如 SSD）
"""

import shutil
import os
import sys
from pathlib import Path

def migrate_knowledge_base(source_dir: str, target_dir: str, copy_mode: bool = True):
    """
    迁移知识库到新目录
    
    Args:
        source_dir: 源目录（当前知识库位置）
        target_dir: 目标目录（如 SSD 路径）
        copy_mode: True=复制（保留原文件），False=移动
    """
    source = Path(source_dir)
    target = Path(target_dir)
    
    # 需要迁移的目录
    dirs_to_migrate = [
        "ragtest/input",      # 原始文档
        "ragtest/output",     # GraphRAG 索引
        "ragtest/cache",      # 缓存
        "ragtest/logs",       # 日志
        "ragtest/fts_index.db",  # FTS 索引
        "ragtest/settings.yaml", # 配置
        "ragtest/.env",       # 环境变量
    ]
    
    print(f"{'复制' if copy_mode else '移动'}知识库")
    print(f"  源: {source}")
    print(f"  目标: {target}")
    print()
    
    # 检查源目录
    if not source.exists():
        print(f"❌ 源目录不存在: {source}")
        return False
    
    # 创建目标目录
    target_ragtest = target / "ragtest"
    target_ragtest.mkdir(parents=True, exist_ok=True)
    
    # 迁移文件
    for item in dirs_to_migrate:
        src_path = source / item
        dst_path = target / item
        
        if src_path.exists():
            print(f"  📁 {item}...", end=" ")
            try:
                if src_path.is_dir():
                    if dst_path.exists():
                        shutil.rmtree(dst_path)
                    if copy_mode:
                        shutil.copytree(src_path, dst_path)
                    else:
                        shutil.move(src_path, dst_path)
                else:
                    dst_path.parent.mkdir(parents=True, exist_ok=True)
                    if copy_mode:
                        shutil.copy2(src_path, dst_path)
                    else:
                        shutil.move(src_path, dst_path)
                print("✅")
            except Exception as e:
                print(f"❌ {e}")
        else:
            print(f"  ⏭️ {item} (不存在，跳过)")
    
    # 复制程序文件
    program_files = [
        "知识库管理器.py",
        "hybrid_search.py",
        "kb.py",
        "kb_client.py",
        "mcp_server.py",
        "mcp_config.json",
    ]
    
    print("\n复制程序文件:")
    for pf in program_files:
        src = source / pf
        dst = target / pf
        if src.exists():
            print(f"  📄 {pf}...", end=" ")
            try:
                shutil.copy2(src, dst)
                print("✅")
            except Exception as e:
                print(f"❌ {e}")
    
    # 更新配置中的路径
    print("\n更新配置文件路径...")
    update_paths_in_config(target)
    
    print("\n" + "="*50)
    print("✅ 迁移完成！")
    print(f"\n新位置: {target}")
    print(f"\n下一步:")
    print(f"  1. 复制 Python 虚拟环境:")
    print(f"     cp -r {source}/.venv312 {target}/")
    print(f"  2. 或在新目录创建虚拟环境:")
    print(f"     cd {target}")
    print(f"     python3.12 -m venv .venv312")
    print(f"     .venv312/bin/pip install -r requirements.txt")
    print(f"  3. 启动知识库管理器:")
    print(f"     cd {target}")
    print(f"     .venv312/bin/streamlit run 知识库管理器.py")
    
    return True


def update_paths_in_config(target_dir: Path):
    """更新配置文件中的路径"""
    
    # 更新 mcp_config.json
    mcp_config = target_dir / "mcp_config.json"
    if mcp_config.exists():
        import json
        config = json.loads(mcp_config.read_text())
        if "mcpServers" in config and "knowledge-base" in config["mcpServers"]:
            config["mcpServers"]["knowledge-base"]["command"] = str(target_dir / ".venv312/bin/python")
            config["mcpServers"]["knowledge-base"]["args"] = [str(target_dir / "mcp_server.py")]
            mcp_config.write_text(json.dumps(config, indent=2, ensure_ascii=False))
            print("  ✅ mcp_config.json 已更新")


def get_size(path: Path) -> int:
    """获取目录大小"""
    total = 0
    if path.is_file():
        return path.stat().st_size
    for f in path.rglob("*"):
        if f.is_file():
            total += f.stat().st_size
    return total


def show_current_status(source_dir: str):
    """显示当前知识库状态"""
    source = Path(source_dir)
    ragtest = source / "ragtest"
    
    print("当前知识库状态:")
    print(f"  位置: {ragtest}")
    
    dirs = ["input", "output", "cache", "logs"]
    total_size = 0
    
    for d in dirs:
        path = ragtest / d
        if path.exists():
            size = get_size(path)
            total_size += size
            print(f"  📁 {d}: {size/1024/1024:.1f} MB")
    
    # FTS 索引
    fts = ragtest / "fts_index.db"
    if fts.exists():
        size = fts.stat().st_size
        total_size += size
        print(f"  📄 fts_index.db: {size/1024:.1f} KB")
    
    print(f"\n  总大小: {total_size/1024/1024:.1f} MB")
    return total_size


if __name__ == "__main__":
    current_dir = Path(__file__).parent
    
    print("="*50)
    print("知识库迁移工具")
    print("="*50)
    print()
    
    # 显示当前状态
    show_current_status(str(current_dir))
    print()
    
    # 交互式输入目标路径
    if len(sys.argv) > 1:
        target = sys.argv[1]
    else:
        print("请输入目标目录路径（如 SSD 路径）:")
        print("例如: /Volumes/MySSD/知识库")
        target = input("> ").strip()
    
    if not target:
        print("未输入目标路径，退出")
        sys.exit(1)
    
    print()
    print(f"确认迁移到: {target}")
    print("选择模式:")
    print("  1. 复制（保留原文件）")
    print("  2. 移动（删除原文件）")
    choice = input("请选择 [1/2]: ").strip()
    
    copy_mode = choice != "2"
    
    print()
    confirm = input("确认开始？[y/N]: ").strip().lower()
    if confirm == 'y':
        migrate_knowledge_base(str(current_dir), target, copy_mode)
    else:
        print("已取消")
