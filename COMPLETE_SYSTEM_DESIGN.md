# 报价数据库 v3 - 完整系统设计

> 包含：智能识别、企业微信集成、企业定额、自动计算

---

## 📊 系统架构

```
┌─────────────────────────────────────────────────────┐
│                  前端与集成层                        │
│  ┌──────────┐  ┌──────────┐  ┌────────────────┐   │
│  │ React Web │  │企业微信  │  │  API 对接      │   │
│  │  界面     │  │  机器人  │  │  (第三方系统)   │   │
│  └──────────┘  └──────────┘  └────────────────┘   │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────┴────────────────────────────┐
│                  API 服务层 (FastAPI)                 │
│  ┌────────────────┐  ┌────────────────┐              │
│  │  价格管理API   │  │  定额计算API   │              │
│  └────────────────┘  └────────────────┘              │
│  ┌────────────────┐  ┌────────────────┐              │
│  │  文件解析服务  │  │  企业微信webhook│              │
│  └────────────────┘  └────────────────┘              │
└────────────────────────┬────────────────────────────┘
                         │
┌────────────────────────┴────────────────────────────┐
│                  数据层                              │
│  ┌──────────┐  ┌──────────┐  ┌────────────────┐    │
│  │ PostgreSQL│  │ GraphRAG │  │  Redis缓存    │    │
│  └──────────┘  └──────────┘  └────────────────┘    │
└─────────────────────────────────────────────────────┘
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
    start_date DATE,
    end_date DATE,
    status VARCHAR(20) DEFAULT 'planning',
    created_at TIMESTAMP DEFAULT NOW()
);
```

### 2. `prices` - 价格表（统一结构）

```sql
CREATE TABLE prices (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 价格类型
    price_type VARCHAR(20) NOT NULL,  -- 'budget', 'cost', 'market'

    -- 基本信息
    price_name VARCHAR(200) NOT NULL,
    source VARCHAR(200),
    source_type VARCHAR(20) DEFAULT 'file',  -- 'file', 'manual', 'wechat', 'calculated'

    -- 7项构成
    labor_amount DECIMAL(12,2) DEFAULT 0,
    material_amount DECIMAL(12,2) DEFAULT 0,
    machinery_amount DECIMAL(12,2) DEFAULT 0,
    overhead_amount DECIMAL(12,2) DEFAULT 0,
    intermediary_amount DECIMAL(12,2) DEFAULT 0,
    profit_amount DECIMAL(12,2) DEFAULT 0,
    tax_amount DECIMAL(12,2) DEFAULT 0,

    -- 总价
    total_amount DECIMAL(14,2),

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 计算依据（如果是自动计算）
    calculation_basis TEXT,  -- JSON格式：记录定额依据

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
```

### 3. `quotation_rules` - 定额规则表

```sql
CREATE TABLE quotation_rules (
    id SERIAL PRIMARY KEY,

    -- 规则信息
    rule_name VARCHAR(200) NOT NULL,     -- 规则名称
    rule_category VARCHAR(50),           -- 规则类别：人工/材料/机械

    -- 适用范围
    project_type VARCHAR(100),           -- 适用项目类型
    region VARCHAR(100),                 -- 适用地区

    -- 费率/单价
    rate_type VARCHAR(20),               -- 'percentage'(费率) / 'unit_price'(单价)
    rate_value DECIMAL(10,4),            -- 费率值或单价

    -- 计算基数类型
    base_type VARCHAR(50),               -- 'labor_amount'(人工费) / 'material_amount'(材料费)
    base_formula VARCHAR(200),           -- 计算公式（可选）

    -- 2024标准参考
    standard_2024_ref VARCHAR(500),      -- 2024标准章节参考

    -- 状态
    is_active BOOLEAN DEFAULT TRUE,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
```

### 4. `wechat_documents` - 企业微信单据表

```sql
CREATE TABLE wechat_documents (
    id SERIAL PRIMARY KEY,

    -- 单据信息
    doc_type VARCHAR(50) NOT NULL,        -- 'purchase_order'(采购单) / 'requisition'(提料单)
    doc_id VARCHAR(100),                  -- 企业微信消息ID

    -- 企业微信信息
    chat_id VARCHAR(100),                 -- 群ID
    sender_name VARCHAR(200),             -- 发送人
    receive_time TIMESTAMP,

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),
    file_size BIGINT,

    -- 解析状态
    parsed BOOLEAN DEFAULT FALSE,
    parse_status VARCHAR(50),             -- 'pending', 'success', 'failed'

    -- 关联的成本记录
    cost_id INTEGER,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (cost_id) REFERENCES prices(id) ON DELETE SET NULL
);
```

