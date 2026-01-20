"""
索引管理 API
提供索引状态、队列管理等功能
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Optional
import json
import subprocess
from pathlib import Path
from datetime import datetime

router = APIRouter()

# ========== 数据模型 ==========

class IndexTask(BaseModel):
    id: str
    task_type: str  # full_index, embedding_only
    status: str  # pending, running, completed, failed
    created_at: str
    finished_at: Optional[str] = None
    error: Optional[str] = None

class IndexStatus(BaseModel):
    is_running: bool
    pid: Optional[int]
    progress: Optional[str]
    current_stage: Optional[str]
    heartbeat_age: Optional[float]
    queue: List[IndexTask]

# ========== 索引状态接口 ==========

@router.get("/status", response_model=IndexStatus)
async def get_index_status():
    """获取索引状态"""
    try:
        import time

        # 检查进程是否运行
        pid_file = Path("/Users/tianmac/vscode/造价投标文件生成/graphrag.pid")
        heartbeat_file = Path("/Users/tianmac/vscode/造价投标文件生成/graphrag_heartbeat.json")

        is_running = False
        pid = None
        progress = None
        heartbeat_age = None

        if pid_file.exists():
            try:
                pid = int(pid_file.read_text().strip())
                # 检查进程是否存在
                import os
                os.kill(pid, 0)
                is_running = True
            except:
                is_running = False

        # 读取心跳
        if heartbeat_file.exists():
            try:
                data = json.loads(heartbeat_file.read_text())
                ts = float(data.get("ts", 0))
                heartbeat_age = time.time() - ts if ts > 0 else None
            except:
                pass

        # 读取进度（从日志）
        log_file = Path("/Volumes/SSD/知识库/logs/indexing-engine.log")
        if log_file.exists():
            try:
                result = subprocess.run(
                    ["tail", "-50", str(log_file)],
                    capture_output=True,
                    text=True
                )
                lines = result.stdout.strip().split('\n')

                # 从后往前找进度
                for line in reversed(lines):
                    if "progress:" in line:
                        # 提取进度信息
                        import re
                        match = re.search(r'progress:\s*(\d+)/(\d+)', line)
                        if match:
                            current = match.group(1)
                            total = match.group(2)
                            percent = f"{int(current) / int(total) * 100:.1f}%"
                            progress = f"{current}/{total} ({percent})"

                            # 尝试获取阶段信息
                            if "extract graph" in line:
                                current_stage = "extract graph"
                            elif "Summarize" in line:
                                current_stage = "summarize"
                            else:
                                current_stage = "processing"
                            break
            except:
                pass

        # 读取队列
        queue_file = Path("/Users/tianmac/vscode/造价投标文件生成/index_queue.json")
        queue = []

        if queue_file.exists():
            try:
                data = json.loads(queue_file.read_text(encoding='utf-8'))
                current_id = data.get("current")

                for task in data.get("tasks", []):
                    is_current = task.get("id") == current_id
                    queue.append(IndexTask(
                        id=task.get("id"),
                        task_type=task.get("task_type", "full_index"),
                        status=task.get("status", "pending"),
                        created_at=task.get("created_at", ""),
                        finished_at=task.get("finished_at"),
                        error=task.get("error")
                    ))
            except:
                pass

        return IndexStatus(
            is_running=is_running,
            pid=pid if is_running else None,
            progress=progress,
            current_stage=current_stage if is_running else None,
            heartbeat_age=heartbeat_age,
            queue=queue
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取状态失败: {str(e)}")

@router.post("/start")
async def start_indexing(background_tasks: BackgroundTasks):
    """启动索引"""
    try:
        # 检查是否已在运行
        status = await get_index_status()
        if status.is_running:
            raise HTTPException(status_code=400, detail="索引已在运行中")

        # 启动索引进程
        project_dir = Path("/Users/tianmac/vscode/造价投标文件生成")
        cmd = f"cd {project_dir} && .venv312/bin/python run_graphrag.py > graphrag_output.log 2>&1 &"
        subprocess.run(cmd, shell=True, executable="/bin/zsh")

        return {"message": "索引已启动", "status": "starting"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"启动失败: {str(e)}")

@router.post("/stop")
async def stop_indexing():
    """停止索引"""
    try:
        # 停止进程
        subprocess.run(
            ["pkill", "-f", "run_graphrag.py"],
            capture_output=True
        )

        return {"message": "索引已停止"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"停止失败: {str(e)}")

@router.get("/queue")
async def get_index_queue():
    """获取索引队列"""
    try:
        queue_file = Path("/Users/tianmac/vscode/造价投标文件生成/index_queue.json")

        if not queue_file.exists():
            return {"tasks": [], "current": None}

        data = json.loads(queue_file.read_text(encoding='utf-8'))
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取队列失败: {str(e)}")

@router.post("/queue")
async def add_index_task(
    task_type: str = "full_index",
    llm_model: Optional[str] = None,
    llm_api_base: Optional[str] = None
):
    """添加索引任务到队列"""
    try:
        queue_file = Path("/Users/tianmac/vscode/造价投标文件生成/index_queue.json")

        if queue_file.exists():
            data = json.loads(queue_file.read_text(encoding='utf-8'))
        else:
            data = {"tasks": [], "current": None}

        # 添加任务
        task_id = f"{int(datetime.now().timestamp())}"
        task = {
            "id": task_id,
            "task_type": task_type,
            "status": "pending",
            "created_at": datetime.now().isoformat(),
            "llm_model": llm_model,
            "llm_api_base": llm_api_base
        }

        data["tasks"].append(task)

        queue_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )

        return {"message": "任务已添加", "task_id": task_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"添加任务失败: {str(e)}")

@router.delete("/queue/{task_id}")
async def remove_index_task(task_id: str):
    """从队列中移除任务"""
    try:
        queue_file = Path("/Users/tianmac/vscode/造价投标文件生成/index_queue.json")

        if not queue_file.exists():
            raise HTTPException(status_code=404, detail="队列不存在")

        data = json.loads(queue_file.read_text(encoding='utf-8'))

        # 只允许删除 pending 状态的任务
        tasks = data.get("tasks", [])
        original_count = len(tasks)
        tasks = [t for t in tasks if t.get("id") != task_id or t.get("status") != "pending"]

        if len(tasks) == original_count:
            raise HTTPException(status_code=400, detail="任务不存在或无法删除")

        data["tasks"] = tasks
        queue_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )

        return {"message": "任务已移除", "task_id": task_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"移除任务失败: {str(e)}")

@router.get("/output")
async def get_output_files():
    """获取索引输出文件列表"""
    try:
        output_dir = Path("/Volumes/SSD/知识库/output")

        if not output_dir.exists():
            return {"files": []}

        files = []
        for f in output_dir.glob("*.parquet"):
            stat = f.stat()
            files.append({
                "name": f.name,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
            })

        return {"files": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取输出文件失败: {str(e)}")
