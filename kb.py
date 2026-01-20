#!/usr/bin/env python3
"""
知识库直接调用模块
不通过 MCP 协议，直接调用功能函数
使用更简单！
"""

import os
import sys
from pathlib import Path

# 添加路径
WORKSPACE = Path(__file__).parent
sys.path.insert(0, str(WORKSPACE))

# 配置 - 支持环境变量覆盖
# 本地: /Volumes/SSD/知识库
# Docker: 通过 KB_DATA_DIR 环境变量配置
RAGTEST_DIR = Path(os.environ.get("KB_DATA_DIR", "/Volumes/SSD/知识库"))
INPUT_DIR = RAGTEST_DIR / "input"
OUTPUT_DIR = RAGTEST_DIR / "output"

# 导入混合搜索
try:
    from hybrid_search import HybridSearchEngine
    _engine = None
    
    def _get_engine():
        global _engine
        if _engine is None:
            _engine = HybridSearchEngine(str(RAGTEST_DIR))
        return _engine
except ImportError:
    _engine = None
    def _get_engine():
        return None


def search(query: str, mode: str = "auto") -> dict:
    """
    搜索知识库
    
    Args:
        query: 搜索查询
        mode: 搜索模式
            - "auto": 自动判断（推荐）
            - "fast": 快速搜索（毫秒级）
            - "deep": 深度分析（需要 GraphRAG 索引）
    
    Returns:
        dict: {
            "success": bool,
            "mode": str,  # 实际使用的模式
            "content": str,  # 主要结果
            "results": list  # 详细结果列表
        }
    
    Example:
        >>> from kb import search
        >>> result = search("投标资质要求")
        >>> print(result["content"])
    """
    engine = _get_engine()
    
    if engine is None:
        # 回退到简单搜索
        return _simple_search(query)
    
    try:
        if mode == "fast":
            results = engine.fts_search(query, limit=10)
            return {
                "success": True,
                "mode": "快速搜索",
                "content": "\n\n".join([f"📄 {r['source']}:\n{r['content'][:500]}" for r in results]) if results else "未找到",
                "results": results
            }
        elif mode == "deep":
            content = engine.graphrag_search(query)
            return {
                "success": True,
                "mode": "深度分析",
                "content": content,
                "results": []
            }
        else:  # auto
            result = engine.hybrid_search(query)
            return {
                "success": True,
                "mode": result.get("mode", "混合搜索"),
                "content": result.get("content", ""),
                "results": result.get("fts_results", [])
            }
    except Exception as e:
        return {
            "success": False,
            "mode": "error",
            "content": f"搜索失败: {e}",
            "results": []
        }


def _simple_search(query: str) -> dict:
    """简单文本搜索"""
    results = []
    if INPUT_DIR.exists():
        for txt_file in INPUT_DIR.glob("*.txt"):
            try:
                content = txt_file.read_text(encoding='utf-8')
                if query.lower() in content.lower():
                    idx = content.lower().find(query.lower())
                    start = max(0, idx - 200)
                    end = min(len(content), idx + 200)
                    results.append({
                        "source": txt_file.name,
                        "content": content[start:end]
                    })
            except:
                pass
    
    return {
        "success": True,
        "mode": "简单搜索",
        "content": "\n\n".join([f"📄 {r['source']}:\n{r['content']}" for r in results[:5]]) if results else "未找到",
        "results": results[:10]
    }


def list_documents(pattern: str = "") -> list:
    """
    列出知识库文档
    
    Args:
        pattern: 文件名过滤（可选）
    
    Returns:
        list: 文档信息列表 [{"name": str, "size": int, "path": str}, ...]
    
    Example:
        >>> from kb import list_documents
        >>> docs = list_documents()
        >>> for doc in docs:
        ...     print(doc["name"])
    """
    documents = []
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob(f"*{pattern}*" if pattern else "*"):
            if f.is_file() and f.suffix == ".txt":
                documents.append({
                    "name": f.name,
                    "size": f.stat().st_size,
                    "path": str(f)
                })
    return documents


def get_document(filename: str) -> str:
    """
    获取文档内容
    
    Args:
        filename: 文件名（支持模糊匹配）
    
    Returns:
        str: 文档内容
    
    Example:
        >>> from kb import get_document
        >>> content = get_document("招标文件")
        >>> print(content[:500])
    """
    # 精确匹配
    file_path = INPUT_DIR / filename
    if file_path.exists():
        return file_path.read_text(encoding='utf-8')
    
    # 模糊匹配
    matches = list(INPUT_DIR.glob(f"*{filename}*"))
    if matches:
        return matches[0].read_text(encoding='utf-8')
    
    return f"文件不存在: {filename}"


