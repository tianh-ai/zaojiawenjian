"""
数据库连接和初始化
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base

# 数据库连接字符串
# TODO: 根据实际情况修改
DATABASE_URL = "postgresql://tianmac@localhost/tender_db"

# 创建引擎
engine = create_engine(DATABASE_URL, echo=False)

# 创建会话
SessionLocal = sessionmaker(autocommit=False, autoflush=False)

# Base 类
Base = declarative_base()

def init_db():
    """初始化数据库表"""
    from models import price, project, rule, wechat

    # 导入所有模型以确保注册
    Base.metadata.create_all(bind=engine)
    print("✅ 数据库表已创建")
