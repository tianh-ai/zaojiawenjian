#!/usr/bin/env python3
"""
造价投标知识库 MCP Server
提供知识库查询、文件管理、索引控制等功能
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

# MCP SDK
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    Tool,
    TextContent,
    Resource,
    ResourceTemplate,
)

# 配置路径
WORKSPACE = Path(__file__).parent
RAGTEST_DIR = WORKSPACE / "ragtest"
INPUT_DIR = RAGTEST_DIR / "input"
OUTPUT_DIR = RAGTEST_DIR / "output"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"

# 导入混合搜索引擎
sys.path.insert(0, str(WORKSPACE))
try:
    from hybrid_search import HybridSearchEngine
    HYBRID_SEARCH_AVAILABLE = True
except ImportError:
    HYBRID_SEARCH_AVAILABLE = False

# 创建 MCP 服务器
server = Server("knowledge-base")


# ============ 工具定义 ============

@server.list_tools()
async def list_tools() -> list[Tool]:
    """列出所有可用工具"""
    return [
        Tool(
            name="search_knowledge",
            description="搜索知识库。支持快速搜索（关键词）和深度分析（复杂问题）。",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索查询内容"
                    },
                    "mode": {
                        "type": "string",
                        "enum": ["auto", "fast", "deep"],
                        "description": "搜索模式：auto=自动判断，fast=快速搜索，deep=深度分析",
                        "default": "auto"
                    }
                },
                "required": ["query"]
            }
        ),
        Tool(
            name="list_documents",
            description="列出知识库中的所有文档",
            inputSchema={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "文件名过滤模式（可选）"
                    }
                }
            }
        ),
        Tool(
            name="get_document_content",
            description="获取指定文档的内容",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "文档文件名"
                    }
                },
                "required": ["filename"]
            }
        ),
        Tool(
            name="add_document",
            description="添加文档到知识库（支持文本内容）",
            inputSchema={
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "文档文件名（不含路径）"
                    },
                    "content": {
                        "type": "string",
                        "description": "文档内容"
                    }
                },
                "required": ["filename", "content"]
            }
        ),
        Tool(
            name="get_index_status",
            description="获取知识库索引状态",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="rebuild_fts_index",
            description="重建快速搜索索引（FTS5）",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="start_graphrag_index",
            description="启动 GraphRAG 深度索引（后台运行）",
            inputSchema={
                "type": "object",
                "properties": {}
            }
        ),
        Tool(
            name="get_archive_files",
            description="获取存档类文件列表（证件、财务报表、截图等）",
            inputSchema={
                "type": "object",
                "properties": {
                    "file_type": {
                        "type": "string",
                        "description": "文件类型过滤（如：身份证、营业执照、财务报表）"
                    }
                }
            }
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """执行工具调用"""
    
    if name == "search_knowledge":
        return await search_knowledge(arguments)
    elif name == "list_documents":
        return await list_documents(arguments)
    elif name == "get_document_content":
        return await get_document_content(arguments)
    elif name == "add_document":
        return await add_document(arguments)
    elif name == "get_index_status":
        return await get_index_status(arguments)
    elif name == "rebuild_fts_index":
        return await rebuild_fts_index(arguments)
    elif name == "start_graphrag_index":
        return await start_graphrag_index(arguments)
    elif name == "get_archive_files":
        return await get_archive_files(arguments)
    else:
        return [TextContent(type="text", text=f"未知工具: {name}")]


# ============ 工具实现 ============

async def search_knowledge(args: dict) -> list[TextContent]:
    """搜索知识库"""
    query = args.get("query", "")
    mode = args.get("mode", "auto")
    
    if not query:
        return [TextContent(type="text", text="错误：查询内容不能为空")]
    
    results = []
    
    # 使用混合搜索
    if HYBRID_SEARCH_AVAILABLE:
        try:
            engine = HybridSearchEngine(str(RAGTEST_DIR))
            
            if mode == "auto":
                # 自动判断
                result = engine.hybrid_search(query)
                results.append(f"【{result['mode']}】\n")
                results.append(result['content'])
                if result.get('fts_results'):
                    results.append(f"\n\n--- 相关文档片段 ---\n")
                    for r in result['fts_results'][:3]:
                        results.append(f"\n📄 {r['source']}:\n{r['content'][:500]}...")
            
            elif mode == "fast":
                # 快速搜索
                fts_results = engine.fts_search(query, limit=10)
                if fts_results:
                    results.append(f"找到 {len(fts_results)} 个相关结果：\n")
                    for i, r in enumerate(fts_results, 1):
                        results.append(f"\n{i}. 📄 {r['source']}\n{r['content'][:500]}...")
                else:
                    results.append("未找到相关内容")
            
            elif mode == "deep":
                # 深度分析（GraphRAG）
                result = engine.graphrag_search(query)
                results.append(result)
        
        except Exception as e:
            results.append(f"搜索错误: {e}")
    else:
        # 回退到简单搜索
        results.append(await simple_search(query))
    
    return [TextContent(type="text", text="\n".join(results))]


async def simple_search(query: str) -> str:
    """简单文本搜索"""
    results = []
    if INPUT_DIR.exists():
        for txt_file in INPUT_DIR.glob("*.txt"):
            try:
                content = txt_file.read_text(encoding='utf-8')
                if query.lower() in content.lower():
                    # 找到匹配的上下文
                    idx = content.lower().find(query.lower())
                    start = max(0, idx - 200)
                    end = min(len(content), idx + 200)
                    snippet = content[start:end]
                    results.append(f"📄 {txt_file.name}:\n...{snippet}...")
            except:
                pass
    
    if results:
        return f"找到 {len(results)} 个相关结果：\n\n" + "\n\n".join(results[:5])
    return "未找到相关内容"


async def list_documents(args: dict) -> list[TextContent]:
    """列出文档"""
    pattern = args.get("pattern", "*")
    
    documents = []
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob(f"*{pattern}*"):
            if f.is_file():
                size = f.stat().st_size
                documents.append(f"{f.name} ({size/1024:.1f} KB)")
    
    if documents:
        return [TextContent(type="text", text=f"知识库文档 ({len(documents)} 个):\n" + "\n".join(documents))]
    return [TextContent(type="text", text="知识库为空")]


async def get_document_content(args: dict) -> list[TextContent]:
    """获取文档内容"""
    filename = args.get("filename", "")
    
    file_path = INPUT_DIR / filename
    if not file_path.exists():
        # 尝试查找
        matches = list(INPUT_DIR.glob(f"*{filename}*"))
        if matches:
            file_path = matches[0]
        else:
            return [TextContent(type="text", text=f"文件不存在: {filename}")]
    
    try:
        content = file_path.read_text(encoding='utf-8')
        # 限制长度
        if len(content) > 10000:
            content = content[:10000] + f"\n\n... (共 {len(content)} 字符，已截断)"
        return [TextContent(type="text", text=f"📄 {file_path.name}\n\n{content}")]
    except Exception as e:
        return [TextContent(type="text", text=f"读取失败: {e}")]


async def add_document(args: dict) -> list[TextContent]:
    """添加文档"""
    filename = args.get("filename", "")
    content = args.get("content", "")
    
    if not filename or not content:
        return [TextContent(type="text", text="错误：文件名和内容不能为空")]
    
    # 确保目录存在
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # 保存文件
    file_path = INPUT_DIR / filename
    try:
        file_path.write_text(content, encoding='utf-8')
        return [TextContent(type="text", text=f"✅ 文档已添加: {filename} ({len(content)} 字符)")]
    except Exception as e:
        return [TextContent(type="text", text=f"保存失败: {e}")]


async def get_index_status(args: dict) -> list[TextContent]:
    """获取索引状态"""
    status = []
    
    # 文档数量
    doc_count = len(list(INPUT_DIR.glob("*.txt"))) if INPUT_DIR.exists() else 0
    status.append(f"📚 文档数量: {doc_count}")
    
    # FTS 索引
    fts_db = RAGTEST_DIR / "fts_index.db"
    if fts_db.exists():
        status.append(f"⚡ FTS索引: 已建立 ({fts_db.stat().st_size/1024:.1f} KB)")
    else:
        status.append("⚡ FTS索引: 未建立")
    
    # GraphRAG 索引
    entities_file = OUTPUT_DIR / "entities.parquet"
    if entities_file.exists():
        status.append(f"🧠 GraphRAG索引: 已建立")
        # 检查进度
        log_file = RAGTEST_DIR / "logs" / "indexing-engine.log"
        if log_file.exists():
            try:
                log_content = log_file.read_text()
                lines = log_content.strip().split('\n')
                for line in reversed(lines[-20:]):
                    if 'progress' in line:
                        status.append(f"   最新进度: {line.split(' - ')[-1]}")
                        break
            except:
                pass
    else:
        status.append("🧠 GraphRAG索引: 未建立或进行中")
    
    return [TextContent(type="text", text="\n".join(status))]


async def rebuild_fts_index(args: dict) -> list[TextContent]:
    """重建 FTS 索引"""
    if not HYBRID_SEARCH_AVAILABLE:
        return [TextContent(type="text", text="错误：混合搜索模块不可用")]
    
    try:
        engine = HybridSearchEngine(str(RAGTEST_DIR))
        result = engine.rebuild_fts_index()
        return [TextContent(type="text", text=f"✅ FTS索引重建完成\n{json.dumps(result, ensure_ascii=False, indent=2)}")]
    except Exception as e:
        return [TextContent(type="text", text=f"重建失败: {e}")]


async def start_graphrag_index(args: dict) -> list[TextContent]:
    """启动 GraphRAG 索引"""
    try:
        cmd = f"cd {RAGTEST_DIR} && nohup {VENV_PYTHON} -m graphrag index --root . > /tmp/graphrag_index.log 2>&1 &"
        subprocess.run(cmd, shell=True)
        return [TextContent(type="text", text="✅ GraphRAG 索引已在后台启动\n查看日志: tail -f /tmp/graphrag_index.log")]
    except Exception as e:
        return [TextContent(type="text", text=f"启动失败: {e}")]


async def get_archive_files(args: dict) -> list[TextContent]:
    """获取存档文件"""
    file_type = args.get("file_type", "")
    
    archive_files = []
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob("*.txt"):
            try:
                content = f.read_text(encoding='utf-8')
                if content.startswith("【存档文件】"):
                    if not file_type or file_type in content:
                        # 提取摘要信息
                        lines = content.split('\n')[:6]
                        archive_files.append(f"📁 {f.stem}\n" + "\n".join(lines[1:5]))
            except:
                pass
    
    if archive_files:
        return [TextContent(type="text", text=f"存档文件 ({len(archive_files)} 个):\n\n" + "\n\n---\n\n".join(archive_files))]
    return [TextContent(type="text", text="没有找到存档文件")]


# ============ 资源定义 ============

@server.list_resources()
async def list_resources() -> list[Resource]:
    """列出可用资源"""
    resources = []
    
    # 列出输入目录的文档
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob("*.txt"):
            resources.append(Resource(
                uri=f"file://{f}",
                name=f.name,
                mimeType="text/plain"
            ))
    
    return resources[:50]  # 限制数量


@server.read_resource()
async def read_resource(uri: str) -> str:
    """读取资源内容"""
    if uri.startswith("file://"):
        path = Path(uri[7:])
        if path.exists():
            return path.read_text(encoding='utf-8')
    return "资源不存在"


# ============ 主函数 ============

async def main():
    """运行 MCP 服务器"""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options()
        )


if __name__ == "__main__":
    asyncio.run(main())