def add_document(filename: str, content: str) -> bool:
    """
    添加文档到知识库
    
    Args:
        filename: 文件名
        content: 文档内容
    
    Returns:
        bool: 是否成功
    
    Example:
        >>> from kb import add_document
        >>> add_document("测试文档.txt", "这是测试内容")
    """
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    file_path = INPUT_DIR / filename
    try:
        file_path.write_text(content, encoding='utf-8')
        return True
    except:
        return False


def get_status() -> dict:
    """
    获取知识库状态
    
    Returns:
        dict: {
            "doc_count": int,
            "fts_ready": bool,
            "graphrag_ready": bool,
            "index_progress": str
        }
    
    Example:
        >>> from kb import get_status
        >>> status = get_status()
        >>> print(f"文档数: {status['doc_count']}")
    """
    status = {
        "doc_count": 0,
        "fts_ready": False,
        "graphrag_ready": False,
        "index_progress": ""
    }
    
    # 文档数量
    if INPUT_DIR.exists():
        status["doc_count"] = len(list(INPUT_DIR.glob("*.txt")))
    
    # FTS 索引
    fts_db = RAGTEST_DIR / "fts_index.db"
    status["fts_ready"] = fts_db.exists()
    
    # GraphRAG 索引
    entities_file = OUTPUT_DIR / "entities.parquet"
    status["graphrag_ready"] = entities_file.exists()
    
    # 进度
    log_file = RAGTEST_DIR / "logs" / "indexing-engine.log"
    if log_file.exists():
        try:
            lines = log_file.read_text().strip().split('\n')
            for line in reversed(lines[-20:]):
                if 'progress' in line:
                    status["index_progress"] = line.split(' - ')[-1]
                    break
        except:
            pass
    
    return status


def rebuild_index() -> dict:
    """
    重建快速搜索索引
    
    Returns:
        dict: 重建结果
    
    Example:
        >>> from kb import rebuild_index
        >>> result = rebuild_index()
        >>> print(result)
    """
    engine = _get_engine()
    if engine:
        return engine.rebuild_fts_index()
    return {"error": "搜索引擎不可用"}


def get_archives(file_type: str = "") -> list:
    """
    获取存档文件（证件、财务报表、截图等）
    
    Args:
        file_type: 类型过滤（如：身份证、营业执照）
    
    Returns:
        list: 存档文件信息
    
    Example:
        >>> from kb import get_archives
        >>> archives = get_archives("身份证")
        >>> for a in archives:
        ...     print(a["name"])
    """
    archives = []
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob("*.txt"):
            try:
                content = f.read_text(encoding='utf-8')
                if content.startswith("【存档文件】"):
                    if not file_type or file_type in content:
                        # 解析信息
                        lines = content.split('\n')
                        info = {"name": f.stem, "path": str(f)}
                        for line in lines[2:6]:
                            if '：' in line:
                                k, v = line.split('：', 1)
                                info[k] = v
                        archives.append(info)
            except:
                pass
    return archives


# ============ 快捷函数 ============

def ask(question: str) -> str:
    """
    向知识库提问（自动选择最佳搜索方式）
    
    Args:
        question: 问题
    
    Returns:
        str: 答案
    
    Example:
        >>> from kb import ask
        >>> answer = ask("投标人需要什么资质？")
        >>> print(answer)
    """
    result = search(question, mode="auto")
    return result["content"]


# ============ 测试 ============

if __name__ == "__main__":
    print("=== 知识库模块测试 ===\n")
    
    # 状态
    status = get_status()
    print(f"📊 状态: 文档数={status['doc_count']}, FTS={status['fts_ready']}, GraphRAG={status['graphrag_ready']}")
    print()
    
    # 文档列表
    docs = list_documents()
    print(f"📚 文档: {len(docs)} 个")
    for d in docs[:5]:
        print(f"   - {d['name']} ({d['size']/1024:.1f}KB)")
    print()
    
    # 搜索测试
    if docs:
        print("🔍 搜索测试: '投标'")
        result = search("投标", mode="fast")
        print(f"   模式: {result['mode']}")
        print(f"   结果: {result['content'][:200]}..." if result['content'] else "   无结果")
