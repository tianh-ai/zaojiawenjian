#!/bin/bash
# 安全索引脚本 - 带自动备份

KB_ROOT="/Volumes/SSD/知识库"
WORKSPACE="/Users/tianmac/vscode/造价投标文件生成"

echo "=== 安全索引脚本 ==="
echo ""

# 1. 索引前自动备份
echo "📦 索引前备份..."
"$WORKSPACE/backup_kb_index.sh"

# 2. 询问确认
echo ""
echo "⚠️  即将清空旧索引并重建"
echo "文档数量: $(ls -1 $KB_ROOT/input/*.txt 2>/dev/null | wc -l)"
echo ""
read -p "确认继续? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
  echo "❌ 已取消"
  exit 1
fi

# 3. 清空旧索引（带确认）
echo ""
echo "🗑️  清空旧索引..."
rm -rf "$KB_ROOT/output/*.parquet"
rm -rf "$KB_ROOT/output/lancedb"
echo "✅ 已清空"

# 4. 执行索引
echo ""
echo "🚀 开始索引..."
cd "$WORKSPACE"
.venv312/bin/python -m graphrag index --root "$KB_ROOT"

# 5. 索引后自动备份
echo ""
echo "📦 索引后备份..."
"$WORKSPACE/backup_kb_index.sh"

echo ""
echo "✅ 索引完成！"
