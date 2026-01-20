"""
📚 知识库可视化管理器 v2.0
基于 Streamlit 的 GraphRAG 知识库管理界面
支持目录选择、大模型配置、知识图谱可视化
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
import json
import yaml
import re
import shutil
from pathlib import Path
from datetime import datetime
import subprocess

# 配置
WORKSPACE = Path("/Users/tianmac/vscode/造价投标文件生成")
# 知识库目录（存储在 SSD 上以获得更好的性能和更大空间）
RAGTEST_DIR = Path("/Volumes/SSD/知识库")
INPUT_DIR = RAGTEST_DIR / "input"
OUTPUT_DIR = RAGTEST_DIR / "output"
LOGS_DIR = RAGTEST_DIR / "logs"
SETTINGS_FILE = RAGTEST_DIR / "settings.yaml"
ENV_FILE = RAGTEST_DIR / ".env"
VENV_PYTHON = WORKSPACE / ".venv312" / "bin" / "python"

# 预定义的大模型配置
LLM_PROVIDERS = {
    "DeepSeek": {
        "api_base": "https://api.deepseek.com/v1",
        "models": ["deepseek-chat", "deepseek-coder"],
        "default_model": "deepseek-chat"
    },
    "阿里云 DashScope": {
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-turbo", "qwen-max"],
        "default_model": "qwen-plus"
    },
    "OpenAI": {
        "api_base": "https://api.openai.com/v1",
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
        "default_model": "gpt-4o-mini"
    },
    "本地 Ollama": {
        "api_base": "http://localhost:11434/v1",
        "models": ["deepseek-r1:14b", "qwen3-vl:8b", "llama3.2"],
        "default_model": "deepseek-r1:14b"
    }
}

EMBEDDING_PROVIDERS = {
    "阿里云 DashScope": {
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "text-embedding-v3"
    },
    "OpenAI": {
        "api_base": "https://api.openai.com/v1",
        "model": "text-embedding-3-small"
    },
    "本地 Ollama": {
        "api_base": "http://localhost:11434/v1",
        "model": "mxbai-embed-large"
    }
}

st.set_page_config(
    page_title="知识库管理器",
    page_icon="📚",
    layout="wide"
)

st.title("📚 GraphRAG 知识库管理器")

# ========== 任务队列管理 ==========

QUEUE_FILE = WORKSPACE / "index_queue.json"
LOCK_FILE = WORKSPACE / "index.lock"
OUTPUT_LOG = WORKSPACE / "graphrag_output.log"
INDEX_LOG = RAGTEST_DIR / "logs" / "indexing-engine.log"  # 使用 RAGTEST_DIR 保持一致

def load_queue():
    """加载任务队列"""
    if QUEUE_FILE.exists():
        try:
            with open(QUEUE_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return {"tasks": [], "current": None}

def save_queue(queue):
    """保存任务队列"""
    with open(QUEUE_FILE, 'w') as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)

def add_to_queue(task_name, files=None, task_type="full_index", source_path=None):
    """添加任务到队列
    
    task_type: 
        - "full_index": 完整索引（提取实体+构建图谱+生成embedding）
        - "entity_only": 仅提取实体
        - "embedding_only": 仅生成embedding
    source_path: 来源文件夹或文件路径
    """
    queue = load_queue()
    files = files or []
    
    # 处理来源路径显示
    if source_path:
        source_display = Path(source_path).name
    elif files and len(files) > 0:
        source_display = f"{len(files)} 个文件"
    else:
        source_display = "全部文档"
    
    task = {
        "id": datetime.now().strftime("%Y%m%d_%H%M%S_%f"),  # 添加微秒避免ID重复
        "name": task_name,
        "task_type": task_type,
        "source_path": source_path or "",
        "source_display": source_display,
        "files": files or [],
        "file_count": len(files) if files else 0,
        "status": "pending",
        "created_at": datetime.now().isoformat()
    }
    queue["tasks"].append(task)
    save_queue(queue)
    return task["id"]

def get_queue_status():
    """获取队列状态"""
    queue = load_queue()
    pending = [t for t in queue["tasks"] if t["status"] == "pending"]
    running = [t for t in queue["tasks"] if t["status"] == "running"]
    completed = [t for t in queue["tasks"] if t["status"] == "completed"]
    failed = [t for t in queue["tasks"] if t["status"] == "failed"]
    return {
        "pending": pending,
        "running": running,
        "completed": completed,
        "failed": failed,
        "current": queue.get("current"),
        "pending_count": len(pending)
    }

def _tail_lines(path: Path, n: int = 80) -> list:
    if not path.exists():
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.readlines()[-n:]
    except Exception:
        return []

def _log_recent(path: Path, seconds: int = 600) -> bool:
    if not path.exists():
        return False
    return (datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)).total_seconds() <= seconds

def refresh_queue_status():
    """根据日志与进程状态刷新队列状态"""
    queue = load_queue()
    running = [t for t in queue["tasks"] if t["status"] == "running"]
    if not running:
        # 无运行任务时，尝试自动启动队列中的下一个任务
        pending = [t for t in queue["tasks"] if t["status"] == "pending"]
        if pending and not is_indexing_running():
            process_queue()
        return

    # 仅处理队首 running 任务
    task = running[0]
    changed = False

    out_lines = _tail_lines(OUTPUT_LOG)
    idx_lines = _tail_lines(INDEX_LOG)

    if any("Pipeline complete" in line for line in out_lines):
        task["status"] = "completed"
        task["finished_at"] = datetime.now().isoformat()
        queue["current"] = None
        changed = True
    elif any("Errors occurred during the pipeline run" in line for line in idx_lines):
        task["status"] = "failed"
        task["finished_at"] = datetime.now().isoformat()
        queue["current"] = None
        changed = True
    else:
        # 如果进程不在运行，且日志长期不更新，判定失败
        if not is_indexing_running() and not _log_recent(INDEX_LOG) and not _log_recent(OUTPUT_LOG):
            task["status"] = "failed"
            task["finished_at"] = datetime.now().isoformat()
            queue["current"] = None
            changed = True

    if changed:
        save_queue(queue)

    # 若当前任务结束且还有待处理，自动续跑
    if changed and not is_indexing_running():
        pending = [t for t in queue["tasks"] if t["status"] == "pending"]
        if pending:
            process_queue()

def process_queue():
    """处理队列中的下一个任务（仅当没有运行中的任务时）"""
    refresh_queue_status()
    if is_indexing_running():
        return "busy"
    
    queue = load_queue()
    pending = [t for t in queue["tasks"] if t["status"] == "pending"]
    
    if not pending:
        return "empty"
    
    # 取出第一个待处理任务
    task = pending[0]
    task["status"] = "running"
    task["started_at"] = datetime.now().isoformat()
    queue["current"] = task["id"]
    save_queue(queue)

    # 如果是目录导入任务，先构建输入 txt
    source_path = task.get("source_path")
    if source_path:
        source_dir = Path(source_path)
        if not source_dir.exists():
            task["status"] = "failed"
            task["finished_at"] = datetime.now().isoformat()
            task["error"] = "source_path_missing"
            queue["current"] = None
            save_queue(queue)
            return "no_source"

        INPUT_DIR.mkdir(parents=True, exist_ok=True)
        for f in INPUT_DIR.glob("*"):
            if f.is_file():
                f.unlink()

        files = scan_directory(source_dir)
        converted = []
        for file_path in files:
            result = convert_file_to_txt(file_path, INPUT_DIR)
            if result:
                converted.append(result)

        task["file_count"] = len(converted)
        if len(converted) == 0:
            task["status"] = "failed"
            task["finished_at"] = datetime.now().isoformat()
            task["error"] = "no_documents_converted"
            queue["current"] = None
            save_queue(queue)
            return "no_input"

        save_queue(queue)
    
    # 启动索引
    run_script = WORKSPACE / "run_graphrag.py"
    if run_script.exists():
        cmd = (
            f"cd {WORKSPACE} && "
            f"{VENV_PYTHON} run_graphrag.py > {WORKSPACE}/graphrag_output.log 2>&1; "
            f"status=$?; STATUS=$status python - <<'PY'\n"
            f"import json, datetime, os\n"
            f"q=json.load(open('{QUEUE_FILE}'))\n"
            f"status=int(os.environ.get('STATUS','1'))\n"
            f"stats_path='{RAGTEST_DIR / 'output' / 'stats.json'}'\n"
            f"num_documents=None\n"
            f"try:\n"
            f"    with open(stats_path,'r',encoding='utf-8') as f:\n"
            f"        stats=json.load(f)\n"
            f"        num_documents=stats.get('num_documents')\n"
            f"except Exception:\n"
            f"    num_documents=None\n"
            f"for t in q['tasks']:\n"
            f"    if t.get('id')=='{task['id']}':\n"
            f"        ok = (status==0) and (num_documents is None or num_documents > 0)\n"
            f"        t['status']='completed' if ok else 'failed'\n"
            f"        if not ok and num_documents == 0:\n"
            f"            t['error']='no_documents_indexed'\n"
            f"        t['finished_at']=datetime.datetime.now().isoformat()\n"
            f"q['current']=None\n"
            f"json.dump(q,open('{QUEUE_FILE}','w'),ensure_ascii=False,indent=2)\n"
            f"PY\n"
            f"&"
        )
        subprocess.Popen(cmd, shell=True)
        return "started"
    
    return "error"

def clear_completed_tasks():
    """清理已完成的任务"""
    queue = load_queue()
    queue["tasks"] = [t for t in queue["tasks"] if t["status"] != "completed"]
    save_queue(queue)


def verify_latest_output():
    """校验最新索引输出是否有效"""
    stats_path = OUTPUT_DIR / "stats.json"
    docs_path = OUTPUT_DIR / "documents.parquet"
    units_path = OUTPUT_DIR / "text_units.parquet"

    if not stats_path.exists():
        return False, "stats_missing"
    try:
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
    except Exception:
        return False, "stats_invalid"

    num_documents = stats.get("num_documents")
    if num_documents is not None and num_documents == 0:
        return False, "no_documents"
    if not docs_path.exists() or not units_path.exists():
        return False, "output_missing"
    return True, "ok"

# ========== 后端进程管理 ==========

def is_indexing_running():
    """检查索引进程是否在运行"""
    try:
        # 检查多种可能的索引进程
        for pattern in ["run_graphrag.py", "graphrag index", "graphrag.cli"]:
            result = subprocess.run(
                ["pgrep", "-f", pattern],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return True
        # 进程不可查时，以日志更新时间判断（60秒内有更新认为在运行）
        return _log_recent(INDEX_LOG, 60) or _log_recent(OUTPUT_LOG, 60)
    except:
        return _log_recent(INDEX_LOG, 60) or _log_recent(OUTPUT_LOG, 60)

def get_indexing_pid():
    """获取索引进程的 PID"""
    try:
        for pattern in ["run_graphrag.py", "graphrag index", "graphrag.cli"]:
            result = subprocess.run(
                ["pgrep", "-f", pattern],
                capture_output=True, text=True
            )
            if result.returncode == 0:
                return result.stdout.strip().split('\n')[0]
    except:
        pass
    return None

def start_indexing_if_needed():
    """如果索引未运行且有待处理文档，则启动索引"""
    if is_indexing_running():
        return "running"
    
    # 检查是否有输入文档
    if not INPUT_DIR.exists() or not list(INPUT_DIR.glob("*.txt")):
        return "no_input"
    
    # 检查是否已有完整索引
    entities_file = OUTPUT_DIR / "entities.parquet"
    if not entities_file.exists():
        entities_file = OUTPUT_DIR / "create_final_entities.parquet"
    
    # 如果没有实体文件，说明需要构建索引
    if not entities_file.exists():
        run_script = WORKSPACE / "run_graphrag.py"
        if run_script.exists():
            cmd = f"cd {WORKSPACE} && {VENV_PYTHON} run_graphrag.py > {WORKSPACE}/graphrag_output.log 2>&1 &"
            subprocess.Popen(cmd, shell=True)
            return "started"
    
    return "complete"

def request_indexing(task_name="手动触发", files=None):
    """请求索引（加入队列或直接执行）"""
    if is_indexing_running():
        # 已有任务运行，加入队列
        task_id = add_to_queue(task_name, files)
        return "queued", task_id
    else:
        # 没有任务运行，直接启动
        run_script = WORKSPACE / "run_graphrag.py"
        if run_script.exists():
            # 记录到队列
            task_id = add_to_queue(task_name, files)
            queue = load_queue()
            for t in queue["tasks"]:
                if t["id"] == task_id:
                    t["status"] = "running"
                    t["started_at"] = datetime.now().isoformat()
            queue["current"] = task_id
            save_queue(queue)
            
            # 启动索引
            cmd = f"cd {WORKSPACE} && {VENV_PYTHON} run_graphrag.py > {WORKSPACE}/graphrag_output.log 2>&1 && python -c \"import json; q=json.load(open('{QUEUE_FILE}')); [t.update({{'status':'completed'}}) for t in q['tasks'] if t['id']=='{task_id}']; q['current']=None; json.dump(q,open('{QUEUE_FILE}','w'))\" &"
            subprocess.Popen(cmd, shell=True)
            return "started", task_id
    return "error", None

# 侧边栏显示后端状态（简化版）
with st.sidebar:
    st.divider()
    st.subheader("🖥️ 后端状态")
    
    queue_status = get_queue_status()
    pending_count = queue_status["pending_count"]
    
    if is_indexing_running():
        pid = get_indexing_pid()
        st.success(f"✅ 索引进程运行中")
        
        # 显示进度
        log_file = LOGS_DIR / "indexing-engine.log"
        if log_file.exists():
            try:
                with open(log_file, 'r') as f:
                    lines = f.readlines()
                tail_lines = lines[-120:] if len(lines) > 120 else lines
                if any("error" in l.lower() or "errors occurred" in l.lower() for l in tail_lines):
                    st.error("索引错误（请查看日志）")
                else:
                    progress_lines = [l for l in tail_lines if "progress:" in l]
                    if progress_lines:
                        last = progress_lines[-1]
                        match = re.search(r'(\d+)/(\d+)', last)
                        if match:
                            current, total = int(match.group(1)), int(match.group(2))
                            st.progress(current / total if total > 0 else 0)
                            st.caption(f"进度: {current}/{total}")
                    elif any("workflow completed: generate_text_embeddings" in l.lower() for l in tail_lines):
                        st.progress(1.0)
                        st.caption("进度: 100%")
            except:
                pass
        
        if pending_count > 0:
            st.info(f"📋 队列: {pending_count} 个任务等待")
    else:
        st.warning("⏸️ 索引进程未运行")
        
        if pending_count > 0:
            st.info(f"📋 {pending_count} 个任务待处理")
            if st.button("▶️ 处理队列", key="process_queue"):
                status = process_queue()
                if status == "started":
                    st.success("✅ 开始处理！")
                    st.rerun()

# 侧边栏导航
page = st.sidebar.radio(
    "导航",
    ["📊 概览", "📁 文档管理", "🤖 模型配置", "🔍 知识图谱", "📈 索引状态", "🔎 知识查询", "⚙️ 高级设置"]
)


# ========== 工具函数 ==========

def get_file_stats():
    """获取文件统计信息"""
    stats = []
    if INPUT_DIR.exists():
        for f in INPUT_DIR.rglob("*.txt"):
            if f.is_file():
                size = f.stat().st_size
                try:
                    with open(f, 'r', encoding='utf-8', errors='ignore') as fp:
                        content = fp.read()
                        char_count = len(content)
                        line_count = content.count('\n')
                except Exception:
                    char_count = 0
                    line_count = 0
                rel_name = f.relative_to(INPUT_DIR).as_posix()
                stats.append({
                    "文件名": rel_name,
                    "大小": f"{size/1024:.1f} KB",
                    "字符数": f"{char_count:,}",
                    "行数": line_count,
                    "修改时间": datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                })
    return pd.DataFrame(stats)


def get_input_txt_files():
    """获取输入目录中的全部 txt 文件（递归）"""
    if not INPUT_DIR.exists():
        return []
    return [f for f in INPUT_DIR.rglob("*.txt") if f.is_file()]


def get_output_num_documents():
    """读取输出统计中的文档数"""
    stats_path = OUTPUT_DIR / "stats.json"
    if not stats_path.exists():
        return None
    try:
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        return stats.get("num_documents")
    except Exception:
        return None


def get_index_status():
    """获取索引状态（兼容旧调用，返回: 状态文本, 当前, 总量）"""
    status = get_index_progress()
    if status["current"] is not None and status["total"] is not None:
        return status["state"], status["current"], status["total"]
    if status["progress"] is not None and status["progress"] > 0:
        return status["state"], int(status["progress"] * 100), 100
    return status["state"], 0, 0


def get_index_progress():
    """解析日志，返回真实进度与阶段信息（避免旧日志影响）"""
    output_log = WORKSPACE / "graphrag_output.log"
    engine_log = LOGS_DIR / "indexing-engine.log"

    def read_tail(path, limit=2000):
        try:
            with open(path, "r") as f:
                lines = f.readlines()
            return lines[-limit:] if len(lines) > limit else lines
        except Exception:
            return []

    def parse_lines(lines):
        if not lines:
            return {
                "state": "未开始",
                "progress": None,
                "stage": None,
                "current": None,
                "total": None,
            }

        if any("error" in l.lower() or "errors occurred" in l.lower() for l in lines):
            return {
                "state": "索引错误",
                "progress": None,
                "stage": None,
                "current": None,
                "total": None,
            }

        # 仅解析最后一次运行（避免旧日志导致进度错乱）
        start_idx = 0
        for i, line in enumerate(lines):
            if "Starting pipeline" in line or "Starting workflow: load_input_documents" in line:
                start_idx = i
        run_lines = lines[start_idx:]

        if any("pipeline complete" in l.lower() for l in run_lines):
            input_count = len(get_input_txt_files())
            num_documents = get_output_num_documents()
            if input_count == 0 or num_documents in (None, 0) or (input_count > 0 and num_documents != input_count):
                return {
                    "state": "索引完成(疑似)",
                    "progress": None,
                    "stage": "完成",
                    "current": None,
                    "total": None,
                }
            return {
                "state": "索引完成",
                "progress": 1.0,
                "stage": "完成",
                "current": None,
                "total": None,
            }

        stages = [
            "load_input_documents",
            "create_base_text_units",
            "create_final_documents",
            "extract_graph",
            "finalize_graph",
            "extract_covariates",
            "create_communities",
            "create_final_text_units",
            "create_community_reports",
            "generate_text_embeddings",
        ]
        stage_labels = {
            "load_input_documents": "加载文档",
            "create_base_text_units": "切分文本",
            "create_final_documents": "生成文档单元",
            "extract_graph": "提取知识图谱",
            "finalize_graph": "完善图谱",
            "extract_covariates": "提取协变量",
            "create_communities": "创建社区",
            "create_final_text_units": "创建文本单元",
            "create_community_reports": "生成社区报告",
            "generate_text_embeddings": "生成向量",
        }

        completed = set()
        current_stage = None
        for line in run_lines:
            m = re.search(r"Workflow complete: ([a-zA-Z_]+)", line)
            if m and m.group(1) in stages:
                completed.add(m.group(1))
            m = re.search(r"Starting workflow: ([a-zA-Z_]+)", line)
            if m and m.group(1) in stages:
                current_stage = m.group(1)

        if current_stage is None:
            current_stage = stages[0]

        stage_progress = 0.0
        current = None
        total = None
        
        # 解析任何阶段的 progress 信息
        progress_pattern = r"progress[:\s]+([\d]+)/([\d]+)"
        for line in reversed(run_lines):
            match = re.search(progress_pattern, line, re.IGNORECASE)
            if match:
                current = int(match.group(1))
                total = int(match.group(2))
                stage_progress = current / total if total > 0 else 0.0
                break
        
        if current_stage == "generate_text_embeddings":
            emb_start = 0
            for i, line in enumerate(run_lines):
                if "Starting workflow: generate_text_embeddings" in line:
                    emb_start = i
            emb_lines = run_lines[emb_start:]
            progress_lines = [
                l for l in emb_lines
                if "progress:" in l.lower() or re.search(r"\b\\d+\\s*/\\s*\\d+\\b", l)
            ]
            if progress_lines:
                last_progress = progress_lines[-1].strip()
                match = re.search(r"(\\d+)\\s*/\\s*(\\d+)", last_progress)
                if match:
                    current = int(match.group(1))
                    total = int(match.group(2))
                    stage_progress = current / total if total > 0 else 0.0
        else:
            stage_progress = 1.0 if current_stage in completed else 0.0

        completed_count = 0
        for s in stages:
            if s == current_stage:
                continue
            if s in completed:
                completed_count += 1

        overall = (completed_count + stage_progress) / len(stages)
        return {
            "state": "索引中",
            "progress": overall,
            "stage": stage_labels.get(current_stage, current_stage),
            "current": current,
            "total": total,
        }

    output_mtime = output_log.stat().st_mtime if output_log.exists() else 0
    engine_mtime = engine_log.stat().st_mtime if engine_log.exists() else 0

    if output_mtime >= engine_mtime and output_mtime > 0:
        lines = read_tail(output_log)
        return parse_lines(lines)
    if engine_mtime > 0:
        lines = read_tail(engine_log)
        return parse_lines(lines)

    return {
        "state": "未开始",
        "progress": None,
        "stage": None,
        "current": None,
        "total": None,
    }


def load_knowledge_graph():
    """加载知识图谱数据"""
    # 尝试多种可能的文件名
    entities_file = OUTPUT_DIR / "entities.parquet"
    if not entities_file.exists():
        entities_file = OUTPUT_DIR / "create_final_entities.parquet"
    
    relationships_file = OUTPUT_DIR / "relationships.parquet"
    if not relationships_file.exists():
        relationships_file = OUTPUT_DIR / "create_final_relationships.parquet"
    
    entities = None
    relationships = None
    
    if entities_file.exists():
        entities = pd.read_parquet(entities_file)
    if relationships_file.exists():
        relationships = pd.read_parquet(relationships_file)
    
    return entities, relationships


def load_settings():
    """加载当前设置"""
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE, 'r') as f:
            return yaml.safe_load(f)
    return {}


def save_settings(settings):
    """保存设置"""
    with open(SETTINGS_FILE, 'w') as f:
        yaml.dump(settings, f, allow_unicode=True, default_flow_style=False)


def load_env():
    """加载环境变量"""
    env = {}
    if ENV_FILE.exists():
        with open(ENV_FILE, 'r') as f:
            for line in f:
                if '=' in line:
                    key, value = line.strip().split('=', 1)
                    env[key] = value
    return env


def save_env(env):
    """保存环境变量"""
    with open(ENV_FILE, 'w') as f:
        for key, value in env.items():
            f.write(f"{key}={value}\n")


# 支持的图片格式
IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']

# 不需要 OCR 解析的文件类型关键词（只记录摘要）
ARCHIVE_ONLY_KEYWORDS = [
    # 证件类
    '身份证', '营业执照', '资质证书', '资格证', '执业证', '职称证',
    '安全生产许可证', '建造师证', '造价师证', '工程师证', '技术员证',
    '毕业证', '学位证', '培训证', '上岗证', '特种作业证',
    '人员证', '注册证', '登记证', '许可证', '从业资格',
    # 财务类
    '财务报表', '财务报告', '资产负债表', '利润表', '现金流量表',
    '审计报告', '验资报告', '纳税证明', '完税证明', '银行流水',
    '社保证明', '公积金', '缴费证明',
    # 截图类
    '截图', '网页截图', '系统截图', '业绩截图', '中标截图',
    '信用截图', '企查查', '天眼查', '国家企业信用', '信用中国',
    '公示截图', '查询截图', '网站截图',
    # 其他凭证
    '合同封面', '中标通知书', '业绩证明', '项目证明', '获奖证书',
    '荣誉证书', '专利证书', '软著证书', '检测报告封面',
]


def is_archive_only_file(file_path):
    """判断文件是否只需要存档（不需要 OCR 解析内容）"""
    filename = Path(file_path).stem.lower()
    for keyword in ARCHIVE_ONLY_KEYWORDS:
        if keyword in filename:
            return True
    return False


def create_archive_summary(file_path):
    """为存档文件创建摘要记录"""
    file_path = Path(file_path)
    filename = file_path.stem
    
    # 尝试从文件名提取信息
    # 常见格式：公司名_证件类型_年份 或 证件类型_公司名 等
    
    # 识别文件类型
    file_type = "文件"
    for keyword in ARCHIVE_ONLY_KEYWORDS:
        if keyword in filename:
            file_type = keyword
            break
    
    # 尝试提取年份
    import re
    year_match = re.search(r'(20\d{2})', filename)
    year_info = f"({year_match.group(1)}年)" if year_match else ""
    
    # 生成摘要
    summary = f"""【存档文件】{filename}

