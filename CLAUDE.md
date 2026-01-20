# 造价投标文件生成系统 - 项目上下文

> **重要**: 每次新会话开始时，请先阅读此文件以了解项目状态和当前问题。
> **自动更新**: 2026-01-20 09:50

---

## ⚠️ **强制执行规则（最高优先级）**

### 🧭 **计划 × 技能 × 验证流程**
1. **计划优先**：任何操作前，先输出多步骤计划（工作分段 + 验证点），未经计划不得运行命令或修改文件。
2. **技能复用**：计划中必须说明将复用的 Skill/模板/MCP（如 `UNIVERSAL_CODING_RULES.md`、`skill-creator` 的标准流程或现存 MCP 任务），已有可用流程时不得重写。
3. **检测把控**：计划完成后按 `reality_check.sh` 与关键命令校验当前状态，上述验证必须全部通过方可继续。
4. **标准记录**：计划、技能与验证信息须记录在 `WORK_LOG.md` 或当前上下文文件，形成可追溯执行链。

### 📖 **智谱AI编程底层规则（必须遵循）**

**来源：** https://docs.bigmodel.cn/cn/coding-plan/best-practice/rules

**核心原则：** Rules 不是限制 AI 的枷锁，而是给 AI 创造力提供明确的边界和方向

**层次化规则：**
- **高优先级（必须遵循）**：代码编译、测试、提交规范
- **中优先级（建议遵循）**：注释、性能、错误处理
- **低优先级（时间充裕）**：文档、国际化、优化

**完整规则：** 见 `ZHIPU_RULES.md`

### ⏰ **定时检查规则（每10个交互或15分钟执行一次）**

**必须执行 `reality_check.sh`，验证：**
1. 索引进程是否真的在运行
2. API 服务是否真的可访问
3. 关键文件是否真的存在
4. 设计文档是否真的是最新版

**验证命令：**
```bash
./reality_check.sh
```

**幻觉检查清单：**
- ❓ 我说的"运行中"是真的吗？ → `ps -p $(cat pid)`
- ❓ 我说的"已完成"是真的吗？ → `ls -lh output/`
- ❓ 我说的"设计要求"对吗？ → `cat FINAL_DESIGN.md`

### 📖 **查找设计文档/需求时，必须执行以下步骤：**

```bash
# 步骤 1: 列出所有相关文档
ls -lht *.md | head -20

# 步骤 2: 查找包含关键字的文档
grep -l "前端\|设计\|页面\|需求" *.md

# 步骤 3: 优先读取文件名包含 FINAL/ENHANCED/LATEST 的文档
# 例如：PAGE_DESIGN_FINAL_ENHANCED.md（这是最终版）

# 步骤 4: 读取 AI_CONTEXT.md 查看最新决策

# 步骤 5: 检查会话记录目录
ls -lht 会话记录/ | head -10
```

### 🚫 **禁止行为：**
- ❌ 随便找一个文档就开始
- ❌ 只读一个文档就下结论
- ❌ 忽略文件名中的 FINAL/ENHANCED/LATEST 标记
- ❌ 不检查会话记录

### ✅ **必须行为：**
- ✅ 列出所有相关文档
- ✅ 按时间排序，读最新的
- ✅ 文件名包含 FINAL/ENHANCED 的优先级最高
- ✅ 读完整设计文档后再回答

---

## 📚 文档结构与执行流程

### 1️⃣ 总则（4条核心原则）
- **诚实优先原则**：只报告经过验证的信息，主观猜测必须标注。
- **验证优先原则**：所有关键结论都必须有验证命令或 Skill 证实。
- **文档优先原则**：优先引用 FINAL/ENHANCED/LATEST 标记的材料，避免即兴凭印象。
- **记录优先原则**：每个执行步骤、技能使用与验证结果都需写入 `WORK_LOG.md` 或上下文文件。

### 2️⃣ 层次化规则体系
┌────────┬────────────────────────┬──────────────────────┬──────────────────────┐
│ 优先级 │          名称           │      违反后果        │         示例         │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🔴 高  │ 上下文理解规则         │ 找错文档、理解错误   │ 列出文档→按优先级阅读  │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🔴 高  │ 现实验证规则           │ 幻觉、错误信息       │ “运行中”→用 `ps` 验证 │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🔴 高  │ 代码安全规则           │ 泄密、系统崩溃       │ API Keys 仅通过 env 管理 │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🔴 高  │ 修改文件规则           │ 数据丢失、破坏       │ 修改前备份 → 阅读 → 验证 │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🟡 中  │ 代码质量规则           │ 难维护               │ 类型注释、完整错误处理     │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🟡 中  │ 工作流程规则           │ 记录缺失             │ 完成后记录日志、反馈       │
├────────┼────────────────────────┼──────────────────────┼──────────────────────┤
│ 🟢 低  │ 文档完善规则           │ 不完善               │ 更新 README、教程         │
└────────┴────────────────────────┴──────────────────────┴──────────────────────┘

