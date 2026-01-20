#!/usr/bin/env python3
"""
GraphRAG 索引监控 & 自动恢复
功能：
1. 检测进程是否存活
2. 检测是否卡住（日志长时间无更新）
3. 自动重启
4. 记录运行状态
"""

import json
import subprocess
import time
import os
import sys
from datetime import datetime
from pathlib import Path
from kb_ingest import convert_file_to_txt, IMAGE_EXTENSIONS

# ========== 配置 ==========
PROJECT_DIR = "/Users/tianmac/vscode/造价投标文件生成"
VENV_PYTHON = f"{PROJECT_DIR}/.venv312/bin/python"
LOG_FILE = f"{PROJECT_DIR}/graphrag_output.log"
MONITOR_LOG = f"{PROJECT_DIR}/graphrag_monitor.log"
PID_FILE = f"{PROJECT_DIR}/graphrag.pid"
IMPORT_QUEUE_FILE = f"{PROJECT_DIR}/import_queue.json"
INDEX_QUEUE_FILE = f"{PROJECT_DIR}/index_queue.json"
HEARTBEAT_FILE = f"{PROJECT_DIR}/graphrag_heartbeat.json"
OUTPUT_DIR = Path("/Volumes/SSD/知识库/output")
INPUT_DIR = OUTPUT_DIR.parent / "input"

# 超时配置（秒）
LOG_STALE_TIMEOUT = 600  # 日志 10 分钟无更新进入“延后处理”观察期
CHECK_INTERVAL = 60      # 每分钟检查一次
MAX_RESTARTS = 5         # 最大重启次数
RESTART_COOLDOWN = 300   # 重启后冷却时间（5分钟内不再检查）
RESTART_THRESHOLD = 1200 # 进度 20 分钟无变化才视为真实卡住并重启
HEARTBEAT_STALE_TIMEOUT = 180

# 导入进行中时放宽阈值，避免频繁重启
IMPORT_LOG_STALE_TIMEOUT = 1800   # 30 分钟
IMPORT_RESTART_THRESHOLD = 3600   # 60 分钟

# ========== 工具函数 ==========

def log(msg, level="INFO"):
    """记录日志"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level}] {msg}"
    print(line)
    with open(MONITOR_LOG, "a") as f:
        f.write(line + "\n")

def get_pid():
    """获取 GraphRAG 进程 PID"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "run_graphrag.py"],
            capture_output=True, text=True
        )
        pids = result.stdout.strip().split('\n')
        pids = [p for p in pids if p]
        return int(pids[0]) if pids else None
    except:
        return None

def is_process_alive(pid):
    """检查进程是否存活"""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def get_log_last_modified():
    """获取日志文件最后修改时间"""
    try:
        return os.path.getmtime(LOG_FILE)
    except:
        return 0

def get_log_progress():
    """从日志获取当前进度"""
    try:
        result = subprocess.run(
            ["tail", "-100", LOG_FILE],
            capture_output=True, text=True
        )
        lines = result.stdout.strip().split('\n')
        
        # 查找最新的进度信息
        for line in reversed(lines):
            if "extract graph progress:" in line.lower():
                # 格式：extract graph progress: 104/599
                parts = line.split(":")[-1].strip()
                if "/" in parts:
                    current, total = parts.split("/")
                    return int(current), int(total)
            elif "progress:" in line.lower():
                # 其他流程的进度信息，直接返回整行摘要
                return line.strip(), None
            elif "Workflow complete:" in line:
                return line.split(":")[-1].strip(), None
            elif "Starting workflow:" in line:
                return f"开始 {line.split(':')[-1].strip()}", None
        return None, None
    except:
        return None, None


def load_index_queue() -> dict:
    if os.path.exists(INDEX_QUEUE_FILE):
        try:
            return json.loads(Path(INDEX_QUEUE_FILE).read_text(encoding="utf-8"))
        except Exception:
            return {"tasks": [], "current": None}
    return {"tasks": [], "current": None}


