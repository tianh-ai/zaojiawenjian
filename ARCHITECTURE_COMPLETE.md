# 知识库管理系统 - 完整架构设计

> 页面、后端、数据、关系的完整映射

---

## 📊 系统架构总览

```
┌──────────────┐
│   前端        │
│  (Streamlit)   │
└──────┬───────┘
       │
       ├────────────────┐
       │                │
       ▼                ▼
┌──────────────┐  ┌──────────────┐
│  页面 1:      │  │  页面 2:      │
│  AI 对话      │  │  系统管理    │
└──────┬───────┘  └──────┬───────┘
       │                │
       │                │
       ▼                ▼
┌──────────────────────────────┐
│          FastAPI 后端          │
├──────────────────────────────┤
│  • ai_chat_api.py               │
│  • shortcuts_api.py             │
│  • search_api.py                │
│  • documents_api.py             │
│  • queue_api.py                 │
│  • users_api.py                 │
│  • settings_api.py              │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│          服务层 (Service)       │
├──────────────────────────────┤
│  • AutoProcessor             │
│  • SearchEngine               │
│  │  ├─ FTS5Engine              │
│  │  └─ GraphRAGEngine           │
│  • AIChatService              │
│  • UserManager                │
│  └── IndexManager              │
└──────────┬───────────────────┘
           │
           ▼
┌──────────────────────────────┐
│          数据层                 │
├──────────────────────────────┘
│  • SQLite (documents.db)         │
│  • FTS5 (fts_index.db)            │
│  │  └─ 全文搜索索引              │
│  • GraphRAG (output/*.parquet)      │
│  │  └─ 知识图谱                   │
│  • File System (upload/, input/)   │
└──────────────────────────────┘
```

---

## 💬 页面 1：AI 对话主页

### 功能 → 后端映射

#### 1.1 大模型对话
```
┌─────────────────────────────────┐
│  前端: AI 对话区                │
├─────────────────────────────────┤
│  平台切换: DeepSeek/ChatGPT/Kimi  │
│  知识库增强: 智能/手动/关闭       │
│  相关文档推荐侧边栏              │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/ai/*                  │
├─────────────────────────────────┤
│  POST /api/ai/chat                │
│    ↓                               │
│  网页端模式:                      │
│  • 返回 iframe HTML 嵌入代码       │
│  • 支持平台切换                  │
│                                     │
│  POST /api/ai/chat-api            │
│  ↓                               │
│  API 模式:                       │
│  • 接收用户消息                    │
│  • 调用知识库搜索 (上下文)       │
│  • 注入相关文档到提示词           │
│  • 调用 DeepSeek/ChatGPT API      │
│  • 流式返回 AI 回复               │
│                                     │
│  GET /api/ai/recommend/{query}    │
│  ↓                               │
│  知识库智能推荐                   │
│  • 实时搜索相关文档               │
│  • 返回 Top 5 文档                 │
└─────────────────────────────────┘
```

#### 1.2 快捷操作
```
┌─────────────────────────────────┐
│  前端: 快捷操作区                │
├─────────────────────────────────┤
│  分类: [招标分析 ▼]              │
│    ├─ 快捷键 1: 技术要求分析     │
│    ├─ 快捷键 2: 资质条件检查     │
│    └─ 快捷键 3: 评分标准梳理     │
│                                     │
│  点击快捷键 → 显示提示词预览      │
│  [📋 复制] [✏️ 编辑] [🚀 发送]    │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/shortcuts/*            │
├─────────────────────────────────┤
│  GET /api/shortcuts                │
│  • 返回分类列表 (shortcuts.json)   │
│                                     │
│  GET /api/shortcuts/{id}            │
│  • 返回快捷键详情                 │
│  • 包含提示词模板                 │
│                                     │
│  POST /api/shortcuts/{id}/copy      │
│  • 复制提示词到输入框             │
│  • 不自动发送                      │
│                                     │
│  POST /api/shortcuts/{id}/send      │
│  • 复制 + 发送给 AI                │
│                                     │
│  (管理页面编辑)                     │
│  POST /api/shortcuts                │
│  PUT /api/shortcuts/{id}            │
│  DELETE /api/shortcuts/{id}          │
└─────────────────────────────────┘
```

#### 1.3 知识库搜索
```
┌─────────────────────────────────┐
│  前端: 搜索区                    │
├─────────────────────────────────┤
│  搜索框: "投标人资质"               │
│  模式: ☑ FTS5  ☑ GraphRAG           │
│  [搜索] 按钮                       │
│  搜索结果: 文档列表                 │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/search                 │
├─────────────────────────────────┤
│  POST /api/search                  │
│    ↓                               │
│  {                               │
│    "query": "投标人资质",           │
│    "mode": "fts5",                │
│    "limit": 10                    │
│  }                               │
│    ↓                               │
│  调用 SearchEngine               │
│  ├─ FTS5Engine                   │
│  │  └─ fts_index.db            │
│  └─ GraphRAGEngine               │
│     └─ output/ *.parquet          │
│                                     │
│  返回: {                         │
│    "results": [...],               │
│    "total": 156,                  │
│    "mode": "fts5",                │
│    "time": 0.05                   │
│  }                               │
└─────────────────────────────────┘
```

