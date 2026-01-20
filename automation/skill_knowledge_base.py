#!/usr/bin/env python3
"""
造价投标知识库构建技能（Skill）
========================================
完整的无人监督自动化流程，包含：
1. 文档收集与预处理
2. OCR 识别
3. GraphRAG 索引构建
4. 知识库验证
5. 服务启动

每个阶段都有步骤 TODO 和验收 TODO
"""

import sys
from pathlib import Path

# 添加项目路径
PROJECT_DIR = Path("/Users/tianmac/vscode/造价投标文件生成")
sys.path.insert(0, str(PROJECT_DIR / "automation"))

from skill_engine import (
    Skill, SkillStep, TodoItem, VerifyItem, SkillEngine, TaskStatus
)

def create_knowledge_base_skill() -> Skill:
    """创建造价投标知识库构建技能"""
    
    return Skill(
        id="build_knowledge_base",
        name="造价投标知识库完整构建",
        description="""
完整的造价投标知识库构建流程：
1. 环境准备 - 检查所有依赖
2. 文档导入 - 收集并预处理文档
3. OCR 处理 - 识别图片和扫描件
4. 索引构建 - GraphRAG 知识图谱
5. 验收测试 - 深度验证
6. 服务部署 - 启动 Web 服务
""",
        version="1.0",
        
        # 环境检查
        env_checks=[
            # Python 环境
            {"type": "python_version", "args": {"min_version": "3.10"}},
            {"type": "dir_exists", "args": {"path": str(PROJECT_DIR / ".venv312")}, "auto_fix": False},
            
            # Ollama 服务
            {"type": "ollama", "auto_fix": True},
            {"type": "ollama_model", "args": {"model": "qwen2.5:7b"}, "auto_fix": True},
            {"type": "ollama_model", "args": {"model": "mxbai-embed-large"}, "auto_fix": True},
            
            # Python 包
            {"type": "python_package", "args": {"package": "graphrag"}, "auto_fix": True},
            {"type": "python_package", "args": {"package": "streamlit"}, "auto_fix": True},
            {"type": "python_package", "args": {"package": "paddleocr"}, "auto_fix": True},
            
            # 目录结构
            {"type": "dir_exists", "args": {"path": str(PROJECT_DIR / "ragtest" / "input")}, "auto_fix": True},
            {"type": "dir_exists", "args": {"path": "/Volumes/SSD/知识库"}, "auto_fix": True},
        ],
        
        # 执行步骤
        steps=[
            # ========== 步骤 1: 环境准备 ==========
            SkillStep(
                id="step_01_env_setup",
                name="环境准备",
                description="确保所有环境依赖就绪",
                todos=[
                    TodoItem(
                        id="todo_01_01",
                        title="激活虚拟环境",
                        description="确保 .venv312 虚拟环境可用",
                        action="source .venv312/bin/activate && python --version",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_01_02", 
                        title="检查 Ollama 模型",
                        description="确认 qwen2.5:7b 和 mxbai-embed-large 已下载",
                        action="curl -s http://localhost:11434/api/tags | python -c 'import sys,json; d=json.load(sys.stdin); print([m[\"name\"] for m in d[\"models\"]])'",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_01_03",
                        title="初始化目录结构",
                        description="创建必要的目录",
                        action="mkdir -p ragtest/input ragtest/cache automation/logs",
                        action_type="command"
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_01_01",
                        title="虚拟环境存在",
                        verify_type="dir_exists",
                        args={"path": str(PROJECT_DIR / ".venv312" / "bin")}
                    ).__dict__,
                    VerifyItem(
                        id="verify_01_02",
                        title="Ollama 服务可用",
                        verify_type="http_service",
                        args={"url": "http://localhost:11434/api/tags"}
                    ).__dict__,
                ]
            ).__dict__,
            
            # ========== 步骤 2: 文档导入 ==========
            SkillStep(
                id="step_02_doc_import",
                name="文档导入",
                description="收集并预处理投标文档",
                dependencies=["step_01_env_setup"],
                todos=[
                    TodoItem(
                        id="todo_02_01",
                        title="扫描待处理文档",
                        description="列出所有待导入的文档",
                        action="ls -la 待处理文件/ 2>/dev/null || echo '无待处理文件'",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_02_02",
                        title="运行文档分类",
                        description="将文档分类为存档和解析两类",
                        action=str(PROJECT_DIR / "文件分类.py"),
                        action_type="script",
                        timeout=600
                    ).__dict__,
                    TodoItem(
                        id="todo_02_03",
                        title="运行文档解析",
                        description="提取文档文本内容",
                        action=str(PROJECT_DIR / "批量解析.py"),
                        action_type="script",
                        timeout=1800
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_02_01",
                        title="输入目录有文件",
                        verify_type="dir_has_files",
                        args={"path": str(PROJECT_DIR / "ragtest" / "input"), "min_count": 1, "pattern": "*.txt"}
                    ).__dict__,
                ]
            ).__dict__,
            
            # ========== 步骤 3: OCR 处理 ==========
            SkillStep(
                id="step_03_ocr",
                name="OCR 处理",
                description="识别图片和扫描件中的文字",
                dependencies=["step_02_doc_import"],
                todos=[
                    TodoItem(
                        id="todo_03_01",
                        title="检查 OCR 队列",
                        description="查看待 OCR 处理的文件",
                        action="ls -la ocr_queue/ 2>/dev/null || echo '无 OCR 队列'",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_03_02",
                        title="运行 PaddleOCR",
                        description="执行 OCR 识别",
                        action=str(PROJECT_DIR / "ocr_processor.py"),
                        action_type="script",
                        timeout=3600
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_03_01",
                        title="OCR 处理完成",
                        verify_type="file_not_empty",
                        args={"path": str(PROJECT_DIR / "ocr_results.json")}
                    ).__dict__,
                ]
            ).__dict__,
            
            # ========== 步骤 4: GraphRAG 索引 ==========
            SkillStep(
                id="step_04_graphrag_index",
                name="GraphRAG 索引构建",
                description="构建知识图谱索引（耗时最长）",
                dependencies=["step_02_doc_import"],  # OCR 可并行，不阻塞
                todos=[
                    TodoItem(
                        id="todo_04_01",
                        title="清理旧输出",
                        description="删除旧的索引结果",
                        action="rm -rf /Volumes/SSD/知识库/output/* 2>/dev/null || true",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_04_02",
                        title="启动索引进程",
                        description="运行 GraphRAG 完整索引",
                        action=str(PROJECT_DIR / "run_graphrag.py"),
                        action_type="script",
                        timeout=14400  # 4 小时超时
                    ).__dict__,
                ],
                verifications=[
                    # 深度验收：检查所有必要输出
                    VerifyItem(
                        id="verify_04_01",
                        title="stats.json 存在且有效",
                        verify_type="json_valid",
                        args={"path": "/Volumes/SSD/知识库/output/stats.json"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_04_02",
                        title="documents.parquet 有效",
                        verify_type="parquet_valid",
                        args={"path": "/Volumes/SSD/知识库/output/documents.parquet"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_04_03",
                        title="text_units.parquet 有效",
                        verify_type="parquet_valid",
                        args={"path": "/Volumes/SSD/知识库/output/text_units.parquet"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_04_04",
                        title="entities.parquet 存在",
                        verify_type="file_exists",
                        args={"path": "/Volumes/SSD/知识库/output/entities.parquet"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_04_05",
                        title="relationships.parquet 存在",
                        verify_type="file_exists",
                        args={"path": "/Volumes/SSD/知识库/output/relationships.parquet"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_04_06",
                        title="日志无致命错误",
                        verify_type="log_no_errors",
                        args={"log_path": str(PROJECT_DIR / "graphrag_output.log"), "error_patterns": ["FATAL", "Traceback", "killed"]}
                    ).__dict__,
                ]
            ).__dict__,
            
            # ========== 步骤 5: 知识库验证 ==========
            SkillStep(
                id="step_05_validation",
                name="知识库验证",
                description="深度验证知识库完整性和可用性",
                dependencies=["step_04_graphrag_index"],
                todos=[
                    TodoItem(
                        id="todo_05_01",
                        title="验证统计信息",
                        description="检查索引统计",
                        action="cat /Volumes/SSD/知识库/output/stats.json | python -c 'import sys,json; d=json.load(sys.stdin); print(f\"文档数: {d.get(\\\"num_documents\\\", 0)}, 实体数: {d.get(\\\"num_entities\\\", 0)}\")'",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_05_02",
                        title="测试查询",
                        description="执行测试查询验证知识库",
                        action=str(PROJECT_DIR / "test_query.py"),
                        action_type="script",
                        timeout=120
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_05_01",
                        title="GraphRAG 输出完整",
                        verify_type="graphrag_output",
                        args={"output_dir": "/Volumes/SSD/知识库/output"}
                    ).__dict__,
                ]
            ).__dict__,
            
            # ========== 步骤 6: 服务部署 ==========
            SkillStep(
                id="step_06_deploy",
                name="服务部署",
                description="启动 Web 服务",
                dependencies=["step_05_validation"],
                todos=[
                    TodoItem(
                        id="todo_06_01",
                        title="停止旧服务",
                        description="终止已有的 Streamlit 进程",
                        action="pkill -f 'streamlit run' 2>/dev/null || true",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_06_02",
                        title="启动 Streamlit",
                        description="后台启动 Web 服务",
                        action="cd /Users/tianmac/vscode/造价投标文件生成 && nohup .venv312/bin/streamlit run 知识库管理器.py --server.address 0.0.0.0 --server.port 8501 >> streamlit.log 2>&1 &",
                        action_type="command"
                    ).__dict__,
                    TodoItem(
                        id="todo_06_03",
                        title="等待服务就绪",
                        description="等待 Streamlit 启动完成",
                        action_type="wait",
                        wait_for="http:http://localhost:8501",
                        timeout=60,
                        interval=5
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_06_01",
                        title="Streamlit 进程运行",
                        verify_type="process_running",
                        args={"process_name": "streamlit"}
                    ).__dict__,
                    VerifyItem(
                        id="verify_06_02",
                        title="Web 服务可访问",
                        verify_type="http_service",
                        args={"url": "http://localhost:8501"}
                    ).__dict__,
                ]
            ).__dict__,
        ]
    )


def create_quick_index_skill() -> Skill:
    """创建快速索引技能（跳过 OCR）"""
    
    return Skill(
        id="quick_index",
        name="快速重建索引",
        description="跳过文档导入和 OCR，直接重建索引",
        version="1.0",
        
        env_checks=[
            {"type": "ollama", "auto_fix": True},
            {"type": "dir_exists", "args": {"path": str(PROJECT_DIR / "ragtest" / "input")}},
        ],
        
        steps=[
            SkillStep(
                id="step_01_index",
                name="重建索引",
                todos=[
                    TodoItem(
                        id="todo_01",
                        title="运行索引",
                        action=str(PROJECT_DIR / "run_graphrag.py"),
                        action_type="script",
                        timeout=14400
                    ).__dict__,
                ],
                verifications=[
                    VerifyItem(
                        id="verify_01",
                        title="输出完整",
                        verify_type="graphrag_output",
                        args={"output_dir": "/Volumes/SSD/知识库/output"}
                    ).__dict__,
                ]
            ).__dict__,
        ]
    )


def main():
    """主入口"""
    engine = SkillEngine()
    
    if len(sys.argv) < 2:
        print("造价投标知识库构建技能")
        print("=" * 40)
        print("用法:")
        print("  python skill_knowledge_base.py register   - 注册技能")
        print("  python skill_knowledge_base.py run        - 执行完整构建")
        print("  python skill_knowledge_base.py quick      - 快速重建索引")
        print("  python skill_knowledge_base.py status     - 查看状态")
        return
    
    cmd = sys.argv[1]
    
    if cmd == "register":
        # 注册两个技能
        skill1 = create_knowledge_base_skill()
        skill2 = create_quick_index_skill()
        engine.register_skill(skill1)
        engine.register_skill(skill2)
        print("已注册技能:")
        print(f"  - {skill1.id}: {skill1.name}")
        print(f"  - {skill2.id}: {skill2.name}")
    
    elif cmd == "run":
        print("开始执行完整知识库构建...")
        # 先注册
        skill = create_knowledge_base_skill()
        engine.register_skill(skill)
        # 再执行
        success = engine.run_skill(skill.id)
        print("\n" + "=" * 40)
        print(f"执行结果: {'✅ 成功' if success else '❌ 失败'}")
        sys.exit(0 if success else 1)
    
    elif cmd == "quick":
        print("开始快速重建索引...")
        skill = create_quick_index_skill()
        engine.register_skill(skill)
        success = engine.run_skill(skill.id)
        print("\n" + "=" * 40)
        print(f"执行结果: {'✅ 成功' if success else '❌ 失败'}")
        sys.exit(0 if success else 1)
    
    elif cmd == "status":
        import json
        print(json.dumps(engine.state, ensure_ascii=False, indent=2, default=str))
    
    else:
        print(f"未知命令: {cmd}")


if __name__ == "__main__":
    main()
