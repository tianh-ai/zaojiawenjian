"""项目管理路由"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database.database import SessionLocal
from models.project import Project
from models.price import Price

router = APIRouter(prefix="/api/projects", tags=["项目管理"])

class ProjectCreate(BaseModel):
    project_name: str
    project_code: str = None
    project_location: str = None
    tender_date: str = None
    construction_period: str = None

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/")
async def list_projects(db: Session = Depends(get_db)):
    """查询项目列表"""
    projects = db.query(Project).order_by(Project.created_at.desc()).all()

    return {
        "projects": [
            {
                "id": p.id,
                "project_name": p.project_name,
                "project_code": p.project_code,
                "project_location": p.project_location,
                "tender_date": p.tender_date.isoformat() if p.tender_date else None,
                "status": p.status,
                "created_at": p.created_at.isoformat()
            }
            for p in projects
        ]
    }

@router.post("/")
async def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    """创建项目"""
    # 检查是否已存在
    existing = db.query(Project).filter_by(project_name=project.project_name).first()
    if existing:
        raise HTTPException(status_code=400, detail="项目名称已存在")

    new_project = Project(
        project_name=project.project_name,
        project_code=project.project_code,
        project_location=project.project_location,
        tender_date=project.tender_date,
        construction_period=project.construction_period
    )

    db.add(new_project)
    db.commit()
    db.refresh(new_project)

    return {"id": new_project.id, "project_name": new_project.project_name, "status": "created"}

@router.get("/{project_id}")
async def get_project(project_id: int, db: Session = Depends(get_db)):
    """获取项目详情"""
    project = db.query(Project).filter_by(id=project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    # 获取项目的所有价格
    prices = db.query(Price).filter_by(project_id=project_id).all()

    return {
        "project": {
            "id": project.id,
            "project_name": project.project_name,
            "project_code": project.project_code,
            "project_location": project.project_location,
            "tender_date": project.tender_date.isoformat() if project.tender_date else None,
            "status": project.status
        },
        "prices": [
            {
                "id": p.id,
                "price_type": p.price_type,
                "price_name": p.price_name,
                "total_amount": float(p.total_amount) if p.total_amount else 0
            }
            for p in prices
        ]
    }

@router.delete("/{project_id}")
async def delete_project(project_id: int, db: Session = Depends(get_db)):
    """删除项目（会级联删除所有价格）"""
    project = db.query(Project).filter_by(id=project_id).first()

    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    db.delete(project)
    db.commit()

    return {"status": "deleted", "id": project_id}
