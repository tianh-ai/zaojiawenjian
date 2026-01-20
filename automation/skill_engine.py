#!/usr/bin/env python3
"""
自动化任务编排引擎（Skill Engine）
====================================
实现无人监督的自动化任务执行，包含：
1. 任务定义与依赖管理
2. 步骤 TODO + 验收 TODO
3. 深度验收机制
4. 环境检测与自动修复
5. 错误恢复与重试
6. 完整日志追踪
"""

import json
import os
import subprocess
import sys
import time
import traceback
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

# ========== 配置 ==========
PROJECT_DIR = Path("/Users/tianmac/vscode/造价投标文件生成")
AUTOMATION_DIR = PROJECT_DIR / "automation"
LOGS_DIR = AUTOMATION_DIR / "logs"
STATE_FILE = AUTOMATION_DIR / "skill_state.json"
SKILL_LOG = AUTOMATION_DIR / "skill_engine.log"

# 确保目录存在
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# ========== 枚举类型 ==========

class TaskStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    BLOCKED = "blocked"  # 依赖未满足

class VerifyResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    PARTIAL = "partial"
    SKIP = "skip"

# ========== 数据类 ==========

@dataclass
class TodoItem:
    """待办事项"""
    id: str
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.NOT_STARTED
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3

@dataclass
class VerifyItem:
    """验收项"""
    id: str
    title: str
    description: str = ""
    verify_func: Optional[str] = None  # 验收函数名
    expected: Any = None
    actual: Any = None
    result: VerifyResult = VerifyResult.SKIP
    verified_at: Optional[str] = None
    error: Optional[str] = None

@dataclass
class SkillStep:
    """技能步骤"""
    id: str
    name: str
    description: str = ""
    todos: list = field(default_factory=list)
    verifications: list = field(default_factory=list)
    dependencies: list = field(default_factory=list)  # 依赖的步骤 ID
    status: TaskStatus = TaskStatus.NOT_STARTED
    started_at: Optional[str] = None
    completed_at: Optional[str] = None

@dataclass
class Skill:
    """技能定义"""
    id: str
    name: str
    description: str = ""
    version: str = "1.0"
    steps: list = field(default_factory=list)
    env_checks: list = field(default_factory=list)  # 环境检查项
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    status: TaskStatus = TaskStatus.NOT_STARTED

# ========== 日志系统 ==========

class Logger:
    def __init__(self, log_file: Path = SKILL_LOG):
        self.log_file = log_file
        
    def log(self, msg: str, level: str = "INFO"):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{timestamp}] [{level}] {msg}"
        print(line)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    
    def info(self, msg): self.log(msg, "INFO")
    def warn(self, msg): self.log(msg, "WARN")
    def error(self, msg): self.log(msg, "ERROR")
    def success(self, msg): self.log(f"✅ {msg}", "SUCCESS")
    def step(self, msg): self.log(f"📌 {msg}", "STEP")
    def verify(self, msg): self.log(f"🔍 {msg}", "VERIFY")

logger = Logger()

# ========== 环境检查器 ==========

