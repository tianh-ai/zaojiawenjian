#!/bin/bash
# =================================================
# 造价投标知识库 - 无人监督自动化启动脚本
# =================================================

set -e

PROJECT_DIR="/Users/tianmac/vscode/造价投标文件生成"
VENV_PYTHON="$PROJECT_DIR/.venv312/bin/python"
AUTOMATION_DIR="$PROJECT_DIR/automation"
LOG_DIR="$AUTOMATION_DIR/logs"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log() { echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"; }
success() { echo -e "${GREEN}✅ $1${NC}"; }
warn() { echo -e "${YELLOW}⚠️  $1${NC}"; }
error() { echo -e "${RED}❌ $1${NC}"; }

# 确保目录存在
mkdir -p "$LOG_DIR"

show_help() {
    echo ""
    echo "造价投标知识库 - 自动化工具"
    echo "=========================================="
    echo ""
    echo "用法: $0 <命令>"
    echo ""
    echo "命令:"
    echo "  build        - 完整构建（文档导入+OCR+索引+部署）"
    echo "  index        - 仅重建索引"
    echo "  watch        - 启动增强版守护进程"
    echo "  status       - 查看所有服务状态"
    echo "  stop         - 停止所有进程"
    echo "  logs         - 查看日志"
    echo ""
}

check_env() {
    log "检查环境..."
    
    # Python
    if [ ! -f "$VENV_PYTHON" ]; then
        error "虚拟环境不存在: $VENV_PYTHON"
        exit 1
    fi
    success "Python 环境就绪"
    
    # Ollama
    if ! curl -s -o /dev/null -w "%{http_code}" http://localhost:11434/api/tags | grep -q "200"; then
        warn "Ollama 未运行，尝试启动..."
        ollama serve &>/dev/null &
        sleep 5
        if ! curl -s -o /dev/null -w "%{http_code}" http://localhost:11434/api/tags | grep -q "200"; then
            error "Ollama 启动失败"
            exit 1
        fi
    fi
    success "Ollama 服务就绪"
}

cmd_build() {
    log "启动完整构建流程..."
    check_env
    
    cd "$PROJECT_DIR"
    
    # 启动技能引擎
    log "注册并执行技能..."
    "$VENV_PYTHON" "$AUTOMATION_DIR/skill_knowledge_base.py" run 2>&1 | tee "$LOG_DIR/skill_build.log"
    
    if [ ${PIPESTATUS[0]} -eq 0 ]; then
        success "构建完成！"
    else
        error "构建失败，查看日志: $LOG_DIR/skill_build.log"
        exit 1
    fi
}

cmd_index() {
    log "启动索引重建..."
    check_env
    
    cd "$PROJECT_DIR"
    
    # 先停止现有进程
    pkill -f "run_graphrag.py" 2>/dev/null || true
    sleep 2
    
    # 启动守护进程（后台）
    log "启动增强版守护进程..."
    nohup "$VENV_PYTHON" "$AUTOMATION_DIR/enhanced_watchdog.py" >> "$LOG_DIR/watchdog.log" 2>&1 &
    WATCHDOG_PID=$!
    success "守护进程已启动 (PID: $WATCHDOG_PID)"
    
    # 启动索引
    log "启动 GraphRAG 索引..."
    nohup "$VENV_PYTHON" "$PROJECT_DIR/run_graphrag.py" >> "$PROJECT_DIR/graphrag_output.log" 2>&1 &
    INDEX_PID=$!
    success "索引进程已启动 (PID: $INDEX_PID)"
    
    echo ""
    log "进程已在后台运行"
    log "查看日志: tail -f $PROJECT_DIR/graphrag_output.log"
    log "查看守护: tail -f $LOG_DIR/watchdog.log"
}

cmd_watch() {
    log "启动增强版守护进程..."
    check_env
    
    cd "$PROJECT_DIR"
    "$VENV_PYTHON" "$AUTOMATION_DIR/enhanced_watchdog.py"
}

cmd_status() {
    echo ""
    echo "=========================================="
    echo "        造价投标知识库 - 服务状态"
    echo "=========================================="
    echo ""
    
    # GraphRAG 索引
    PID=$(pgrep -f "run_graphrag.py" 2>/dev/null || echo "")
    if [ -n "$PID" ]; then
        success "GraphRAG 索引: 运行中 (PID: $PID)"
    else
        warn "GraphRAG 索引: 未运行"
    fi
    
    # 守护进程
    PID=$(pgrep -f "enhanced_watchdog.py" 2>/dev/null || echo "")
    if [ -n "$PID" ]; then
        success "增强版守护: 运行中 (PID: $PID)"
    else
        warn "增强版守护: 未运行"
    fi
    
    # 旧守护进程
    PID=$(pgrep -f "graphrag_watchdog.py" 2>/dev/null || echo "")
    if [ -n "$PID" ]; then
        warn "旧版守护: 运行中 (PID: $PID) - 建议停止"
    fi
    
    # Streamlit
    PID=$(pgrep -f "streamlit.*知识库管理器" 2>/dev/null || echo "")
    if [ -n "$PID" ]; then
        success "Streamlit Web: 运行中 (PID: $PID)"
        success "访问地址: http://localhost:8501"
    else
        warn "Streamlit Web: 未运行"
    fi
    
    # Ollama
    if curl -s -o /dev/null -w "%{http_code}" http://localhost:11434/api/tags 2>/dev/null | grep -q "200"; then
        success "Ollama 服务: 运行中"
    else
        warn "Ollama 服务: 未运行"
    fi
    
    # 输出目录
    echo ""
    echo "索引输出:"
    if [ -d "/Volumes/SSD/知识库/output" ]; then
        ls -lh /Volumes/SSD/知识库/output/*.parquet 2>/dev/null | head -5
        if [ -f "/Volumes/SSD/知识库/output/stats.json" ]; then
            cat /Volumes/SSD/知识库/output/stats.json 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'  文档数: {d.get(\"num_documents\", 0)}, 实体数: {d.get(\"num_entities\", 0)}')" 2>/dev/null || true
        fi
    else
        warn "  输出目录不存在"
    fi
    
    echo ""
    echo "=========================================="
}

cmd_stop() {
    log "停止所有进程..."
    
    pkill -f "run_graphrag.py" 2>/dev/null && success "已停止 GraphRAG 索引" || true
    pkill -f "enhanced_watchdog.py" 2>/dev/null && success "已停止增强版守护" || true
    pkill -f "graphrag_watchdog.py" 2>/dev/null && success "已停止旧版守护" || true
    pkill -f "import_watchdog.py" 2>/dev/null && success "已停止导入守护" || true
    
    log "所有进程已停止"
}

cmd_logs() {
    echo ""
    echo "可用日志文件:"
    echo "  1. GraphRAG 索引: $PROJECT_DIR/graphrag_output.log"
    echo "  2. 增强版守护: $LOG_DIR/watchdog.log"
    echo "  3. 技能引擎: $LOG_DIR/skill_build.log"
    echo "  4. Streamlit: $PROJECT_DIR/streamlit.log"
    echo ""
    echo "查看索引日志:"
    echo "  tail -f $PROJECT_DIR/graphrag_output.log"
    echo ""
}

# 主入口
case "${1:-}" in
    build)  cmd_build ;;
    index)  cmd_index ;;
    watch)  cmd_watch ;;
    status) cmd_status ;;
    stop)   cmd_stop ;;
    logs)   cmd_logs ;;
    *)      show_help ;;
esac