def save_index_queue(queue: dict) -> None:
    Path(INDEX_QUEUE_FILE).write_text(
        json.dumps(queue, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _get_running_task(queue: dict) -> dict | None:
    for task in queue.get("tasks", []):
        if task.get("status") == "running":
            return task
    return None


def _get_pending_task(queue: dict) -> dict | None:
    for task in queue.get("tasks", []):
        if task.get("status") == "pending":
            return task
    return None


def kill_graphrag():
    """终止 GraphRAG 进程"""
    subprocess.run(["pkill", "-f", "run_graphrag.py"], capture_output=True)
    time.sleep(2)

def start_graphrag(task_type: str = "full_index", task: dict | None = None):
    """启动 GraphRAG 进程"""
    os.chdir(PROJECT_DIR)
    
    # 使用 nohup 后台启动
    cmd = f"cd {PROJECT_DIR} && source .venv312/bin/activate && nohup python run_graphrag.py >> {LOG_FILE} 2>&1 &"
    env = os.environ.copy()
    env["KB_ROOT"] = "/Volumes/SSD/知识库"
    env["TASK_TYPE"] = task_type
    if task:
        if task.get("llm_model"):
            env["LLM_MODEL"] = task["llm_model"]
        if task.get("llm_api_base"):
            env["LLM_API_BASE"] = task["llm_api_base"]
        if task.get("llm_type"):
            env["LLM_TYPE"] = task["llm_type"]
        if task.get("llm_concurrent_requests") is not None:
            env["LLM_CONCURRENT"] = str(task["llm_concurrent_requests"])
        if task.get("llm_requests_per_minute") is not None:
            env["LLM_RPM"] = str(task["llm_requests_per_minute"])
    subprocess.run(cmd, shell=True, executable="/bin/zsh", env=env)
    
    time.sleep(3)
    pid = get_pid()
    if pid:
        with open(PID_FILE, "w") as f:
            f.write(str(pid))
        return pid
    return None


def start_graphrag_for_task(task: dict, queue: dict) -> bool:
    if not prepare_input_for_task(task):
        task["status"] = "failed"
        task["error"] = "no_documents_converted"
        task["finished_at"] = datetime.now().isoformat()
        queue["current"] = None
        save_index_queue(queue)
        return False
    task["status"] = "running"
    task["started_at"] = datetime.now().isoformat()
    task.setdefault("restart_count", 0)
    queue["current"] = task.get("id")
    save_index_queue(queue)
    task_type = task.get("task_type", "full_index")
    return bool(start_graphrag(task_type, task))


def check_ollama():
    """检查 Ollama 是否运行"""
    try:
        result = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", 
             "http://localhost:11434/api/tags"],
            capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip() == "200"
    except:
        return False


def _heartbeat_age() -> float | None:
    if not os.path.exists(HEARTBEAT_FILE):
        return None
    try:
        payload = json.loads(Path(HEARTBEAT_FILE).read_text(encoding="utf-8"))
        ts = float(payload.get("ts", 0))
        if ts <= 0:
            return None
        return time.time() - ts
    except Exception:
        return None


def _scan_source_dir(source_dir: Path) -> list[Path]:
    extensions = ['.txt', '.pdf', '.docx', '.doc'] + list(IMAGE_EXTENSIONS)
    files = []
    if source_dir.exists():
        for ext in extensions:
            files.extend(source_dir.glob(f'**/*{ext}'))
            files.extend(source_dir.glob(f'**/*{ext.upper()}'))
    return list(set(files))


def prepare_input_for_task(task: dict) -> bool:
    task_files = task.get("files") or []
    source_path = task.get("source_path")
    if not task_files and not source_path:
        return True

    if task_files:
        source_files = [Path(p) for p in task_files]
    else:
        source_files = _scan_source_dir(Path(source_path))

    if not source_files:
        return False

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in INPUT_DIR.glob("*"):
        if f.is_file():
            f.unlink()

    converted = []
    for file_path in source_files:
        if not file_path.exists():
            continue
        result = convert_file_to_txt(file_path, INPUT_DIR)
        if result:
            category = task.get("kb_category")
            if category:
                try:
                    content = Path(result).read_text(encoding="utf-8", errors="ignore")
                    if not content.startswith("【分类】"):
                        Path(result).write_text(f"【分类】{category}\n{content}", encoding="utf-8")
                except Exception:
                    pass
            converted.append(result)

    task["file_count"] = len(converted)
    return len(converted) > 0


def verify_latest_output(started_at: str | None = None) -> tuple[bool, str]:
    stats_path = OUTPUT_DIR / "stats.json"
    docs_path = OUTPUT_DIR / "documents.parquet"
    units_path = OUTPUT_DIR / "text_units.parquet"

    if not stats_path.exists():
        return False, "stats_missing"
    try:
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
    except Exception:
        return False, "stats_invalid"

    if started_at:
        try:
            started_time = datetime.fromisoformat(started_at)
            if stats_path.stat().st_mtime < started_time.timestamp():
                return False, "output_older_than_task"
        except Exception:
            return False, "started_at_invalid"

    num_documents = stats.get("num_documents")
    if num_documents is not None and num_documents == 0:
        return False, "no_documents"
    if not docs_path.exists() or not units_path.exists():
        return False, "output_missing"
    return True, "ok"


def get_status_summary():
    """获取状态摘要"""
    pid = get_pid()
    alive = is_process_alive(pid)
    ollama_ok = check_ollama()
    progress, total = get_log_progress()
    last_update = datetime.fromtimestamp(get_log_last_modified()).strftime("%H:%M:%S") if get_log_last_modified() else "N/A"
    hb_age = _heartbeat_age()
    
    return {
        "pid": pid,
        "alive": alive,
        "ollama": ollama_ok,
        "progress": progress,
        "total": total,
        "last_update": last_update,
        "heartbeat_age": hb_age,
    }


def is_import_running():
    try:
        import json
        if not os.path.exists(IMPORT_QUEUE_FILE):
            return False
        data = json.loads(Path(IMPORT_QUEUE_FILE).read_text(encoding="utf-8"))
        tasks = data.get("tasks", [])
        return any(t.get("status") == "running" for t in tasks)
    except Exception:
        return False


def has_import_pending():
    try:
        import json
        if not os.path.exists(IMPORT_QUEUE_FILE):
            return False
        data = json.loads(Path(IMPORT_QUEUE_FILE).read_text(encoding="utf-8"))
        tasks = data.get("tasks", [])
        return any(t.get("status") == "pending" for t in tasks)
    except Exception:
        return False

# ========== 主监控循环 ==========

def monitor():
    """主监控函数"""
    log("=" * 50)
    log("GraphRAG 监控启动")
    log(f"检查间隔: {CHECK_INTERVAL}秒, 卡住超时: {LOG_STALE_TIMEOUT}秒")
    log("=" * 50)
    
    restart_count = 0
    last_restart_time = 0
    last_progress = None
    last_progress_time = time.time()
    stale_since = None
    
    while True:
        try:
            queue = load_index_queue()
            running_task = _get_running_task(queue)
            pending_task = _get_pending_task(queue)
            status = get_status_summary()
            current_time = time.time()
            import_running = is_import_running()
            import_pending = has_import_pending()
            stale_timeout = IMPORT_LOG_STALE_TIMEOUT if import_running else LOG_STALE_TIMEOUT
            restart_threshold = IMPORT_RESTART_THRESHOLD if import_running else RESTART_THRESHOLD
            if import_running:
                log("📥 导入进行中，放宽卡住阈值", "INFO")

            if not status["alive"]:
                if running_task:
                    ok, reason = verify_latest_output(running_task.get("started_at"))
                    running_task["status"] = "completed" if ok else "failed"
                    if not ok:
                        running_task["error"] = reason
                    running_task["finished_at"] = datetime.now().isoformat()
                    queue["current"] = None
                    save_index_queue(queue)
                    log(f"✅ 任务结束: {running_task.get('id')} ({running_task['status']})")
                    running_task = None
                if pending_task and not import_running and not import_pending:
                    log(f"🔄 启动索引任务: {pending_task.get('id')}")
                    start_graphrag_for_task(pending_task, queue)
                time.sleep(CHECK_INTERVAL)
                continue
            
            # 冷却期内不做检查
            if current_time - last_restart_time < RESTART_COOLDOWN:
                remaining = int(RESTART_COOLDOWN - (current_time - last_restart_time))
                log(f"冷却中...剩余 {remaining}秒")
                time.sleep(CHECK_INTERVAL)
                continue
            
            if not running_task:
                external_task = {
                    "id": f"external_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                    "name": "外部启动索引",
                    "task_type": "full_index",
                    "source_path": "",
                    "source_display": "外部启动",
                    "files": [],
                    "file_count": 0,
                    "status": "running",
                    "created_at": datetime.now().isoformat(),
                    "started_at": None,
                    "external": True,
                }
                queue.setdefault("tasks", []).append(external_task)
                queue["current"] = external_task["id"]
                save_index_queue(queue)
                running_task = external_task

            # 检查 Ollama
            if not status["ollama"]:
                log("⚠️ Ollama 未运行！尝试启动...", "WARN")
                subprocess.run(["ollama", "serve"], capture_output=True)
                time.sleep(5)
                if not check_ollama():
                    log("❌ Ollama 启动失败，等待重试...", "ERROR")
                    time.sleep(30)
                    continue
                log("✅ Ollama 已启动")
            
            # 检查是否卡住（日志长时间无更新）
            log_mtime = get_log_last_modified()
            log_age = current_time - log_mtime
            hb_age = status.get("heartbeat_age")
            
            progress_str = f"{status['progress']}/{status['total']}" if status['total'] else str(status['progress'])
            
            if log_age > stale_timeout:
                if stale_since is None:
                    stale_since = current_time
                    log(f"⚠️ 日志已 {int(log_age)}秒 无更新，进入延后观察期，进度: {progress_str}", "WARN")
                else:
                    stale_duration = current_time - stale_since
                    log(f"⚠️ 延后观察中 {int(stale_duration)}秒，进度: {progress_str}", "WARN")
                    
                    # 如果进度长时间无变化，才判定为真实卡住
                    time_since_progress = current_time - last_progress_time
                    if time_since_progress > restart_threshold:
                        log("🔄 进度长时间无变化，判定真实卡住，准备重启...", "WARN")
                        
                        if restart_count >= MAX_RESTARTS:
                            log(f"❌ 已达最大重启次数 ({MAX_RESTARTS})，停止监控", "ERROR")
                            break
                        
                        kill_graphrag()
                        time.sleep(3)
                        if running_task:
                            running_task.setdefault("restart_count", 0)
                            running_task["restart_count"] += 1
                            running_task["started_at"] = datetime.now().isoformat()
                            save_index_queue(queue)
                        pid = start_graphrag()
                        if pid:
                            log(f"✅ 重启成功，PID: {pid}")
                            restart_count += 1
                            last_restart_time = current_time
                            stale_since = None
                        else:
                            log("❌ 重启失败", "ERROR")
            else:
                # 日志有更新，重置状态
                if stale_since is not None:
                    log("✅ 恢复正常运行")
                stale_since = None
                
                # 进度有变化，重置重启计数
                if last_progress != status['progress'] and status['progress']:
                    if restart_count > 0:
                        log(f"✅ 进度更新，重置重启计数 ({restart_count} -> 0)")
                        restart_count = 0
                    last_progress = status['progress']
                    last_progress_time = current_time
                
                hb_info = f" | 心跳: {int(hb_age)}s" if hb_age is not None else ""
                log(f"✅ 运行中 | PID: {status['pid']} | 进度: {progress_str} | 更新: {status['last_update']}{hb_info}")
            
            time.sleep(CHECK_INTERVAL)
            
        except KeyboardInterrupt:
            log("监控被手动终止")
            break
        except Exception as e:
            log(f"监控异常: {e}", "ERROR")
            time.sleep(CHECK_INTERVAL)
    
    log("监控结束")

def status():
    """打印当前状态"""
    s = get_status_summary()
    print("\n" + "=" * 50)
    print("GraphRAG 索引状态")
    print("=" * 50)
    print(f"  进程 PID:    {s['pid'] or '未运行'}")
    print(f"  进程状态:    {'✅ 运行中' if s['alive'] else '❌ 未运行'}")
    print(f"  Ollama:      {'✅ 正常' if s['ollama'] else '❌ 未运行'}")
    print(f"  当前进度:    {s['progress']}/{s['total'] or '?'}" if s['progress'] else "  当前进度:    未知")
    print(f"  最后更新:    {s['last_update']}")
    if s.get("heartbeat_age") is not None:
        print(f"  心跳间隔:    {int(s['heartbeat_age'])} 秒前")
    print("=" * 50 + "\n")

def restart():
    """强制重启"""
    log("手动触发重启...")
    kill_graphrag()
    time.sleep(2)
    pid = start_graphrag()
    if pid:
        log(f"✅ 重启成功，PID: {pid}")
    else:
        log("❌ 重启失败", "ERROR")

# ========== 入口 ==========

if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "status":
            status()
        elif cmd == "restart":
            restart()
        elif cmd == "start":
            if get_pid():
                print("GraphRAG 已在运行")
            else:
                pid = start_graphrag()
                print(f"已启动，PID: {pid}" if pid else "启动失败")
        elif cmd == "stop":
            kill_graphrag()
            print("已停止")
        elif cmd == "monitor":
            monitor()
        else:
            print(f"未知命令: {cmd}")
            print("用法: python graphrag_watchdog.py [status|start|stop|restart|monitor]")
    else:
        # 默认运行监控
        monitor()
