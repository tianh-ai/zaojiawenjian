# 自动文档处理系统设计

> 自动解析、去重、索引、存储，全程无提示

---

## 🎯 核心需求

### 用户体验
```
用户拖入/选择文件
  ↓
【静默处理，无任何提示】
  ↓
文档自动：
  • 解析（PDF/DOCX/图片 → 文本）
  • 去重检测
  • 分解大文件
  • 存入数据库
  • 添加到索引队列
  ↓
完成（无干扰）
```

**关键**：
- ❌ 不询问"是否处理"
- ❌ 不提示"文件重复"
- ❌ 不显示进度条
- ✅ 静默处理，完全自动化

---

## 🔄 处理流程

### 完整流程图
```
文件上传
  ↓
┌─────────────────────────────────┐
│ 1. 文件接收                      │
│    • 保存到临时目录               │
│    • 计算文件 Hash (MD5)          │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 2. 去重检测                      │
│    • 查询数据库: Hash 是否存在  │
│    • 存在？→ 跳过（静默）          │
│    • 不存在？→ 继续              │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 3. 文档解析                      │
│    • PDF → pdfplumber             │
│    • DOCX → python-docx           │
│    • 图片 → PaddleOCR             │
│    • TXT → 直接读取               │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 4. 内容处理                      │
│    • 清洗文本                     │
│    • 删除空白页                   │
│    • OCR 后处理                  │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 5. 大文件分解                    │
│    • 文件 > 10MB → 分块           │
│    • 按章节/页码分割               │
│    • 每块独立处理                │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 6. 存入数据库                    │
│    • documents 表                  │
│    • 文件元数据                   │
│    • 解析结果                     │
└─────────────────────────────────┘
  ↓
┌─────────────────────────────────┐
│ 7. 添加到索引队列                │
│    • 写入 input/ 目录             │
│    • GraphRAG 自动检测            │
│    • FTS5 自动更新                │
└─────────────────────────────────┘
  ↓
完成（用户无感知）
```

---

## 🗄️ 数据库设计

### documents 表
```sql
CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    -- 文件信息
    file_name TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size INTEGER,
    file_hash TEXT UNIQUE,  -- MD5 hash，用于去重
    file_type TEXT,  -- pdf/docx/txt/image

    -- 内容信息
    content TEXT,  -- 解析后的文本内容
    page_count INTEGER,  -- 页数
    ocr_used BOOLEAN DEFAULT 0,  -- 是否使用了 OCR

    -- 处理状态
    status TEXT DEFAULT 'pending',  -- pending/processing/completed/failed
    processed_at TIMESTAMP,

    -- 索引状态
    kb_indexed BOOLEAN DEFAULT 0,
    fts_indexed BOOLEAN DEFAULT 0,
    indexed_at TIMESTAMP,

    -- 元数据
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- 错误信息（如果失败）
    error_message TEXT,

    UNIQUE(file_hash)  -- 防止重复
);
```

### processing_logs 表（后台日志，不显示给用户）
```sql
CREATE TABLE processing_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER,
    action TEXT,  -- received/dedup/parsed/split/stored/queued
    status TEXT,  -- success/failed/skipped
    message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (document_id) REFERENCES documents(id)
);
```

---

## 🔧 实现方案

### 方案 A：后台 Worker 进程（推荐）

#### 架构
```
首页上传
  ↓
文件 → 临时目录
  ↓
写入 documents 表 (status=pending)
  ↓
后台进程检测到新文件
  ↓
自动处理流程
```

#### 代码结构
```python
# auto_processor.py
class AutoDocumentProcessor:
    """自动文档处理器"""

    def __init__(self):
        self.db_path = "database/documents.db"
        self.input_dir = "/Volumes/SSD/知识库/input"

    async def process_file(self, file_path: str):
        """处理单个文件（无提示）"""

        # 1. 计算文件 hash
        file_hash = self.calculate_hash(file_path)

        # 2. 去重检测（静默）
        if self.is_duplicate(file_hash):
            return  # 静默跳过

        # 3. 解析文档
        content = self.parse_document(file_path)

        # 4. 大文件分解
        chunks = self.split_if_large(content, file_path)

        # 5. 存入数据库
        doc_id = self.save_to_database(file_path, file_hash, content)

        # 6. 添加到索引队列
        self.add_to_index_queue(file_path, doc_id)

        # 7. 完成（无提示）

    def is_duplicate(self, file_hash: str) -> bool:
        """去重检测"""
        # 查询数据库
        result = self.db_query(
            "SELECT id FROM documents WHERE file_hash = ?",
            (file_hash,)
        )
        return result is not None

    def parse_document(self, file_path: str) -> str:
        """解析文档（根据类型）"""
        ext = Path(file_path).suffix.lower()

        if ext == '.pdf':
            return self.parse_pdf(file_path)
        elif ext == '.docx':
            return self.parse_docx(file_path)
        elif ext in ['.jpg', '.png', '.jpeg']:
            return self.parse_image(file_path)
        elif ext == '.txt':
            return self.parse_txt(file_path)
        else:
            return ""

    def split_if_large(self, content: str, file_path: str) -> list:
        """大文件分解"""
        file_size = Path(file_path).stat().st_size

        # 小于 10MB：不分解
        if file_size < 10 * 1024 * 1024:
            return [content]

        # 大于 10MB：按章节分解
        # 简单实现：按字数分割
        chunk_size = 50000  # 50k 字符
        chunks = []

        for i in range(0, len(content), chunk_size):
            chunk = content[i:i+chunk_size]
            chunks.append({
                'content': chunk,
                'chunk_index': len(chunks),
                'total_chunks': len(content) // chunk_size + 1
            })

        return chunks

    def add_to_index_queue(self, file_path: str, doc_id: int):
        """添加到索引队列（无提示）"""
        # 复制文件到 input 目录
        target_path = f"/Volumes/SSD/知识库/input/{Path(file_path).name}"
        shutil.copy(file_path, target_path)

        # GraphRAG 和 FTS5 会自动检测
        # GraphRAG watchdog 会监控 input/ 目录
        # FTS5 会在文件添加后自动更新索引
```

