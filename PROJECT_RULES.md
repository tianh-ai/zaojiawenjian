# 造价投标文件生成系统 - 开发规则

> **最后更新**: 2026-01-20 09:57

> **说明**: 本文档从 `rules.json` 和当前系统状态自动生成，请使用命令行工具添加/修改规则。

---

## 🔴 高优先级规则（必须遵循）

### 通用规则

#### 智谱AI Rules规则

所有修改必须先阅读 AI_CONTEXT.md、PROJECT_RULES.md 和 ZHIPU_RULES.md，执行 ./reality_check.sh 和 ./check_design_docs.sh

_(更新于: 2026-01-20 09:57_)

#### 必须先读上下文

所有修改必须先阅读 AI_CONTEXT.md 和 PROJECT_RULES.md 了解当前状态

_(更新于: 2026-01-19 18:16_)

### GraphRAG 索引规则

#### 禁止停止 GraphRAG 索引

当前索引正在运行（PID 48499），禁止 kill 进程。索引支持断点续传，无需担心中断。

_(更新于: 2026-01-19 18:16_)

#### 禁止停止 GraphRAG 索引

当前索引正在运行（PID 48499），禁止 kill 进程。索引支持断点续传，无需重启。

_(更新于: N/A_)

## 🟡 中优先级规则（建议遵循）

### 通用规则

#### 更新上下文

完成任务后运行 python auto_update_context.py --generate-all 更新所有文档

_(更新于: 2026-01-19 18:16_)

## 🟢 低优先级规则（时间充裕时）

### 通用规则

#### 添加类型注解

为新函数添加类型注解，提高代码可维护性

_(更新于: 2026-01-19 18:16_)

## ⚠️ 常见陷阱

### ❌ 假设索引已完成

不要假设索引已完成，先用 ls /Volumes/SSD/知识库/output/*.parquet 检查输出文件

_(更新于: 2026-01-19 18:16_)

---

## 🛠️ 规则管理命令

### 添加规则
```bash
# 添加高优先级规则
python auto_update_context.py --add-rule high '规则标题' '规则内容' general

# 添加 GraphRAG 相关规则
python auto_update_context.py --add-rule high '规则标题' '规则内容' graphrag

# 添加陷阱提示
python auto_update_context.py --add-rule medium '标题' '内容' trap
```

### 更新所有文档
```bash
python auto_update_context.py --generate-all
```

这会同时更新:
- `AI_CONTEXT.md` (对话上下文)
- `PROJECT_RULES.md` (开发规则)

---

**最后更新**: 2026-01-20 09:57
**数据源**: `ai_context.json`, `rules.json` + 动态检测
