#!/usr/bin/env python3
import json
import os
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
import argparse
import sys

# 添加自动化模块路径
sys.path.insert(0, str(Path(__file__).parent / "automation"))

from kb_ingest import convert_file_to_txt, create_archive_summary, set_kb_root, is_archive_only_file

# 尝试导入内存保护模块
try:
    from memory_protection import (
        MemoryProtector, get_memory_status, force_gc,
        MEMORY_WARNING_THRESHOLD, MEMORY_CRITICAL_THRESHOLD, MEMORY_EMERGENCY_THRESHOLD
    )
    MEMORY_PROTECTION_ENABLED = True
except ImportError:
    MEMORY_PROTECTION_ENABLED = False
    print("警告: 内存保护模块未加载")


WORKSPACE = Path("/Users/tianmac/vscode/造价投标文件生成")
IMPORT_QUEUE_FILE = WORKSPACE / "import_queue.json"
INDEX_QUEUE_FILE = WORKSPACE / "index_queue.json"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"
RUN_GRAPHRAG = WORKSPACE / "run_graphrag.py"
HEARTBEAT_FILE = WORKSPACE / "import_heartbeat.json"
HEARTBEAT_INTERVAL = 15
CONVERT_TIMEOUT_SEC = 300
INDEX_CHUNK_SIZE = 10

TIER_BY_CATEGORY = {
    "默认库": "full_index",
    "招标文件": "embedding_only",
    "投标文件": "full_index",
    "合同文件": "full_index",
    "资料文件": "full_index",
    "财务": "full_index",
    "法律": "full_index",
    "规范": "full_index",
    "图纸": "embedding_only",
    "公司管理": "embedding_only",
}

CERTIFICATE_KEYWORDS = [
    "身份证",
    "营业执照",
    "资质证书",
    "资格证",
    "执业证",
    "职称证",
    "安全生产许可证",
    "建造师证",
    "造价师证",
    "工程师证",
    "技术员证",
    "毕业证",
    "学位证",
    "培训证",
    "上岗证",
    "特种作业证",
    "人员证",
    "注册证",
    "登记证",
    "许可证",
    "从业资格",
]

# 内存保护配置
MEMORY_CHECK_EVERY_N_FILES = 5  # 每处理 N 个文件检查一次内存
MEMORY_PAUSE_THRESHOLD = 85     # 内存使用率超过此值暂停处理
MEMORY_RESUME_THRESHOLD = 70    # 内存降到此值以下恢复处理


def load_queue(path):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {"tasks": []}
    return {"tasks": []}


