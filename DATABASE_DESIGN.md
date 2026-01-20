# 预算/报价管理系统 - 数据库设计

> 设计原则：**数据库 + 知识库混合存储**

---

## 💾 核心表结构

### 1. `quotations` - 报价主表

```sql
CREATE TABLE quotations (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL,          -- 项目名称
    project_code VARCHAR(100),                   -- 项目编号
    tender_no VARCHAR(100),                      -- 招标编号

    -- 文件信息
    file_name VARCHAR(255) NOT NULL,             -- 原始文件名
    file_path VARCHAR(500) NOT NULL,             -- 文件存储路径
    file_type VARCHAR(20),                       -- PDF/Excel/Word
    file_size BIGINT,                            -- 文件大小（字节）

    -- 金额信息
    total_price DECIMAL(14,2),                   -- 投标总价
    currency VARCHAR(10) DEFAULT 'CNY',          -- 币种

    -- 状态管理
    status VARCHAR(20) DEFAULT 'draft',          -- draft(草稿)/submitted(已提交)/won(中标)/lost(未中标)

    -- 元数据
    bidder_name VARCHAR(200),                    -- 投标人
    submit_date DATE,                            -- 提交日期

    -- 知识库集成
    kb_indexed BOOLEAN DEFAULT FALSE,            -- 是否已加入知识库
    kb_doc_id VARCHAR(100),                      -- 知识库文档ID

    -- 时间戳
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    -- 索引
    CONSTRAINT idx_project_name ON quotations(project_name),
    CONSTRAINT idx_status ON quotations(status),
    CONSTRAINT idx_submit_date ON quotations(submit_date)
);
```

### 2. `quotation_items` - 报价明细表

```sql
CREATE TABLE quotation_items (
    id SERIAL PRIMARY KEY,
    quotation_id INTEGER NOT NULL,               -- 关联报价主表
    seq_no INTEGER,                              -- 序号

    -- 项目信息
    item_code VARCHAR(100),                      -- 项目编码
    item_name TEXT NOT NULL,                      -- 项目名称
    unit VARCHAR(20),                            -- 计量单位
    quantity DECIMAL(10,2),                       -- 工程数量

    -- 金额信息
    unit_price DECIMAL(10,2),                    -- 单价
    total_price DECIMAL(12,2),                   -- 合价

    -- 分类
    category VARCHAR(50),                         -- 分部分项/措施/其他

    -- 备注
    remarks TEXT,

    -- 外键
    CONSTRAINT fk_quotation
        FOREIGN KEY (quotation_id)
        REFERENCES quotations(id) ON DELETE CASCADE,

    -- 索引
    CONSTRAINT idx_quotation_id ON quotation_items(quotation_id),
    CONSTRAINT idx_item_code ON quotation_items(item_code)
);
```

### 3. `documents` - 通用文档表

```sql
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,

    -- 文件信息
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    file_type VARCHAR(20),                       -- 报价/标书/图纸/合同

    -- 项目关联
    project_id INTEGER,                           -- 关联项目（如果有）
    quotation_id INTEGER,                         -- 关联报价（如果有）

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,
    kb_doc_id VARCHAR(100),

    -- 元数据
    file_size BIGINT,
    upload_time TIMESTAMP DEFAULT NOW(),

    -- 外键
    CONSTRAINT fk_quotation_doc
        FOREIGN KEY (quotation_id)
        REFERENCES quotations(id) ON DELETE SET NULL
);
```

### 4. `projects` - 项目表（可选）

```sql
CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL,
    project_code VARCHAR(100),

    -- 项目信息
    location VARCHAR(200),                       -- 建设地点
    owner VARCHAR(200),                          -- 建设单位
    budget DECIMAL(14,2),                        -- 预算金额

    -- 时间
    start_date DATE,
    end_date DATE,

    -- 状态
    status VARCHAR(20) DEFAULT 'planning',       -- planning(策划)/tendering(招标)/construction(施工)/completed(竣工)

    created_at TIMESTAMP DEFAULT NOW()
);
```

---

## 🔗 关系图

```
projects (项目表)
    │
    ├──── 1:N ───> quotations (报价表)
    │                   │
    │                   └──── 1:N ───> quotation_items (报价明细)
    │
    └──── 1:N ───> documents (通用文档表)
                        │
                        └──── N:1 ───> quotations (报价文档)
```

---

## 📤 上传与解析流程

### 方案 A: 自动解析 PDF 表格 ⭐ 推荐

```python
# api/quotation_parser.py
import pdfplumber
import pandas as pd

def parse_quotation_pdf(file_path: str) -> dict:
    """解析报价 PDF"""

    # 1. 提取表格
    with pdfplumber.open(file_path) as pdf:
        tables = pdf.pages[0].extract_tables()

    # 2. 解析为 DataFrame
    df = pd.DataFrame(tables[0])

    # 3. 提取关键字段
    total_price = extract_total_price(df)  # 提取总价
    items = parse_items(df)                  # 解析明细项

    # 4. 返回结构化数据
    return {
        "project_name": extract_project_name(df),
        "total_price": total_price,
        "items": items
    }

def save_to_database(parsed_data: dict, file_path: str):
    """保存到数据库"""

    # 1. 创建报价主记录
    quotation = Quotation(
        project_name=parsed_data["project_name"],
        file_name=os.path.basename(file_path),
        file_path=file_path,
        total_price=parsed_data["total_price"]
    )
    db.add(quotation)
    db.flush()

    # 2. 创建明细记录
    for item in parsed_data["items"]:
        db.add(QuotationItem(
            quotation_id=quotation.id,
            item_code=item["code"],
            item_name=item["name"],
            unit_price=item["unit_price"],
            total_price=item["total_price"]
        ))

    db.commit()

    # 3. 异步加入知识库索引
    index_to_kb.delay(file_path, quotation.id)
```

