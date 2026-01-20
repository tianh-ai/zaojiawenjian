"""
价格管理 API 路由
"""

from fastapi import APIRouter, Depends, UploadFile, HTTPException
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime

from database.database import SessionLocal, engine
from models.price import Price, PriceItem
from models.project import Project
from pydantic import BaseModel

router = APIRouter(prefix="/api/prices", tags=["价格管理"])

# Pydantic 模型
class PriceUpload(BaseModel):
    project_id: int
    price_type: str = None  # 可选：手动指定类型

class ManualPriceInput(BaseModel):
    project_id: int
    price_name: str
    price_type: str  # budget/cost/market
    labor_amount: float = 0
    material_amount: float = 0
    machinery_amount: float = 0
    overhead_amount: float = 0
    intermediary_amount: float = 0
    profit_amount: float = 0
    tax_amount: float = 0
    remarks: str = None

# 依赖项
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/")
async def list_prices(
    project_id: int = None,
    price_type: str = None,
    db: Session = Depends(get_db)
):
    """查询价格列表"""
    query = db.query(Price)

    if project_id:
        query = query.filter_by(project_id=project_id)
    if price_type:
        query = query.filter_by(price_type=price_type)

    prices = query.order_by(Price.created_at.desc()).all()

    return {
        "prices": [
            {
                "id": p.id,
                "project_name": p.project.project_name if p.project else None,
                "price_type": p.price_type,
                "price_name": p.price_name,
                "total_amount": float(p.total_amount) if p.total_amount else 0,
                "source": p.source,
                "kb_indexed": p.kb_indexed,
                "created_at": p.created_at.isoformat()
            }
            for p in prices
        ]
    }

@router.post("/upload")
async def upload_price_file(
    project_id: int,
    file: UploadFile,
    price_type: str = None,
    db: Session = Depends(get_db)
):
    """上传价格文件"""
    # TODO: 实现文件解析逻辑
    # 1. 保存文件
    # 2. 识别类型
    # 3. 解析内容
    # 4. 保存到数据库

    return {
        "message": "文件上传功能开发中",
        "project_id": project_id,
        "filename": file.filename,
        "price_type": price_type
    }

@router.post("/manual")
async def manual_input_price(
    data: ManualPriceInput,
    db: Session = Depends(get_db)
):
    """手动录入价格"""
    # 计算总价
    total_amount = (
        data.labor_amount +
        data.material_amount +
        data.machinery_amount +
        data.overhead_amount +
        data.intermediary_amount +
        data.profit_amount +
        data.tax_amount
    )

    # 创建价格记录
    price = Price(
        project_id=data.project_id,
        price_type=data.price_type,
        price_name=data.price_name,
        source='手动录入',
        source_type='manual',
        labor_amount=data.labor_amount,
        material_amount=data.material_amount,
        machinery_amount=data.machinery_amount,
        overhead_amount=data.overhead_amount,
        intermediary_amount=data.intermediary_amount,
        profit_amount=data.profit_amount,
        tax_amount=data.tax_amount,
        total_amount=total_amount
    )

    db.add(price)
    db.commit()
    db.refresh(price)

    return {
        "id": price.id,
        "price_name": price.price_name,
        "total_amount": float(total_amount),
        "status": "created"
    }

@router.get("/{price_id}")
async def get_price_detail(
    price_id: int,
    db: Session = Depends(get_db)
):
    """获取价格详情"""
    price = db.query(Price).filter_by(id=price_id).first()

    if not price:
        raise HTTPException(status_code=404, detail="价格不存在")

    # 获取明细项
    items = db.query(PriceItem).filter_by(price_id=price_id).all()

    return {
        "price": {
            "id": price.id,
            "price_type": price.price_type,
            "price_name": price.price_name,
            "total_amount": float(price.total_amount),
            "source": price.source,
            "kb_indexed": price.kb_indexed
        },
        "breakdown": {
            "labor": float(price.labor_amount) if price.labor_amount else 0,
            "material": float(price.material_amount) if price.material_amount else 0,
            "machinery": float(price.machinery_amount) if price.machinery_amount else 0,
            "overhead": float(price.overhead_amount) if price.overhead_amount else 0,
            "intermediary": float(price.intermediary_amount) if price.intermediary_amount else 0,
            "profit": float(price.profit_amount) if price.profit_amount else 0,
            "tax": float(price.tax_amount) if price.tax_amount else 0
        },
        "items": [
            {
                "category": item.category,
                "item_name": item.item_name,
                "quantity": float(item.quantity) if item.quantity else 0,
                "unit": item.unit,
                "unit_price": float(item.unit_price) if item.unit_price else 0,
                "total_price": float(item.total_price) if item.total_price else 0
            }
            for item in items
        ]
    }

@router.get("/projects/{project_id}/comparison")
async def get_price_comparison(
    project_id: int,
    db: Session = Depends(get_db)
):
    """获取项目价格对比"""
    # 获取三种价格
    budget = db.query(Price).filter_by(project_id=project_id, price_type='budget').first()
    cost = db.query(Price).filter_by(project_id=project_id, price_type='cost').first()
    market = db.query(Price).filter_by(project_id=project_id, price_type='market').first()

    project = db.query(Project).filter_by(id=project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    comparison = {
        "project_name": project.project_name,
        "budget": {
            "exists": budget is not None,
            "total": float(budget.total_amount) if budget else 0,
            "breakdown": {
                "labor": float(budget.labor_amount) if budget else 0,
                "material": float(budget.material_amount) if budget else 0,
                "machinery": float(budget.machinery_amount) if budget else 0,
                "overhead": float(budget.overhead_amount) if budget else 0,
                "intermediary": float(budget.intermediary_amount) if budget else 0,
                "profit": float(budget.profit_amount) if budget else 0,
                "tax": float(budget.tax_amount) if budget else 0
            } if budget else None
        },
        "cost": {
            "exists": cost is not None,
            "total": float(cost.total_amount) if cost else 0,
            "breakdown": {
                "labor": float(cost.labor_amount) if cost else 0,
                "material": float(cost.material_amount) if cost else 0,
                "machinery": float(cost.machinery_amount) if cost else 0,
                "overhead": float(cost.overhead_amount) if cost else 0,
                "intermediary": float(cost.intermediary_amount) if cost else 0,
                "profit": float(cost.profit_amount) if cost else 0,
                "tax": float(cost.tax_amount) if cost else 0
            } if cost else None
        },
        "market": {
            "exists": market is not None,
            "total": float(market.total_amount) if market else 0,
            "breakdown": {
                "labor": float(market.labor_amount) if market else 0,
                "material": float(market.material_amount) if market else 0,
                "machinery": float(market.machinery_amount) if market else 0,
                "overhead": float(market.overhead_amount) if market else 0,
                "intermediary": float(market.intermediary_amount) if market else 0,
                "profit": float(market.profit_amount) if market else 0,
                "tax": float(market.tax_amount) if market else 0
            } if market else None
        }
    }

    # 计算差异
    if budget and cost:
        comparison['savings'] = float(budget.total_amount - cost.total_amount)
        comparison['savings_rate'] = float((budget.total_amount - cost.total_amount) / budget.total_amount * 100) if budget.total_amount > 0 else 0

    return comparison

@router.delete("/{price_id}")
async def delete_price(
    price_id: int,
    db: Session = Depends(get_db)
):
    """删除价格"""
    price = db.query(Price).filter_by(id=price_id).first()

    if not price:
        raise HTTPException(status_code=404, detail="价格不存在")

    db.delete(price)
    db.commit()

    return {"status": "deleted", "id": price_id}
