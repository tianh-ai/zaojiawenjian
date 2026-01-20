# 报价数据库 v2 - 统一结构设计

> 核心理念：预算、成本、市场价 **结构完全相同**

---

## 📊 数据模型

```
projects (项目)
    │
    ├── prices (价格表)
    │   ├── price_type = 'budget'    (预算)
    │   ├── price_type = 'cost'      (成本)
    │   └── price_type = 'market'    (市场价)
    │
    └── price_items (价格明细)
        ├── labor       (人工)
        ├── material    (材料)
        ├── machinery  (机械)
        ├── overhead   (管理费)
        ├── intermediary (居间费)
        ├── profit     (利润)
        └── tax        (税金)
```

---

## 🗄️ 数据库表结构

### 1. `projects` - 项目表

```sql
CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL UNIQUE,
    project_code VARCHAR(100),
    project_location VARCHAR(200),
    tender_date DATE,
    construction_period VARCHAR(100),
    status VARCHAR(20) DEFAULT 'planning',
    created_at TIMESTAMP DEFAULT NOW()
);
```

### 2. `prices` - 价格表（统一结构）

```sql
CREATE TABLE prices (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 价格类型（核心区分字段）
    price_type VARCHAR(20) NOT NULL,  -- 'budget'(预算) / 'cost'(成本) / 'market'(市场价)

    -- 基本信息
    price_name VARCHAR(200) NOT NULL,
    source VARCHAR(200),              -- 来源（手动/招标文件/合同/询价）
    source_type VARCHAR(20) DEFAULT 'file',  -- 'manual'(手动) / 'file'(文件)

    -- 金额（7项构成）
    labor_amount DECIMAL(12,2),      -- 人工
    material_amount DECIMAL(12,2),   -- 材料
    machinery_amount DECIMAL(12,2),  -- 机械
    overhead_amount DECIMAL(12,2),   -- 管理费
    intermediary_amount DECIMAL(12,2), -- 居间费
    profit_amount DECIMAL(12,2),     -- 利润
    tax_amount DECIMAL(12,2),        -- 税金

    -- 总价
    total_amount DECIMAL(14,2),      -- 总价（7项之和）

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 知识库集成
    kb_indexed BOOLEAN DEFAULT FALSE,

    -- 时间戳
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- 索引
CREATE INDEX idx_prices_project ON prices(project_id);
CREATE INDEX idx_prices_type ON prices(price_type);
```

### 3. `price_items` - 价格明细表

```sql
CREATE TABLE price_items (
    id SERIAL PRIMARY KEY,
    price_id INTEGER NOT NULL,

    -- 分类（7项之一）
    category VARCHAR(20) NOT NULL,  -- 'labor', 'material', 'machinery', 'overhead', 'intermediary', 'profit', 'tax'

    -- 项目信息
    seq_no INTEGER,
    item_code VARCHAR(100),
    item_name TEXT NOT NULL,
    unit VARCHAR(20),
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_price DECIMAL(12,2),

    -- 备注
    remarks TEXT,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (price_id) REFERENCES prices(id) ON DELETE CASCADE
);

-- 索引
CREATE INDEX idx_price_items_id ON price_items(price_id);
CREATE INDEX idx_price_items_category ON price_items(category);
```

---

## 🎯 核心功能

### 功能1: 智能识别文件类型