def save_queue(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_indexing_running():
    try:
        result = subprocess.run(
            ["pgrep", "-f", "run_graphrag.py"], capture_output=True, text=True
        )
        return result.returncode == 0
    except Exception:
        return False


def has_pending_import_tasks() -> bool:
    queue = load_queue(IMPORT_QUEUE_FILE)
    tasks = queue.get("tasks", [])
    return any(t.get("status") == "pending" for t in tasks)


def _chunk_files(files: list, size: int = INDEX_CHUNK_SIZE) -> list[list]:
    return [files[i:i + size] for i in range(0, len(files), size)]


def _start_heartbeat(state: dict) -> None:
    def _loop() -> None:
        while True:
            try:
                payload = {
                    "ts": time.time(),
                    "pid": os.getpid(),
                    "task_id": state.get("task_id"),
                    "status": state.get("status"),
                    "current_file": state.get("current_file", ""),
                    "done": state.get("done", 0),
                    "total": state.get("total", 0),
                }
                HEARTBEAT_FILE.write_text(
                    json.dumps(payload, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
            time.sleep(HEARTBEAT_INTERVAL)

    threading.Thread(target=_loop, daemon=True).start()


def enqueue_index_task(
    task_name,
    source_path=None,
    files=None,
    kb_root=None,
    task_type="full_index",
    llm_settings: dict | None = None,
):
    queue = load_queue(INDEX_QUEUE_FILE)
    files = files or []
    if files and len(files) > INDEX_CHUNK_SIZE:
        task_ids = []
        chunks = _chunk_files(files, INDEX_CHUNK_SIZE)
        total = len(chunks)
        batch_id = datetime.now().strftime("%Y%m%d%H%M%S")
        for idx, chunk in enumerate(chunks, start=1):
            task = {
                "id": f"{batch_id}_{idx:03d}",
                "name": f"{task_name} ({idx}/{total})",
                "status": "pending",
                "created_at": datetime.now().isoformat(),
                "task_type": task_type,
                "type": task_type,
                "source_path": source_path,
                "kb_root": kb_root,
                **(llm_settings or {}),
                "files": chunk,
                "file_count": len(chunk),
                "batch_id": batch_id,
            }
            queue.setdefault("tasks", []).append(task)
            task_ids.append(task["id"])
        queue["current"] = None
        save_queue(INDEX_QUEUE_FILE, queue)
        return task_ids[0]

    task_id = datetime.now().strftime("%Y%m%d%H%M%S")
    task = {
        "id": task_id,
        "name": task_name,
        "status": "pending",
        "created_at": datetime.now().isoformat(),
        "task_type": task_type,
        "type": task_type,
        "source_path": source_path,
        "kb_root": kb_root,
        **(llm_settings or {}),
        "files": files,
        "file_count": len(files) if files else 0,
    }
    queue.setdefault("tasks", []).append(task)
    queue["current"] = None
    save_queue(INDEX_QUEUE_FILE, queue)
    return task_id


def _convert_with_timeout(file_path: Path, output_dir: Path, env_overrides: dict | None = None) -> Path | None:
    cmd = [
        str(VENV_PYTHON),
        "-c",
        (
            "import sys\n"
            "from kb_ingest import convert_file_to_txt\n"
            "from pathlib import Path\n"
            "out = convert_file_to_txt(Path(sys.argv[1]), Path(sys.argv[2]))\n"
            "print(str(out) if out else '')\n"
        ),
        str(file_path),
        str(output_dir),
    ]
    env = os.environ.copy()
    if env_overrides:
        env.update(env_overrides)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=env,
            timeout=CONVERT_TIMEOUT_SEC,
        )
    except subprocess.TimeoutExpired:
        return None
    if result.returncode != 0:
        return None
    path_text = result.stdout.strip()
    return Path(path_text) if path_text else None


def _write_fallback_summary(file_path: Path, output_dir: Path) -> Path:
    summary = create_archive_summary(file_path)
    txt_path = output_dir / f"{file_path.stem}.txt"
    txt_path.write_text(summary, encoding="utf-8")
    return txt_path


def _apply_category_tag(txt_path: Path, category: str | None) -> None:
    if not category or not txt_path.exists():
        return
    try:
        content = txt_path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return


def _get_task_type_for_category(category: str | None) -> str:
    return TIER_BY_CATEGORY.get(category or "默认库", "full_index")


def _is_certificate_file(path: Path) -> bool:
    name = path.stem.lower()
    return any(keyword in name for keyword in CERTIFICATE_KEYWORDS)


def _should_archive_only(category: str | None, path: Path) -> bool:
    if category != "投标文件":
        return False
    return _is_certificate_file(path) or is_archive_only_file(path)
    if content.startswith("【分类】"):
        return
    try:
        txt_path.write_text(f"【分类】{category}\n{content}", encoding="utf-8")
    except Exception:
        return


def mark_index_task_running(task_id: str) -> None:
    queue = load_queue(INDEX_QUEUE_FILE)
    for task in queue.get("tasks", []):
        if task.get("id") == task_id:
            task["status"] = "running"
            task["started_at"] = datetime.now().isoformat()
            queue["current"] = task_id
            break
    save_queue(INDEX_QUEUE_FILE, queue)


def run_index_if_needed(task_id: str | None = None, kb_root: str | None = None):
    if RUN_GRAPHRAG.exists() and not is_indexing_running() and not has_pending_import_tasks():
        kb_root = kb_root or os.environ.get("KB_ROOT", "/Volumes/SSD/知识库")
        task_type = "full_index"
        if task_id:
            queue = load_queue(INDEX_QUEUE_FILE)
            task = next((t for t in queue.get("tasks", []) if t.get("id") == task_id), None)
            if task and task.get("files"):
                task_type = task.get("task_type", "full_index")
                kb_root = Path(kb_root)
                input_dir = kb_root / "input"
                input_dir.mkdir(parents=True, exist_ok=True)
                for f in input_dir.glob("*"):
                    if f.is_file():
                        f.unlink()
                for file_path in task.get("files", []):
                    path = Path(file_path)
                    if path.exists():
                        convert_file_to_txt(path, input_dir)
            mark_index_task_running(task_id)
        env = os.environ.copy()
        env["KB_ROOT"] = str(kb_root)
        env["TASK_TYPE"] = task_type
        if task and task.get("llm_model"):
            env["LLM_MODEL"] = task["llm_model"]
        if task and task.get("llm_api_base"):
            env["LLM_API_BASE"] = task["llm_api_base"]
        if task and task.get("llm_type"):
            env["LLM_TYPE"] = task["llm_type"]
        if task and task.get("llm_concurrent_requests") is not None:
            env["LLM_CONCURRENT"] = str(task["llm_concurrent_requests"])
        if task and task.get("llm_requests_per_minute") is not None:
            env["LLM_RPM"] = str(task["llm_requests_per_minute"])
        subprocess.Popen([str(VENV_PYTHON), str(RUN_GRAPHRAG)], cwd=str(WORKSPACE), env=env)


def main(task_id=None):
    kb_root = os.environ.get("KB_ROOT", "/Volumes/SSD/知识库")

    queue = load_queue(IMPORT_QUEUE_FILE)
    tasks = queue.get("tasks", [])

    task = None
    if task_id:
        task = next((t for t in tasks if t.get("id") == task_id), None)
    if task is None:
        task = next((t for t in tasks if t.get("status") == "pending"), None)
    if task is None:
        return
    set_kb_root(kb_root)
    input_dir = Path(kb_root) / "input"
    input_dir.mkdir(parents=True, exist_ok=True)

    task["status"] = "running"
    task["started_at"] = datetime.now().isoformat()
    task["current_file"] = ""
    task["done"] = 0
    task["total"] = len(task.get("files", []))
    task["errors"] = []
    task["memory_pauses"] = 0  # 记录内存暂停次数
    save_queue(IMPORT_QUEUE_FILE, queue)

    state = {
        "task_id": task.get("id"),
        "status": "running",
        "current_file": "",
        "done": 0,
        "total": task.get("total", 0),
    }
    _start_heartbeat(state)

    success_count = 0
    archive_count = 0
    cleanup_dir = task.get("cleanup_dir")
    cleanup_root = Path(cleanup_dir) if cleanup_dir else None
    category = task.get("kb_category")
    index_llm_settings = task.get("index_llm_settings") or {}
    task_type = _get_task_type_for_category(category)
    index_files = []
    archive_dir = Path(kb_root) / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # 初始化内存保护器
    memory_protector = None
    if MEMORY_PROTECTION_ENABLED:
        memory_protector = MemoryProtector(
            warning_threshold=MEMORY_WARNING_THRESHOLD,
            critical_threshold=MEMORY_PAUSE_THRESHOLD,
            emergency_threshold=MEMORY_EMERGENCY_THRESHOLD,
        )

    while is_indexing_running():
        task["paused_reason"] = "indexing_running"
        task["last_update"] = datetime.now().isoformat()
        save_queue(IMPORT_QUEUE_FILE, queue)
        state["status"] = "paused_indexing"
        time.sleep(HEARTBEAT_INTERVAL)
    if task.get("paused_reason"):
        task["paused_reason"] = ""
        save_queue(IMPORT_QUEUE_FILE, queue)
    state["status"] = "running"

    for idx, file_path in enumerate(task.get("files", [])):
        # ========== 内存保护检查 ==========
        if MEMORY_PROTECTION_ENABLED and idx % MEMORY_CHECK_EVERY_N_FILES == 0:
            mem_status = get_memory_status()
            if mem_status.percent >= MEMORY_PAUSE_THRESHOLD:
                task["paused_reason"] = f"memory_high_{mem_status.percent:.0f}%"
                task["last_update"] = datetime.now().isoformat()
                save_queue(IMPORT_QUEUE_FILE, queue)
                state["status"] = "paused_memory"
                
                print(f"⚠️ 内存过高 ({mem_status.percent:.1f}%)，暂停处理...")
                
                # 强制垃圾回收
                force_gc()
                
                # 等待内存降低
                wait_count = 0
                max_wait = 60  # 最多等待 30 分钟
                while wait_count < max_wait:
                    time.sleep(30)
                    wait_count += 1
                    mem_status = get_memory_status()
                    print(f"   等待内存释放... ({wait_count}/{max_wait}) 当前: {mem_status.percent:.1f}%")
                    
                    if mem_status.percent < MEMORY_RESUME_THRESHOLD:
                        print(f"✅ 内存已恢复 ({mem_status.percent:.1f}%)，继续处理")
                        break
                    
                    # 每 5 次检查执行一次 GC
                    if wait_count % 5 == 0:
                        force_gc()
                
                task["memory_pauses"] = task.get("memory_pauses", 0) + 1
                task["paused_reason"] = ""
                save_queue(IMPORT_QUEUE_FILE, queue)
                state["status"] = "running"
        
        task["current_file"] = file_path
        task["last_update"] = datetime.now().isoformat()
        save_queue(IMPORT_QUEUE_FILE, queue)
        state["current_file"] = file_path
        try:
            file_path_obj = Path(file_path)
            if _should_archive_only(category, file_path_obj):
                result = convert_file_to_txt(file_path_obj, archive_dir)
                if result:
                    _apply_category_tag(Path(result), category)
                    archive_count += 1
                    success_count += 1
                task["done"] = task.get("done", 0) + 1
                task["last_update"] = datetime.now().isoformat()
                save_queue(IMPORT_QUEUE_FILE, queue)
                state["done"] = task.get("done", 0)
                continue

            output_path = input_dir / f"{file_path_obj.stem}.txt"
            if output_path.exists():
                result = output_path
            else:
                result = _convert_with_timeout(file_path_obj, input_dir)
                if result is None and file_path_obj.suffix.lower() == ".pdf":
                    result = _convert_with_timeout(
                        file_path_obj,
                        input_dir,
                        env_overrides={"OCR_PDF_BACKEND": "marker"},
                    )
                if result is None and file_path_obj.suffix.lower() == ".pdf":
                    result = _convert_with_timeout(
                        file_path_obj,
                        input_dir,
                        env_overrides={"OCR_PDF_BACKEND": "paddle"},
                    )
                if result is None:
                    result = _write_fallback_summary(file_path_obj, input_dir)
                    task["errors"].append(f"{file_path}: convert_timeout_or_failed")
            if result:
                _apply_category_tag(Path(result), category)
                success_count += 1
                index_files.append(file_path)
            if cleanup_root:
                try:
                    fpath = file_path_obj
                    if cleanup_root in fpath.parents:
                        fpath.unlink(missing_ok=True)
                except Exception:
                    pass
        except Exception as e:
            task["errors"].append(f"{file_path}: {e}")
        task["done"] = task.get("done", 0) + 1
        task["last_update"] = datetime.now().isoformat()
        save_queue(IMPORT_QUEUE_FILE, queue)
        state["done"] = task.get("done", 0)

    task["finished_at"] = datetime.now().isoformat()
    task["success_count"] = success_count
    task["archive_count"] = archive_count
    if task.get("errors"):
        task["status"] = "completed_with_errors"
    else:
        task["status"] = "completed"
    task["current_file"] = ""
    save_queue(IMPORT_QUEUE_FILE, queue)
    state["status"] = task["status"]
    state["current_file"] = ""

    if task.get("build_after_import") and index_files:
        index_task_id = enqueue_index_task(
            "导入并生成知识库",
            source_path=task.get("source_path"),
            files=index_files,
            kb_root=kb_root,
            task_type=task_type,
            llm_settings=index_llm_settings,
        )
        run_index_if_needed(index_task_id, kb_root=kb_root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", default=None)
    args = parser.parse_args()
    main(args.task_id)