### 5. `cost_items` - 成本明细表

```sql
CREATE TABLE cost_items (
    id SERIAL PRIMARY KEY,
    price_id INTEGER NOT NULL,

    -- 来源
    source_type VARCHAR(50),               -- 'wechat'(企业微信) / 'manual'(手动) / 'contract'(合同)
    source_id INTEGER,                    -- wechat_documents.id

    -- 项目信息
    item_date DATE,
    supplier VARCHAR(200),                -- 供应商
    item_name TEXT NOT NULL,
    specification TEXT,                  -- 规格型号
    unit VARCHAR(20),
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_price DECIMAL(12,2),

    -- 分类
    category VARCHAR(50),                 -- 人工/材料/机械

    remarks TEXT,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (price_id) REFERENCES prices(id) ON DELETE CASCADE
);
```

---

## 🔧 核心功能模块

### 模块1: 企业微信集成

```python
# api/wechat_integration.py
from fastapi import APIRouter, Request
import xml.etree.ElementTree as ET

router = APIRouter(prefix="/api/wechat")

@router.post("/webhook")
async def wechat_webhook(request: Request):
    """企业微信机器人接收消息"""

    # 1. 解析XML消息
    body = await request.body()
    root = ET.fromstring(body)

    msg_type = root.find("MsgType").text
    chat_id = root.find("ChatRoomId").text if root.find("ChatRoomId") is not None else root.find("FromUserName").text

    if msg_type == "file":
        # 2. 接收文件
        file_id = root.find("FileId").text
        file_name = root.find("FileName").text

        # 3. 下载文件
        file_path = download_wechat_file(file_id, file_name)

        # 4. 识别单据类型
        doc_type = identify_document_type(file_name)

        # 5. 保存到数据库
        wechat_doc = WechatDocument(
            doc_type=doc_type,
            doc_id=file_id,
            chat_id=chat_id,
            file_name=file_name,
            file_path=file_path,
            receive_time=datetime.now()
        )
        db.add(wechat_doc)
        db.flush()

        # 6. 异步解析
        parse_wechat_document.delay(wechat_doc.id)

    return {"errcode": 0, "errmsg": "ok"}

def identify_document_type(filename: str) -> str:
    """识别单据类型"""
    filename_lower = filename.lower()

    if '采购' in filename_lower or 'purchase' in filename_lower:
        return 'purchase_order'
    elif '提料' in filename_lower or 'requisition' in filename_lower:
        return 'requisition'
    else:
        return 'unknown'

@router.get("/documents")
async def list_wechat_documents(
    doc_type: str = None,
    parsed: bool = None
):
    """查询企业微信单据列表"""

    query = db.query(WechatDocument)

    if doc_type:
        query = query.filter_by(doc_type=doc_type)
    if parsed is not None:
        query = query.filter_by(parsed=parsed)

    docs = query.order_by(WechatDocument.receive_time.desc()).all()

    return {
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "file_name": d.file_name,
                "sender": d.sender_name,
                "receive_time": d.receive_time,
                "parsed": d.parsed,
                "parse_status": d.parse_status
            }
            for d in docs
        ]
    }
```

### 模块2: 企业定额计算