### 3️⃣ 4个实战技巧
- **项目状态快速检查（3个问题）**：当前进展？上次更改？现有阻塞？回答前查看 `WORK_LOG.md` 与 `AI_CONTEXT.md`。
- **避免幻觉的5步法**：列出预期 → 查命令 → 验证输出 → 写明证据 → 记录到日志。
- **查找信息的优先级**：FINAL/ENHANCED 文件→会话记录→上下文索引→其他资料，不随意挑选。
- **上下文记忆管理**：新的结论记笔记、过期信息归档到新版章节，防止遗忘。

### 4️⃣ 强制检查清单
- **每次修改代码前（6项）**：
  1. 确认计划文档已完成并记录；
  2. 说明将复用的 Skill/MCP/模板；
  3. 执行 `./reality_check.sh` 并记录输出；
  4. 核对 API key 安全（只读环境变量）；
  5. 上下文文件已备份（如 `CLAUDE.md.backup`）；
  6. 保存修改前的 diff/screenshot 以备查。
- **每次修改代码后（5项）**：
  1. 执行相关测试/校验命令；
  2. 比对验证输出和计划预期；
  3. 更新 `WORK_LOG.md` 与本文件对应内容；
  4. 提交前执行 `git status` 与 `git diff`；
  5. 记录验证专家（Validation Expert）与流程专家（Workflow Expert）意见。
- **每次回答问题时（5项）**：
  1. 阅读 `UNIVERSAL_CODING_RULES.md` 或最新规则；
  2. 确认上下文是否最新；
  3. 所有结论附带命令/文档引用；
  4. 补充至少一条验证命令/状态；
  5. 写下未解疑问供 Skill 跟进。

### 5️⃣ 5个常见陷阱
- 假设索引已完成。
- 说“应该可以”而不验证。
- 随便选文档就下结论。
- 不验证就答问题。
- 忘记上述规则导致执行偏差。

---

## 💬 专家反馈与否定机制
1. **第一轮否定（毒舌专家）**：「没有计划就不要动」——计划模糊、技能复用不足、验证未列时自动拒绝继续。
2. **第二轮否定（现实专家）**：「验证不通过就别插手」——即便计划完成，但 reality-check 或关键命令失败，也需复审，输出必须说明失败原因。
3. **专家角色**：
   - **Validation Expert**：对验证手段、命令输出与 API 状态提出不同意见。
   - **Workflow Expert**：对计划顺序、技能选择、文档同步提出批评。
4. **毒舌反馈记录**：每次否定都写入 `WORK_LOG.md`，并附带下一步改进措施。

---

## 📋 项目概述

这是一个基于 **GraphRAG** 的知识库管理系统，用于处理造价投标相关文档。

### 核心功能
- 📚 **文档管理**: 导入 PDF、DOCX、图片等文档，自动转换为文本
- 🕸️ **知识图谱**: 使用 GraphRAG 构建实体关系网络
- 🔍 **混合搜索**:
  - **FTS5 快速检索**: 毫秒级全文搜索
  - **GraphRAG 深度分析**: 基于知识图谱的推理查询
- 🤖 **自动化**: 看门狗程序监控索引和导入进程

---

## 🛠️ 技术栈

| 组件 | 技术 |
|------|------|
| 前端界面 | Streamlit |
| 知识图谱 | Microsoft GraphRAG |
| 全文搜索 | SQLite FTS5 |
| OCR识别 | PaddleOCR |
| 向量存储 | GraphRAG embeddings |
| 进程管理 | Python subprocess + watchdog |

---

## 📁 关键路径

```
工作目录: /Users/tianmac/vscode/造价投标文件生成
知识库目录: /Volumes/SSD/知识库
├── input/           # 原始文档(txt格式)
├── output/          # GraphRAG 输出(图谱、向量)
├── logs/            # 索引日志
├── fts_index.db     # FTS5 全文搜索索引
└── settings.yaml    # GraphRAG 配置

Python 环境: .venv312/bin/python
```

---

## 🔥 当前问题

### ⚠️ **GraphRAG 索引正在运行 (7228/67614 (10.7%))** (优先级: 高)