class EnvChecker:
    """环境检查与自动修复"""
    
    @staticmethod
    def check_python_version(min_version: str = "3.10") -> tuple[bool, str]:
        """检查 Python 版本"""
        import sys
        current = f"{sys.version_info.major}.{sys.version_info.minor}"
        ok = tuple(map(int, current.split("."))) >= tuple(map(int, min_version.split(".")))
        return ok, f"Python {current} (需要 >= {min_version})"
    
    @staticmethod
    def check_command_exists(cmd: str) -> tuple[bool, str]:
        """检查命令是否存在"""
        result = subprocess.run(["which", cmd], capture_output=True)
        exists = result.returncode == 0
        return exists, f"命令 '{cmd}' {'已安装' if exists else '未找到'}"
    
    @staticmethod
    def check_ollama() -> tuple[bool, str]:
        """检查 Ollama 服务"""
        try:
            result = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", 
                 "http://localhost:11434/api/tags"],
                capture_output=True, text=True, timeout=10
            )
            ok = result.stdout.strip() == "200"
            return ok, "Ollama 服务" + ("正常" if ok else "未运行")
        except:
            return False, "Ollama 服务无法访问"
    
    @staticmethod
    def check_ollama_model(model: str) -> tuple[bool, str]:
        """检查 Ollama 模型是否已下载"""
        try:
            result = subprocess.run(
                ["curl", "-s", "http://localhost:11434/api/tags"],
                capture_output=True, text=True, timeout=10
            )
            data = json.loads(result.stdout)
            models = [m["name"] for m in data.get("models", [])]
            ok = model in models or any(model in m for m in models)
            return ok, f"模型 '{model}' " + ("已安装" if ok else "未安装")
        except:
            return False, f"无法检查模型 '{model}'"
    
    @staticmethod
    def check_python_package(package: str) -> tuple[bool, str]:
        """检查 Python 包是否安装"""
        try:
            __import__(package)
            return True, f"包 '{package}' 已安装"
        except ImportError:
            return False, f"包 '{package}' 未安装"
    
    @staticmethod
    def check_dir_exists(path: str) -> tuple[bool, str]:
        """检查目录是否存在"""
        exists = Path(path).exists()
        return exists, f"目录 '{path}' {'存在' if exists else '不存在'}"
    
    @staticmethod
    def check_file_exists(path: str) -> tuple[bool, str]:
        """检查文件是否存在"""
        exists = Path(path).is_file()
        return exists, f"文件 '{path}' {'存在' if exists else '不存在'}"
    
    @staticmethod
    def auto_fix_ollama() -> tuple[bool, str]:
        """自动启动 Ollama"""
        logger.info("尝试启动 Ollama...")
        subprocess.run(["ollama", "serve"], capture_output=True, start_new_session=True)
        time.sleep(5)
        ok, msg = EnvChecker.check_ollama()
        return ok, "Ollama 启动" + ("成功" if ok else "失败")
    
    @staticmethod
    def auto_fix_ollama_model(model: str) -> tuple[bool, str]:
        """自动下载 Ollama 模型"""
        logger.info(f"正在下载模型 '{model}'...")
        result = subprocess.run(
            ["ollama", "pull", model],
            capture_output=True, text=True
        )
        ok = result.returncode == 0
        return ok, f"模型 '{model}' 下载" + ("成功" if ok else f"失败: {result.stderr}")
    
    @staticmethod
    def auto_fix_python_package(package: str) -> tuple[bool, str]:
        """自动安装 Python 包"""
        venv_pip = PROJECT_DIR / ".venv312" / "bin" / "pip"
        pip_cmd = str(venv_pip) if venv_pip.exists() else "pip"
        
        logger.info(f"正在安装包 '{package}'...")
        result = subprocess.run(
            [pip_cmd, "install", package],
            capture_output=True, text=True
        )
        ok = result.returncode == 0
        return ok, f"包 '{package}' 安装" + ("成功" if ok else f"失败: {result.stderr}")
    
    @staticmethod
    def auto_fix_directory(path: str) -> tuple[bool, str]:
        """自动创建目录"""
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
            return True, f"目录 '{path}' 创建成功"
        except Exception as e:
            return False, f"目录创建失败: {e}"

# ========== 验收器 ==========