---

## ⚙️ 页面 2：系统管理

### 功能 → 后端映射

#### 2.1 文档管理
```
┌─────────────────────────────────┐
│  前端: 文档管理区                │
├─────────────────────────────────┤
│  [上传文档] 按钮                   │
│  ├─ 拖拽上传                       │
│  └─ 文件选择器                     │
│                                     │
│  文档列表: 635 个文档               │
│  ├─ 分页: 1-50 / 50               │
│  ├─ 搜索: 按名称/日期/类型           │
│  ├─ 过滤: 已索引/处理中/待处理       │
│  └─ 操作: 查看/删除                 │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/documents/*             │
├─────────────────────────────────┤
│  POST /api/documents/upload        │
│    ↓                               │
│  • 接收文件                        │
│  • 保存到 upload/                  │
│  • 提交到 AutoProcessor          │
│  • 返回 {document_id, status}      │
│                                     │
│  GET /api/documents               │
│  • 支持分页 (page, per_page)       │
│  • 支持搜索 (query)                │
│  • 支持过滤 (status, type)          │
│  • 支持权限过滤 (User: 仅自己的) │
│  • 返回文档列表                    │
│                                     │
│  GET /api/documents/{id}            │
│  • 返回文档详情                    │
│  • 包含解析结果、索引状态          │
│                                     │
│  DELETE /api/documents/{id}          │
│  • 删除文件                        │
│  • 从数据库删除记录                │
│  • 从 GraphRAG 索引删除            │
│  • 从 FTS5 索引删除               │
└─────────────────────────────────┘
```

#### 2.2 任务队列
```
┌─────────────────────────────────┐
│  前端: 任务队列区                │
├─────────────────────────────────┤
│  状态栏:                          │
│  • 正在处理: 导入招标文件.pdf      │
│  • 队列中: 127 个文档               │
│  • 已完成: 508 个                   │
│                                     │
│  进度条: ████████░░░░ 80%          │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/queue/*                 │
├─────────────────────────────────┤
│  GET /api/queue/status             │
│  ↓                               │
│  • 查询 processing_logs 表          │
│  • 统计各状态任务数量              │
│  • 返回 {processing, queued, done}  │
│                                     │
│  GET /api/queue/tasks             │
│  • 返回任务列表                    │
│  • 支持按状态过滤                  │
│                                     │
│  POST /api/queue/clear             │
│  • 清空队列                        │
│  • 仅管理员                        │
└─────────────────────────────────┘
```

#### 2.3 索引状态监控
```
┌─────────────────────────────────┐
│  前端: 索引状态区                │
├─────────────────────────────────┤
│  🔄 GraphRAG 索引运行中            │
│  进度: 7,228 / 67,614 (10.7%)       │
│  阶段: extract graph                │
│  预计剩余: 40 小时                  │
│  [查看日志] [重启索引]             │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/index/*                 │
├─────────────────────────────────┤
│  GET /api/index/status             │
│  ↓                               │
│  • 检查 GraphRAG 进程状态          │
│  • 解析日志文件                    │
│  • 计算进度百分比                │
│  • 返回 {progress, stage, eta}    │
│                                     │
│  GET /api/index/logs              │
│  ↓                               │
│  • 读取日志文件 (tail -n 50)      │
│  • 返回最近日志                    │
│                                     │
│  POST /api/index/restart          │
│  ↓                               │
│  • 重启 GraphRAG 索引              │
│  • 仅管理员                        │
└─────────────────────────────────┘
```

#### 2.4 用户管理
```
┌─────────────────────────────────┐
│  前端: 用户管理区                │
├─────────────────────────────────┤
│  用户列表表格:                     │
│  ├─ 用户名                       │
│  ├─ 角色 (admin/user)              │
│  ├─ 上传文档数                   │
│  ├─ 创建时间                     │
│  ├─ 最后登录                     │
│  └─ 操作: [编辑] [删除]           │
│                                     │
│  [新建用户] 按钮                   │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/users/*                  │
├─────────────────────────────────┤
│  GET /api/users                   │
│  ↓                               │
│  • 查询 users 表                   │
│  • 返回用户列表                    │
│  • (管理员权限)                  │
│                                     │
│  POST /api/users                  │
│  ↓                               │
│  • 创建新用户                      │
│  • bcrypt 加密密码                 │
│  • 设置角色 (admin/user)            │
│  • (管理员权限)                  │
│                                     │
│  PUT /api/users/{id}               │
│  ↓                               │
│  • 更新用户信息                    │
│  • 修改权限                        │
│  • (管理员权限)                  │
│                                     │
│  DELETE /api/users/{id}            │
│  ↓                               │
│  • 删除用户                        │
│  • (管理员权限)                  │
└─────────────────────────────────┘
```

