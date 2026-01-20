#!/usr/bin/env python3
"""
增强版索引守护进程
====================
功能：
1. 同时监控 GraphRAG 索引和文件导入进程
2. 任一进程运行中都不算卡住
3. 没有任务运行时也是正常状态（空闲模式）
4. 基于实际进度变化检测卡住
5. 自动处理常见错误
6. 内存监控和保护
"""

import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# ========== 配置 ==========
PROJECT_DIR = Path("/Users/tianmac/vscode/造价投标文件生成")
LOG_FILE = PROJECT_DIR / "graphrag_output.log"
IMPORT_LOG_FILE = PROJECT_DIR / "import_output.log"
MONITOR_LOG = PROJECT_DIR / "automation" / "enhanced_watchdog.log"
HEARTBEAT_FILE = PROJECT_DIR / "graphrag_heartbeat.json"
IMPORT_HEARTBEAT_FILE = PROJECT_DIR / "import_heartbeat.json"
IMPORT_QUEUE_FILE = PROJECT_DIR / "import_queue.json"
INDEX_QUEUE_FILE = PROJECT_DIR / "index_queue.json"
OUTPUT_DIR = Path("/Volumes/SSD/知识库/output")
VENV_PYTHON = PROJECT_DIR / ".venv312" / "bin" / "python"

# 超时配置
LOG_UPDATE_TIMEOUT = 300      # 日志 5 分钟无更新
PROGRESS_TIMEOUT = 600        # 进度 10 分钟无变化
HEARTBEAT_TIMEOUT = 120       # 心跳 2 分钟无响应
CHECK_INTERVAL = 30           # 30 秒检查一次
MAX_RESTARTS = 3              # 最大重启次数
RESTART_COOLDOWN = 180        # 重启后冷却 3 分钟

# 内存保护配置
MEMORY_WARNING_THRESHOLD = 75
MEMORY_CRITICAL_THRESHOLD = 85
MEMORY_EMERGENCY_THRESHOLD = 92

# 尝试导入内存保护模块
try:
    from memory_protection import get_memory_status, MemoryStatus
    MEMORY_MONITOR_ENABLED = True
except ImportError:
    MEMORY_MONITOR_ENABLED = False

# ========== 工具函数 ==========

