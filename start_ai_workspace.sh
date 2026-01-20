#!/bin/bash
# 启动 AI 工作台

echo "🚀 启动造价投标 AI 工作台..."
echo ""

# 打开 HTML 文件
if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS
    open ai_workspace.html
else
    # Linux
    xdg-open ai_workspace.html
fi

echo "✅ AI 工作台已启动"
echo ""
echo "💡 提示："
echo "  - 如果 DeepSeek 页面无法显示，请安装 Chrome 插件："
echo "    'Ignore X-Frame-Options'"
echo "  - 插件地址：https://chrome.google.com/webstore"
echo ""
echo "⌨️  快捷键："
echo "  - Ctrl/Cmd + 1: 切换到 DeepSeek"
echo "  - Ctrl/Cmd + 2: 切换到 ChatGPT"
echo "  - Ctrl/Cmd + K: 打开知识库"
