#!/bin/bash
# 检查设计文档的标准流程
# 使用方法：每次需要查找设计文档时，先运行此脚本

echo "=========================================="
echo "📋 设计文档检查清单"
echo "=========================================="
echo ""

echo "🔍 步骤 1: 列出所有设计文档（按时间排序）"
echo "---"
ls -lht *.md 2>/dev/null | grep -E "DESIGN|FRONT|PAGE|AI_CONTEXT" | head -20
echo ""

echo "🔍 步骤 2: 查找包含关键字的文档"
echo "---"
grep -l "前端\|设计\|页面\|需求" *.md 2>/dev/null | head -20
echo ""

echo "🔍 步骤 3: 检查会话记录（最新的）"
echo "---"
ls -lht 会话记录/*.md 2>/dev/null | head -10
echo ""

echo "🔍 步骤 4: 优先级提示"
echo "---"
echo "🔴 最高优先级: PAGE_DESIGN_FINAL_ENHANCED.md"
echo "🔴 最高优先级: AI_CONTEXT.md"
echo "🟡 次优先级: FRONTEND_DESIGN.md"
echo "🟡 次优先级: COMPLETE_SYSTEM_DESIGN.md"
echo ""

echo "=========================================="
echo "⚠️  禁止：随便找一个文档就开始"
echo "⚠️  禁止：只读一个文档就下结论"
echo "=========================================="