**状态**: 运行中

**详情**: 阶段: extract graph

---

### ⚠️ **API Keys 未配置** (优先级: 中)

**状态**: 需要配置

**详情**: 缺少环境变量: GRAPHRAG_API_KEY, EMBEDDING_API_KEY

---

### 📊 GraphRAG 索引详情

- **进程 PID**: 48499
- **进度**: 7228/67614 (10.7%)
- **阶段**: extract graph
- **状态**: ✅ 运行中

**已生成文件**:
- ✅ text_units.parquet
- ✅ documents.parquet

**监控命令**:
```bash
# 查看进度
tail -f /Volumes/SSD/知识库/logs/indexing-engine.log | grep progress

# 检查进程
ps aux | grep 'graphrag index' | grep -v grep
```

---

## 🎯 核心文件说明

### 主要程序

| 文件 | 功能 | 行数 |
|------|------|------|
| `知识库管理器.py` | Streamlit 可视化界面 | ~2300 |
| `hybrid_search.py` | FTS5 + GraphRAG 混合搜索 | ~440 |
| `run_graphrag.py` | GraphRAG 索引启动脚本 | - |
| `kb.py` | 知识库命令行工具 | ~300 |
| `auto_update_context.py` | 自动更新上下文工具 | - |

### 自动化脚本

| 文件 | 功能 |
|------|------|
| `automation/enhanced_watchdog.py` | 增强看门狗: 监控索引+导入进程 |
| `graphrag_watchdog.py` | GraphRAG 索引监控 |
| `import_worker.py` | 文档导入工作进程 |

---

## ⚙️ 重要配置

### LLM 模型配置
- **LLM**: DeepSeek `deepseek-chat` (实体提取、关系分析)
  - API: `https://api.deepseek.com/v1`
- **Embedding**: 阿里云 DashScope `text-embedding-v3` (向量化)
  - API: `https://dashscope.aliyuncs.com/compatible-mode/v1`

### GraphRAG 关键参数
- **Chunk size**: 200 tokens
- **Chunk overlap**: 50 tokens
- **并发请求**: 10
- **实体类型**: organization, person, geo, event

---

## 📊 项目状态

### Git 状态
- **分支**: main
- **修改中的文件**:
  - M automation/enhanced_watchdog.py
  - M graphrag.pid
  - M graphrag_heartbeat.json
  - M graphrag_watchdog.py
  - M hybrid_search.py
  - M import_heartbeat.json
  - M import_worker.py
  - M index_queue.json
  - M kb.py
  - M ragtest/settings.yaml
  - M run_graphrag.py
  - M "\347\237\245\350\257\206\345\272\223\347\256\241\347\220\206\345\231\250.py"

---

## 🚀 快速启动

### 启动知识库管理器
```bash
cd /Users/tianmac/vscode/造价投标文件生成
.venv312/bin/python -m streamlit run 知识库管理器.py
```

### 手动构建索引
```bash
# 设置 API keys
export GRAPHRAG_API_KEY=sk-2ac3845be7f04f438df165efc4c0ca5c
export EMBEDDING_API_KEY=sk-17745e25a6b74f4994de3b8b42341b57

# 启动索引
cd /Volumes/SSD/知识库
/Users/tianmac/vscode/造价投标文件生成/.venv312/bin/python -m graphrag index --root .
```

### 更新上下文
```bash
# 自动检测并更新 CLAUDE.md
python auto_update_context.py
```

---

## 🐛 常见问题

### Q: GraphRAG 索引很慢？
A: 正常现象，extract graph 阶段最耗时。预计需要 40-50 小时完成全部索引。

### Q: 如何查看索引是否完成？
A: 检查输出文件，应包含 6 个 parquet 文件：
```bash
ls -lh /Volumes/SSD/知识库/output/*.parquet
```

### Q: 搜索结果不准确？
A: 可能需要：
1. 等待索引完全完成
2. 检查 community_reports.parquet 是否生成（深度搜索必需）

---

## 📞 协作指南

### AI 协作时
1. **开始工作前**: 阅读本文档了解当前状态
2. **完成任务后**: 运行 `python auto_update_context.py` 更新上下文
3. **遇到问题**: 在 WORK_LOG.md 中记录

### 多 AI 注意事项
- ⚠️ 避免同时修改同一文件
- ✅ 使用 Git 分支隔离工作
- ✅ 重要修改前先备份

---

**最后更新**: 2026-01-19 18:09
**维护者**: tianmac
**项目阶段**: GraphRAG 索引构建中
