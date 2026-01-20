"""
SQLAlchemy 模型定义
"""

from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean, DECIMAL, ForeignKey, Numeric
from sqlalchemy.orm import relationship
from database.database import Base

class Project(Base):
    __tablename__ = 'projects'

    id = Column(Integer, primary_key=True, index=True)
    project_name = Column(String(200), nullable=False, unique=True)
    project_code = Column(String(100))
    project_location = Column(String(200))
    tender_date = Column(DateTime)
    construction_period = Column(String(100))
    status = Column(String(20), default='planning')
    created_at = Column(DateTime, server_default='func(now())')
    updated_at = Column(DateTime, server_default='func(now())')

    # 关系
    prices = relationship("Price", back_populates="project")

class Price(Base):
    __tablename__ = 'prices'

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)

    # 价格类型
    price_type = Column(String(20), nullable=False)  # 'budget', 'cost', 'market'

    # 基本信息
    price_name = Column(String(200), nullable=False)
    source = Column(String(200))
    source_type = Column(String(20), default='file')

    # 7项构成
    labor_amount = Column(Numeric(12, 2), default=0)
    material_amount = Column(Numeric(12, 2), default=0)
    machinery_amount = Column(Numeric(12, 2), default=0)
    overhead_amount = Column(Numeric(12, 2), default=0)
    intermediary_amount = Column(Numeric(12, 2), default=0)
    profit_amount = Column(Numeric(12, 2), default=0)
    tax_amount = Column(Numeric(12, 2), default=0)

    # 总价
    total_amount = Column(Numeric(14, 2), nullable=False)

    # 文件信息
    file_name = Column(String(255))
    file_path = Column(String(500))

    # 计算依据
    calculation_basis = Column(Text)

    # 知识库
    kb_indexed = Column(Boolean, default=False)

    created_at = Column(DateTime, server_default='func(now())')
    updated_at = Column(DateTime, server_default='func(now())')

    # 关系
    project = relationship("Project", back_populates="prices")
    items = relationship("PriceItem", back_populates="price")

class QuotationRule(Base):
    __tablename__ = 'quotation_rules'

    id = Column(Integer, primary_key=True, index=True)
    rule_name = Column(String(200), nullable=False)
    rule_category = Column(String(50), nullable=False)  # labor/material/machinery/overhead/profit/tax/intermediary

    # 适用范围
    project_type = Column(String(100))
    region = Column(String(100), default='通用')

    # 费率/单价
    rate_type = Column(String(20), nullable=False)  # 'percentage', 'unit_price'
    rate_value = Column(Numeric(10, 4), nullable=False)

    base_type = Column(String(50))

    # 2024标准参考
    standard_2024_ref = Column(String(500)

    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, server_default='func(now())')
    updated_at = Column(DateTime, server_default='func(now())')

class WechatDocument(Base):
    __tablename__ = 'wechat_documents'

    id = Column(Integer, primary_key=True, index=True)

    # 单据信息
    doc_type = Column(String(50), nullable=False)  # 'purchase_order', 'requisition'
    doc_id = Column(String(100))
    chat_id = Column(String(100), index=True)

    # 企业微信信息
    sender_name = Column(String(200))
    receive_time = Column(DateTime)

    # 文件信息
    file_name = Column(String(255))
    file_path = Column(String(500))
    file_size = Column(Integer)

    # 解析状态
    parsed = Column(Boolean, default=False)
    parse_status = Column(String(50), default='pending')

    # 关联成本
    price_id = Column(Integer, ForeignKey('prices.id', ondelete='SET NULL'))

    created_at = Column(DateTime, server_default='func(now()'))

class PriceItem(Base):
    __tablename__ = 'price_items'

    id = Column(Integer, primary_key=True, index=True)
    price_id = Column(Integer, ForeignKey('prices.id', ondelete='CASCADE'), nullable=False, index=True)

    # 分类
    category = Column(String(20), nullable=False)  # labor/material/machinery/overhead/intermediary/profit/tax

    # 项目信息
    seq_no = Column(Integer)
    item_code = Column(String(100))
    item_name = Column(Text, nullable=False)
    unit = Column(String(20))
    quantity = Column(Numeric(10, 2))
    unit_price = Column(Numeric(10, 2))
    total_price = Column(Numeric(12, 2))

    # 来源
    source_type = Column(String(50))
    source_id = Column(Integer)

    remarks = Column(Text)

    created_at = Column(DateTime, server_default='func(now()'))

    # 关系
    price = relationship("Price", back_populates="items")
