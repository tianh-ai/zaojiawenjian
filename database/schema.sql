-- 报价数据库表结构
-- PostgreSQL

-- 1. 项目表
CREATE TABLE projects (
    id SERIAL PRIMARY KEY,
    project_name VARCHAR(200) NOT NULL UNIQUE,
    project_code VARCHAR(100),
    project_location VARCHAR(200),
    tender_date DATE,
    status VARCHAR(20) DEFAULT 'planning',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- 2. 预算表（招标控制价）
CREATE TABLE budgets (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,
    budget_name VARCHAR(200),
    total_amount DECIMAL(14,2),
    file_name VARCHAR(255),
    file_path VARCHAR(500),
    kb_indexed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- 3. 成本表（细分为合同、采购、询价）
CREATE TABLE costs (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 成本信息
    cost_name VARCHAR(200) NOT NULL,
    cost_type VARCHAR(50) NOT NULL,  -- contract(合同)/purchase(采购)/inquiry(询价)

    -- 金额
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_amount DECIMAL(14,2),

    -- 合同信息（如果是合同成本）
    supplier_name VARCHAR(200),           -- 供应商名称
    contract_no VARCHAR(100),             -- 合同编号
    contract_date DATE,                   -- 合同日期

    -- 文件信息
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- 4. 市场价表（手动填写 + 外部报价）
CREATE TABLE market_prices (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,

    -- 价格信息
    price_name VARCHAR(200) NOT NULL,
    source VARCHAR(200),                  -- 来源（手动填写/XX公司）
    source_type VARCHAR(20) DEFAULT 'manual',  -- manual(手动)/file(文件)

    -- 金额
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_amount DECIMAL(14,2),

    -- 文件信息（如果是文件上传）
    file_name VARCHAR(255),
    file_path VARCHAR(500),

    -- 备注
    remarks TEXT,

    -- 知识库
    kb_indexed BOOLEAN DEFAULT FALSE,

    created_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- 5. 价格明细表（通用）
CREATE TABLE price_items (
    id SERIAL PRIMARY KEY,

    -- 关联（只能关联一个）
    budget_id INTEGER REFERENCES budgets(id) ON DELETE CASCADE,
    cost_id INTEGER REFERENCES costs(id) ON DELETE CASCADE,
    market_price_id INTEGER REFERENCES market_prices(id) ON DELETE CASCADE,

    -- 项目信息
    seq_no INTEGER,
    item_code VARCHAR(100),
    item_name TEXT NOT NULL,
    unit VARCHAR(20),
    quantity DECIMAL(10,2),
    unit_price DECIMAL(10,2),
    total_price DECIMAL(12,2),

    category VARCHAR(50),
    remarks TEXT,

    created_at TIMESTAMP DEFAULT NOW()
);

-- 索引
CREATE INDEX idx_costs_project ON costs(project_id);
CREATE INDEX idx_costs_type ON costs(cost_type);
CREATE INDEX idx_market_prices_project ON market_prices(project_id);
CREATE INDEX idx_price_items_cost ON price_items(cost_id);
