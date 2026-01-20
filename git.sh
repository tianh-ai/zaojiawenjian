#!/bin/zsh
# Git 快捷脚本 - 用于多 AI 协作时同步代码变更
# 用法: ./git.sh [命令]

cd "$(dirname "$0")"

case "${1:-status}" in
    s|status)
        # 查看状态
        echo "📊 Git 状态"
        echo "==========="
        git status --short
        echo ""
        echo "📝 最近提交:"
        git log --oneline -5
        ;;
    
    c|commit)
        # 快速提交 (自动添加所有变更)
        if [ -z "$2" ]; then
            MSG="自动提交 $(date '+%Y-%m-%d %H:%M')"
        else
            shift
            MSG="$*"
        fi
        git add -A
        git commit -m "$MSG"
        echo "✅ 已提交: $MSG"
        ;;
    
    d|diff)
        # 查看最近变更
        echo "📋 最近变更:"
        git diff HEAD~1 --stat 2>/dev/null || git diff --cached --stat
        ;;
    
    l|log)
        # 详细日志
        git log --oneline -10 --decorate
        ;;
    
    sync)
        # 给另一个 AI 看的同步信息
        echo "=== AI 同步信息 ==="
        echo "📅 时间: $(date '+%Y-%m-%d %H:%M')"
        echo ""
        echo "📝 最近 5 次提交:"
        git log --oneline -5
        echo ""
        echo "📋 最近一次变更的文件:"
        git diff HEAD~1 --name-only 2>/dev/null | head -10
        echo ""
        echo "📊 当前未提交的变更:"
        git status --short
        ;;
    
    h|help|*)
        echo "Git 快捷脚本"
        echo "============"
        echo "用法: ./git.sh [命令]"
        echo ""
        echo "命令:"
        echo "  s, status  - 查看状态和最近提交 (默认)"
        echo "  c, commit  - 快速提交 (./git.sh c \"提交信息\")"
        echo "  d, diff    - 查看最近变更"
        echo "  l, log     - 查看提交历史"
        echo "  sync       - 生成 AI 同步信息"
        echo "  h, help    - 显示帮助"
        ;;
esac