class Verifier:
    """深度验收器"""
    
    @staticmethod
    def verify_file_exists(path: str) -> tuple[bool, Any]:
        """验证文件存在"""
        exists = Path(path).is_file()
        size = Path(path).stat().st_size if exists else 0
        return exists, {"exists": exists, "size": size}
    
    @staticmethod
    def verify_file_not_empty(path: str) -> tuple[bool, Any]:
        """验证文件非空"""
        p = Path(path)
        if not p.is_file():
            return False, {"exists": False, "size": 0}
        size = p.stat().st_size
        return size > 0, {"exists": True, "size": size}
    
    @staticmethod
    def verify_dir_has_files(path: str, min_count: int = 1, pattern: str = "*") -> tuple[bool, Any]:
        """验证目录有文件"""
        p = Path(path)
        if not p.is_dir():
            return False, {"exists": False, "count": 0}
        files = list(p.glob(pattern))
        count = len(files)
        return count >= min_count, {"exists": True, "count": count, "files": [f.name for f in files[:10]]}
    
    @staticmethod
    def verify_process_running(process_name: str) -> tuple[bool, Any]:
        """验证进程运行中"""
        result = subprocess.run(
            ["pgrep", "-f", process_name],
            capture_output=True, text=True
        )
        pids = [p for p in result.stdout.strip().split('\n') if p]
        running = len(pids) > 0
        return running, {"running": running, "pids": pids}
    
    @staticmethod
    def verify_http_service(url: str, timeout: int = 10) -> tuple[bool, Any]:
        """验证 HTTP 服务可访问"""
        try:
            result = subprocess.run(
                ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", url],
                capture_output=True, text=True, timeout=timeout
            )
            code = result.stdout.strip()
            ok = code.startswith("2") or code == "304"
            return ok, {"status_code": code, "accessible": ok}
        except Exception as e:
            return False, {"error": str(e), "accessible": False}
    
    @staticmethod
    def verify_json_valid(path: str) -> tuple[bool, Any]:
        """验证 JSON 文件有效"""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            return True, {"valid": True, "keys": list(data.keys())[:10] if isinstance(data, dict) else "array"}
        except Exception as e:
            return False, {"valid": False, "error": str(e)}
    
    @staticmethod
    def verify_parquet_valid(path: str) -> tuple[bool, Any]:
        """验证 Parquet 文件有效"""
        try:
            import pandas as pd
            df = pd.read_parquet(path)
            return True, {"valid": True, "rows": len(df), "columns": list(df.columns)[:10]}
        except Exception as e:
            return False, {"valid": False, "error": str(e)}
    
    @staticmethod
    def verify_graphrag_output(output_dir: str) -> tuple[bool, Any]:
        """验证 GraphRAG 输出完整性"""
        p = Path(output_dir)
        required_files = ["documents.parquet", "text_units.parquet", "stats.json"]
        optional_files = ["entities.parquet", "relationships.parquet", "communities.parquet"]
        
        results = {}
        all_required = True
        
        for f in required_files:
            exists = (p / f).exists()
            results[f] = {"exists": exists, "required": True}
            if not all_required:
                all_required = exists
        
        for f in optional_files:
            results[f] = {"exists": (p / f).exists(), "required": False}
        
        # 检查 stats.json 内容
        stats_path = p / "stats.json"
        if stats_path.exists():
            try:
                stats = json.loads(stats_path.read_text())
                results["stats_content"] = stats
            except:
                results["stats_content"] = "invalid"
        
        return all_required, results
    
    @staticmethod
    def verify_log_no_errors(log_path: str, error_patterns: list = None) -> tuple[bool, Any]:
        """验证日志无错误"""
        if error_patterns is None:
            error_patterns = ["ERROR", "Exception", "Traceback", "FAILED"]
        
        try:
            content = Path(log_path).read_text(encoding="utf-8", errors="ignore")
            lines = content.split('\n')
            error_lines = []
            
            for i, line in enumerate(lines):
                for pattern in error_patterns:
                    if pattern in line:
                        error_lines.append({"line": i+1, "content": line[:200]})
                        break
            
            return len(error_lines) == 0, {
                "error_count": len(error_lines),
                "errors": error_lines[:10]
            }
        except Exception as e:
            return False, {"error": str(e)}

# ========== 技能执行引擎 ==========

