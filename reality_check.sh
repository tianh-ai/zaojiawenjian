#!/bin/bash
# 现实检查脚本 - 清除AI幻觉
# 在每次重要操作前必须执行

echo "=========================================="
echo "🔍 现实检查（Reality Check）"
echo "=========================================="
echo ""

echo "📊 当前系统状态"
echo "---"
echo "1. GraphRAG 索引状态："
if [ -f "graphrag.pid" ]; then
    pid=$(cat graphrag.pid)
    if ps -p $pid > /dev/null 2>&1; then
        echo "   ✅ 运行中 (PID: $pid)"
    else
        echo "   ❌ 已停止（PID文件存在但进程不存在）"
    fi
else
    echo "   ⏹ 未运行"
fi

echo ""
echo "2. 知识库文件："
echo "   - 输入文档: $(ls /Volumes/SSD/知识库/input/*.txt 2>/dev/null | wc -l | tr -d ' ') 个"
echo "   - 输出文件: $(ls /Volumes/SSD/知识库/output/*.parquet 2>/dev/null | wc -l | tr -d ' ') 个"

echo ""
echo "3. API 服务状态："
if lsof -i :8001 > /dev/null 2>&1; then
    echo "   ✅ 运行中 (端口 8001)"
else
    echo "   ❌ 未运行"
fi

echo ""
echo "4. 前端状态："
if lsof -i :8501 > /dev/null 2>&1; then
    echo "   ✅ Streamlit 运行中 (端口 8501)"
else
    echo "   ⏹ Streamlit 未运行"
fi

echo ""
echo "=========================================="
echo "📋 关键文件状态"
echo "---"

files=(
    "CLAUDE.md"
    "AI_CONTEXT.md"
    "PAGE_DESIGN_FINAL_ENHANCED.md"
    "WORK_LOG.md"
)

for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        size=$(ls -lh "$file" | awk '{print $5}')
        modified=$(stat -f "%Sm" -t "%Y-%m-%d %H:%M" "$file")
        echo "✅ $file (${size}, 修改: $modified)"
    else
        echo "❌ $file (不存在)"
    fi
done

echo ""
echo "=========================================="
echo "⚠️  幻觉检查清单"
echo "---"
echo "❓ 索引是否真的在运行？"
echo "   → 验证: ps -p \$(cat graphrag.pid)"
echo ""
echo "❓ API 是否真的可用？"
echo "   → 验证: curl http://localhost:8001/"
echo ""
echo "❓ 前端是否真的打开？"
echo "   → 验证: curl http://localhost:8501"
echo ""
echo "❓ 文档设计真的是3个页面吗？"
echo "   → 验证: cat PAGE_DESIGN_FINAL_ENHANCED.md | grep '页面'"
echo ""
echo "=========================================="
echo "🔗 必须重新读取的文档："
echo "1. AI_CONTEXT.md（最新决策）"
echo "2. PAGE_DESIGN_FINAL_ENHANCED.md（最终设计）"
echo "3. WORK_LOG.md（最近操作）"
echo "=========================================="
