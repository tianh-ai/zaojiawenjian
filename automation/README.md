# 造价投标知识库 - 自动化系统

## 概述

这是一个无人监督的自动化任务编排系统，用于构建和维护造价投标知识库。

## 核心组件

### 1. 技能引擎 (Skill Engine)
`automation/skill_engine.py`

通用的任务编排引擎，支持：
- **环境检查** - 自动检测并修复依赖问题
- **任务依赖** - 步骤间的依赖关系管理
- **深度验收** - 每个步骤都有验收检查点
- **自动重试** - 失败时自动重试
- **完整日志** - 全程记录执行状态

### 2. 知识库构建技能 (Knowledge Base Skill)
`automation/skill_knowledge_base.py`

预定义的完整构建流程：
1. 环境准备 - 检查 Python、Ollama、模型
2. 文档导入 - 分类和解析文档
3. OCR 处理 - 识别图片文字
4. GraphRAG 索引 - 构建知识图谱
5. 知识库验证 - 深度验收
6. 服务部署 - 启动 Web 服务

### 3. 增强版守护进程 (Enhanced Watchdog)
`automation/enhanced_watchdog.py`

修复原有监控的问题：
- 不再因"导入进行中"无限放宽阈值
- 基于实际进度变化检测卡住
- 更准确的心跳检测
- 自动处理常见错误

## 快速开始

### 一键启动脚本
```bash
# 进入项目目录
cd /Users/tianmac/vscode/造价投标文件生成

# 查看帮助
./automation/auto.sh

# 查看状态
./automation/auto.sh status

# 完整构建（推荐）
./automation/auto.sh build

# 仅重建索引
./automation/auto.sh index

# 启动守护进程
./automation/auto.sh watch

# 停止所有进程
./automation/auto.sh stop
```

### 手动使用技能引擎
```bash
# 激活虚拟环境
source .venv312/bin/activate

# 注册技能
python automation/skill_knowledge_base.py register

# 执行完整构建
python automation/skill_knowledge_base.py run

# 快速重建索引
python automation/skill_knowledge_base.py quick

# 查看状态
python automation/skill_knowledge_base.py status
```

### 使用增强版守护
```bash
# 前台运行（可看到实时日志）
python automation/enhanced_watchdog.py

# 查看状态
python automation/enhanced_watchdog.py status

# 重启索引
python automation/enhanced_watchdog.py restart

# 停止索引
python automation/enhanced_watchdog.py stop
```

## 技能定义格式

```python
Skill(
    id="my_skill",
    name="我的技能",
    description="技能描述",
    
    # 环境检查（失败可自动修复）
    env_checks=[
        {"type": "ollama", "auto_fix": True},
        {"type": "python_package", "args": {"package": "graphrag"}, "auto_fix": True},
    ],
    
    # 执行步骤
    steps=[
        SkillStep(
            id="step_01",
            name="步骤1",
            dependencies=[],  # 依赖的步骤 ID
            
            # 待办事项
            todos=[
                TodoItem(
                    id="todo_01",
                    title="执行命令",
                    action="echo hello",
                    action_type="command"  # command | script | wait | none
                ).__dict__,
            ],
            
            # 验收项
            verifications=[
                VerifyItem(
                    id="verify_01",
                    title="文件存在",
                    verify_type="file_exists",
                    args={"path": "/path/to/file"}
                ).__dict__,
            ]
        ).__dict__,
    ]
)
```

## 验收类型

| 类型 | 说明 | 参数 |
|------|------|------|
| file_exists | 文件存在 | path |
| file_not_empty | 文件非空 | path |
| dir_has_files | 目录有文件 | path, min_count, pattern |
| process_running | 进程运行中 | process_name |
| http_service | HTTP 服务可访问 | url, timeout |
| json_valid | JSON 文件有效 | path |
| parquet_valid | Parquet 文件有效 | path |
| graphrag_output | GraphRAG 输出完整 | output_dir |
| log_no_errors | 日志无错误 | log_path, error_patterns |

## 环境检查类型

| 类型 | 说明 | 可自动修复 |
|------|------|------------|
| python_version | Python 版本 | ❌ |
| command_exists | 命令存在 | ❌ |
| ollama | Ollama 服务 | ✅ |
| ollama_model | Ollama 模型 | ✅ |
| python_package | Python 包 | ✅ |
| dir_exists | 目录存在 | ✅ |
| file_exists | 文件存在 | ❌ |

## 日志文件

| 文件 | 内容 |
|------|------|
| automation/logs/skill_build.log | 技能执行日志 |
| automation/logs/watchdog.log | 守护进程日志 |
| automation/skill_state.json | 技能状态存储 |
| graphrag_output.log | GraphRAG 索引日志 |
| streamlit.log | Web 服务日志 |

## 故障排查

### 索引卡住
1. 查看守护日志：`tail -f automation/logs/watchdog.log`
2. 手动重启：`./automation/auto.sh stop && ./automation/auto.sh index`

### Ollama 问题
1. 检查服务：`curl http://localhost:11434/api/tags`
2. 重启：`ollama serve`

### 验收失败
1. 查看技能状态：`python automation/skill_knowledge_base.py status`
2. 检查具体验收项的 `actual` 字段

## 扩展

### 添加新技能
1. 参考 `skill_knowledge_base.py` 创建新文件
2. 定义 `Skill` 对象
3. 在引擎中注册并执行

### 添加新验收类型
1. 在 `skill_engine.py` 的 `Verifier` 类中添加 `verify_xxx` 方法
2. 方法签名：`def verify_xxx(self, **args) -> tuple[bool, Any]`