class SkillEngine:
    """技能执行引擎"""
    
    def __init__(self):
        self.env_checker = EnvChecker()
        self.verifier = Verifier()
        self.state = self._load_state()
        self.current_skill: Optional[Skill] = None
        
    def _load_state(self) -> dict:
        """加载状态"""
        if STATE_FILE.exists():
            try:
                return json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except:
                pass
        return {"skills": {}, "last_run": None}
    
    def _save_state(self):
        """保存状态"""
        STATE_FILE.write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8"
        )
    
    def register_skill(self, skill: Skill):
        """注册技能"""
        self.state["skills"][skill.id] = asdict(skill)
        self._save_state()
        logger.info(f"技能已注册: {skill.name} ({skill.id})")
    
    def run_skill(self, skill_id: str) -> bool:
        """执行技能"""
        if skill_id not in self.state["skills"]:
            logger.error(f"技能未找到: {skill_id}")
            return False
        
        skill_data = self.state["skills"][skill_id]
        logger.info("=" * 60)
        logger.info(f"🚀 开始执行技能: {skill_data['name']}")
        logger.info("=" * 60)
        
        # 环境检查
        if not self._check_environment(skill_data.get("env_checks", [])):
            logger.error("环境检查失败，技能无法执行")
            return False
        
        # 执行步骤
        steps = skill_data.get("steps", [])
        for i, step in enumerate(steps):
            logger.step(f"[{i+1}/{len(steps)}] {step['name']}")
            
            # 检查依赖
            if not self._check_dependencies(step, steps):
                logger.warn(f"步骤 '{step['name']}' 依赖未满足，跳过")
                step["status"] = TaskStatus.BLOCKED.value
                continue
            
            # 执行步骤
            step["status"] = TaskStatus.IN_PROGRESS.value
            step["started_at"] = datetime.now().isoformat()
            self._save_state()
            
            success = self._execute_step(step)
            
            if success:
                # 验收
                verify_ok = self._verify_step(step)
                if verify_ok:
                    step["status"] = TaskStatus.COMPLETED.value
                    step["completed_at"] = datetime.now().isoformat()
                    logger.success(f"步骤完成: {step['name']}")
                else:
                    step["status"] = TaskStatus.FAILED.value
                    logger.error(f"步骤验收失败: {step['name']}")
            else:
                step["status"] = TaskStatus.FAILED.value
                logger.error(f"步骤执行失败: {step['name']}")
            
            self._save_state()
            
            if step["status"] == TaskStatus.FAILED.value:
                # 检查是否可以重试
                if step.get("retry_count", 0) < step.get("max_retries", 3):
                    step["retry_count"] = step.get("retry_count", 0) + 1
                    logger.warn(f"重试步骤 ({step['retry_count']}/{step.get('max_retries', 3)})")
                    # 递归重试当前步骤
                    continue
                else:
                    logger.error("已达最大重试次数")
                    return False
        
        logger.success(f"技能执行完成: {skill_data['name']}")
        return True
    
    def _check_environment(self, env_checks: list) -> bool:
        """检查环境"""
        logger.info("🔧 环境检查...")
        all_ok = True
        
        for check in env_checks:
            check_type = check.get("type")
            check_args = check.get("args", {})
            auto_fix = check.get("auto_fix", False)
            
            # 获取检查函数
            check_func = getattr(self.env_checker, f"check_{check_type}", None)
            if not check_func:
                logger.warn(f"未知检查类型: {check_type}")
                continue
            
            ok, msg = check_func(**check_args) if check_args else check_func()
            
            if ok:
                logger.info(f"  ✓ {msg}")
            else:
                logger.warn(f"  ✗ {msg}")
                
                # 尝试自动修复
                if auto_fix:
                    fix_func = getattr(self.env_checker, f"auto_fix_{check_type}", None)
                    if fix_func:
                        logger.info(f"    → 尝试自动修复...")
                        fix_ok, fix_msg = fix_func(**check_args) if check_args else fix_func()
                        if fix_ok:
                            logger.success(f"    → {fix_msg}")
                            ok = True
                        else:
                            logger.error(f"    → {fix_msg}")
                
                if not ok:
                    all_ok = False
        
        return all_ok
    
    def _check_dependencies(self, step: dict, all_steps: list) -> bool:
        """检查步骤依赖"""
        deps = step.get("dependencies", [])
        if not deps:
            return True
        
        step_map = {s["id"]: s for s in all_steps}
        for dep_id in deps:
            dep_step = step_map.get(dep_id)
            if not dep_step:
                logger.warn(f"依赖步骤未找到: {dep_id}")
                return False
            if dep_step.get("status") != TaskStatus.COMPLETED.value:
                return False
        
        return True
    
    def _execute_step(self, step: dict) -> bool:
        """执行步骤中的 TODO"""
        todos = step.get("todos", [])
        
        for todo in todos:
            todo_id = todo.get("id")
            todo_title = todo.get("title")
            todo_action = todo.get("action")  # 执行函数名或命令
            
            logger.info(f"    → TODO: {todo_title}")
            todo["status"] = TaskStatus.IN_PROGRESS.value
            todo["started_at"] = datetime.now().isoformat()
            
            try:
                if todo.get("action_type") == "command":
                    # 执行 shell 命令
                    result = subprocess.run(
                        todo_action,
                        shell=True,
                        capture_output=True,
                        text=True,
                        timeout=todo.get("timeout", 300)
                    )
                    ok = result.returncode == 0
                    if not ok:
                        todo["error"] = result.stderr[:500]
                elif todo.get("action_type") == "function":
                    # 执行 Python 函数（通过 exec）
                    # 这里可以扩展为调用预定义的函数库
                    exec(todo_action)
                    ok = True
                elif todo.get("action_type") == "script":
                    # 执行 Python 脚本
                    script_path = todo_action
                    venv_python = PROJECT_DIR / ".venv312" / "bin" / "python"
                    python_cmd = str(venv_python) if venv_python.exists() else "python"
                    
                    result = subprocess.run(
                        [python_cmd, script_path],
                        capture_output=True,
                        text=True,
                        timeout=todo.get("timeout", 3600),
                        cwd=str(PROJECT_DIR)
                    )
                    ok = result.returncode == 0
                    if not ok:
                        todo["error"] = result.stderr[:500]
                elif todo.get("action_type") == "wait":
                    # 等待某个条件
                    wait_func = todo.get("wait_for")
                    timeout = todo.get("timeout", 3600)
                    interval = todo.get("interval", 30)
                    
                    ok = self._wait_for_condition(wait_func, timeout, interval)
                else:
                    # 默认：无操作（仅标记）
                    ok = True
                
                if ok:
                    todo["status"] = TaskStatus.COMPLETED.value
                    todo["completed_at"] = datetime.now().isoformat()
                else:
                    todo["status"] = TaskStatus.FAILED.value
                    return False
                    
            except Exception as e:
                todo["status"] = TaskStatus.FAILED.value
                todo["error"] = str(e)
                logger.error(f"    ✗ TODO 执行失败: {e}")
                return False
        
        return True
    
    def _verify_step(self, step: dict) -> bool:
        """验收步骤"""
        verifications = step.get("verifications", [])
        if not verifications:
            return True
        
        logger.verify(f"验收步骤: {step['name']}")
        all_pass = True
        
        for v in verifications:
            v_id = v.get("id")
            v_title = v.get("title")
            v_type = v.get("verify_type")
            v_args = v.get("args", {})
            
            verify_func = getattr(self.verifier, f"verify_{v_type}", None)
            if not verify_func:
                logger.warn(f"  未知验收类型: {v_type}")
                v["result"] = VerifyResult.SKIP.value
                continue
            
            try:
                ok, actual = verify_func(**v_args)
                v["actual"] = actual
                v["result"] = VerifyResult.PASS.value if ok else VerifyResult.FAIL.value
                v["verified_at"] = datetime.now().isoformat()
                
                status = "✓" if ok else "✗"
                logger.info(f"  {status} {v_title}: {json.dumps(actual, ensure_ascii=False)[:100]}")
                
                if not ok:
                    all_pass = False
                    
            except Exception as e:
                v["result"] = VerifyResult.FAIL.value
                v["error"] = str(e)
                logger.error(f"  ✗ 验收异常: {e}")
                all_pass = False
        
        return all_pass
    
    def _wait_for_condition(self, condition: str, timeout: int, interval: int) -> bool:
        """等待条件满足"""
        start_time = time.time()
        
        while time.time() - start_time < timeout:
            try:
                # 解析条件
                if condition.startswith("process:"):
                    process_name = condition.split(":", 1)[1]
                    ok, _ = self.verifier.verify_process_running(process_name)
                    if not ok:  # 进程结束
                        return True
                elif condition.startswith("file:"):
                    file_path = condition.split(":", 1)[1]
                    ok, _ = self.verifier.verify_file_exists(file_path)
                    if ok:
                        return True
                elif condition.startswith("http:"):
                    url = condition.split(":", 1)[1]
                    ok, _ = self.verifier.verify_http_service(url)
                    if ok:
                        return True
                else:
                    # 默认：执行命令检查返回值
                    result = subprocess.run(
                        condition, shell=True, capture_output=True
                    )
                    if result.returncode == 0:
                        return True
            except:
                pass
            
            time.sleep(interval)
        
        return False