```python
# api/quotation_calculator.py
from api.rules import get_2024_rules
from api.calculator import calculate_price_by_rules

router = APIRouter(prefix="/api/quotation")

@router.post("/calculate-cost")
async def calculate_project_cost(req: CostCalculationRequest):
    """
    根据企业定额自动计算成本

    输入：
    - 项目信息（类型、地区、规模）
    - 工程量清单
    - 定额依据（2024标准）
    """

    # 1. 获取适用定额规则
    rules = get_2024_rules(
        project_type=req.project_type,
        region=req.region,
        year=2024
    )

    # 2. 计算各项费用
    breakdown = {}

    # 2.1 人工费
    labor_rules = [r for r in rules if r.rule_category == 'labor']
    breakdown['labor_amount'] = calculate_category_cost(
        req.bill_of_quantities,
        labor_rules
    )

    # 2.2 材料费
    material_rules = [r for r in rules if r.rule_category == 'material']
    breakdown['material_amount'] = calculate_category_cost(
        req.bill_of_quantities,
        material_rules
    )

    # 2.3 机械费
    machinery_rules = [r for r in rules if r.rule_category == 'machinery']
    breakdown['machinery_amount'] = calculate_category_cost(
        req.bill_of_quantities,
        machinery_rules
    )

    # 2.4 管理费（根据定额）
    overhead_rate = get_overhead_rate(rules)
    breakdown['overhead_amount'] = (
        (breakdown['labor_amount'] + breakdown['material_amount']) * overhead_rate
    )

    # 2.5 利润
    profit_rate = get_profit_rate(rules)
    breakdown['profit_amount'] = (
        (breakdown['labor_amount'] + breakdown['material_amount'] + breakdown['machinery_amount']) * profit_rate
    )

    # 2.6 税金
    tax_rate = get_tax_rate(rules)
    breakdown['tax_amount'] = (
        (breakdown['labor_amount'] + breakdown['material_amount'] + breakdown['machinery_amount']
         + breakdown['overhead_amount'] + breakdown['profit_amount']) * tax_rate
    )

    # 2.7 居间费（如果有）
    intermediary_rate = get_intermediary_rate(rules)
    if intermediary_rate:
        breakdown['intermediary_amount'] = (
            (breakdown['labor_amount'] + breakdown['material_amount']) * intermediary_rate
        )
    else:
        breakdown['intermediary_amount'] = 0

    # 3. 计算总价
    total_amount = sum(breakdown.values())

    # 4. 保存到数据库
    price = Price(
        project_id=req.project_id,
        price_type='cost',
        price_name=f"{req.project_name}（按定额计算）",
        source='企业定额计算',
        source_type='calculated',
        calculation_basis=json.dumps({
            'project_type': req.project_type,
            'region': req.region,
            'rules_used': [r.rule_name for r in rules],
            'standard_2024_ref': [r.standard_2024_ref for r in rules]
        }),
        **breakdown,
        total_amount=total_amount
    )

    db.add(price)
    db.commit()
    db.refresh(price)

    return {
        "price_id": price.id,
        "breakdown": breakdown,
        "total_amount": total_amount,
        "rules_applied": len(rules)
    }

def calculate_category_cost(quantities: list, rules: list) -> float:
    """计算某类别的总成本"""
    total = 0

    for item in quantities:
        for rule in rules:
            if item['item_name'] == rule['item_name'] or rule['rule_name'] == 'default':
                if rule['rate_type'] == 'unit_price':
                    # 单价 * 数量
                    total += rule['rate_value'] * item['quantity']
                elif rule['rate_type'] == 'percentage':
                    # 费率 * 基数
                    base_amount = get_base_amount(item, rule['base_type'], quantities)
                    total += base_amount * rule['rate_value']

    return total
```

### 模块3: 2024定额规则管理

```python
# api/rules.py
import requests
import json

# 2024工程量清单计算规则
RULES_2024 = {
    "人工费": {
        "费率": 0.35,  # 35%
        "基数": "材料费"
    },
    "材料费": {
        "单价": {},
        "计算规则": "∑(工程量 × 单价)"
    },
    "机械费": {
        "费率": 0.08,  # 8%
        "基数": "人工费 + 材料费"
    },
    "管理费": {
        "费率": 0.06,  # 6%
        "基数": "人工费 + 材料费 + 机械费"
    },
    "利润": {
        "费率": 0.05,  # 5%
        "基数": "人工费 + 材料费 + 机械费"
    },
    "税金": {
        "费率": 0.09,  # 9%
        "基数": "人工费 + 材料费 + 机械费 + 管理费 + 利润"
    },
    "居间费": {
        "费率": 0.04,  # 4%
        "基数": "人工费 + 材料费",
        "可选": True
    }
}

def get_2024_rules(project_type: str, region: str, year: int = 2024):
    """
    获取2024标准定额规则

    TODO:
    - 从数据库读取企业自定义定额
    - 根据 project_type 和 region 调整费率
    - 参考 2024 工程量清单计算规则
    """

    # 1. 基础规则
    base_rules = RULES_2024.copy()

    # 2. 地区调整
    if region == "北京":
        base_rules["人工费"]["费率"] = 0.38
    elif region == "上海":
        base_rules["人工费"]["费率"] = 0.37

    # 3. 项目类型调整
    if project_type == "装修":
        base_rules["利润"]["费率"] = 0.07
    elif project_type == "市政":
        base_rules["利润"]["费率"] = 0.04

    return base_rules

@router.get("/rules")
async def list_rules(
    category: str = None,
    project_type: str = None
):
    """查询定额规则"""

    rules = db.query(QuotationRule).filter_by(is_active=True)

    if category:
        rules = rules.filter_by(rule_category=category)
    if project_type:
        rules = rules.filter_by(project_type=project_type)

    return {
        "rules": [
            {
                "id": r.id,
                "rule_name": r.rule_name,
                "rule_category": r.rule_category,
                "rate_value": float(r.rate_value) if r.rate_value else None,
                "base_type": r.base_type,
                "project_type": r.project_type,
                "region": r.region,
                "standard_2024_ref": r.standard_2024_ref
            }
            for r in rules.all()
        ]
    }

@router.post("/rules")
async def create_rule(rule: QuotationRuleCreate):
    """创建自定义定额规则"""

    new_rule = QuotationRule(
        rule_name=rule.rule_name,
        rule_category=rule.rule_category,
        project_type=rule.project_type,
        region=rule.region or "通用",
        rate_type=rule.rate_type,
        rate_value=rule.rate_value,
        base_type=rule.base_type,
        standard_2024_ref=rule.standard_2024_ref
    )

    db.add(new_rule)
    db.commit()

    return {"id": new_rule.id, "status": "created"}
```