def log(msg: str, level: str = "INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level}] {msg}"
    print(line)
    MONITOR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(MONITOR_LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ========== 进程检测函数 ==========

def get_graphrag_pid() -> int | None:
    """获取 GraphRAG 进程 PID"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "run_graphrag.py"],
            capture_output=True, text=True
        )
        pids = [p for p in result.stdout.strip().split('\n') if p]
        return int(pids[0]) if pids else None
    except:
        return None

def get_import_pid() -> int | None:
    """获取文件导入进程 PID"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "import_watchdog.py"],
            capture_output=True, text=True
        )
        pids = [p for p in result.stdout.strip().split('\n') if p]
        return int(pids[0]) if pids else None
    except:
        return None

def is_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def is_import_task_running() -> bool:
    """检查导入队列中是否有正在运行的任务"""
    if not IMPORT_QUEUE_FILE.exists():
        return False
    try:
        data = json.loads(IMPORT_QUEUE_FILE.read_text(encoding="utf-8"))
        tasks = data.get("tasks", [])
        return any(t.get("status") == "running" for t in tasks)
    except:
        return False

def is_index_task_running() -> bool:
    """检查索引队列中是否有正在运行的任务"""
    if not INDEX_QUEUE_FILE.exists():
        return False
    try:
        data = json.loads(INDEX_QUEUE_FILE.read_text(encoding="utf-8"))
        tasks = data.get("tasks", [])
        return any(t.get("status") == "running" for t in tasks)
    except:
        return False

def has_pending_tasks() -> bool:
    """检查是否有待处理的任务"""
    for queue_file in [IMPORT_QUEUE_FILE, INDEX_QUEUE_FILE]:
        if queue_file.exists():
            try:
                data = json.loads(queue_file.read_text(encoding="utf-8"))
                tasks = data.get("tasks", [])
                if any(t.get("status") == "pending" for t in tasks):
                    return True
            except:
                pass
    return False

def get_log_mtime() -> float:
    try:
        return LOG_FILE.stat().st_mtime
    except:
        return 0

def get_heartbeat_age() -> float | None:
    """获取心跳年龄（秒）"""
    if not HEARTBEAT_FILE.exists():
        return None
    try:
        data = json.loads(HEARTBEAT_FILE.read_text())
        ts = float(data.get("ts", 0))
        return time.time() - ts if ts > 0 else None
    except:
        return None

def parse_progress() -> tuple[str, int | None, int | None]:
    """解析日志获取进度
    返回: (进度描述, 当前, 总数)
    """
    try:
        result = subprocess.run(
            ["tail", "-200", str(LOG_FILE)],
            capture_output=True, text=True
        )
        lines = result.stdout.strip().split('\n')
        
        # 从后往前找进度信息
        for line in reversed(lines):
            # 匹配 "X / Y" 格式
            if " / " in line and "..." in line:
                parts = line.split()
                for i, p in enumerate(parts):
                    if "/" in p:
                        continue
                    if i + 2 < len(parts) and parts[i + 1] == "/":
                        try:
                            current = int(parts[i])
                            total = int(parts[i + 2])
                            return f"{current}/{total}", current, total
                        except:
                            pass
            
            # 匹配 Workflow 状态
            if "Workflow complete:" in line:
                workflow = line.split(":")[-1].strip()
                return f"完成 {workflow}", None, None
            
            if "Starting workflow:" in line:
                workflow = line.split(":")[-1].strip()
                return f"开始 {workflow}", None, None
        
        return "未知", None, None
    except:
        return "解析失败", None, None

def kill_graphrag():
    """终止进程"""
    subprocess.run(["pkill", "-f", "run_graphrag.py"], capture_output=True)
    time.sleep(2)

def _current_task_type() -> str:
    try:
        data = json.loads(INDEX_QUEUE_FILE.read_text(encoding="utf-8"))
        current_id = data.get("current")
        for task in data.get("tasks", []):
            if task.get("id") == current_id:
                return task.get("task_type", "full_index")
    except Exception:
        pass
    return "full_index"


def _current_task_overrides() -> dict:
    try:
        data = json.loads(INDEX_QUEUE_FILE.read_text(encoding="utf-8"))
        current_id = data.get("current")
        for task in data.get("tasks", []):
            if task.get("id") == current_id:
                return {
                    "llm_model": task.get("llm_model"),
                    "llm_api_base": task.get("llm_api_base"),
                    "llm_type": task.get("llm_type"),
                    "llm_concurrent_requests": task.get("llm_concurrent_requests"),
                    "llm_requests_per_minute": task.get("llm_requests_per_minute"),
                }
    except Exception:
        pass
    return {}


def start_graphrag(task_type: str | None = None) -> int | None:
    """启动进程"""
    os.chdir(PROJECT_DIR)
    cmd = f"cd {PROJECT_DIR} && source .venv312/bin/activate && nohup python run_graphrag.py >> {LOG_FILE} 2>&1 &"
    env = os.environ.copy()
    env["KB_ROOT"] = "/Volumes/SSD/知识库"
    env["TASK_TYPE"] = task_type or _current_task_type()
    overrides = _current_task_overrides()
    if overrides.get("llm_model"):
        env["LLM_MODEL"] = overrides["llm_model"]
    if overrides.get("llm_api_base"):
        env["LLM_API_BASE"] = overrides["llm_api_base"]
    if overrides.get("llm_type"):
        env["LLM_TYPE"] = overrides["llm_type"]
    if overrides.get("llm_concurrent_requests") is not None:
        env["LLM_CONCURRENT"] = str(overrides["llm_concurrent_requests"])
    if overrides.get("llm_requests_per_minute") is not None:
        env["LLM_RPM"] = str(overrides["llm_requests_per_minute"])
    subprocess.run(cmd, shell=True, executable="/bin/zsh", env=env)
    time.sleep(3)
    return get_graphrag_pid()

def check_ollama() -> bool:
    """检查 Ollama"""
    try:
        result = subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", 
             "http://localhost:11434/api/tags"],
            capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip() == "200"
    except:
        return False