文件类型：{file_type}
文件名称：{filename}{year_info}
原始文件：{file_path.name}
文件格式：{file_path.suffix.upper()}
存档说明：此文件为{file_type}类文件，已完整存档。内容无需解析，调用时直接引用原文件即可。

---
备注：如需查看完整内容，请打开原始文件：{file_path}
"""
    return summary


def convert_file_to_txt(file_path, output_dir, force_ocr=False):
    """将文件转换为 txt 格式
    
    Args:
        file_path: 源文件路径
        output_dir: 输出目录
        force_ocr: 强制 OCR（忽略存档判断）
    """
    file_path = Path(file_path)
    output_dir = Path(output_dir)
    
    # 检查是否为存档类文件（证件、财务报表、截图等）
    if not force_ocr and is_archive_only_file(file_path):
        # 只创建摘要记录，不解析内容
        summary = create_archive_summary(file_path)
        txt_path = output_dir / (file_path.stem + '.txt')
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(summary)
        return txt_path
    
    if file_path.suffix.lower() == '.txt':
        shutil.copy(file_path, output_dir / file_path.name)
        return output_dir / file_path.name
    
    elif file_path.suffix.lower() == '.pdf':
        text = ""
        try:
            import fitz
            doc = fitz.open(file_path)
            for page in doc:
                text += page.get_text()
            doc.close()
        except Exception:
            # Fallback: use pdftotext if PyMuPDF is unavailable
            import subprocess
            txt_path = output_dir / (file_path.stem + '.txt')
            result = subprocess.run(
                ["pdftotext", "-layout", str(file_path), str(txt_path)],
                capture_output=True,
                text=True
            )
            if result.returncode == 0 and txt_path.exists():
                return txt_path
        
        # 如果提取的文本太少，可能是扫描件，尝试 OCR
        if len(text.strip()) < 100:
            try:
                from pdf2image import convert_from_path
                from paddleocr import PaddleOCR
                import logging
                logging.getLogger('ppocr').setLevel(logging.ERROR)
                
                # 初始化 PaddleOCR（中文）
                ocr = PaddleOCR(lang='ch')
                
                # PDF 转图片
                images = convert_from_path(str(file_path), dpi=200)
                
                ocr_text = []
                for i, img in enumerate(images):
                    # 保存临时图片
                    import tempfile
                    with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as tmp:
                        img.save(tmp.name, 'PNG')
                        # OCR 识别
                        result = ocr.ocr(tmp.name)
                        if result and result[0]:
                            page_text = '\n'.join([line[1][0] for line in result[0]])
                            ocr_text.append(f"--- 第 {i+1} 页 ---\n{page_text}")
                        Path(tmp.name).unlink()  # 删除临时文件
                
                if ocr_text:
                    text = '\n\n'.join(ocr_text)
            except Exception as e:
                print(f"OCR 失败: {e}，使用原始文本")
        
        txt_path = output_dir / (file_path.stem + '.txt')
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(text)
        return txt_path
    
    elif file_path.suffix.lower() in ['.docx', '.doc']:
        try:
            from docx import Document
            doc = Document(file_path)
            text = '\n'.join([p.text for p in doc.paragraphs])
        except Exception:
            # Fallback: use macOS textutil for doc/docx
            import subprocess
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-stdout", str(file_path)],
                capture_output=True,
                text=True
            )
            text = result.stdout if result.returncode == 0 else ""
        
        txt_path = output_dir / (file_path.stem + '.txt')
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(text)
        return txt_path
    
    elif file_path.suffix.lower() in IMAGE_EXTENSIONS:
        # 图片文件处理
        try:
            from paddleocr import PaddleOCR
            import logging
            logging.getLogger('ppocr').setLevel(logging.ERROR)
            
            # 初始化 PaddleOCR（中文）
            ocr = PaddleOCR(lang='ch')
            
            # OCR 识别
            result = ocr.ocr(str(file_path))
            
            if result and result[0]:
                text = '\n'.join([line[1][0] for line in result[0]])
            else:
                text = f"【图片文件】{file_path.name}\n\n图片内容无法识别或为空白图片。"
            
            txt_path = output_dir / (file_path.stem + '.txt')
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(text)
            return txt_path
            
        except Exception as e:
            # OCR 失败，创建占位记录
            txt_path = output_dir / (file_path.stem + '.txt')
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(f"【图片文件】{file_path.name}\n\nOCR 识别失败: {e}")
            return txt_path
    
    return None


def scan_directory(dir_path, extensions=['.txt', '.pdf', '.docx', '.doc'] + IMAGE_EXTENSIONS):
    """扫描目录中的文档"""
    dir_path = Path(dir_path)
    files = []
    
    if dir_path.exists():
        for ext in extensions:
            files.extend(dir_path.glob(f'**/*{ext}'))
            files.extend(dir_path.glob(f'**/*{ext.upper()}'))
    
    return list(set(files))  # 去重


def get_existing_files():
    """获取知识库中已存在的文件（用于去重）"""
    existing = set()
    if INPUT_DIR.exists():
        for f in INPUT_DIR.glob("*.txt"):
            existing.add(f.stem)  # 文件名（不含扩展名）
    return existing


def filter_duplicate_files(files, existing_files=None):
    """过滤掉已存在于知识库的文件
    
    返回: (new_files, duplicate_files)
    """
    if existing_files is None:
        existing_files = get_existing_files()
    
    new_files = []
    duplicate_files = []
    
    for f in files:
        file_stem = Path(f).stem
        if file_stem in existing_files:
            duplicate_files.append(f)
        else:
            new_files.append(f)
    
    return new_files, duplicate_files


def get_subdirectories(path):
    """获取目录下的子目录列表"""
    path = Path(path)
    dirs = []
    if path.exists() and path.is_dir():
        try:
            for item in sorted(path.iterdir()):
                if item.is_dir() and not item.name.startswith('.'):
                    dirs.append(item)
        except PermissionError:
            pass
    return dirs


def get_common_directories():
    """获取常用目录列表"""
    home = Path.home()
    common = [
        home,
        home / "Documents",
        home / "Downloads",
        home / "Desktop",
        Path("/Users/tianmac/vscode/造价投标文件生成"),
        Path("/"),
    ]
    return [p for p in common if p.exists()]


# ========== 页面内容 ==========

if page == "📊 概览":
    st.header("知识库概览")
    
    col1, col2, col3, col4 = st.columns(4)
    
    stats_df = get_file_stats()
    if not stats_df.empty:
        total_chars = sum(int(x.replace(',', '')) for x in stats_df["字符数"])
        total_files = len(stats_df)
    else:
        total_chars = 0
        total_files = 0
    
    with col1:
        st.metric("📄 文档数量", f"{total_files} 个")
    
    with col2:
        st.metric("📝 总字数", f"{total_chars/10000:.1f} 万字")
    
    progress_info = get_index_progress()
    with col3:
        if progress_info["progress"] is not None:
            st.metric("🔄 索引进度", f"{progress_info['progress']*100:.1f}%")
            if progress_info["stage"]:
                st.caption(f"阶段: {progress_info['stage']}")
        else:
            st.metric("🔄 索引进度", "未开始")
    
    entities, relationships = load_knowledge_graph()
    with col4:
        if entities is not None:
            st.metric("🔗 实体数量", f"{len(entities):,}")
        else:
            st.metric("🔗 实体数量", "待构建")
    
    st.divider()
    
    # 当前配置摘要
    settings = load_settings()
    st.subheader("⚙️ 当前配置")
    col1, col2 = st.columns(2)
    with col1:
        llm_model = settings.get('llm', {}).get('model', '未配置')
        # 去掉 openai/ 前缀以便显示更清晰
        llm_model_display = llm_model.replace('openai/', '') if llm_model else '未配置'
        st.info(f"**LLM 模型**: {llm_model_display}")
    with col2:
        embed_model = settings.get('embeddings', {}).get('llm', {}).get('model', '未配置')
        embed_model_display = embed_model.replace('openai/', '') if embed_model else '未配置'
        st.info(f"**嵌入模型**: {embed_model_display}")
    
    st.divider()
    
    st.subheader("📁 文档列表")
    if not stats_df.empty:
        st.dataframe(stats_df, use_container_width=True)
    else:
        st.info("暂无文档，请前往「文档管理」添加文档")
    
    if progress_info.get("state"):
        st.subheader("📋 最新索引状态")
        st.code(progress_info["state"])
        input_count = len(get_input_txt_files())
        num_documents = get_output_num_documents()
        if num_documents is not None and input_count > 0 and num_documents != input_count:
            st.warning(f"索引输出与输入数量不一致：输入 {input_count}，输出 {num_documents}")
    
    # ========== 任务队列详情（在索引状态下方显示） ==========
    st.divider()
    st.subheader("📋 任务队列")
    
    refresh_queue_status()
    queue_info = get_queue_status()
    running_tasks = queue_info["running"]
    pending_tasks = queue_info["pending"]
    failed_tasks = queue_info["failed"]
    completed_tasks = queue_info["completed"]
    
    # 正在执行的任务
    if running_tasks or is_indexing_running():
        st.markdown("#### 🔄 正在执行")
        if running_tasks:
            for t in running_tasks:
                progress_info = get_index_progress()
                task_type = t.get("task_type", "full_index")
                type_label = {"full_index": "完整索引", "entity_only": "提取实体", "embedding_only": "生成向量"}.get(task_type, task_type)
                # 计算显示来源：优先显示 source_display，其次 source_path 的文件夹名，最后显示文件数量
                files_list = t.get("files", [])
                file_count = len(files_list) if files_list else t.get('file_count', 0)
                if t.get("source_display"):
                    source = t["source_display"]
                elif t.get("source_path"):
                    source = Path(t["source_path"]).name
                elif file_count > 0:
                    source = f"{file_count} 个文件"
                else:
                    source = "全部文档"
                
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.success(f"**{t['name']}** - {source}")
                    if files_list and len(files_list) > 0:
                        with st.expander(f"📄 包含 {len(files_list)} 个文件", expanded=False):
                            for f in files_list[:10]:
                                st.caption(f"• {f}")
                            if len(files_list) > 10:
                                st.caption(f"... 还有 {len(files_list)-10} 个文件")
                    if progress_info.get("stage"):
                        st.caption(f"阶段: {progress_info['stage']}")
                    if t.get("started_at"):
                        try:
                            start_time = datetime.fromisoformat(t["started_at"])
                            elapsed_min = max((datetime.now() - start_time).total_seconds() / 60.0, 0.01)
                            if progress_info.get("current") is not None and progress_info.get("total") is not None:
                                rate = progress_info["current"] / elapsed_min
                                st.caption(f"处理速率: {rate:.2f} 块/分钟")
                                if rate > 0:
                                    remaining = progress_info["total"] - progress_info["current"]
                                    eta_min = remaining / rate
                                    st.caption(f"预计剩余: {eta_min:.1f} 分钟")
                        except Exception:
                            pass
                with col2:
                    st.caption(f"类型: {type_label}")
                    st.caption(f"开始: {t.get('started_at', '')[:16]}")
        else:
            # 有索引进程但不在队列中（可能是手动启动的）
            st.info("🔄 索引进程运行中（非队列任务）")
    
    # 排队等待的任务
    if pending_tasks:
        st.markdown("#### ⏳ 排队等待")
        for i, t in enumerate(pending_tasks):
            task_type = t.get("task_type", "full_index")
            type_label = {"full_index": "完整索引", "entity_only": "提取实体", "embedding_only": "生成向量"}.get(task_type, task_type)
            # 计算显示来源
            files_list = t.get("files", [])
            file_count = len(files_list) if files_list else t.get('file_count', 0)
            if t.get("source_display"):
                source = t["source_display"]
            elif t.get("source_path"):
                source = Path(t["source_path"]).name
            elif file_count > 0:
                source = f"{file_count} 个文件"
            else:
                source = "全部文档"
            
            col1, col2, col3 = st.columns([0.5, 3, 1])
            with col1:
                st.markdown(f"**#{i+1}**")
            with col2:
                st.warning(f"**{t['name']}** - {source}")
                if files_list and len(files_list) > 0:
                    with st.expander(f"📄 包含 {len(files_list)} 个文件", expanded=False):
                        for f in files_list[:10]:
                            st.caption(f"• {f}")
                        if len(t["files"]) > 10:
                            st.caption(f"... 还有 {len(t['files'])-10} 个文件")
            with col3:
                st.caption(f"类型: {type_label}")
                st.caption(f"创建: {t.get('created_at', '')[:16]}")
        
        # 如果没有运行中的任务，显示处理按钮
        if not is_indexing_running():
            if st.button("▶️ 开始处理队列", type="primary", key="main_process_queue"):
                result = process_queue()
                if result == "started":
                    st.success("✅ 开始处理队列任务！")
                    st.rerun()

    # 已完成任务处理
    if completed_tasks:
        st.markdown("#### ✅ 已完成任务")
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("✅ 自检已完成任务", key="verify_completed_tasks"):
                ok, reason = verify_latest_output()
                if not ok:
                    queue = load_queue()
                    for t in queue["tasks"]:
                        if t["status"] == "completed":
                            t["status"] = "failed"
                            t["error"] = reason
                            t["finished_at"] = datetime.now().isoformat()
                    save_queue(queue)
                    st.error(f"自检失败: {reason}")
                else:
                    st.success("自检通过：输出有效")
                st.rerun()
        with col_b:
            if st.button("🗑️ 清除已完成任务", key="clear_completed_tasks"):
                clear_completed_tasks()
                st.success("已清除完成任务记录")
                st.rerun()
    
    # 没有任何任务
    if not running_tasks and not pending_tasks and not is_indexing_running():
        st.info("📭 当前没有任务在队列中")

    # 失败任务
    if failed_tasks:
        st.markdown("#### ❌ 失败任务")
        for t in failed_tasks[-5:]:
            source = t.get("source_display") or Path(t.get("source_path", "")).name or f"{t.get('file_count', 0)} 个文件"
            st.error(f"**{t['name']}** - {source}")
            st.caption(f"开始: {t.get('started_at', '')[:16]} 结束: {t.get('finished_at', '')[:16]}")


elif page == "📁 文档管理":
    st.header("文档管理")
    
    tab1, tab2, tab3, tab4 = st.tabs(["📄 文档列表", "📂 从目录导入", "📤 上传文件", "🗑️ 管理文档"])
    
    with tab1:
        stats_df = get_file_stats()
        if not stats_df.empty:
            st.dataframe(stats_df, use_container_width=True)
            
            selected_file = st.selectbox("选择文档查看内容", stats_df["文件名"].tolist())
            if selected_file:
                file_path = INPUT_DIR / selected_file
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                st.text_area("文档内容预览", content[:5000] + ("..." if len(content) > 5000 else ""), height=300)
        else:
            st.info("暂无文档")
    
    with tab2:
        st.subheader("📂 从本地目录导入")
        
        # 初始化 session state
        if 'browse_path' not in st.session_state:
            st.session_state['browse_path'] = str(Path.home())
        if 'selected_files' not in st.session_state:
            st.session_state['selected_files'] = []
        
        # ===== 原生文件/文件夹选择 =====
        st.markdown("### 📁 选择文件或文件夹")
        
        # 使用原生对话框选择
        col_folder, col_file, col_info = st.columns([1, 1, 2])
        
        with col_folder:
            if st.button("🗂️ 选择文件夹", type="primary", use_container_width=True):
                # 使用 AppleScript 打开原生文件夹选择对话框
                applescript = '''
tell application "System Events"
    activate
    set folderPath to POSIX path of (choose folder with prompt "选择要导入的文件夹")
    return folderPath
end tell
'''
                try:
                    result = subprocess.run(
                        ['osascript', '-e', applescript],
                        capture_output=True, text=True, timeout=120
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        selected_path = result.stdout.strip()
                        st.session_state['browse_path'] = selected_path
                        st.session_state['selected_files'] = []  # 清空文件选择
                        st.success(f"✅ 已选择文件夹: {selected_path}")
                        st.rerun()
                    elif result.returncode == 1 and "(-128)" in result.stderr:
                        st.info("已取消选择")
                    else:
                        st.warning("未选择文件夹或已取消")
                except subprocess.TimeoutExpired:
                    st.error("选择超时，请重试")
                except Exception as e:
                    st.error(f"打开选择器失败: {e}")
        
        with col_file:
            if st.button("📄 选择文件", type="secondary", use_container_width=True):
                # 使用 AppleScript 打开原生文件选择对话框（支持多选）
                applescript = '''
tell application "System Events"
    activate
    set fileList to choose file with prompt "选择要导入的文件（可多选）" with multiple selections allowed
    set output to ""
    repeat with f in fileList
        set output to output & POSIX path of f & linefeed
    end repeat
    return output
end tell
'''
                try:
                    result = subprocess.run(
                        ['osascript', '-e', applescript],
                        capture_output=True, text=True, timeout=120
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        files = [f.strip() for f in result.stdout.strip().split('\n') if f.strip()]
                        st.session_state['selected_files'] = files
                        st.session_state['browse_path'] = str(Path(files[0]).parent) if files else st.session_state['browse_path']
                        st.success(f"✅ 已选择 {len(files)} 个文件")
                        st.rerun()
                    elif result.returncode == 1 and "(-128)" in result.stderr:
                        st.info("已取消选择")
                    else:
                        st.warning("未选择文件或已取消")
                except subprocess.TimeoutExpired:
                    st.error("选择超时，请重试")
                except Exception as e:
                    st.error(f"打开选择器失败: {e}")
        
        with col_info:
            if st.session_state.get('selected_files'):
                st.success(f"📄 已选择 **{len(st.session_state['selected_files'])}** 个文件")
            else:
                st.info(f"📂 当前目录: **{st.session_state['browse_path']}**")
        
        # 显示已选择的文件
        if st.session_state.get('selected_files'):
            with st.expander(f"📋 已选择的文件 ({len(st.session_state['selected_files'])} 个)", expanded=True):
                for f in st.session_state['selected_files']:
                    st.caption(f"• {Path(f).name}")
                if st.button("❌ 清除文件选择"):
                    st.session_state['selected_files'] = []
                    st.rerun()
        
        st.divider()
        
        # 快捷位置
        st.markdown("**快捷位置：**")
        quick_cols = st.columns(6)
        quick_paths = [
            ("🏠 主目录", str(Path.home())),
            ("📄 文稿", str(Path.home() / "Documents")),
            ("⬇️ 下载", str(Path.home() / "Downloads")),
            ("🖥️ 桌面", str(Path.home() / "Desktop")),
            ("💼 项目", str(WORKSPACE)),
            ("💾 根目录", "/"),
        ]
        for i, (label, path) in enumerate(quick_paths):
            with quick_cols[i]:
                if st.button(label, key=f"qk_{i}", use_container_width=True):
                    if os.path.isdir(path):
                        st.session_state['browse_path'] = path
                        st.session_state['selected_files'] = []
                        st.rerun()
        
        st.divider()
        
        # 当前路径输入框
        col_input, col_go, col_finder = st.columns([4, 1, 1])
        with col_input:
            new_path = st.text_input(
                "📍 当前路径",
                value=st.session_state['browse_path'],
                label_visibility="collapsed",
                placeholder="输入路径后按回车"
            )
        with col_go:
            if st.button("前往", use_container_width=True):
                if os.path.isdir(new_path):
                    st.session_state['browse_path'] = new_path
                    st.rerun()
                else:
                    st.error("路径无效")
        with col_finder:
            if st.button("📂 访达", use_container_width=True, type="primary"):
                # 在访达中打开当前目录
                subprocess.run(["open", st.session_state['browse_path']])
                st.toast(f"已在访达中打开: {st.session_state['browse_path']}")
        
        # 如果用户在输入框中改变了路径
        if new_path != st.session_state['browse_path'] and os.path.isdir(new_path):
            st.session_state['browse_path'] = new_path
        
        current_path = Path(st.session_state['browse_path'])
        
        # 路径导航（面包屑）+ 在访达打开链接
        col_bread, col_open = st.columns([5, 1])
        with col_bread:
            parts = current_path.parts
            breadcrumb_cols = st.columns(min(len(parts), 8))
            for i, part in enumerate(parts[:8]):
                with breadcrumb_cols[i]:
                    path_to = Path(*parts[:i+1])
                    if st.button(part or "/", key=f"bread_{i}", use_container_width=True):
                        st.session_state['browse_path'] = str(path_to)
                        st.rerun()
        
        # 上级目录按钮
        if current_path.parent != current_path:
            if st.button("⬆️ 返回上级目录"):
                st.session_state['browse_path'] = str(current_path.parent)
                st.rerun()
        
        # 显示当前目录内容（仅当没有直接选择文件时）
        if not st.session_state.get('selected_files'):
            st.markdown(f"**当前目录：** `{current_path}`")
            
            try:
                items = sorted(current_path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
                
                # 分离文件夹和文件
                folders = [f for f in items if f.is_dir() and not f.name.startswith('.')]
                files_in_dir = [f for f in items if f.is_file() and f.suffix.lower() in ['.txt', '.pdf', '.docx', '.doc', '.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp']]
                
                # 显示文件夹
                if folders:
                    st.markdown("**📂 子文件夹：** *(点击进入)*")
                    folder_cols = st.columns(4)
                    for i, folder in enumerate(folders[:20]):
                        with folder_cols[i % 4]:
                            if st.button(f"📂 {folder.name}", key=f"folder_{i}", use_container_width=True):
                                st.session_state['browse_path'] = str(folder)
                                st.rerun()
                    if len(folders) > 20:
                        st.caption(f"... 还有 {len(folders) - 20} 个文件夹")
                
                # 显示当前目录的文档文件
                if files_in_dir:
                    st.markdown(f"**📄 当前目录文档：** {len(files_in_dir)} 个")
                    for f in files_in_dir[:10]:
                        st.caption(f"  • {f.name} ({f.stat().st_size/1024:.1f} KB)")
                    if len(files_in_dir) > 10:
                        st.caption(f"  ... 还有 {len(files_in_dir) - 10} 个文件")
                
                if not folders and not files_in_dir:
                    st.info("此目录为空或没有支持的文档文件")
                    
            except PermissionError:
                st.error("❌ 没有权限访问此目录")
            except Exception as e:
                st.error(f"❌ 无法读取目录: {e}")
        
        st.divider()
        
        # 确认选择此目录或文件
        st.markdown("### ✅ 确认导入设置")
        
        # 如果有直接选择的文件，直接导入这些文件
        if st.session_state.get('selected_files'):
            st.success(f"**已选择 {len(st.session_state['selected_files'])} 个文件，可直接导入**")
            
            if st.button(f"📥 导入选中的 {len(st.session_state['selected_files'])} 个文件", type="primary"):
                INPUT_DIR.mkdir(parents=True, exist_ok=True)
                
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                success_count = 0
                files_to_import = [Path(f) for f in st.session_state['selected_files']]
                
                for i, file_path in enumerate(files_to_import):
                    status_text.text(f"正在处理: {file_path.name}")
                    try:
                        result = convert_file_to_txt(file_path, INPUT_DIR)
                        if result:
                            success_count += 1
                    except Exception as e:
                        st.warning(f"⚠️ 处理 {file_path.name} 失败: {e}")
                    
                    progress_bar.progress((i + 1) / len(files_to_import))
                
                status_text.text("")
                st.success(f"✅ 成功导入 {success_count} 个文件到知识库")
                st.session_state['selected_files'] = []
                st.session_state['dir_import_success'] = success_count
                st.rerun()
        
        # 显示导入成功后的"生成知识库"按钮
        if st.session_state.get('dir_import_success', 0) > 0:
            st.divider()
            st.success(f"🎉 已成功导入 {st.session_state['dir_import_success']} 个文件！")
            st.info("💡 **下一步：** 点击下方按钮生成/更新知识图谱索引")
            
            col1, col2 = st.columns(2)
            with col1:
                btn_disabled = is_indexing_running()
                btn_text = "🚀 立即生成知识库" if not btn_disabled else f"⏳ 正在索引中..."
                if st.button(btn_text, type="primary", use_container_width=True, key="gen_kb_dir1", disabled=btn_disabled):
                    st.session_state['dir_import_success'] = 0
                    # 获取当前已导入的文档
                    docs = [f.name for f in INPUT_DIR.glob("*.txt")] if INPUT_DIR.exists() else []
                    source_dir = st.session_state.get('browse_path', '')
                    task_id = add_to_queue("生成知识库", docs, source_path=source_dir)
                    if task_id:
                        process_queue()  # 尝试立即处理
                        st.success(f"✅ 任务已加入队列 (ID: {task_id})")
                        st.info("📊 请到「📊 索引管理」页面查看进度")
                    else:
                        st.error("❌ 加入队列失败")
            with col2:
                if st.button("📄 继续导入文件", use_container_width=True, key="continue_import1"):
                    st.session_state['dir_import_success'] = 0
                    st.rerun()
        elif not st.session_state.get('selected_files'):
            # 从目录导入
            st.info(f"**已选择目录：** `{st.session_state['browse_path']}`")
            
            col1, col2 = st.columns([1, 3])
            with col1:
                scan_subdirs = st.checkbox("包含子目录", value=True)
            with col2:
                file_types = st.multiselect(
                    "文件类型",
                    [".txt", ".pdf", ".docx", ".doc", ".jpg", ".jpeg", ".png"],
                    default=[".txt", ".pdf", ".docx", ".jpg", ".png"]
                )
            
            dir_path = st.session_state['browse_path']
            
            if st.button("🔍 扫描目录", type="primary"):
                if os.path.isdir(dir_path):
                    all_files = scan_directory(dir_path, file_types)
                    # 使用文件去重功能
                    new_files, duplicate_files = filter_duplicate_files(all_files)
                    
                    st.session_state['scanned_files'] = new_files
                    st.session_state['duplicate_files'] = duplicate_files
                    
                    if new_files:
                        st.success(f"✅ 找到 {len(new_files)} 个新文件")
                    if duplicate_files:
                        st.warning(f"⚠️ 已过滤 {len(duplicate_files)} 个重复文件（已在知识库中）")
                    if not new_files and not duplicate_files:
                        st.info("📭 目录中没有找到符合条件的文件")
                    elif not new_files:
                        st.info("📭 所有文件都已在知识库中")
                else:
                    st.error("❌ 目录不存在，请检查路径")
        
        # 显示重复文件（可展开查看）
        if st.session_state.get('duplicate_files'):
            with st.expander(f"🔄 已过滤的重复文件 ({len(st.session_state['duplicate_files'])} 个)", expanded=False):
                for f in st.session_state['duplicate_files'][:20]:
                    st.caption(f"• {f.name}")
                if len(st.session_state['duplicate_files']) > 20:
                    st.caption(f"... 还有 {len(st.session_state['duplicate_files'])-20} 个")
        
        # 显示扫描结果
        if 'scanned_files' in st.session_state and st.session_state['scanned_files']:
            files = st.session_state['scanned_files']
            
            st.write("**扫描到的文件：**")
            file_data = []
            for f in files:
                file_data.append({
                    "选择": True,
                    "文件名": f.name,
                    "路径": str(f.parent),
                    "大小": f"{f.stat().st_size/1024:.1f} KB",
                    "类型": f.suffix
                })
            
            df = pd.DataFrame(file_data)
            
            edited_df = st.data_editor(
                df,
                column_config={
                    "选择": st.column_config.CheckboxColumn("选择", default=True)
                },
                disabled=["文件名", "路径", "大小", "类型"],
                hide_index=True,
                use_container_width=True
            )
            
            selected_files = [files[i] for i, row in edited_df.iterrows() if row["选择"]]
            
            # 两个按钮：仅导入 / 导入并生成知识库
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                import_only = st.button(f"📥 导入选中的 {len(selected_files)} 个文件", type="secondary", key="import_scanned", use_container_width=True)
            with col_btn2:
                import_and_build = st.button(f"🚀 导入并生成知识库", type="primary", key="import_and_build", use_container_width=True)
            
            if import_only or import_and_build:
                INPUT_DIR.mkdir(parents=True, exist_ok=True)
                
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                success_count = 0
                for i, file_path in enumerate(selected_files):
                    status_text.text(f"正在处理: {file_path.name}")
                    try:
                        result = convert_file_to_txt(file_path, INPUT_DIR)
                        if result:
                            success_count += 1
                    except Exception as e:
                        st.warning(f"⚠️ 处理 {file_path.name} 失败: {e}")
                    
                    progress_bar.progress((i + 1) / len(selected_files))
                
                status_text.text("")
                st.success(f"✅ 成功导入 {success_count} 个文件到知识库")
                st.session_state['scanned_files'] = []
                
                # 如果选择了"导入并生成知识库"，将任务加入队列
                if import_and_build:
                    docs = [f.name for f in INPUT_DIR.glob("*.txt")] if INPUT_DIR.exists() else []
                    source_dir = st.session_state.get('browse_path', '')
                    task_id = add_to_queue("导入并生成知识库", docs, source_path=source_dir)
                    if task_id:
                        process_queue()  # 尝试立即处理
                        if is_indexing_running():
                            st.info(f"📋 已有索引任务在运行，新任务已排队 (ID: {task_id})")
                        else:
                            st.success("🚀 知识库索引已在后台启动！")
                        st.info("📊 请到「📊 索引管理」页面查看进度")
                else:
                    st.session_state['scan_import_success'] = success_count
                st.rerun()
        
        # 扫描导入成功后显示"生成知识库"按钮（仅导入时显示）
        if st.session_state.get('scan_import_success', 0) > 0:
            st.divider()
            st.success(f"🎉 已成功导入 {st.session_state['scan_import_success']} 个文件！")
            st.info("💡 **下一步：** 点击下方按钮生成/更新知识图谱索引")
            
            col1, col2 = st.columns(2)
            with col1:
                btn_disabled2 = is_indexing_running()
                btn_text2 = "🚀 立即生成知识库" if not btn_disabled2 else f"⏳ 正在索引中..."
                if st.button(btn_text2, type="primary", use_container_width=True, key="gen_kb_scan", disabled=btn_disabled2):
                    st.session_state['scan_import_success'] = 0
                    docs = [f.name for f in INPUT_DIR.glob("*.txt")] if INPUT_DIR.exists() else []
                    source_dir = st.session_state.get('browse_path', '')
                    task_id = add_to_queue("生成知识库", docs, source_path=source_dir)
                    if task_id:
                        process_queue()  # 尝试立即处理
                        st.success(f"✅ 任务已加入队列 (ID: {task_id})")
                        st.info("📊 请到「📊 索引管理」页面查看进度")
                    else:
                        st.error("❌ 加入队列失败")
            with col2:
                if st.button("📄 继续导入文件", use_container_width=True, key="continue_import_scan"):
                    st.session_state['scan_import_success'] = 0
                    st.rerun()
    
    with tab3:
        st.subheader("📤 上传文件")
        
        uploaded_files = st.file_uploader(
            "选择文件上传",
            type=["txt", "pdf", "docx", "doc", "jpg", "jpeg", "png", "bmp", "tiff", "tif", "webp"],
            accept_multiple_files=True,
            help="支持 TXT、PDF、DOCX、图片(JPG/PNG)格式，可多选"
        )
        
        if uploaded_files:
            st.write(f"已选择 {len(uploaded_files)} 个文件:")
            for uf in uploaded_files:
                st.write(f"  - {uf.name} ({uf.size/1024:.1f} KB)")
            
            if st.button("📥 添加到知识库", type="primary"):
                INPUT_DIR.mkdir(parents=True, exist_ok=True)
                
                success_count = 0
                for uploaded_file in uploaded_files:
                    temp_path = WORKSPACE / uploaded_file.name
                    with open(temp_path, 'wb') as f:
                        f.write(uploaded_file.read())
                    
                    try:
                        result = convert_file_to_txt(temp_path, INPUT_DIR)
                        if result:
                            st.success(f"✅ 已添加: {result.name}")
                            success_count += 1
                        
                        if temp_path.exists() and temp_path.suffix.lower() != '.txt':
                            temp_path.unlink()
                    except Exception as e:
                        st.error(f"❌ 处理 {uploaded_file.name} 失败: {e}")
                
                if success_count > 0:
                    st.session_state['files_just_added'] = success_count
                st.rerun()
        
        # 显示"生成知识库"提示和按钮
        if st.session_state.get('files_just_added', 0) > 0:
            st.divider()
            st.success(f"🎉 已成功添加 {st.session_state['files_just_added']} 个文件到知识库！")
            st.info("💡 **下一步：** 点击下方按钮生成/更新知识图谱索引")
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🚀 立即生成知识库", type="primary", use_container_width=True):
                    st.session_state['files_just_added'] = 0
                    # 启动索引
                    run_script = WORKSPACE / "run_graphrag.py"
                    if run_script.exists():
                        cmd = f"cd {WORKSPACE} && {VENV_PYTHON} run_graphrag.py > /dev/null 2>&1 &"
                    else:
                        cmd = f"cd {RAGTEST_DIR} && {VENV_PYTHON} -m graphrag index --root . > /dev/null 2>&1 &"
                    subprocess.Popen(cmd, shell=True)
                    st.success("✅ 知识库索引已在后台启动！")
                    st.info("📊 请到「📊 索引管理」页面查看进度")
            with col2:
                if st.button("📄 继续添加文件", use_container_width=True):
                    st.session_state['files_just_added'] = 0
                    st.rerun()
        
        # 显示现有文件数量
        existing_files = list(INPUT_DIR.glob("*.txt")) if INPUT_DIR.exists() else []
        if existing_files:
            st.divider()
            st.caption(f"📁 当前知识库已有 {len(existing_files)} 个文档")
            if st.button("🔄 重新生成知识库索引"):
                run_script = WORKSPACE / "run_graphrag.py"
                if run_script.exists():
                    cmd = f"cd {WORKSPACE} && {VENV_PYTHON} run_graphrag.py > /dev/null 2>&1 &"
                else:
                    cmd = f"cd {RAGTEST_DIR} && {VENV_PYTHON} -m graphrag index --root . > /dev/null 2>&1 &"
                subprocess.Popen(cmd, shell=True)
                st.success("✅ 知识库索引已在后台启动！请到「📊 索引管理」页面查看进度")
    
    with tab4:
        st.subheader("🗑️ 管理文档")
        
        stats_df = get_file_stats()
        if not stats_df.empty:
            files_to_delete = st.multiselect(
                "选择要删除的文档",
                stats_df["文件名"].tolist()
            )
            
            col1, col2 = st.columns(2)
            with col1:
                if files_to_delete and st.button("🗑️ 删除选中文档", type="primary"):
                    for fname in files_to_delete:
                        file_path = INPUT_DIR / fname
                        if file_path.exists():
                            file_path.unlink()
                            st.success(f"已删除: {fname}")
                    st.rerun()
            
            with col2:
                confirm_clear = st.checkbox("确认清空所有文档？")
                if confirm_clear and st.button("🗑️ 清空所有文档"):
                    for f in INPUT_DIR.glob("*"):
                        if f.is_file():
                            f.unlink()
                    st.success("已清空所有文档")
                    st.rerun()
        else:
            st.info("暂无文档")


elif page == "🤖 模型配置":
    st.header("大模型配置")
    
    settings = load_settings()
    env = load_env()
    
    tab1, tab2, tab3 = st.tabs(["🧠 LLM 配置", "📊 嵌入模型", "🔑 API 密钥"])
    
    with tab1:
        st.subheader("语言模型 (LLM) 配置")
        
        llm_provider = st.selectbox(
            "选择 LLM 提供商",
            list(LLM_PROVIDERS.keys()),
            index=0
        )
        
        provider_config = LLM_PROVIDERS[llm_provider]
        
        api_base = st.text_input(
            "API 地址",
            value=provider_config["api_base"],
            help="LLM API 的基础地址"
        )
        
        col1, col2 = st.columns(2)
        with col1:
            model = st.selectbox(
                "选择模型",
                provider_config["models"],
                index=provider_config["models"].index(provider_config["default_model"]) if provider_config["default_model"] in provider_config["models"] else 0
            )
        with col2:
            custom_model = st.text_input("或输入自定义模型名", value="")
        
        final_model = custom_model if custom_model else model
        
        with st.expander("🔧 高级参数"):
            col1, col2 = st.columns(2)
            with col1:
                max_tokens = st.number_input("max_tokens", value=4000, min_value=100, max_value=32000)
                temperature = st.slider("temperature", 0.0, 2.0, 0.0, 0.1)
            with col2:
                concurrent_requests = st.number_input("并发请求数", value=10, min_value=1, max_value=50)
                requests_per_minute = st.number_input("每分钟请求数", value=60, min_value=1, max_value=1000)
    
    with tab2:
        st.subheader("嵌入模型配置")
        
        embed_provider = st.selectbox(
            "选择嵌入模型提供商",
            list(EMBEDDING_PROVIDERS.keys()),
            index=0
        )
        
        embed_config = EMBEDDING_PROVIDERS[embed_provider]
        
        embed_api_base = st.text_input(
            "嵌入 API 地址",
            value=embed_config["api_base"],
            key="embed_api_base"
        )
        
        embed_model = st.text_input(
            "嵌入模型名称",
            value=embed_config["model"]
        )
        
        st.divider()
        
        st.subheader("📋 当前嵌入配置")
        current_embed = settings.get('embeddings', {}).get('llm', {})
        st.json({
            "model": current_embed.get('model', '未配置'),
            "api_base": current_embed.get('api_base', '未配置')
        })
    
    with tab3:
        st.subheader("🔑 API 密钥管理")
        
        st.warning("⚠️ API 密钥将保存在本地 .env 文件中，请妥善保管")
        
        current_llm_key = env.get('GRAPHRAG_API_KEY', '')
        llm_api_key = st.text_input(
            "LLM API 密钥",
            value=current_llm_key,
            type="password",
            help="用于 LLM 调用的 API 密钥"
        )
        
        use_different_embed_key = st.checkbox("嵌入模型使用不同的 API 密钥")
        if use_different_embed_key:
            current_embed_key = env.get('EMBEDDING_API_KEY', '')
            embed_api_key = st.text_input(
                "嵌入模型 API 密钥",
                value=current_embed_key,
                type="password"
            )
        else:
            embed_api_key = llm_api_key
    
    st.divider()
    
    if st.button("💾 保存所有配置", type="primary"):
        settings['llm'] = {
            'type': 'openai_chat',
            'model': f"openai/{final_model}",
            'api_base': api_base,
            'api_key': '${GRAPHRAG_API_KEY}',
            'max_tokens': max_tokens,
            'temperature': temperature,
            'concurrent_requests': concurrent_requests,
            'requests_per_minute': requests_per_minute
        }
        
        settings['embeddings'] = {
            'llm': {
                'type': 'openai_embedding',
                'model': f"openai/{embed_model}",
                'api_base': embed_api_base,
                'api_key': '${EMBEDDING_API_KEY}' if use_different_embed_key else '${GRAPHRAG_API_KEY}'
            }
        }
        
        save_settings(settings)
        
        env['GRAPHRAG_API_KEY'] = llm_api_key
        if use_different_embed_key:
            env['EMBEDDING_API_KEY'] = embed_api_key
        
        save_env(env)
        
        st.success("✅ 配置已保存！")
        st.info("💡 如果修改了模型配置，建议重新构建索引")


elif page == "🔍 知识图谱":
    st.header("知识图谱可视化")
    
    entities, relationships = load_knowledge_graph()
    
    if entities is not None and relationships is not None:
        col1, col2 = st.columns(2)
        
        with col1:
            st.metric("实体总数", f"{len(entities):,}")
        with col2:
            st.metric("关系总数", f"{len(relationships):,}")
        
        st.divider()
        
        if 'type' in entities.columns:
            st.subheader("📊 实体类型分布")
            type_counts = entities['type'].value_counts().head(15)
            fig = px.bar(
                x=type_counts.index, 
                y=type_counts.values,
                labels={'x': '实体类型', 'y': '数量'},
                title="实体类型分布（前15）"
            )
            st.plotly_chart(fig, use_container_width=True)
        
        st.subheader("📋 实体列表")
        display_cols = [c for c in ['title', 'type', 'description'] if c in entities.columns]
        if display_cols:
            st.dataframe(entities[display_cols].head(100), use_container_width=True)
        
        st.subheader("🔗 关系列表")
        display_cols = [c for c in ['source', 'target', 'description'] if c in relationships.columns]
        if display_cols:
            st.dataframe(relationships[display_cols].head(100), use_container_width=True)
        
        st.subheader("🕸️ 知识网络图")
        sample_size = st.slider("显示节点数", 10, 100, 30)
        
        if len(entities) > 0 and len(relationships) > 0:
            import networkx as nx
            
            sample_entities = entities.head(sample_size)
            entity_titles = set(sample_entities['title'].tolist()) if 'title' in sample_entities.columns else set()
            
            if 'source' in relationships.columns and 'target' in relationships.columns:
                sample_rels = relationships[
                    (relationships['source'].isin(entity_titles)) | 
                    (relationships['target'].isin(entity_titles))
                ].head(sample_size * 2)
                
                G = nx.Graph()
                
                for _, row in sample_entities.iterrows():
                    if 'title' in row:
                        G.add_node(row['title'])
                
                for _, row in sample_rels.iterrows():
                    if row['source'] in G.nodes and row['target'] in G.nodes:
                        G.add_edge(row['source'], row['target'])
                
                if len(G.nodes) > 0:
                    pos = nx.spring_layout(G, k=2, iterations=50)
                    
                    edge_x, edge_y = [], []
                    for edge in G.edges():
                        x0, y0 = pos[edge[0]]
                        x1, y1 = pos[edge[1]]
                        edge_x.extend([x0, x1, None])
                        edge_y.extend([y0, y1, None])
                    
                    node_x = [pos[node][0] for node in G.nodes()]
                    node_y = [pos[node][1] for node in G.nodes()]
                    node_text = list(G.nodes())
                    
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode='lines', 
                                            line=dict(width=0.5, color='#888'), hoverinfo='none'))
                    fig.add_trace(go.Scatter(x=node_x, y=node_y, mode='markers+text',
                                            marker=dict(size=10, color='#1f77b4'),
                                            text=node_text, textposition="top center",
                                            hoverinfo='text'))
                    fig.update_layout(showlegend=False, height=600,
                                     xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                                     yaxis=dict(showgrid=False, zeroline=False, showticklabels=False))
                    st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("🔄 知识图谱尚未构建完成，请等待索引完成后查看")
        
        if st.button("🔄 刷新状态"):
            st.rerun()


elif page == "📈 索引状态":
    st.header("索引状态监控")
    
    progress_info = get_index_progress()
    if progress_info["progress"] is not None:
        st.progress(progress_info["progress"])
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("阶段", progress_info["stage"] or "未知")
        with col2:
            st.metric("完成百分比", f"{progress_info['progress']*100:.1f}%")
        with col3:
            if progress_info["current"] is not None and progress_info["total"] is not None:
                st.metric("向量进度", f"{progress_info['current']}/{progress_info['total']}")
            else:
                st.metric("向量进度", "等待中")
    else:
        st.info("索引尚未开始或已完成")
    
    st.subheader("📋 索引日志")
    log_file = LOGS_DIR / "indexing-engine.log"
    
    if log_file.exists():
        with open(log_file, 'r') as f:
            lines = f.readlines()
        
        num_lines = st.slider("显示行数", 10, 100, 30)
        log_content = ''.join(lines[-num_lines:])
        st.code(log_content, language="text")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("🔄 刷新日志"):
                st.rerun()
        with col2:
            # 检查是否有错误
            errors = [l for l in lines if 'error' in l.lower() or 'exception' in l.lower()]
            if errors:
                st.warning(f"⚠️ 发现 {len(errors)} 条错误日志")
    else:
        st.warning("日志文件不存在")
    
    st.divider()
    
    st.subheader("⚙️ 索引控制")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("▶️ 启动索引", type="primary"):
            # 使用 run_graphrag.py 启动（带 patch）
            run_script = WORKSPACE / "run_graphrag.py"
            if run_script.exists():
                cmd = f"cd {WORKSPACE} && {VENV_PYTHON} run_graphrag.py > /dev/null 2>&1 &"
            else:
                cmd = f"cd {RAGTEST_DIR} && {VENV_PYTHON} -m graphrag index --root . > /dev/null 2>&1 &"
            subprocess.Popen(cmd, shell=True)
            st.success("✅ 索引已在后台启动，请刷新查看进度")
    
    with col2:
        if st.button("⏹️ 停止索引"):
            subprocess.run("pkill -f 'graphrag index'", shell=True)
            st.warning("⚠️ 已发送停止信号")
    
    with col3:
        confirm_rebuild = st.checkbox("确认重建？")
        if confirm_rebuild and st.button("🔄 重建索引"):
            if OUTPUT_DIR.exists():
                shutil.rmtree(OUTPUT_DIR)
            if LOGS_DIR.exists():
                shutil.rmtree(LOGS_DIR)
            st.success("✅ 已清除索引数据，请点击「启动索引」重新构建")


elif page == "🔎 知识查询":
    st.header("知识库查询")
    
    # 导入混合搜索模块
    try:
        from hybrid_search import HybridSearch, get_search_engine
        has_hybrid = True
    except ImportError:
        has_hybrid = False
    
    # 检查索引状态
    entities, relationships = load_knowledge_graph()
    community_reports_file = OUTPUT_DIR / "community_reports.parquet"
    has_graphrag = community_reports_file.exists()
    
    # 状态显示
    col_s1, col_s2, col_s3 = st.columns(3)
    with col_s1:
        if has_hybrid:
            st.success("✅ FTS5 快速检索")
        else:
            st.warning("⚠️ FTS5 未启用")
    with col_s2:
        if entities is not None:
            st.success(f"✅ 知识图谱 ({len(entities)} 实体)")
        else:
            st.warning("⚠️ 知识图谱未构建")
    with col_s3:
        if has_graphrag:
            st.success("✅ GraphRAG 完整索引")
        else:
            st.info("⏳ GraphRAG 构建中")
    
    st.divider()
    
    # 查询输入
    query = st.text_input(
        "输入查询问题", 
        placeholder="例如：投标人需要提供哪些资质证明？",
        key="query_text_input"
    )
    
    # 搜索模式选择
    col_m1, col_m2 = st.columns([2, 3])
    with col_m1:
        search_mode = st.radio(
            "搜索模式",
            ["🤖 智能选择", "⚡ 快速搜索", "🧠 深度分析", "🔄 混合模式"],
            horizontal=False,
            help="智能选择会根据问题自动判断最佳搜索方式"
        )
    with col_m2:
        mode_desc = {
            "🤖 智能选择": "根据问题类型自动选择：简单问题用 FTS5（毫秒级），复杂问题用 GraphRAG（秒级）",
            "⚡ 快速搜索": "使用 FTS5 全文检索，关键词匹配，速度极快（< 100ms）",
            "🧠 深度分析": "使用 GraphRAG 知识图谱，适合汇总、推理、关系分析等复杂问题",
            "🔄 混合模式": "同时执行两种搜索，对比结果"
        }
        st.info(mode_desc.get(search_mode, ""))
    
    # 查询类型预判断
    if query and has_hybrid:
        engine = get_search_engine()
        predicted_type = engine.classify_query(query)
        type_labels = {'simple': '⚡ 简单查询', 'complex': '🧠 复杂查询', 'hybrid': '🔄 混合查询'}
        if search_mode == "🤖 智能选择":
            st.caption(f"预判断类型: {type_labels.get(predicted_type, predicted_type)}")
    
    # 执行查询
    if st.button("🔍 开始查询", type="primary", disabled=not query):
        
        # 确定搜索模式
        mode_map = {
            "🤖 智能选择": "auto",
            "⚡ 快速搜索": "fts5",
            "🧠 深度分析": "graphrag",
            "🔄 混合模式": "both"
        }
        actual_mode = mode_map.get(search_mode, "auto")
        
        results_container = st.container()
        
        with results_container:
            # FTS5 快速搜索
            if actual_mode in ['auto', 'fts5', 'both'] and has_hybrid:
                with st.spinner("⚡ FTS5 快速检索中..."):
                    import time
                    start = time.time()
                    engine = get_search_engine()
                    fts_results = engine.fts_search(query, limit=5)
                    fts_time = (time.time() - start) * 1000
                
                st.subheader(f"⚡ 快速搜索结果 ({fts_time:.1f}ms)")
                if fts_results:
                    for i, r in enumerate(fts_results, 1):
                        with st.expander(f"📄 {r['filename']}", expanded=(i==1)):
                            st.markdown(r['snippet'].replace('【', '**【').replace('】', '】**'))
                else:
                    st.info("未找到匹配结果")
                
                # 智能模式下，如果 FTS5 结果好，可能不需要 GraphRAG
                if actual_mode == 'auto' and fts_results:
                    engine = get_search_engine()
                    query_type = engine.classify_query(query)
                    if query_type == 'simple':
                        st.success("✅ 已使用快速搜索返回结果")
                        actual_mode = 'done'
            
            # GraphRAG 深度分析
            if actual_mode in ['auto', 'graphrag', 'both'] and actual_mode != 'done':
                if has_graphrag:
                    st.divider()
                    with st.spinner("🧠 GraphRAG 深度分析中（可能需要 10-30 秒）..."):
                        import time
                        start = time.time()
                        
                        # 选择 local 或 global
                        method = 'local'
                        safe_query = query.replace('"', '\\"').replace("'", "\\'")
                        cmd = f'cd {RAGTEST_DIR} && {VENV_PYTHON} -m graphrag query --root . --method {method} --query "{safe_query}" 2>&1'
                        
                        try:
                            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
                            graphrag_time = time.time() - start
                            
                            st.subheader(f"🧠 深度分析结果 ({graphrag_time:.1f}s)")
                            if result.returncode == 0 and result.stdout.strip():
                                # 清理输出
                                output = result.stdout
                                # 移除一些调试信息
                                lines = [l for l in output.split('\n') if not l.startswith('INFO:') and not l.startswith('WARNING:')]
                                st.markdown('\n'.join(lines))
                            else:
                                st.warning("GraphRAG 查询无结果")
                                if result.stderr:
                                    with st.expander("查看详情"):
                                        st.code(result.stderr)
                        except subprocess.TimeoutExpired:
                            st.warning("⏰ GraphRAG 查询超时")
                        except Exception as e:
                            st.error(f"查询错误: {e}")
                else:
                    st.info("💡 GraphRAG 索引尚未完成，暂时只能使用快速搜索")
    
    st.divider()
    
    # 查询示例
    st.subheader("💡 查询示例")
    col_e1, col_e2 = st.columns(2)
    with col_e1:
        st.markdown("**⚡ 适合快速搜索：**")
        examples_simple = ["资质证明", "投标担保函", "开标一览表", "工程造价"]
        for ex in examples_simple:
            if st.button(ex, key=f"ex_simple_{ex}"):
                st.session_state['query_text_input'] = ex
                st.rerun()
    with col_e2:
        st.markdown("**🧠 适合深度分析：**")
        examples_complex = [
            "投标人需要提供哪些资质？",
            "汇总所有评分标准",
            "招标人和投标人的权利义务",
        ]
        for ex in examples_complex:
            if st.button(ex, key=f"ex_complex_{ex}"):
                st.session_state['query_text_input'] = ex
                st.rerun()
    



elif page == "⚙️ 高级设置":
    st.header("高级设置")
    
    st.subheader("📁 路径配置")
    st.code(f"""