### 模块4: 文件解析器

```python
# api/parsers.py
import pdfplumber
import openpyxl
from typing import Dict, List

class PriceFileParser:
    """价格文件解析器"""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.file_ext = Path(file_path).suffix.lower()

    def parse(self) -> Dict:
        """解析文件"""

        # 1. 根据文件类型选择解析器
        if self.file_ext == '.pdf':
            return self._parse_pdf()
        elif self.file_ext in ['.xlsx', '.xls']:
            return self._parse_excel()
        elif self.file_ext == '.docx':
            return self._parse_word()
        else:
            raise ValueError(f"不支持的文件类型: {self.file_ext}")

    def _parse_pdf(self) -> Dict:
        """解析PDF文件"""

        with pdfplumber.open(self.file_path) as pdf:
            # 提取所有表格
            all_tables = []
            for page in pdf.pages:
                tables = page.extract_tables()
                all_tables.extend(tables)

            # 转换为DataFrame
            df = pd.DataFrame(all_tables[0])

            # 识别7项
            return self._extract_7_categories(df)

    def _parse_excel(self) -> Dict:
        """解析Excel文件"""
        df = pd.read_excel(self.file_path)
        return self._extract_7_categories(df)

    def _extract_7_categories(self, df: pd.DataFrame) -> Dict:
        """从DataFrame中提取7项构成"""

        category_mapping = {
            '人工': 'labor',
            '材料': 'material',
            '机械': 'machinery',
            '管理费': 'overhead',
            '居间费': 'intermediary',
            '利润': 'profit',
            '税金': 'tax'
        }

        result = {
            'labor_amount': 0,
            'material_amount': 0,
            'machinery_amount': 0,
            'overhead_amount': 0,
            'intermediary_amount': 0,
            'profit_amount': 0,
            'tax_amount': 0,
            'detail_items': []
        }

        # 遍历表格行
        for _, row in df.iterrows():
            # 识别分类
            category = None
            for key, value in category_mapping.items():
                if any(key in str(cell) for cell in row):
                    category = value
                    break

            if category:
                # 提取金额
                amount = self._extract_amount_from_row(row)
                if amount:
                    result[f'{category}_amount'] = amount

        # 计算总价
        result['total_amount'] = sum(
            result[f'{cat}_amount'] for cat in ['labor', 'material', 'machinery', 'overhead', 'intermediary', 'profit', 'tax']
        )

        return result

    def _extract_amount_from_row(self, row) -> float:
        """从行中提取金额"""
        for cell in row:
            if isinstance(cell, (int, float)):
                return float(cell)
            if isinstance(cell, str):
                # 提取数字
                import re
                match = re.search(r'[\d,]+\.?\d*', cell.replace(',', ''))
                if match:
                    return float(match.group())
        return 0.0
```

---

## 🖥️ 前端界面设计

### 页面1: 成本管理（企业微信集成）