#### 后台 Worker
```python
# auto_worker.py
import asyncio
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class AutoFileHandler(FileSystemEventHandler):
    """文件监听处理器"""

    def __init__(self, processor):
        self.processor = processor
        self.processing = set()  # 正在处理的文件

    def on_created(self, event):
        """新文件创建时"""
        if event.is_directory:
            return

        file_path = event.src_path

        # 静默处理，不提示
        asyncio.create_task(self.processor.process_file(file_path))

    def on_moved(self, event):
        """文件移动到上传目录时"""
        if event.is_directory:
            return

        file_path = event.dest_path

        # 静默处理
        asyncio.create_task(self.processor.process_file(file_path))

# 启动后台监听
async def start_auto_processor():
    processor = AutoDocumentProcessor()
    handler = AutoFileHandler(processor)

    observer = Observer()
    observer.schedule(handler, "/path/to/upload/directory")
    observer.start()

    # 持续运行
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
```

---

### 方案 B：Streamlit 上传 + 后台处理

#### 上传页面
```python
def show_upload_area():
    """上传区域（无提示）"""

    # 文件上传组件
    uploaded_files = st.file_uploader(
        "上传文档",
        type=['pdf', 'docx', 'txt', 'png', 'jpg'],
        accept_multiple_files=True,
        label_visibility="collapsed"  # 隐藏标签
    )

    # 拖拽上传区
    st.markdown("""
    <div class="upload-zone">
        <p>📤 拖拽文件到此处，或选择文件</p>
        <p style="font-size: 12px; color: #888;">
            支持 PDF、DOCX、TXT、图片
        </p>
    </div>
    """, unsafe_allow_html=True)

    # 处理上传的文件（静默）
    if uploaded_files:
        for file in uploaded_files:
            # 保存到临时目录
            temp_path = save_temp_file(file)

            # 提交到后台队列（无提示）
            submit_to_queue(temp_path)

        # 不显示任何成功/失败提示
        st.rerun()
```

---

## 📊 处理状态监控

### 后台日志（仅管理员可见）
```python
# 在管理页显示
def show_processing_stats():
    """显示处理统计（管理员）"""

    stats = {
        'total_received': 156,
        'processed': 150,
        'skipped_duplicate': 5,
        'failed': 1,
        'pending': 0
    }

    st.write(f"📊 今日处理统计")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("接收", stats['total_received'])
    col2.metric("已处理", stats['processed'])
    col3.metric("跳过", stats['skipped_duplicate'])
    col4.metric("失败", stats['failed'])
```

### 日志文件
```python
# 记录到日志文件（不显示给用户）
import logging

logging.basicConfig(
    filename='logs/auto_processor.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

logger.info(f"文件 {file_path} 处理完成")
logger.info(f"文件 {file_path} 重复，跳过")
```

---

## 🎯 用户体验

### 首页上传区
```
┌─────────────────────────────────────────────────┐
│  📤 文档上传                                  │
├─────────────────────────────────────────────────┤
│                                                 │
│  ┌─────────────────────────────────────────┐   │
│  │                                         │   │
│  │     📄 拖拽文件到此处                │   │
│  │     或点击选择文件                     │   │
│  │                                         │   │
│  │     支持: PDF, DOCX, TXT, 图片       │   │
│  │                                         │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  [选择文件]  [选择文件夹]                     │
│                                                 │
└─────────────────────────────────────────────────┘
```

**无任何进度条、成功提示、失败提示**

---

## ⚙️ 配置

### auto_processor_config.json
```json
{
  "upload_dir": "/path/to/upload",
  "input_dir": "/Volumes/SSD/知识库/input",
  "db_path": "database/documents.db",

  "文件处理": {
    "auto_parse": true,
    "auto_dedup": true,
    "skip_duplicate": true,
    "large_file_threshold": 10485760,
    "chunk_size": 50000
  },

  "索引": {
    "auto_add_to_queue": true,
    "graphrag_enabled": true,
    "fts5_enabled": true
  },

  "日志": {
    "level": "INFO",
    "file": "logs/auto_processor.log",
    "show_to_user": false
  }
}
```

---

## 🚀 实施计划

### 第 1 步：数据库创建（30 分钟）
- 创建 documents 表
- 创建 processing_logs 表
- 添加索引

### 第 2 步：自动处理引擎（2 小时）
- 文档解析模块
- 去重检测
- 大文件分解
- 数据库存储

### 第 3 步：后台 Worker（1 小时）
- 文件监听
- 队列处理
- 错误重试

### 第 4 步：集成到首页（1 小时）
- 上传组件
- 无提示设计
- 后台处理启动

---

## 📝 总结

**核心特性**：
1. ✅ **自动化**：拖入即处理，无需确认
2. ✅ **静默**：无提示、无进度条、无打扰
3. ✅ **去重**：自动检测重复，静默跳过
4. ✅ **智能**：大文件自动分解
5. ✅ **后台**：Worker 进程处理，不阻塞界面

**用户体验**：
- 拖入文件 → 忘略 → 完成
- 全程无感知
- 需要查看状态？去管理页

---

需要我现在开始实现这个自动化系统吗？
