import sqlite3
import time
from pathlib import Path

# 创建 FTS5 索引
start = time.time()
conn = sqlite3.connect(':memory:')
conn.execute('CREATE VIRTUAL TABLE docs USING fts5(filename, content)')

input_dir = Path('ragtest/input')
for f in input_dir.glob('*.txt'):
    content = f.read_text(encoding='utf-8', errors='ignore')
    conn.execute('INSERT INTO docs VALUES (?, ?)', (f.name, content))

conn.commit()
build_time = time.time() - start
print(f"✅ FTS5 索引构建时间: {build_time:.2f} 秒")

# 测试查询
queries = ["资质证明", "投标人", "工程造价"]
for q in queries:
    start = time.time()
    results = conn.execute(f"SELECT filename, snippet(docs, 1, '【', '】', '...', 30) FROM docs WHERE docs MATCH '{q}' LIMIT 3").fetchall()
    query_time = (time.time() - start) * 1000
    print(f"\n查询 '{q}' ({query_time:.1f}ms):")
    for fname, snippet in results:
        print(f"  - {fname[:30]}: {snippet[:80]}...")

conn.close()