# ========== 技能定义示例 ==========

def create_graphrag_index_skill() -> Skill:
    """创建 GraphRAG 索引技能"""
    return Skill(
        id="graphrag_full_index",
        name="GraphRAG 完整索引构建",
        description="构建造价投标知识库的完整 GraphRAG 索引",
        env_checks=[
            {"type": "ollama", "auto_fix": True},
            {"type": "ollama_model", "args": {"model": "qwen2.5:7b"}, "auto_fix": True},
            {"type": "ollama_model", "args": {"model": "mxbai-embed-large"}, "auto_fix": True},
            {"type": "dir_exists", "args": {"path": str(PROJECT_DIR / "ragtest" / "input")}},
            {"type": "python_package", "args": {"package": "graphrag"}, "auto_fix": True},
        ],
        steps=[
            SkillStep(
                id="prepare",
                name="准备阶段",
                todos=[
                    TodoItem(
                        id="check_input",
                        title="检查输入文件",
                        action="ls -la ragtest/input/",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="clear_cache",
                        title="清理缓存",
                        action="rm -rf ragtest/cache/* 2>/dev/null || true",
                        action_type="command"
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="input_files",
                        title="输入目录有文件",
                        verify_type="dir_has_files",
                        args={"path": str(PROJECT_DIR / "ragtest" / "input"), "min_count": 1}
                    ).__dict__,
                ]
            ).__dict__,
            SkillStep(
                id="index",
                name="执行索引",
                dependencies=["prepare"],
                todos=[
                    TodoItem(
                        id="run_index",
                        title="运行 GraphRAG 索引",
                        action=str(PROJECT_DIR / "run_graphrag.py"),
                        action_type="script",
                        timeout=14400  # 4 小时
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="output_complete",
                        title="输出文件完整",
                        verify_type="graphrag_output",
                        args={"output_dir": "/Volumes/SSD/知识库/output"}
                    ).__dict__,
                ]
            ).__dict__,
            SkillStep(
                id="validate",
                name="验收阶段",
                dependencies=["index"],
                todos=[
                    TodoItem(
                        id="check_stats",
                        title="检查统计信息",
                        action_type="none"
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="stats_valid",
                        title="stats.json 有效",
                        verify_type="json_valid",
                        args={"path": "/Volumes/SSD/知识库/output/stats.json"}
                    ).__dict__,
                    VerifyItem(
                        id="docs_valid",
                        title="documents.parquet 有效",
                        verify_type="parquet_valid",
                        args={"path": "/Volumes/SSD/知识库/output/documents.parquet"}
                    ).__dict__,
                    VerifyItem(
                        id="log_no_errors",
                        title="日志无严重错误",
                        verify_type="log_no_errors",
                        args={"log_path": str(PROJECT_DIR / "graphrag_output.log")}
                    ).__dict__,
                ]
            ).__dict__,
        ]
    )

