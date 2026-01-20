#!/bin/bash
# 索引保护脚本 - 防止误删

KB_ROOT="/Volumes/SSD/知识库"
PROTECT_FILE="$KB_ROOT/.index_protected"

# 创建保护标记
if [ ! -f "$PROTECT_FILE" ]; then
  echo "# 索引保护启用" > "$PROTECT_FILE"
  echo "# 创建时间: $(date)" >> "$PROTECT_FILE"
  echo "# 要删除索引，必须先删除此文件" >> "$PROTECT_FILE"
  echo "⚠️  索引保护已启用"
fi

# 检查是否有保护
if [ -f "$PROTECT_FILE" ]; then
  echo "✅ 索引受保护"
  echo ""
  echo "保护规则："
  echo "1. 使用 safe_reindex.sh 安全重建索引"
  echo "2. 删除索引前会自动备份"
  echo "3. 要强制删除，需先删除 $PROTECT_FILE"
fi
