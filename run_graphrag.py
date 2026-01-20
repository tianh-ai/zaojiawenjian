#!/usr/bin/env python3
"""运行 GraphRAG 索引，修复 Ollama 本地模型兼容性问题"""

import sys
import os
import json
import threading
import time
import tempfile
import yaml

# 设置工作目录
os.chdir("/Users/tianmac/vscode/造价投标文件生成")

# ========== 增加 LiteLLM 超时时间（Ollama 本地模型较慢）==========
os.environ['LITELLM_REQUEST_TIMEOUT'] = '600'  # 10 分钟超时
os.environ['OLLAMA_REQUEST_TIMEOUT'] = '600'

# ========== 关键：绕过代理，直接连接本地 Ollama ==========
os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
os.environ['no_proxy'] = 'localhost,127.0.0.1'
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('ALL_PROXY', None)
print("✓ 已清除代理环境变量，直连 localhost")
print("✓ 已设置超时时间: 600秒")

# ========== Patch: 修复 Ollama embedding encoding_format 问题 ==========
import litellm.llms.openai.openai as litellm_openai

_original_make_sync_request = litellm_openai.OpenAIChatCompletion.make_sync_openai_embedding_request
_original_make_async_request = litellm_openai.OpenAIChatCompletion.make_openai_embedding_request

def patched_make_sync_request(self, openai_client, data, timeout, max_retries, logging_obj):
    # 强制设置 encoding_format 为 float
    if 'encoding_format' not in data or data.get('encoding_format') is None:
        data['encoding_format'] = 'float'
    return _original_make_sync_request(self, openai_client, data, timeout, max_retries, logging_obj)

async def patched_make_async_request(self, openai_aclient, data, timeout, logging_obj):
    # 强制设置 encoding_format 为 float
    if 'encoding_format' not in data or data.get('encoding_format') is None:
        data['encoding_format'] = 'float'
    return await _original_make_async_request(self, openai_aclient, data, timeout, logging_obj)

litellm_openai.OpenAIChatCompletion.make_sync_openai_embedding_request = patched_make_sync_request
litellm_openai.OpenAIChatCompletion.make_openai_embedding_request = patched_make_async_request

print("✓ 已应用 Ollama embedding 兼容性补丁 (encoding_format=float)")
print("✓ 使用模型: qwen2.5:7b (LLM) + mxbai-embed-large (Embedding)")
print("✓ 并发请求: 2 (qwen2.5:7b 速度快，可适度并发)")

# 索引心跳（用于判断“卡住还是在计算”）
HEARTBEAT_FILE = os.path.join("/Users/tianmac/vscode/造价投标文件生成", "graphrag_heartbeat.json")

def _heartbeat_loop(interval: int = 15):
    while True:
        try:
            data = {"ts": time.time(), "pid": os.getpid()}
            with open(HEARTBEAT_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass
        time.sleep(interval)

threading.Thread(target=_heartbeat_loop, daemon=True).start()

# 记录当前正在索引的文件（用于前端显示）
CURRENT_FILE_LOG = os.path.join("/Users/tianmac/vscode/造价投标文件生成", "graphrag_current_file.log")
try:
    import re
    from graphrag.index.input import util as input_util

    async def _patched_load_files(loader, config, storage):
        files = list(
            storage.find(
                re.compile(config.file_pattern),
                file_filter=config.file_filter,
            )
        )

        if len(files) == 0:
            msg = f"No {config.file_type} files found in {config.storage.base_dir}"
            raise ValueError(msg)

        files_loaded = []
        total = len(files)
        for idx, (file, group) in enumerate(files, start=1):
            try:
                with open(CURRENT_FILE_LOG, "w", encoding="utf-8") as f:
                    f.write(file)
            except Exception:
                pass
            print(f"[index] file {idx}/{total}: {file}")
            try:
                files_loaded.append(await loader(file, group))
            except Exception as e:  # noqa: BLE001
                input_util.logger.warning("Warning! Error loading file %s. Skipping...", file)
                input_util.logger.warning("Error: %s", e)

        input_util.logger.info(
            "Found %d %s files, loading %d", len(files), config.file_type, len(files_loaded)
        )
        result = input_util.pd.concat(files_loaded)
        total_files_log = (
            f"Total number of unfiltered {config.file_type} rows: {len(result)}"
        )
        input_util.logger.info(total_files_log)
        return result

    input_util.load_files = _patched_load_files
    print("✓ 已启用索引文件追踪（逐文件日志）")
except Exception as e:
    print(f"⚠️ 无法启用索引文件追踪: {e}")

# 运行 graphrag 索引
from graphrag.cli.main import app
kb_root = os.environ.get("KB_ROOT", "/Volumes/SSD/知识库")
task_type = os.environ.get("TASK_TYPE", "full_index")
llm_model = os.environ.get("LLM_MODEL")
llm_api_base = os.environ.get("LLM_API_BASE")
llm_type = os.environ.get("LLM_TYPE")
llm_concurrent = os.environ.get("LLM_CONCURRENT")
llm_rpm = os.environ.get("LLM_RPM")

config_path = None
settings_path = os.path.join(kb_root, "settings.yaml")
settings = None
if os.path.exists(settings_path):
    settings = yaml.safe_load(open(settings_path, "r")) or {}

if task_type == "embedding_only" and settings is not None:
    settings["workflows"] = [
        "load_input_documents",
        "create_base_text_units",
        "create_final_documents",
        "generate_text_embeddings",
    ]

if llm_model and settings is not None:
    settings.setdefault("llm", {})
    settings.setdefault("models", {}).setdefault("default_chat_model", {})
    settings["llm"]["model"] = llm_model
    settings["models"]["default_chat_model"]["model"] = llm_model
    if llm_api_base:
        settings["llm"]["api_base"] = llm_api_base
        settings["models"]["default_chat_model"]["api_base"] = llm_api_base
    if llm_type:
        settings["llm"]["type"] = llm_type
        settings["models"]["default_chat_model"]["type"] = llm_type
    if llm_concurrent:
        try:
            concurrent = int(llm_concurrent)
            settings["llm"]["concurrent_requests"] = concurrent
            settings["models"]["default_chat_model"]["concurrent_requests"] = concurrent
        except ValueError:
            pass
    if llm_rpm:
        try:
            rpm = int(llm_rpm)
            settings["llm"]["requests_per_minute"] = rpm
            settings["models"]["default_chat_model"]["requests_per_minute"] = rpm
        except ValueError:
            pass

if settings is not None and (task_type == "embedding_only" or llm_model):
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", prefix="graphrag_override_", delete=False
    )
    yaml.safe_dump(settings, tmp, allow_unicode=True, default_flow_style=False)
    tmp.close()
    config_path = tmp.name

if config_path:
    sys.argv = ["graphrag", "index", "--root", kb_root, "--config", config_path]
else:
    sys.argv = ["graphrag", "index", "--root", kb_root]
app()