```python
# api/file_type_detector.py
from typing import Literal, Dict
import pdfplumber
import re

def detect_file_type(file_path: str) -> Dict[str, any]:
    """
    自动识别文件类型和数据结构

    返回:
    {
        'price_type': 'budget' | 'cost' | 'market',
        'confidence': 0.95,
        'structure': 'standard' | 'custom'
    }
    """

    # 1. 检查文件名关键词
    filename = os.path.basename(file_path).lower()

    if '预算' in filename or '招标' in filename or '控制价' in filename:
        return {'price_type': 'budget', 'confidence': 0.9}

    if '成本' in filename or '内部' in filename or '测算' in filename:
        return {'price_type': 'cost', 'confidence': 0.9}

    if '报价' in filename or '询价' in filename or '对比' in filename:
        return {'price_type': 'market', 'confidence': 0.85}

    # 2. 检查文件内容
    with pdfplumber.open(file_path) as pdf:
        first_page = pdf.pages[0]
        text = first_page.extract_text()

        # 检测关键词
        budget_keywords = ['招标控制价', '预算金额', '最高限价']
        cost_keywords = ['成本', '内部测算', '实际支出']
        market_keywords = ['报价', '询价', '市场价', '对比']

        budget_score = sum(1 for kw in budget_keywords if kw in text)
        cost_score = sum(1 for kw in cost_keywords if kw in text)
        market_score = sum(1 for kw in market_keywords if kw in text)

        # 判断
        if budget_score >= 2:
            return {'price_type': 'budget', 'confidence': 0.8}
        elif cost_score >= 2:
            return {'price_type': 'cost', 'confidence': 0.8}
        elif market_score >= 2:
            return {'price_type': 'market', 'confidence': 0.8}

    # 3. 默认类型
    return {'price_type': 'budget', 'confidence': 0.5, 'needs_confirmation': True}
```

### 功能2: 解析报价文件（提取7项）

```python
# api/price_parser.py
import pdfplumber
import pandas as pd

def parse_price_file(file_path: str, price_type: str) -> Dict:
    """
    解析报价文件，提取7项构成

    返回:
    {
        'price_name': '长春市二次供水工程',
        'items': [
            {'category': 'labor', 'amount': 100000},
            {'category': 'material', 'amount': 500000},
            {'category': 'machinery', 'amount': 80000},
            {'category': 'overhead', 'amount': 50000},
            {'category': 'intermediary', 'amount': 30000},
            {'category': 'profit', 'amount': 40000},
            {'category': 'tax', 'amount': 34567},
        ],
        'total_amount': 834567
    }
    """

    # 1. 提取表格
    with pdfplumber.open(file_path) as pdf:
        tables = []
        for page in pdf.pages:
            tables.extend(page.extract_tables())

    # 2. 解析表格
    df = pd.DataFrame(tables[0])

    # 3. 识别7项关键词
    category_mapping = {
        '人工': 'labor',
        '材料': 'material',
        '机械': 'machinery',
        '管理费': 'overhead',
        '居间费': 'intermediary',
        '利润': 'profit',
        '税金': 'tax'
    }

    items = []
    for _, row in df.iterrows():
        # 查找分类
        category = None
        for key, value in category_mapping.items():
            if any(key in str(cell) for cell in row):
                category = value
                break

        if category:
            # 提取金额
            amount = extract_amount(row)
            if amount:
                items.append({
                    'category': category,
                    'amount': amount
                })

    # 4. 计算总价
    total_amount = sum(item['amount'] for item in items)

    return {
        'items': items,
        'total_amount': total_amount
    }

def extract_amount(row) -> float:
    """从行数据中提取金额"""
    for cell in row:
        if isinstance(cell, (int, float)):
            return float(cell)
        if isinstance(cell, str):
            # 提取数字
            match = re.search(r'[\d,]+\.?\d*', cell.replace(',', ''))
            if match:
                return float(match.group())
    return 0.0
```

### 功能3: 上传并识别