```
┌─────────────────────────────────────────────────┐
│ 📱 成本管理                                  [刷新] │
├─────────────────────────────────────────────────┤
│                                                 │
│  ┌─ 企业微信单据 ─────────────────────────┐   │
│  │                                         │   │
│  │  📄 采购单_水泥.pdf        2分钟前       │   │
│  │     供应商：XX建材有限公司              │   │
│  │     金额：¥50,000                    │   │
│  │     [解析中...]                       │   │
│  │                                         │   │
│  │  📄 提料单_钢筋.pdf        1小时前       │   │
│  │     项目：长春二次供水                │   │
│  │     金额：¥120,000                   │   │
│  │     ✅ 已解析                         │   │
│  │     [查看详情]                       │   │
│  │                                         │   │
│  │  [查看更多 15 条]                      │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  ┌─ 成本库汇总 ───────────────────────────┐   │
│  │                                         │   │
│  │  项目          来源            金额    │   │
│  │  ────────────────────────────────────── │   │
│  │  长春二次供水   企业微信+合同    ¥850,000 │   │
│  │  沈阳供水改造   手动录入        ¥320,000 │   │
│  │  大连管道工程   定额计算        ¥560,000 │   │
│  │                                         │   │
│  │  总成本: ¥1,730,000                    │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  [手动添加成本] [生成定额成本]              │
└─────────────────────────────────────────────────┘
```

### 页面2: 定额计算

```
┌─────────────────────────────────────────────────┐
│ 🧮 定额成本计算                               │
├─────────────────────────────────────────────────┤
│                                                 │
│  项目信息                                       │
│  ─────────────────────────────────────────────  │
│  项目名称: [输入项目名称]                       │
│  项目类型: [装修 ▼]  [市政 ▼]  [建筑 ▼]        │
│  地区:     [全国 ▼]  [北京 ▼]  [上海 ▼]        │
│                                                 │
│  工程量清单                                       │
│  ┌─────────────────────────────────────────┐   │
│  │  项目         单位    数量      单价    │   │
│  │  ────────────────────────────────────  │   │
│  │  人工工日       工日   100     120    │   │
│  │  普通水泥       吨     50      450    │   │
│  │  钢筋          吨     10      4200   │   │
│  │  ...                                    │   │
│  │                                         │   │
│  │  [导入Excel] [添加项目] [移除]       │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  定额依据                                       │
│  ─────────────────────────────────────────────  │
│  ☑ 使用2024工程量清单计算规则                │
│  ☑ 企业自定义定额                            │
│  2024标准: [建筑安装工程 装修工程 市政工程 ▼]   │
│                                                 │
│  [计算成本]                                   │
│                                                 │
│  ┌─ 预估结果 ──────────────────────────────┐   │
│  │                                         │   │
│  │  人工费: ¥120,000                        │   │
│  │  材料费: ¥450,000                        │   │
│  │  机械费: ¥36,000                         │   │
│  │  管理费: ¥29,160  (6%)                  │   │
│  │  居间费: ¥22,800  (4%)                  │   │
│  │  利润:   ¥30,300  (5%)                  │   │
│  │  税金:   ¥60,234  (9%)                  │   │
│  │  ────────────────────────────────────  │   │
│  │  总计:   ¥778,494                       │   │
│  │                                         │   │
│  └─────────────────────────────────────────┘   │
│                                                 │
│  [保存为成本] [导出报表]                      │
└─────────────────────────────────────────────────┘
```

---

## 📋 完整功能清单

### ✅ 企业微信集成
- 接收群文件（提料单、采购单）
- 自动识别单据类型
- 下载并保存文件
- 异步解析单据
- 生成成本记录

### ✅ 成本库管理
- 汇总所有来源的成本
- 按项目分类展示
- 追溯成本来源
- 支持手动添加

### ✅ 定额计算
- 根据2024标准计算成本
- 支持自定义定额
- 工程量清单导入
- 自动计算7项费用

### ✅ 价格对比
- 预算 vs 成本 vs 市场价
- 费用构成对比
- 利润率分析
- 导出对比报表

---

## 🚀 实施步骤

### 阶段1: 数据库创建 (1小时)
- 创建 PostgreSQL 表
- 设置索引和约束

### 阶段2: 核心API开发 (2-3天)
- 文件上传和解析
- 定额计算引擎
- 企业微信webhook

### 阶段3: 前端开发 (2-3天)
- 成本管理界面
- 定额计算界面
- 价格对比界面

### 阶段4: 集成测试 (1天)
- 端到端测试
- 性能优化
- Bug修复

---

**总工作量: 6-8 天**

现在开始实施吗？我建议按以下顺序：

1. 先创建数据库表
2. 再实现核心API（上传、解析、计算）
3. 最后集成到React前端

你想从哪一步开始？