def verify_output() -> tuple[bool, str]:
    """验证输出"""
    required = ["documents.parquet", "text_units.parquet", "stats.json"]
    missing = [f for f in required if not (OUTPUT_DIR / f).exists()]
    if missing:
        return False, f"缺少: {missing}"
    
    # 检查 stats
    try:
        stats = json.loads((OUTPUT_DIR / "stats.json").read_text())
        if stats.get("num_documents", 0) == 0:
            return False, "文档数为0"
    except:
        return False, "stats.json 无效"
    
    return True, "完整"

def get_import_heartbeat_age() -> float | None:
    """获取导入进程心跳年龄"""
    if not IMPORT_HEARTBEAT_FILE.exists():
        return None
    try:
        data = json.loads(IMPORT_HEARTBEAT_FILE.read_text())
        ts = float(data.get("ts", 0))
        return time.time() - ts if ts > 0 else None
    except:
        return None

# ========== 主监控循环 ==========

class EnhancedWatchdog:
    def __init__(self):
        self.restart_count = 0
        self.last_restart_time = 0
        self.last_progress = None
        self.last_progress_time = time.time()
        self.stale_since = None
        self.idle_logged = False  # 避免重复打印空闲状态
    
    def run(self):
        log("=" * 60)
        log("🐕 增强版守护进程启动（监控索引+导入）")
        log(f"   日志超时: {LOG_UPDATE_TIMEOUT}s")
        log(f"   进度超时: {PROGRESS_TIMEOUT}s")
        log(f"   心跳超时: {HEARTBEAT_TIMEOUT}s")
        log(f"   检查间隔: {CHECK_INTERVAL}s")
        log("=" * 60)
        
        while True:
            try:
                self._check_once()
                time.sleep(CHECK_INTERVAL)
            except KeyboardInterrupt:
                log("手动终止")
                break
            except Exception as e:
                log(f"异常: {e}", "ERROR")
                time.sleep(CHECK_INTERVAL)
    
    def _check_once(self):
        now = time.time()
        
        # 获取所有进程状态
        graphrag_pid = get_graphrag_pid()
        import_pid = get_import_pid()
        graphrag_alive = is_alive(graphrag_pid)
        import_alive = is_alive(import_pid)
        
        # 检查队列任务状态
        import_task_running = is_import_task_running()
        index_task_running = is_index_task_running()
        pending_tasks = has_pending_tasks()
        
        # 检测"孤儿任务"：队列标记 running 但进程已死
        # 这种情况下任务实际已中断，不应视为正在运行
        import_really_running = import_task_running and import_alive
        graphrag_really_running = graphrag_alive  # GraphRAG 直接看进程
        
        # 判断系统是否有活跃任务（必须进程在运行）
        any_task_active = graphrag_really_running or import_really_running
        
        # ========== 空闲状态 ==========
        if not graphrag_really_running and not import_really_running:
            # 没有任务在运行
            # 检查是否有"孤儿任务"需要清理提示
            if import_task_running and not import_alive:
                log("⚠️ 导入任务标记为运行中但进程已停止，可能需要手动处理", "WARN")
            
            if pending_tasks:
                # 有待处理任务但没在运行 - 可能需要启动
                if not self.idle_logged:
                    log("⏳ 有待处理任务，等待调度...")
                    self.idle_logged = True
            else:
                # 完全空闲
                if not self.idle_logged:
                    log("😴 系统空闲，无运行中或待处理任务")
                    self.idle_logged = True
                    self.idle_logged = True
            
            # 重置卡住检测状态
            self.stale_since = None
            self.last_progress = None
            self.last_progress_time = now
            return
        
        # 有任务在运行，重置空闲标记
        self.idle_logged = False
        
        # ========== 导入任务优先 ==========
        if import_task_running:
            # 导入进行中 - 检查导入心跳
            import_hb = get_import_heartbeat_age()
            if import_hb is not None and import_hb < HEARTBEAT_TIMEOUT:
                log(f"📥 导入运行中 | 心跳: {int(import_hb)}s")
                # 导入正常，重置卡住状态
                self.stale_since = None
                return
            elif import_hb is not None:
                log(f"⚠️ 导入心跳过期 ({int(import_hb)}s)", "WARN")
        
        # ========== GraphRAG 索引监控 ==========
        if not graphrag_alive:
            # GraphRAG 未运行，但导入在运行 - 正常
            if import_task_running:
                return
            
            # GraphRAG 未运行，检查输出
            ok, msg = verify_output()
            if ok:
                log(f"✅ 索引完成: {msg}")
                return
            
            # 需要重启？
            if now - self.last_restart_time < RESTART_COOLDOWN:
                remaining = int(RESTART_COOLDOWN - (now - self.last_restart_time))
                log(f"⏳ 冷却中 {remaining}s...")
                return
            
            if self.restart_count >= MAX_RESTARTS:
                log(f"❌ 已达最大重启次数 ({MAX_RESTARTS})", "ERROR")
                return
            
            # 检查是否有待索引任务
            if index_task_running or (INDEX_QUEUE_FILE.exists() and has_pending_tasks()):
                if not check_ollama():
                    log("⚠️ Ollama 未运行，尝试启动...", "WARN")
                    subprocess.run(["ollama", "serve"], capture_output=True, start_new_session=True)
                    time.sleep(10)
                    if not check_ollama():
                        log("❌ Ollama 启动失败", "ERROR")
                        return
                
                log(f"🔄 重启索引 ({self.restart_count + 1}/{MAX_RESTARTS})...")
                new_pid = start_graphrag()
                if new_pid:
                    log(f"✅ 启动成功, PID: {new_pid}")
                    self.restart_count += 1
                    self.last_restart_time = now
                    self.stale_since = None
                    self.last_progress = None
                    self.last_progress_time = now
                else:
                    log("❌ 启动失败", "ERROR")
            return
        
        # ========== GraphRAG 运行中 - 检查是否卡住 ==========
        log_mtime = get_log_mtime()
        log_age = now - log_mtime
        hb_age = get_heartbeat_age()
        progress, current, total = parse_progress()
        
        # 记录进度变化
        if progress != self.last_progress:
            self.last_progress = progress
            self.last_progress_time = now
            if self.stale_since:
                log("✅ 进度恢复正常")
                self.stale_since = None
        
        progress_stale = now - self.last_progress_time
        
        # 状态判断
        is_log_stale = log_age > LOG_UPDATE_TIMEOUT
        is_progress_stale = progress_stale > PROGRESS_TIMEOUT
        is_hb_stale = hb_age is not None and hb_age > HEARTBEAT_TIMEOUT
        
        # 真正卡住的判断：日志停止 + 进度停止
        is_stuck = is_log_stale and is_progress_stale
        
        if is_stuck:
            if self.stale_since is None:
                self.stale_since = now
                log(f"⚠️ 可能卡住 | 日志: {int(log_age)}s | 进度: {int(progress_stale)}s | {progress}", "WARN")
            else:
                stuck_duration = now - self.stale_since
                log(f"⚠️ 卡住 {int(stuck_duration)}s | {progress}", "WARN")
                
                # 如果卡住超过进度超时时间的 1.5 倍，重启
                if stuck_duration > PROGRESS_TIMEOUT * 1.5:
                    # 检查冷却期
                    if now - self.last_restart_time < RESTART_COOLDOWN:
                        log("⏳ 冷却期内，等待...")
                        return
                    
                    if self.restart_count >= MAX_RESTARTS:
                        log(f"❌ 已达最大重启次数", "ERROR")
                        return
                    
                    log(f"🔄 检测到真实卡住，重启...")
                    kill_graphrag()
                    time.sleep(3)
                    new_pid = start_graphrag()
                    if new_pid:
                        log(f"✅ 重启成功, PID: {new_pid}")
                        self.restart_count += 1
                        self.last_restart_time = now
                        self.stale_since = None
                        self.last_progress = None
                        self.last_progress_time = now
        else:
            # 正常运行
            import_info = " | 📥导入中" if import_task_running else ""
            hb_info = f" | 心跳: {int(hb_age)}s" if hb_age else ""
            log(f"✅ 索引运行中 | PID: {graphrag_pid} | {progress} | 日志: {int(log_age)}s{hb_info}{import_info}")