```python
# api/routes/prices.py
from fastapi import APIRouter, UploadFile, UploadFile
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/prices")

@router.post("/upload")
async def upload_price_file(
    project_id: int,
    file: UploadFile,
    price_type: str = None,  # 可选：手动指定类型
    db: Session = Depends(get_db)
):
    """上传价格文件（自动识别类型）"""

    # 1. 保存文件
    file_path = save_upload_file(file)

    # 2. 自动识别类型（如果未指定）
    if not price_type:
        detection = detect_file_type(file_path)
        price_type = detection['price_type']
        confidence = detection['confidence']

        # 如果置信度低，询问用户
        if confidence < 0.7:
            return {
                'needs_confirmation': True,
                'detected_type': price_type,
                'message': f'系统识别为：{get_type_name(price_type)}，是否正确？'
            }

    # 3. 解析文件
    parsed_data = parse_price_file(file_path, price_type)

    # 4. 保存到数据库
    price = Price(
        project_id=project_id,
        price_type=price_type,
        price_name=parsed_data['price_name'],
        source=file.filename,
        source_type='file',
        file_path=file_path,
        **extract_category_amounts(parsed_data['items']),
        total_amount=parsed_data['total_amount']
    )
    db.add(price)
    db.commit()
    db.refresh(price)

    # 5. 保存明细项（如果有）
    for item in parsed_data.get('detail_items', []):
        db.add(PriceItem(
            price_id=price.id,
            category=item['category'],
            item_name=item['name'],
            unit_price=item['unit_price'],
            total_price=item['total_price']
        ))
    db.commit()

    return {
        'id': price.id,
        'price_type': price_type,
        'price_name': price.price_name,
        'total_amount': price.total_amount,
        'breakdown': {
            'labor': price.labor_amount,
            'material': price.material_amount,
            'machinery': price.machinery_amount,
            'overhead': price.overhead_amount,
            'intermediary': price.intermediary_amount,
            'profit': price.profit_amount,
            'tax': price.tax_amount
        }
    }

def extract_category_amounts(items: list) -> dict:
    """从项目列表中提取各类别金额"""
    category_map = {
        'labor': 'labor_amount',
        'material': 'material_amount',
        'machinery': 'machinery_amount',
        'overhead': 'overhead_amount',
        'intermediary': 'intermediary_amount',
        'profit': 'profit_amount',
        'tax': 'tax_amount'
    }

    amounts = {v: 0 for v in category_map.values()}

    for item in items:
        cat = item['category']
        amt = item['amount']
        if cat in category_map:
            amounts[category_map[cat]] = amt

    return amounts

def get_type_name(price_type: str) -> str:
    """获取类型中文名"""
    names = {
        'budget': '预算',
        'cost': '成本',
        'market': '市场价'
    }
    return names.get(price_type, price_type)
```

### 功能4: 手动录入市场价

```python
@router.post("/manual-input")
async def manual_input_market_price(
    project_id: int,
    price_data: ManualPriceInput,
    db: Session = Depends(get_db)
):
    """手动录入市场价"""

    price = MarketPrice(
        project_id=project_id,
        price_type='market',
        price_name=price_data.price_name,
        source='手动录入',
        source_type='manual',
        labor_amount=price_data.labor_amount,
        material_amount=price_data.material_amount,
        machinery_amount=price_data.machinery_amount,
        overhead_amount=price_data.overhead_amount,
        intermediary_amount=price_data.intermediary_amount,
        profit_amount=price_data.profit_amount,
        tax_amount=price_data.tax_amount,
        total_amount=sum([
            price_data.labor_amount or 0,
            price_data.material_amount or 0,
            price_data.machinery_amount or 0,
            price_data.overhead_amount or 0,
            price_data.intermediary_amount or 0,
            price_data.profit_amount or 0,
            price_data.tax_amount or 0
        ]),
        remarks=price_data.remarks
    )

    db.add(price)
    db.commit()
    db.refresh(price)

    return {'id': price.id, 'status': 'success'}

class ManualPriceInput(BaseModel):
    project_id: int
    price_name: str
    labor_amount: float = 0
    material_amount: float = 0
    machinery_amount: float = 0
    overhead_amount: float = 0
    intermediary_amount: float = 0
    profit_amount: float = 0
    tax_amount: float = 0
    remarks: str = None
```

### 功能5: 三种价格对比