#### 2.5 系统设置
```
┌─────────────────────────────────┐
│  前端: 系统设置区                │
├─────────────────────────────────┤
│  大模型配置:                        │
│  ├─ 平台选择                      │
│  ├─ API Key 输入                   │
│  └─ 模型选择                      │
│                                     │
│  知识库集成:                        │
│  ├─ 集成模式选择                  │
│  ├─ 相关度阈值                    │
│  └─ 最大推荐数                    │
│                                     │
│  自动处理器配置:                    │
│  ├─ 大文件阈值                    │
│  ├─ 去重策略                      │
│  └─ 分解大小                      │
└─────────────────────────────────┘
           ↓
┌─────────────────────────────────┐
│  后端: /api/settings/*              │
├─────────────────────────────────┤
│  GET /api/settings                 │
│  ↓                               │
│  • 返回所有配置                    │
│  • 包括 LLM、知识库、处理器配置   │
│                                     │
│  PUT /api/settings/llm             │
│  ↓                               │
│  • 更新大模型配置                  │
│  • provider / model / api_key       │
│  • 保存到 llm_config.json          │
│  • (管理员权限)                  │
│                                     │
│  PUT /api/settings/kb              │
│  ↓                               │
│  • 更新知识库集成配置              │
│  • integration_mode / threshold   │
│  • 保存到 settings.yaml            │
│  • (管理员权限)                  │
│                                     │
│  PUT /api/settings/auto-processor │
│  ↓                               │
│  • 更新自动处理器配置              │
│  • chunk_size / thresholds       │
│  • 保存到 config.json              │
│  • (管理员权限)                  │
└─────────────────────────────────┘
```

---

## 🔄 页面间关系

### 页面 1 → 页面 2
```
场景: 用户在使用页发现需要管理
┌─────────────────────────────────┐
│  页面 1: AI 对话                  │
│  ├─ [⚙️ 系统管理] 按钮            │
│  └─ 点击 → 切换到页面 2          │
└─────────────────────────────────┘

关系: 导航关系
```

### 页面 2 → 页面 1
```
场景: 管理员修改配置
┌─────────────────────────────────┐
│  页面 2: 系统管理                │
│  ├─ 编辑快捷操作                  │
│  ├─ 保存配置                       │
│  └─ 配置生效 → 页面 1 自动更新   │
└─────────────────────────────────┘

关系: 配置关系
```

### 数据共享关系
```
┌─────────────────┐     ┌─────────────────┐
│  页面 1        │     │  页面 2        │
└────────┬────────┘     └────────┬────────┘
         │                     │
         └──────────┬──────────┘
                    │
                    ▼
         ┌─────────────────────┐
         │   SQLite 数据库      │
         │   ├─ documents      │
         │   ├─ shortcuts      │
         │   ├─ users          │
         │   └─ processing_logs│
         └─────────────────────┘
```

---

## 🔐 权限关系

### 基于角色的页面访问

| 功能 | Guest | User | Admin |
|------|-------|------|--------|
| **页面 1: AI 对话** |      |      |        |
| ├─ AI 对话 | ✅ | ✅ | ✅ |
| ├─ 知识库搜索 | ✅ | ✅ | ✅ |
| ├─ 使用快捷操作 | ❌ | ✅ | ✅ |
| ├─ 自定义提示词 | ❌ | ✅ | ✅ |
| └─ 查看相关文档 | ✅ | ✅ | ✅ |
| **页面 2: 系统管理** |      |      |        |
| ├─ 访问页面 | ❌ | ✅ | ✅ |
| ├─ 上传文档 | ❌ | ✅ | ✅ |
| ├─ 查看所有文档 | ❌ | ❌ | ✅ |
| ├─ 查看自己的文档 | ❌ | ✅ | ✅ |
| ├─ 任务队列监控 | ❌ | ❌ | ✅ |
| ├─ 索引状态监控 | ❌ | ❌ | ✅ |
| ├─ 快捷操作管理 | ❌ | ❌ | ✅ |
| └─ 系统设置 | ❌ | ❌ | ✅ |

---

## 📊 数据流转关系