### 方案 B: 手动录入补充

```python
# 前端提供表单，允许用户修正自动解析的结果
```

---

## 🔍 查询场景

### 场景 1: 查找某个项目的所有报价

```sql
SELECT q.project_name, q.total_price, d.file_name
FROM quotations q
LEFT JOIN documents d ON d.quotation_id = q.id
WHERE q.project_name LIKE '%二次供水%'
ORDER BY q.submit_date DESC;
```

### 场景 2: 对比不同投标人的报价

```sql
SELECT
    bidder_name,
    total_price,
    submit_date
FROM quotations
WHERE project_name = '长春市居民二次供水设施改造工程'
ORDER BY total_price ASC;
```

### 场景 3: 统计总投标金额

```sql
SELECT
    DATE_TRUNC('month', submit_date) as month,
    COUNT(*) as count,
    SUM(total_price) as total_amount
FROM quotations
WHERE status = 'submitted'
GROUP BY month
ORDER BY month DESC;
```

### 场景 4: 查找特定的材料价格

```sql
SELECT
    qi.item_name,
    AVG(qi.unit_price) as avg_price,
    MIN(qi.unit_price) as min_price,
    MAX(qi.unit_price) as max_price
FROM quotation_items qi
JOIN quotations q ON qi.quotation_id = q.id
WHERE qi.item_name LIKE '%水泵%'
GROUP BY qi.item_name
ORDER BY avg_price DESC;
```

---

## 🧠 知识库集成

### 何时使用知识库？

| 场景 | 存储方案 | 原因 |
|------|---------|------|
| 精确查询报价总额 | 数据库 | 结构化查询 |
| 搜索特定材料价格 | 数据库 | 精确匹配 |
| 查找报价中的技术条款 | 知识库 | 语义搜索 |
| 分析报价策略 | 知识库 | 深度理解 |
| 比对不同项目要求 | 知识库 | 关联分析 |

### 混合查询示例

```python
# Step 1: 从数据库查找所有相关报价
quotations = db.query(Quotation).filter(
    Quotation.project_name.like('%二次供水%')
).all()

# Step 2: 从知识库获取深度分析
kb_results = kb.search("二次供水设施的投标要求", mode="graphrag")

# Step 3: 合并结果返回
return {
    "quotations": quotations,      # 结构化数据
    "analysis": kb_results,       # 语义分析
    "recommendations": ai_analyze() # AI 建议
}
```

---

## 📋 API 设计

### 报价管理 API

```python
from fastapi import APIRouter, UploadFile

router = APIRouter(prefix="/api/quotations")

@router.post("/upload")
async def upload_quotation(
    file: UploadFile,
    background_tasks: BackgroundTasks
):
    """上传报价文件"""
    # 1. 保存文件
    file_path = save_file(file)

    # 2. 解析 PDF
    parsed = parse_quotation_pdf(file_path)

    # 3. 保存到数据库
    quotation = save_to_db(parsed, file_path)

    # 4. 异步加入知识库
    background_tasks.add_task(index_to_kb, file_path, quotation.id)

    return {"quotation_id": quotation.id, "status": "indexed"}

@router.get("/")
async def list_quotations(
    project_name: str = None,
    status: str = None,
    page: int = 1,
    page_size: int = 20
):
    """查询报价列表"""
    query = db.query(Quotation)

    if project_name:
        query = query.filter(Quotation.project_name.like(f"%{project_name}%"))
    if status:
        query = query.filter(Quotation.status == status)

    return paginate(query, page, page_size)

@router.get("/{quotation_id}")
async def get_quotation(quotation_id: int):
    """获取报价详情"""
    quotation = db.get(Quotation, quotation_id)
    items = db.query(QuotationItem).filter_by(quotation_id=quotation_id).all()

    return {
        "quotation": quotation,
        "items": items
    }

@router.get("/{quotation_id}/compare")
async def compare_quotations(project_name: str):
    """对比同一项目的不同报价"""
    quotations = db.query(Quotation).filter_by(project_name=project_name).all()

    comparison = {
        "prices": [q.total_price for q in quotations],
        "bidders": [q.bidder_name for q in quotations],
        "difference": max(q.total_price for q in quotations) - min(q.total_price for q in quotations)
    }

    return comparison
```

---

## 🎯 实施建议

### 优先级 1: 数据库表创建
```sql
-- 执行 SQL 创建表
CREATE TABLE quotations (...);
CREATE TABLE quotation_items (...);
```

### 优先级 2: PDF 解析功能
```python
# 安装依赖
pip install pdfplumber pandas openpyxl

# 实现解析器
# api/quotation_parser.py
```

### 优先级 3: 集成到前端
```typescript
// 在 React 中添加报价管理页面
// src/pages/quotations/QuotationManage.tsx
```

---

## 📦 完整功能清单

### 报价管理功能
- ✅ 上传报价文件（PDF/Excel）
- ✅ 自动解析表格数据
- ✅ 手动修正解析结果
- ✅ 查询报价列表
- ✅ 对比不同报价
- ✅ 统计分析（按项目/时间/投标人）
- ✅ 导出报表

### 知识库功能
- ✅ 语义搜索技术条款
- ✅ 分析报价策略
- ✅ 推荐类似项目
- ✅ 知识图谱展示

---

**总结**：

1. **数据库**: 存储结构化数据（金额、数量、状态）
2. **知识库**: 存储非结构化内容（技术条款、说明）
3. **结合使用**: 精确查询用数据库，语义搜索用知识库

需要我开始实施吗？