工作目录: {WORKSPACE}
知识库目录: {RAGTEST_DIR}
输入目录: {INPUT_DIR}
输出目录: {OUTPUT_DIR}
日志目录: {LOGS_DIR}
Python环境: {VENV_PYTHON}
    """)
    
    st.subheader("🔧 完整 GraphRAG 配置")
    if SETTINGS_FILE.exists():
        with open(SETTINGS_FILE, 'r') as f:
            settings_content = f.read()
        
        edited_settings = st.text_area("settings.yaml", settings_content, height=400)
        
        if st.button("💾 保存配置文件"):
            with open(SETTINGS_FILE, 'w') as f:
                f.write(edited_settings)
            st.success("✅ 配置已保存")
    
    st.subheader("🌐 环境变量")
    if ENV_FILE.exists():
        with open(ENV_FILE, 'r') as f:
            env_content = f.read()
        env_display = re.sub(r'(sk-[a-zA-Z0-9]{8})[a-zA-Z0-9]+', r'\1********', env_content)
        st.code(env_display)
    
    st.subheader("🧹 清理操作")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🗑️ 清除所有缓存"):
            cache_dir = RAGTEST_DIR / "cache"
            if cache_dir.exists():
                shutil.rmtree(cache_dir)
                st.success("缓存已清除")
    with col2:
        if st.button("🔄 重置所有配置"):
            confirm = st.checkbox("确认重置？这将删除所有配置！")
            if confirm:
                if SETTINGS_FILE.exists():
                    SETTINGS_FILE.unlink()
                if ENV_FILE.exists():
                    ENV_FILE.unlink()
                st.success("配置已重置")


# 页脚
st.sidebar.divider()
st.sidebar.caption("📚 GraphRAG 知识库管理器 v2.0")
st.sidebar.caption(f"最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M')}")

# 自动刷新
if st.sidebar.checkbox("🔄 自动刷新 (10秒)"):
    import time
    time.sleep(10)
    st.rerun()