### 文档处理流程
```
用户在页面 2 上传文档
  ↓
POST /api/documents/upload
  ↓
documents_api.py 保存到 upload/
  ↓
AutoProcessor 自动处理
  ├─ 计算 MD5 hash
  ├─ 去重检测 (查询数据库)
  ├─ 解析文档 (PDF/DOCX/图片)
  ├─ 大文件分解 (>10MB)
  ├─ 存入 documents 表
  └─ 添加到 input/ 目录
  ↓
GraphRAG 自动检测 input/
  ├─ 读取新文件
  ├─ 生成索引 (*.parquet)
  └─ 更新 fts_index.db
  ↓
页面 1 搜索可用
```

### 快捷操作编辑流程
```
管理员在页面 2 编辑快捷操作
  ↓
PUT /api/shortcuts/{id}
  ↓
shortcuts_api.py 更新 shortcuts.json
  ↓
页面 1 读取 shortcuts.json
  ↓
快捷操作区自动更新（实时）
```

---

## 🗄️ 数据库表关系

### ER 图
```
users (用户表)
  │
  └── documents (文档表, 通过 uploader_id)
       │
       ├──────────┐
       │          │
       ▼          ▼
   shortcuts    processing_logs
```

### 表结构
```sql
-- 用户表
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE,
    password_hash TEXT,
    role TEXT,  -- 'admin' | 'user'
    created_at TIMESTAMP
);

-- 文档表
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_hash TEXT UNIQUE,
    file_type TEXT,
    content TEXT,
    page_count INTEGER,
    ocr_used BOOLEAN DEFAULT 0,
    status TEXT DEFAULT 'pending',  -- pending/processing/completed/failed
    kb_indexed BOOLEAN DEFAULT 0,
    fts_indexed BOOLEAN DEFAULT 0,
    uploader_id INTEGER,
    processed_at TIMESTAMP,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    FOREIGN KEY (uploader_id) REFERENCES users(id),
    UNIQUE(file_hash)
);

-- 快捷操作表
CREATE TABLE shortcuts (
    id INTEGER PRIMARY KEY,
    category_id INTEGER,
    title TEXT,
    prompt TEXT,
    variables TEXT,  -- JSON: ["file_content", "project_name"]
    usage_count INTEGER DEFAULT 0,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

-- 处理日志表
CREATE TABLE processing_logs (
    id INTEGER PRIMARY KEY,
    document_id INTEGER,
    action TEXT,  -- received/dedup/parsed/split/stored/queued
    status TEXT,  -- success/failed/skipped
    message TEXT,
    created_at TIMESTAMP,
    FOREIGN KEY (document_id) REFERENCES documents(id)
);
```

---

## 🎯 API 端点完整清单

### 页面 1 使用
```
# AI 对话
POST   /api/ai/chat              # 网页端模式（返回 iframe）
POST   /api/ai/chat-api         # API 模式（调用大模型）
GET    /api/ai/recommend/{query}  # 知识库推荐
POST   /api/ai/send             # 发送消息到 AI

# 搜索
POST   /api/search                # 知识库搜索
GET    /api/search/history       # 搜索历史

# 快捷操作
GET    /api/shortcuts            # 获取快捷操作列表
GET    /api/shortcuts/{id}        # 获取快捷键详情
POST   /api/shortcuts/{id}/copy  # 复制到输入框
POST   /api/shortcuts/{id}/send  # 复制并发送
```

### 页面 2 管理
```
# 文档管理
POST   /api/documents/upload    # 上传文档
GET    /api/documents           # 文档列表（分页、搜索、过滤）
GET    /api/documents/{id}       # 文档详情
DELETE /api/documents/{id}     # 删除文档
GET    /api/documents/{id}/content  # 获取内容

# 任务队列
GET    /api/queue/status      # 队列状态
GET    /api/queue/tasks       # 任务列表
POST   /api/queue/clear       # 清空队列

# 索引管理
GET    /api/index/status       # 索引状态
GET    /api/index/logs         # 索引日志
POST   /api/index/restart     # 重启索引

# 用户管理
GET    /api/users              # 用户列表
POST   /api/users             # 创建用户
PUT    /api/users/{id}         # 更新用户
DELETE /api/users/{id}       # 删除用户

# 系统设置
GET    /api/settings           # 获取所有配置
PUT    /api/settings/llm        # 更新大模型配置
PUT    /api/settings/kb          # 更新知识库配置
PUT    /api/settings/auto-processor  # 更新自动处理器配置
```

---

## 📝 总结

### 核心架构
- **2 个页面**：AI 对话（使用）+ 管理（后台）
- **FastAPI 后端**：统一的 API 层
- **单一数据源**：SQLite 数据库
- **自动处理**：后台 AutoProcessor

### 页面职责
- **页面 1**：日常工作，使用频率 90%
- **页面 2**：系统管理，使用频率 10%

### 数据关系
- 页面共享数据库
- 页面 2 配置 → 页面 1 生效
- 文档上传 → 自动索引 → 页面 1 可搜索

---

**这个架构文档现在明确了所有关系，可以开始实现吗？**
