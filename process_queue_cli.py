#!/usr/bin/env python3
import argparse
import datetime
import json
import os
import shutil
import subprocess
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent
QUEUE_FILE = WORKSPACE / "index_queue.json"
RAGTEST_DIR = WORKSPACE / "ragtest"
INPUT_DIR = RAGTEST_DIR / "input"
OUTPUT_DIR = RAGTEST_DIR / "output"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"


def load_queue():
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(queue):
    QUEUE_FILE.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")


def clear_input_dir():
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in INPUT_DIR.glob("*"):
        if f.is_file():
            f.unlink()


def safe_output_name(source_dir: Path, file_path: Path) -> str:
    rel = file_path.relative_to(source_dir).as_posix()
    rel = rel.replace("/", "__")
    if rel.lower().endswith(".txt"):
        return rel
    return rel + ".txt"


def convert_source_dir(source_dir: Path) -> int:
    clear_input_dir()
    count = 0
    for file_path in source_dir.rglob("*"):
        if not file_path.is_file():
            continue
        suffix = file_path.suffix.lower()
        if suffix not in {".txt", ".docx", ".doc", ".pdf"}:
            continue

        out_name = safe_output_name(source_dir, file_path)
        out_path = INPUT_DIR / out_name
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if suffix == ".txt":
            shutil.copy2(file_path, out_path)
            count += 1
            continue

        if suffix in {".docx", ".doc"}:
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-output", str(out_path), str(file_path)],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0 and out_path.exists():
                count += 1
            continue

        if suffix == ".pdf":
            result = subprocess.run(
                ["pdftotext", "-layout", str(file_path), str(out_path)],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0 and out_path.exists():
                count += 1
            continue
    return count


def run_graphrag():
    log_path = WORKSPACE / "graphrag_output.log"
    env = os.environ.copy()
    env["MPLCONFIGDIR"] = str(WORKSPACE / ".matplotlib")
    with open(log_path, "a", encoding="utf-8") as log:
        return subprocess.run(
            [str(VENV_PYTHON), "run_graphrag.py"],
            cwd=str(WORKSPACE),
            stdout=log,
            stderr=log,
            env=env,
        ).returncode


def read_num_documents():
    stats_path = OUTPUT_DIR / "stats.json"
    if not stats_path.exists():
        return None
    try:
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        return stats.get("num_documents")
    except Exception:
        return None


def process_next(task_id: str | None = None):
    queue = load_queue()
    tasks = queue.get("tasks", [])
    if task_id:
        task = next((t for t in tasks if t.get("id") == task_id), None)
    else:
        task = next((t for t in tasks if t.get("status") in {"pending", "failed"}), None)

    if not task:
        return "empty"

    task["status"] = "running"
    task["started_at"] = datetime.datetime.now().isoformat()
    queue["current"] = task["id"]
    save_queue(queue)

    source_path = task.get("source_path")
    if source_path:
        source_dir = Path(source_path)
        if not source_dir.exists():
            task["status"] = "failed"
            task["finished_at"] = datetime.datetime.now().isoformat()
            task["error"] = "source_path_missing"
            queue["current"] = None
            save_queue(queue)
            return "no_source"
        task["file_count"] = convert_source_dir(source_dir)
        if task["file_count"] == 0:
            task["status"] = "failed"
            task["finished_at"] = datetime.datetime.now().isoformat()
            task["error"] = "no_documents_converted"
            queue["current"] = None
            save_queue(queue)
            return "no_input"

    status = run_graphrag()
    num_documents = read_num_documents()
    ok = (status == 0) and (num_documents is None or num_documents > 0)
    task["status"] = "completed" if ok else "failed"
    if not ok and num_documents == 0:
        task["error"] = "no_documents_indexed"
    task["finished_at"] = datetime.datetime.now().isoformat()
    queue["current"] = None
    save_queue(queue)
    return task["status"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", help="Process a specific task id")
    args = parser.parse_args()
    result = process_next(args.task_id)
    print(result)


if __name__ == "__main__":
    main()
