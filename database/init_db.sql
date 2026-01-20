-- 报价数据库初始化脚本
-- 创建数据库和表结构

-- 创建数据库
-- CREATE DATABASE tender_db;
-- \c tender_db

-- 1. 项目表
CREATE TABLE IF NOT EXISTS projects (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL UNIQUE,
    project_code VARCHAR(100),
    project_location VARCHAR(200),
    tender_date DATE,
    construction_period VARCHAR(100),
    status VARCHAR(20) DEFAULT 'planning',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- 2. 价格表（统一结构：预算、成本、市场价）
CREATE TABLE IF NOT EXISTS prices (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 价格类型
    price_type VARCHAR(20) NOT NULL CHECK (price_type IN ('budget', 'cost', 'market')),

    -- 基本信息
    price_name VARCHAR(200) NOT NULL,
    source VARCHAR(200),
    source_type VARCHAR(20) DEFAULT 'file' CHECK (source_type IN ('file', 'manual', 'wechat', 'calculated')),

    -- 7项构成
    labor_amount DECIMAL(12,2) DEFAULT 0 CHECK (labor_amount >= 0),
    material_amount DECIMAL(12,2) DEFAULT 0 CHECK (material_amount >= 0),
    machinery_amount DECIMAL(12,2) DEFAULT 0 CHECK (machinery_amount >= 0),
    overhead_amount DECIMAL(12,2) DEFAULT 0 CHECK (overhead_amount >= 0),
    intermediary_amount DECIMAL(12,2) DEFAULT 0 CHECK (intermediary_amount >= 0),
    profit_amount DECIMAL(12,2) DEFAULT 0 CHECK (profit_amount >= 0),
    tax_amount DECIMAL(12,2) DEFAULT 0 CHECK (tax_amount >= 0),

    -- 总价
    total_amount DECIMAL(14,2) NOT NULL,

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 计算依据（如果是自动计算）
    calculation_basis TEXT,

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- 3. 定额规则表
CREATE TABLE IF NOT EXISTS quotation_rules (
    id SERIAL PRIMARY KEY,

    -- 规则信息
    rule_name VARCHAR(200) NOT NULL,
    rule_category VARCHAR(50) NOT NULL, -- labor/material/machinery/overhead/profit/tax/intermediary

    -- 适用范围
    project_type VARCHAR(100),
    region VARCHAR(100) DEFAULT '通用',

    -- 费率/单价
    rate_type VARCHAR(20) NOT NULL CHECK (rate_type IN ('percentage', 'unit_price')),
    rate_value DECIMAL(10,4) NOT NULL,

    -- 计算基数类型
    base_type VARCHAR(50),

    -- 2024标准参考
    standard_2024_ref VARCHAR(500),

    -- 状态
    is_active BOOLEAN DEFAULT TRUE,

    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- 4. 企业微信单据表
CREATE TABLE IF NOT EXISTS wechat_documents (
    id SERIAL PRIMARY KEY,

    -- 单据信息
    doc_type VARCHAR(50) NOT NULL CHECK (doc_type IN ('purchase_order', 'requisition')),
    doc_id VARCHAR(100), -- 企业微信消息ID
    chat_id VARCHAR(100),

    -- 企业微信信息
    sender_name VARCHAR(200),
    receive_time TIMESTAMP,

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),
    file_size BIGINT,

    -- 解析状态
    parsed BOOLEAN DEFAULT FALSE,
    parse_status VARCHAR(50) DEFAULT 'pending',

    -- 关联的成本记录
    price_id INTEGER,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (price_id) REFERENCES prices(id) ON DELETE SET NULL
);

-- 5. 价格明细表
CREATE TABLE IF NOT EXISTS price_items (
    id SERIAL PRIMARY KEY,
    price_id INTEGER NOT NULL,

    -- 分类
    category VARCHAR(20) NOT NULL CHECK (category IN ('labor', 'material', 'machinery', 'overhead', 'intermediary', 'profit', 'tax')),

    -- 项目信息
    seq_no INTEGER,
    item_code VARCHAR(100),
    item_name TEXT NOT NULL,
    unit VARCHAR(20),
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_price DECIMAL(12,2),

    -- 来源
    source_type VARCHAR(50),
    source_id INTEGER, -- wechat_documents.id

    remarks TEXT,

    created_at TIMESTAMP DEFAULT NOW(),

    FOREIGN KEY (price_id) REFERENCES prices(id) ON DELETE CASCADE
);

-- 创建索引
CREATE INDEX IF NOT EXISTS idx_prices_project ON prices(project_id);
CREATE INDEX IF NOT EXISTS idx_prices_type ON prices(price_type);
CREATE INDEX IF NOT EXISTS idx_prices_project_type ON prices(project_id, price_type);

CREATE INDEX IF NOT EXISTS idx_rules_category ON quotation_rules(rule_category);
CREATE INDEX IF NOT EXISTS idx_rules_active ON quotation_rules(is_active);

CREATE INDEX IF NOT EXISTS idx_wechat_chat_id ON wechat_documents(chat_id);
CREATE INDEX IF NOT EXISTS idx_wechat_parsed ON wechat_documents(parsed);

CREATE INDEX IF NOT EXISTS idx_items_price_id ON price_items(price_id);
CREATE INDEX IF NOT EXISTS idx_items_category ON price_items(category);

-- 插入默认2024定额规则
INSERT INTO quotation_rules (rule_name, rule_category, rate_type, rate_value, base_type, standard_2024_ref) VALUES
  -- 人工费
  ('2024-人工费率', 'labor', 'percentage', 0.35, 'material_amount', '2024建筑安装工程计价定额'),
  -- 材料费
  ('2024-材料费', 'material', 'unit_price', 0, NULL, '2024建筑安装工程计价定额'),
  -- 机械费
  ('2024-机械费率', 'machinery', 'percentage', 0.08, 'labor_material_sum', '2024建筑安装工程计价定额'),
  -- 管理费
  ('2024-管理费率', 'overhead', 'percentage', 0.06, 'labor_machinery_sum', '2024建筑安装工程计价定额'),
  -- 利润
  ('2024-利润率', 'profit', 'percentage', 0.05, 'labor_material_machinery_sum', '2024建筑安装工程计价定额'),
  -- 税金
  ('2024-税率', 'tax', 'percentage', 0.09, 'total_before_tax', '2024建筑安装工程计价定额'),
  -- 居间费
  ('2024-居间费率', 'intermediary', 'percentage', 0.04, 'labor_material_sum', '2024建筑安装工程计价定额');

-- 创建视图：价格对比
CREATE OR REPLACE VIEW price_comparison_view AS
SELECT
    p.id AS project_id,
    p.project_name,

    -- 预算
    b.id AS budget_id,
    b.total_amount AS budget_amount,
    b.labor_amount AS budget_labor,
    b.material_amount AS budget_material,

    -- 成本
    c.id AS cost_id,
    c.total_amount AS cost_amount,
    c.labor_amount AS cost_labor,
    c.material_amount AS cost_material,

    -- 市场价
    m.id AS market_id,
    m.total_amount AS market_amount,
    m.labor_amount AS market_labor,
    m.material_amount AS market_material,

    -- 差异
    (b.total_amount - c.total_amount) AS budget_minus_cost,
    (b.total_amount - c.total_amount) / NULLIF(b.total_amount, 0) * 100 AS savings_rate

FROM projects p
LEFT JOIN prices b ON b.project_id = p.id AND b.price_type = 'budget'
LEFT JOIN prices c ON c.project_id = p.id AND c.price_type = 'cost'
LEFT JOIN prices m ON m.project_id = p.id AND m.price_type = 'market';

-- 授权（根据需要修改）
-- GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO tender_user;
-- GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO tender_user;

COMMENT ON TABLE projects IS '项目表';
COMMENT ON TABLE prices IS '价格表（预算/成本/市场价，结构统一）';
COMMENT ON TABLE quotation_rules IS '定额规则表（企业自定义）';
COMMENT ON TABLE wechat_documents IS '企业微信单据表';
COMMENT ON TABLE price_items IS '价格明细表';