# ========== CLI ==========

def main():
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "status":
            graphrag_pid = get_graphrag_pid()
            import_pid = get_import_pid()
            graphrag_alive = is_alive(graphrag_pid)
            import_alive = is_alive(import_pid)
            import_task = is_import_task_running()
            index_task = is_index_task_running()
            progress, _, _ = parse_progress()
            hb = get_heartbeat_age()
            import_hb = get_import_heartbeat_age()
            ok, msg = verify_output()
            
            # 检测孤儿任务
            import_really_running = import_task and import_alive
            graphrag_really_running = graphrag_alive
            
            # 内存状态
            mem_status = None
            if MEMORY_MONITOR_ENABLED:
                mem_status = get_memory_status()
            
            print("\n" + "=" * 55)
            print("        系统状态总览")
            print("=" * 55)
            
            # 内存状态
            if mem_status:
                if mem_status.percent >= MEMORY_EMERGENCY_THRESHOLD:
                    mem_level = "🚨 紧急"
                elif mem_status.percent >= MEMORY_CRITICAL_THRESHOLD:
                    mem_level = "⚠️ 危险"
                elif mem_status.percent >= MEMORY_WARNING_THRESHOLD:
                    mem_level = "⚡ 警告"
                else:
                    mem_level = "✅ 正常"
                print(f"\n💾 内存: {mem_status.percent:.1f}% ({mem_status.used_mb/1024:.1f}/{mem_status.total_mb/1024:.1f} GB) {mem_level}")
            
            print("\n📊 GraphRAG 索引:")
            print(f"   进程: {'✅ 运行中' if graphrag_alive else '⏹ 未运行'} (PID: {graphrag_pid or '-'})")
            print(f"   任务: {'🔄 索引中' if graphrag_alive else '⏸ 无任务'}")
            print(f"   进度: {progress}")
            print(f"   心跳: {int(hb) if hb else '-'}秒前")
            
            print("\n📥 文件导入:")
            print(f"   进程: {'✅ 运行中' if import_alive else '⏹ 未运行'} (PID: {import_pid or '-'})")
            if import_task and not import_alive:
                print(f"   任务: ⚠️ 异常中断 (队列标记运行但进程已停)")
            else:
                print(f"   任务: {'🔄 导入中' if import_really_running else '⏸ 无任务'}")
            print(f"   心跳: {int(import_hb) if import_hb else '-'}秒前")
            
            print("\n📁 索引输出:")
            print(f"   状态: {msg}")
            
            # 系统状态判断（基于实际运行情况）
            if mem_status and mem_status.percent >= MEMORY_EMERGENCY_THRESHOLD:
                status = "🔴 内存紧急"
            elif graphrag_really_running or import_really_running:
                status = "🟢 工作中"
            elif import_task and not import_alive:
                status = "🟠 有异常中断的任务"
            elif has_pending_tasks():
                status = "🟡 有待处理任务"
            else:
                status = "⚪ 空闲"
            print(f"\n💡 系统状态: {status}")
            print("=" * 55 + "\n")
        
        elif cmd == "restart":
            log("手动重启索引...")
            kill_graphrag()
            time.sleep(2)
            pid = start_graphrag()
            print(f"已重启, PID: {pid}" if pid else "启动失败")
        
        elif cmd == "stop":
            kill_graphrag()
            print("索引已停止")
        
        elif cmd == "cleanup":
            # 清理异常中断的任务
            cleaned = False
            for queue_file, name in [(IMPORT_QUEUE_FILE, "导入"), (INDEX_QUEUE_FILE, "索引")]:
                if queue_file.exists():
                    try:
                        data = json.loads(queue_file.read_text(encoding="utf-8"))
                        tasks = data.get("tasks", [])
                        for task in tasks:
                            if task.get("status") == "running":
                                task["status"] = "failed"
                                task["error"] = "进程异常中断，已由守护进程标记为失败"
                                task["finished_at"] = datetime.now().isoformat()
                                cleaned = True
                                print(f"✅ 已清理{name}任务: {task.get('id')}")
                        queue_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                    except Exception as e:
                        print(f"❌ 清理{name}队列失败: {e}")
            if not cleaned:
                print("没有需要清理的异常任务")
        
        else:
            print(f"用法: python {sys.argv[0]} [status|restart|stop|cleanup]")
            print("       或直接运行启动守护进程")
            print("")
            print("命令说明:")
            print("  status   - 查看系统状态")
            print("  restart  - 重启 GraphRAG 索引")
            print("  stop     - 停止 GraphRAG 索引")
            print("  cleanup  - 清理异常中断的任务")
    else:
        watchdog = EnhancedWatchdog()
        watchdog.run()

if __name__ == "__main__":
    main()