# ========== CLI 入口 ==========

def main():
    engine = SkillEngine()
    
    if len(sys.argv) < 2:
        print("用法: python skill_engine.py <command> [args]")
        print("命令:")
        print("  register <skill_name>  - 注册技能")
        print("  run <skill_id>         - 执行技能")
        print("  status                 - 查看状态")
        print("  list                   - 列出技能")
        return
    
    cmd = sys.argv[1]
    
    if cmd == "register":
        skill_name = sys.argv[2] if len(sys.argv) > 2 else "graphrag_full_index"
        if skill_name == "graphrag_full_index":
            skill = create_graphrag_index_skill()
            engine.register_skill(skill)
            print(f"已注册技能: {skill.name}")
    
    elif cmd == "run":
        skill_id = sys.argv[2] if len(sys.argv) > 2 else "graphrag_full_index"
        success = engine.run_skill(skill_id)
        sys.exit(0 if success else 1)
    
    elif cmd == "status":
        print(json.dumps(engine.state, ensure_ascii=False, indent=2, default=str))
    
    elif cmd == "list":
        for skill_id, skill_data in engine.state.get("skills", {}).items():
            print(f"  - {skill_id}: {skill_data.get('name')}")
    
    else:
        print(f"未知命令: {cmd}")

if __name__ == "__main__":
    main()