```python
@router.get("/projects/{project_id}/comparison")
async def get_price_comparison(
    project_id: int,
    db: Session = Depends(get_db)
):
    """获取项目的三种价格对比"""

    # 获取三种价格
    budget = db.query(Price).filter_by(
        project_id=project_id,
        price_type='budget'
    ).first()

    cost = db.query(Price).filter_by(
        project_id=project_id,
        price_type='cost'
    ).first()

    market = db.query(Price).filter_by(
        project_id=project_id,
        price_type='market'
    ).first()

    # 构建对比数据
    comparison = {
        'budget': {
            'exists': budget is not None,
            'total': budget.total_amount if budget else 0,
            'breakdown': {
                'labor': budget.labor_amount if budget else 0,
                'material': budget.material_amount if budget else 0,
                'machinery': budget.machinery_amount if budget else 0,
                'overhead': budget.overhead_amount if budget else 0,
                'intermediary': budget.intermediary_amount if budget else 0,
                'profit': budget.profit_amount if budget else 0,
                'tax': budget.tax_amount if budget else 0
            }
        },
        'cost': {
            'exists': cost is not None,
            'total': cost.total_amount if cost else 0,
            'breakdown': {
                'labor': cost.labor_amount if cost else 0,
                'material': cost.material_amount if cost else 0,
                'machinery': cost.machinery_amount if cost else 0,
                'overhead': cost.overhead_amount if cost else 0,
                'intermediary': cost.intermediary_amount if cost else 0,
                'profit': cost.profit_amount if cost else 0,
                'tax': cost.tax_amount if cost else 0
            }
        },
        'market': {
            'exists': market is not None,
            'total': market.total_amount if market else 0,
            'breakdown': {
                'labor': market.labor_amount if market else 0,
                'material': market.material_amount if market else 0,
                'machinery': market.machinery_amount if market else 0,
                'overhead': market.overhead_amount if market else 0,
                'intermediary': market.intermediary_amount if market else 0,
                'profit': market.profit_amount if market else 0,
                'tax': market.tax_amount if market else 0
            }
        }
    }

    # 计算差异
    if budget and cost:
        comparison['savings'] = budget.total_amount - cost.total_amount
        comparison['savings_rate'] = (comparison['savings'] / budget.total_amount * 100) if budget.total_amount > 0 else 0

    return comparison
```

---

## 🖥️ 前端界面

### 上传界面（自动识别）

```
┌─────────────────────────────────────────────────┐
│ 📤 上传价格文件                                 │
├─────────────────────────────────────────────────┤
│                                                 │
│  项目: [长春市二次供水工程 ▼]                   │
│                                                 │
│  拖拽文件到此处，或                             │
│  [选择文件]                                     │
│                                                 │
│  文件类型: 自动识别 ✅                         │
│  ─────────────────────────────────────────────  │
│  💡 系统将自动识别文件类型：                    │
│  • 预算（招标控制价）                           │
│  • 成本（内部测算）                             │
│  • 市场价（报价/询价）                          │
│                                                 │
│  [上传并解析]                                   │
└─────────────────────────────────────────────────┘
```

### 价格对比界面

```
┌─────────────────────────────────────────────────┐
│ 💰 价格对比                                    │
├─────────────────────────────────────────────────┤
│                                                 │
│  项目: 长春市二次供水工程                         │
│                                                 │
│  ┌─ 三种价格总览 ──────────────────────────┐    │
│  │                                         │    │
│  │  预算: ¥1,234,567                       │    │
│  │  ████████████░░░░░░░ 100%             │    │
│  │                                         │    │
│  │  成本: ¥980,000                         │    │
│  │  ██████████░░░░░░░░░ 79%               │    │
│  │                                         │    │
│  │  市场价: ¥1,100,000                     │    │
│  │  █████████████░░░░░ 89%               │    │
│  │                                         │    │
│  └─────────────────────────────────────────┘    │
│                                                 │
│  ┌─ 费用构成对比 ──────────────────────────┐    │
│  │              预算    成本    市场价         │    │
│  │  ───────────────────────────────────  │    │
│  │  人工      30%    35%     32%         │    │
│  │  材料      40%    38%     41%         │    │
│  │  机械      10%    8%      9%          │    │
│  │  管理费     8%    6%      7%          │    │
│  │  居间费     4%    3%      4%          │    │
│  │  利润       5%    7%      4%          │    │
│  │  税金       3%    3%      3%          │    │
│  └─────────────────────────────────────────┘    │
│                                                 │
│  [查看详细] [导出报表]                          │
└─────────────────────────────────────────────────┘
```

---

## 📦 完整功能清单

### ✅ 已设计功能

1. **智能识别** - 自动识别预算/成本/市场价
2. **文件上传** - 支持PDF/Excel文件
3. **手动录入** - 支持手动输入市场价
4. **数据解析** - 自动提取7项构成
5. **价格对比** - 三种价格横向对比
6. **费用构成分析** - 各项占比分析
7. **知识库集成** - 价格文件加入知识库搜索

---

## 🚀 下一步

需要我开始实现吗？我会：

1. 创建数据库表
2. 实现FastAPI接口
3. 实现文件解析功能
4. 集成到React前端

**请确认是否开始实施？**
