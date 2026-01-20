#!/usr/bin/env python3
"""
Import queue watchdog with auto-recovery.
Monitors import_queue.json and restarts import_worker when stuck.
"""

from __future__ import annotations

import json
import subprocess
import os
import time
from datetime import datetime
from pathlib import Path

WORKSPACE = Path("/Users/tianmac/vscode/造价投标文件生成")
IMPORT_QUEUE_FILE = WORKSPACE / "import_queue.json"
HEARTBEAT_FILE = WORKSPACE / "import_heartbeat.json"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"
IMPORT_WORKER = WORKSPACE / "import_worker.py"
LOG_FILE = WORKSPACE / "import_monitor.log"

CHECK_INTERVAL = 60
STALE_TIMEOUT = 900  # 15 minutes
HEARTBEAT_TIMEOUT = 180
RESTART_COOLDOWN = 300
MAX_RESTARTS = 10


def log(msg: str, level: str = "INFO") -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] [{level}] {msg}"
    print(line)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_queue() -> dict:
    if not IMPORT_QUEUE_FILE.exists():
        return {"tasks": []}
    try:
        return json.loads(IMPORT_QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"tasks": []}


def save_queue(data: dict) -> None:
    IMPORT_QUEUE_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def is_worker_running() -> bool:
    try:
        result = subprocess.run(
            ["pgrep", "-f", "import_worker.py"],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def is_indexing_running() -> bool:
    try:
        result = subprocess.run(
            ["pgrep", "-f", "run_graphrag.py"],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def start_worker(task_id: str | None = None) -> None:
    if not IMPORT_WORKER.exists():
        log("import_worker.py not found", "ERROR")
        return
    cmd = [str(VENV_PYTHON), str(IMPORT_WORKER)]
    if task_id:
        cmd += ["--task-id", task_id]
    env = dict(os.environ)
    env.setdefault("KB_ROOT", "/Volumes/SSD/知识库")
    subprocess.Popen(cmd, cwd=str(WORKSPACE), env=env)
    log(f"worker started (task_id={task_id or 'auto'})")


def _heartbeat_age(task_id: str | None) -> float | None:
    if not task_id or not HEARTBEAT_FILE.exists():
        return None
    try:
        payload = json.loads(HEARTBEAT_FILE.read_text(encoding="utf-8"))
        if payload.get("task_id") != task_id:
            return None
        ts = float(payload.get("ts", 0))
        if ts <= 0:
            return None
        return time.time() - ts
    except Exception:
        return None


def _parse_time(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except Exception:
        return None


def main() -> None:
    log("Import watchdog started")
    restart_count = 0
    last_restart_time = 0.0

    while True:
        queue = load_queue()
        tasks = queue.get("tasks", [])
        running = next((t for t in tasks if t.get("status") == "running"), None)
        pending = next((t for t in tasks if t.get("status") == "pending"), None)

        now = time.time()
        if now - last_restart_time < RESTART_COOLDOWN:
            time.sleep(CHECK_INTERVAL)
            continue

        indexing = is_indexing_running()
        if running:
            last_update = _parse_time(running.get("last_update")) or _parse_time(
                running.get("started_at")
            )
            stale = last_update is not None and (now - last_update) > STALE_TIMEOUT
            hb_age = _heartbeat_age(running.get("id"))
            heartbeat_stale = hb_age is not None and hb_age > HEARTBEAT_TIMEOUT
            worker_ok = is_worker_running()
            if indexing:
                if not worker_ok:
                    running["status"] = "pending"
                    running.setdefault("stalled_count", 0)
                    running["stalled_count"] += 1
                    running["last_error"] = "worker_missing_during_index"
                    save_queue(queue)
                time.sleep(CHECK_INTERVAL)
                continue
            if not worker_ok or stale or heartbeat_stale:
                reason = "worker_missing" if not is_worker_running() else "stale_timeout"
                if heartbeat_stale:
                    reason = "heartbeat_stale"
                log(f"task {running.get('id')} stalled ({reason})", "WARN")
                running["status"] = "pending"
                running.setdefault("stalled_count", 0)
                running["stalled_count"] += 1
                running["last_error"] = reason
                save_queue(queue)
                if restart_count >= MAX_RESTARTS:
                    log("max restarts reached, stop watchdog", "ERROR")
                    break
                try:
                    subprocess.run(["pkill", "-f", "import_worker.py"])
                except Exception:
                    pass
                start_worker(running.get("id"))
                restart_count += 1
                last_restart_time = now
        else:
            if pending and not is_worker_running() and not indexing:
                start_worker(pending.get("id"))
            elif pending and indexing:
                log("indexing running, delay import start")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()
