# 报价数据库功能设计

> 核心场景：管理成本、预算、市场价三种价格数据

---

## 📊 数据模型

### 核心概念

```
项目 (Project)
    │
    ├── 预算 (Budget)          - 招标控制价/预算金额
    │
    ├── 成本 (Cost)           - 实际成本/内部测算
    │
    └── 市场价 (MarketPrice)   - 市场参考价/竞品价格
```

---

## 🗄️ 数据库表结构

### 1. `projects` - 项目表

```sql
CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL,
    project_code VARCHAR(100),
    project_location VARCHAR(200),

    -- 时间
    tender_date DATE,
    construction_period VARCHAR(100),

    -- 状态
    status VARCHAR(20) DEFAULT 'planning',

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

### 2. `budgets` - 预算表

```sql
CREATE TABLE budgets (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 预算信息
    budget_name VARCHAR(200),                    -- 预算名称
    budget_type VARCHAR(50),                     -- 招标控制价/概算/预算

    -- 金额
    total_amount DECIMAL(14,2),                  -- 总金额

    -- 文件
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
```

### 3. `costs` - 成本表

```sql
CREATE TABLE costs (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 成本信息
    cost_name VARCHAR(200),                      -- 成本名称
    cost_type VARCHAR(50),                       -- 材料费/人工费/机械费

    -- 金额
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_amount DECIMAL(14,2),

    -- 文件
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
```

### 4. `market_prices` - 市场价表

```sql
CREATE TABLE market_prices (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 市场价信息
    price_name VARCHAR(200),                     -- 价格名称
    source VARCHAR(100),                         -- 来源（如：XX公司报价）
    price_type VARCHAR(50),                      -- 参考价/竞品价

    -- 金额
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_amount DECIMAL(14,2),

    -- 文件
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
```

### 5. `price_items` - 价格明细表（通用）

```sql
CREATE TABLE price_items (
    id SERIAL PRIMARY KEY,

    -- 关联三种价格表
    budget_id INTEGER,                           -- 预算明细
    cost_id INTEGER,                             -- 成本明细
    market_price_id INTEGER,                     -- 市场价明细

    -- 项目信息
    item_code VARCHAR(100),
    item_name TEXT NOT NULL,
    unit VARCHAR(20),
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_price DECIMAL(12,2),

    -- 分类
    category VARCHAR(50),
    remarks TEXT,

    FOREIGN KEY (budget_id) REFERENCES budgets(id) ON DELETE CASCADE,
    FOREIGN KEY (cost_id) REFERENCES costs(id) ON DELETE CASCADE,
    FOREIGN KEY (market_price_id) REFERENCES market_prices(id) ON DELETE CASCADE
);
```

---

## 🎯 核心功能场景

### 场景 1: 上传价格文件

```python
# api/price_upload.py
from fastapi import APIRouter, UploadFile
import pdfplumber
import pandas as pd

router = APIRouter(prefix="/api/prices")

@router.post("/upload/{price_type}")
async def upload_price(
    price_type: str,  # budget/cost/market
    file: UploadFile,
    project_id: int
):
    """上传价格文件"""

    # 1. 保存文件
    file_path = save_file(file)

    # 2. 解析 PDF
    items = parse_price_pdf(file_path, price_type)

    # 3. 保存到数据库
    if price_type == "budget":
        price_record = Budget(
            project_id=project_id,
            budget_name=file.filename,
            total_amount=items["total_amount"],
            file_path=file_path
        )
    elif price_type == "cost":
        price_record = Cost(...)
    elif price_type == "market":
        price_record = MarketPrice(...)

    db.add(price_record)
    db.flush()

    # 4. 保存明细项
    for item in items["details"]:
        db.add(PriceItem(
            **{f"{price_type}_id": price_record.id},
            item_name=item["name"],
            unit_price=item["unit_price"],
            total_price=item["total_price"]
        ))

    db.commit()

    return {"id": price_record.id, "status": "success"}
```

### 场景 2: 查看三种价格对比

```python
@router.get("/projects/{project_id}/price-comparison")
async def get_price_comparison(project_id: int):
    """获取项目的三种价格对比"""

    project = db.get(Project, project_id)

    # 获取三种价格
    budget = db.query(Budget).filter_by(project_id=project_id).first()
    cost = db.query(Cost).filter_by(project_id=project_id).first()
    market_price = db.query(MarketPrice).filter_by(project_id=project_id).first()

    return {
        "project_name": project.project_name,
        "budget": {
            "amount": budget.total_amount if budget else None,
            "items": get_budget_items(budget.id) if budget else []
        },
        "cost": {
            "amount": cost.total_amount if cost else None,
            "items": get_cost_items(cost.id) if cost else []
        },
        "market_price": {
            "amount": market_price.total_amount if market_price else None,
            "items": get_market_items(market_price.id) if market_price else []
        },
        "comparison": {
            "budget_vs_cost": (budget.total_amount - cost.total_amount) if budget and cost else None,
            "cost_vs_market": (cost.total_amount - market_price.total_amount) if cost and market_price else None,
            "profit_margin": ((budget.total_amount - cost.total_amount) / budget.total_amount * 100) if budget and cost else None
        }
    }
```

### 场景 3: 价格分析

```python
@router.get("/analytics/profit-margin")
async def analyze_profit_margin():
    """分析利润率"""

    results = db.query(
        Project.id,
        Project.project_name,
        Budget.total_amount.label('budget'),
        Cost.total_amount.label('cost'),
        (Budget.total_amount - Cost.total_amount).label('profit'),
        ((Budget.total_amount - Cost.total_amount) / Budget.total_amount * 100).label('margin')
    ).join(Budget, Project.id == Budget.project_id)\
     .join(Cost, Project.id == Cost.project_id)\
     .all()

    return {
        "projects": results,
        "avg_margin": sum(r.margin for r in results) / len(results),
        "total_profit": sum(r.profit for r in results)
    }
```

---

## 🖥️ 前端界面设计

### 页面：价格管理 (`/price-management`)

```
┌─────────────────────────────────────────────────┐
│ 💰 价格管理                         [新建项目] │
├─────────────────────────────────────────────────┤
│                                                 │
│  项目: [长春市二次供水工程 ▼]                   │
│                                                 │
│  ┌─ 价格对比 ──────────────────────────────┐   │
│  │                                         │   │
│  │  💰 预算: ¥1,234,567                  │   │
│  │  📊 成本: ¥980,000                    │   │
│  │  🏷️  市场价: ¥1,100,000                │   │
│  │                                         │   │
│  │  利润: ¥254,567 (20.6%)              │   │
│  │                                         │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  ┌─ 详细数据 ──────────────────────────────┐   │
│  │                                         │   │
│  │  类型    金额        来源              │   │
│  │  ─────────────────────────────────────  │   │
│  │  预算    ¥1,234,567  招标文件.pdf      │   │
│  │  成本    ¥980,000    内部测算.xlsx      │   │
│  │  市场价  ¥1,100,000   XX公司报价.pdf    │   │
│  │                                         │   │
│  │  [查看明细] [上传文件] [导出报表]      │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
└─────────────────────────────────────────────────┘
```

---

## 🚀 实施计划

### 第1步: 创建数据库表
```bash
# 创建 PostgreSQL 数据库表
createdb tender_db
psql tender_db < schema.sql
```

### 第2步: 实现后端API
```python
# FastAPI 服务
api/
├── main.py
├── routes/
│   ├── projects.py
│   ├── prices.py
│   └── analytics.py
├── models.py
└── database.py
```

### 第3步: 前端集成
```typescript
// React 页面
src/pages/prices/
├── PriceManagement.tsx      // 主页面
├── PriceUpload.tsx          // 上传组件
└── PriceComparison.tsx      // 对比组件
```

---

## ❓ 需要确认

**Q1**: 你现在使用什么数据库？
- [ ] PostgreSQL
- [ ] MySQL
- [ ] SQLite
- [ ] 其他

**Q2**: 优先实现哪些功能？
- [ ] 上传价格文件
- [ ] 查看价格对比
- [ ] 价格分析统计
- [ ] 与知识库集成

**Q3**: 有多少项目需要录入？

告诉我你的答案，我立即开始实现！
