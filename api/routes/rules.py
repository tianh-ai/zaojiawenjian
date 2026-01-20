"""定额规则路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database.database import SessionLocal
from models.rule import QuotationRule

router = APIRouter(prefix="/api/rules", tags=["定额规则"])

class RuleCreate(BaseModel):
    rule_name: str
    rule_category: str  # labor/material/machinery/overhead/profit/tax/intermediary
    project_type: str = None
    region: str = "通用"
    rate_type: str  # percentage/unit_price
    rate_value: float
    base_type: str = None
    standard_2024_ref: str = None

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/")
async def list_rules(
    category: str = None,
    project_type: str = None,
    db: Session = Depends(get_db)
):
    """查询定额规则"""
    query = db.query(QuotationRule).filter_by(is_active=True)

    if category:
        query = query.filter_by(rule_category=category)
    if project_type:
        query = query.filter_by(project_type=project_type)

    rules = query.all()

    return {
        "rules": [
            {
                "id": r.id,
                "rule_name": r.rule_name,
                "rule_category": r.rule_category,
                "project_type": r.project_type,
                "region": r.region,
                "rate_type": r.rate_type,
                "rate_value": float(r.rate_value) if r.rate_value else None,
                "base_type": r.base_type,
                "standard_2024_ref": r.standard_2024_ref
            }
            for r in rules
        ]
    }

@router.post("/")
async def create_rule(rule: RuleCreate, db: Session = Depends(get_db)):
    """创建自定义定额规则"""
    new_rule = QuotationRule(
        rule_name=rule.rule_name,
        rule_category=rule.rule_category,
        project_type=rule.project_type,
        region=rule.region,
        rate_type=rule.rate_type,
        rate_value=rule.rate_value,
        base_type=rule.base_type,
        standard_2024_ref=rule.standard_2024_ref
    )

    db.add(new_rule)
    db.commit()
    db.refresh(new_rule)

    return {"id": new_rule.id, "status": "created", "rule_name": new_rule.rule_name}

@router.put("/{rule_id}")
async def update_rule(
    rule_id: int,
    rule: RuleCreate,
    db: Session = Depends(get_db)
):
    """更新定额规则"""
    existing_rule = db.query(QuotationRule).filter_by(id=rule_id).first()

    if not existing_rule:
        raise HTTPException(status_code=404, detail="规则不存在")

    existing_rule.rule_name = rule.rule_name
    existing_rule.rule_category = rule.rule_category
    existing_rule.rate_type = rule.rate_type
    existing_rule.rate_value = rule.rate_value
    # ... 更新其他字段

    db.commit()

    return {"status": "updated", "id": rule_id}

@router.delete("/{rule_id}")
async def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    """删除定额规则（软删除）"""
    rule = db.query(QuotationRule).filter_by(id=rule_id).first()

    if not rule:
        raise HTTPException(status_code=404, detail="规则不存在")

    rule.is_active = False
    db.commit()

    return {"status": "deleted", "id": rule_id}
