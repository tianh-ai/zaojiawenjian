"""
混合搜索模块：FTS5 快速检索 + GraphRAG 深度分析
FTS5 索引覆盖全部原始文件（input_source），提供即时搜索能力
"""
import sqlite3
import subprocess
from pathlib import Path
from typing import List, Dict, Tuple
import re
import os

# 路径配置
WORKSPACE = Path(__file__).parent
INPUT_DIR = WORKSPACE / "ragtest" / "input"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"

# 知识库配置（包含全部原始文件）
KB_ROOT = Path("/Volumes/SSD/知识库")
INPUT_SOURCE_DIR = KB_ROOT / "input_source"

# FTS5 索引放在知识库目录，索引全部文件
FTS_DB = KB_ROOT / "fts_index.db"


class HybridSearch:
    """混合搜索引擎"""
    
    def __init__(self):
        self.fts_conn = None
        self._init_fts()
    
    def _init_fts(self):
        """初始化 FTS5 索引"""
        self.fts_conn = sqlite3.connect(str(FTS_DB))
        
        # 检查表是否存在
        cursor = self.fts_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='docs'"
        )
        if not cursor.fetchone():
            self._rebuild_fts()
    
    def _rebuild_fts(self):
        """重建 FTS5 索引 - 索引 input_source 全部文件"""
        self.fts_conn.execute('DROP TABLE IF EXISTS docs')
        self.fts_conn.execute('''
            CREATE VIRTUAL TABLE docs USING fts5(
                filename, 
                content,
                tokenize='unicode61'
            )
        ''')
        
        # 优先索引 input_source（全部原始文件）
        source_dir = INPUT_SOURCE_DIR if INPUT_SOURCE_DIR.exists() else INPUT_DIR
        
        if source_dir.exists():
            count = 0
            for f in source_dir.glob('*.txt'):
                try:
                    content = f.read_text(encoding='utf-8', errors='ignore')
                    self.fts_conn.execute(
                        'INSERT INTO docs VALUES (?, ?)', 
                        (f.name, content)
                    )
                    count += 1
                except Exception as e:
                    print(f"警告: 无法索引 {f.name}: {e}")
        
        self.fts_conn.commit()
        print(f"✅ FTS5 索引已重建，共 {self._get_doc_count()} 个文档 (来源: {source_dir})")
    
    def _get_doc_count(self) -> int:
        """获取文档数量"""
        cursor = self.fts_conn.execute('SELECT COUNT(*) FROM docs')
        return cursor.fetchone()[0]
    
    def update_index(self):
        """更新索引（检测新文件）"""
        # 获取已索引的文件
        cursor = self.fts_conn.execute('SELECT filename FROM docs')
        indexed = set(row[0] for row in cursor.fetchall())
        
        # 优先检查 input_source
        source_dir = INPUT_SOURCE_DIR if INPUT_SOURCE_DIR.exists() else INPUT_DIR
        current = set(f.name for f in source_dir.glob('*.txt')) if source_dir.exists() else set()
        
        # 新增文件
        new_files = current - indexed
        # 删除的文件
        removed_files = indexed - current
        
        if new_files or removed_files:
            # 有变化，重建索引（FTS5 不支持高效删除）
            self._rebuild_fts()
            return True
        return False
    
    def classify_query(self, query: str) -> str:
        """兜底搜索：直接在 input_source 原始文件中搜索
        
        当 FTS5 和 GraphRAG 都无结果时，用 grep 搜索全部原始文件。
        这样即使索引还没覆盖到，用户也能找到相关内容。
        
        返回:
            [{'filename': str, 'snippet': str, 'source': 'input_source', 'indexed': False}, ...]
        """
        results = []
        
        if not INPUT_SOURCE_DIR.exists():
            return results
        
        try:
            # 使用 grep 快速搜索
            cmd = ['grep', '-l', '-i', query, '--include=*.txt']
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                cwd=str(INPUT_SOURCE_DIR)
            )
            
            matching_files = []
            if result.returncode == 0:
                matching_files = [f.strip() for f in result.stdout.strip().split('\n') if f.strip()]
            
            # 如果 grep -l 没找到，尝试直接遍历
            if not matching_files:
                for f in INPUT_SOURCE_DIR.glob('*.txt'):
                    try:
                        content = f.read_text(encoding='utf-8', errors='ignore')
                        if query.lower() in content.lower():
                            matching_files.append(f.name)
                            if len(matching_files) >= limit * 2:
                                break
                    except:
                        continue
            
            # 获取每个匹配文件的上下文片段
            for fname in matching_files[:limit * 2]:
                fpath = INPUT_SOURCE_DIR / fname
                if not fpath.exists():
                    continue
                    
                try:
                    content = fpath.read_text(encoding='utf-8', errors='ignore')
                    
                    # 找到关键词位置并提取上下文
                    lower_content = content.lower()
                    lower_query = query.lower()
                    pos = lower_content.find(lower_query)
                    
                    if pos >= 0:
                        # 提取前后各 100 个字符的上下文
                        start = max(0, pos - 100)
                        end = min(len(content), pos + len(query) + 100)
                        snippet = content[start:end]
                        
                        # 添加省略号
                        if start > 0:
                            snippet = '...' + snippet
                        if end < len(content):
                            snippet = snippet + '...'
                        
                        # 高亮关键词
                        snippet = snippet.replace('\n', ' ').replace('\r', '')
                        
                        results.append({
                            'filename': fname,
                            'snippet': snippet,
                            'source': 'input_source',
                            'indexed': False,  # 标记：还未被索引
                            'score': 0  # 兜底搜索不计算分数
                        })
                        
                        if len(results) >= limit:
                            break
                except Exception as e:
                    continue
                    
        except subprocess.TimeoutExpired:
            pass
        except Exception as e:
            print(f"兜底搜索错误: {e}")
        
        return results
    
    def classify_query(self, query: str) -> str:
        """判断查询类型
        
        返回:
            'simple': 简单关键词查询，用 FTS5
            'complex': 复杂分析查询，用 GraphRAG
            'hybrid': 先 FTS5 再 GraphRAG
        """
        # 复杂查询特征
        complex_patterns = [
            r'(汇总|总结|整理|列出|所有|全部)',
            r'(哪些|什么.*要求|需要.*什么)',
            r'(关系|之间|如何.*影响)',
            r'(对比|区别|比较|分析)',
            r'(为什么|原因|怎么.*才能)',
            r'(涉及|相关|关联)',
        ]
        
        # 简单查询特征
        simple_patterns = [
            r'^.{0,10}(是什么|什么是)',
            r'^(找|搜|查).{0,20}$',
            r'^[^？?]*$',  # 没有问号的短查询
        ]
        
        # 检查复杂模式
        for pattern in complex_patterns:
            if re.search(pattern, query):
                return 'complex'
        
        # 检查简单模式
        for pattern in simple_patterns:
            if re.search(pattern, query) and len(query) < 20:
                return 'simple'
        
        # 默认混合模式
        return 'hybrid'
    
    def fts_search(self, query: str, limit: int = 5) -> List[Dict]:
        """FTS5 快速搜索
        
        返回:
            [{'filename': str, 'snippet': str, 'score': float}, ...]
        """
        results = []
        
        try:
            # 转义特殊字符
            safe_query = query.replace('"', '""')
            
            # 尝试精确匹配
            cursor = self.fts_conn.execute(f'''
                SELECT filename, 
                       snippet(docs, 1, '【', '】', '...', 50),
                       bm25(docs)
                FROM docs 
                WHERE docs MATCH '"{safe_query}"'
                ORDER BY bm25(docs)
                LIMIT ?
            ''', (limit,))
            
            results = cursor.fetchall()
            
            # 如果精确匹配太少，尝试分词匹配
            if len(results) < limit:
                words = query.split()
                if len(words) > 1:
                    or_query = ' OR '.join(f'"{w}"' for w in words if len(w) > 1)
                    cursor = self.fts_conn.execute(f'''
                        SELECT filename, 
                               snippet(docs, 1, '【', '】', '...', 50),
                               bm25(docs)
                        FROM docs 
                        WHERE docs MATCH '{or_query}'
                        ORDER BY bm25(docs)
                        LIMIT ?
                    ''', (limit,))
                    
                    additional = cursor.fetchall()
                    seen = set(r[0] for r in results)
                    for r in additional:
                        if r[0] not in seen:
                            results.append(r)
                            if len(results) >= limit:
                                break
        
        except Exception as e:
            print(f"FTS5 搜索错误: {e}")
        
        return [
            {'filename': r[0], 'snippet': r[1], 'score': abs(r[2])}
            for r in results
        ]
    
    def graphrag_search(self, query: str, method: str = 'local') -> str:
        """GraphRAG 深度搜索

        Args:
            query: 查询问题
            method: 'local' (局部搜索) 或 'global' (全局搜索)

        返回:
            GraphRAG 生成的答案
        """
        try:
            cmd = [
                str(VENV_PYTHON), '-m', 'graphrag', 'query',
                '--root', str(KB_ROOT),  # 修复: 使用 KB_ROOT 而不是 WORKSPACE/ragtest
                '--method', method,
                '--query', query
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=str(WORKSPACE)
            )

            if result.returncode == 0:
                return result.stdout
            else:
                return f"GraphRAG 查询失败: {result.stderr}"

        except subprocess.TimeoutExpired:
            return "GraphRAG 查询超时"
        except Exception as e:
            return f"GraphRAG 查询错误: {e}"
    
    def search(self, query: str, mode: str = 'auto') -> Dict:
        """混合搜索
        
        Args:
            query: 查询问题
            mode: 'auto' (自动判断), 'fts5', 'graphrag', 'both'
        
        返回:
            {
                'query_type': str,
                'fts_results': List[Dict],
                'graphrag_answer': str,
                'recommendation': str
            }
        """
        result = {
            'query': query,
            'query_type': None,
            'fts_results': [],
            'graphrag_answer': None,
            'recommendation': None
        }
        
        # 确定查询类型
        if mode == 'auto':
            query_type = self.classify_query(query)
        else:
            query_type = mode
        
        result['query_type'] = query_type
        
        # 执行搜索
        if query_type in ['simple', 'hybrid', 'both', 'fts5']:
            result['fts_results'] = self.fts_search(query)
        
        if query_type in ['complex', 'hybrid', 'both', 'graphrag']:
            # 对于 hybrid 模式，先检查 FTS5 结果质量
            if query_type == 'hybrid' and result['fts_results']:
                # 如果 FTS5 结果很好（分数高），可能不需要 GraphRAG
                if result['fts_results'][0]['score'] < 5:
                    result['recommendation'] = 'FTS5 结果质量较好，可直接使用'
                else:
                    result['graphrag_answer'] = self.graphrag_search(query)
            else:
                result['graphrag_answer'] = self.graphrag_search(query)
        
        # === 兜底搜索：当索引中无结果时，搜索原始文件 ===
        has_fts_results = bool(result['fts_results'])
        has_graphrag_results = result['graphrag_answer'] and not any(
            x in str(result['graphrag_answer']).lower() 
            for x in ['无结果', '没有找到', 'no result', '超时', 'timeout', '失败', 'error']
        )
        
        if not has_fts_results and not has_graphrag_results:
            # 两者都无结果，启用兜底搜索
            fallback_results = self.fallback_search(query)
            if fallback_results:
                result['fallback_results'] = fallback_results
                result['recommendation'] = (
                    f'⚠️ 当前索引范围内未找到相关内容，但在未索引的原始文件中找到 {len(fallback_results)} 条结果。'
                    f'这些文件尚未被 GraphRAG 索引，待索引完成后可获得更好的搜索效果。'
                )
            else:
                result['recommendation'] = '在索引和原始文件中均未找到相关内容。'
        
        return result
    
    def close(self):
        """关闭连接"""
        if self.fts_conn:
            self.fts_conn.close()


# 便捷函数
_search_engine = None

def get_search_engine() -> HybridSearch:
    """获取搜索引擎单例"""
    global _search_engine
    if _search_engine is None:
        _search_engine = HybridSearch()
    return _search_engine


def quick_search(query: str, mode: str = 'auto') -> Dict:
    """快速搜索"""
    engine = get_search_engine()
    return engine.search(query, mode)


def update_fts_index():
    """更新 FTS5 索引"""
    engine = get_search_engine()
    return engine.update_index()


if __name__ == '__main__':
    # 测试
    engine = HybridSearch()
    
    print("=" * 50)
    print("测试查询分类")
    print("=" * 50)
    
    test_queries = [
        "资质证明",
        "投标人需要提供哪些资质？",
        "汇总所有评分标准",
        "什么是工程造价",
        "招标人和投标人之间的关系",
    ]
    
    for q in test_queries:
        qtype = engine.classify_query(q)
        print(f"  '{q}' → {qtype}")
    
    print("\n" + "=" * 50)
    print("测试 FTS5 搜索")
    print("=" * 50)
    
    results = engine.fts_search("投标人资质")
    for r in results:
        print(f"  - {r['filename']}: {r['snippet'][:60]}...")
    
    engine.close()
