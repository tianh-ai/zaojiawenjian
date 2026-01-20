#!/bin/bash
# 知识库索引自动备份脚本

KB_ROOT="/Volumes/SSD/知识库"
BACKUP_ROOT="/Volumes/SSD/知识库/backups"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="$BACKUP_ROOT/backup_$TIMESTAMP"

# 创建备份目录
mkdir -p "$BACKUP_DIR"

# 备份索引文件
echo "📦 开始备份索引..."

# 备份 parquet 文件
if [ -d "$KB_ROOT/output" ]; then
  cp -r "$KB_ROOT/output" "$BACKUP_DIR/"
  echo "✅ 已备份 output 目录"
fi

# 备份 FTS5 索引
if [ -f "$KB_ROOT/fts_index.db" ]; then
  cp "$KB_ROOT/fts_index.db" "$BACKUP_DIR/"
  echo "✅ 已备份 FTS5 索引"
fi

# 保留最近 10 个备份
cd "$BACKUP_ROOT"
ls -t | tail -n +11 | xargs rm -rf
echo "🧹 已清理旧备份，保留最新 10 个"

echo "✅ 备份完成: $BACKUP_DIR"
