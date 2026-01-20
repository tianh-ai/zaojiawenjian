"""企业微信集成路由"""
from fastapi import APIRouter, Request, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database.database import SessionLocal
from models.wechat import WechatDocument
from models.price import Price

router = APIRouter(prefix="/api/wechat", tags=["企业微信"])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/webhook")
async def wechat_webhook(request: Request):
    """
    企业微信机器人 Webhook
    接收群消息和文件
    """
    import xml.etree.ElementTree as ET
    from datetime import datetime

    # 解析 XML
    body = await request.body()
    root = ET.fromstring(body)

    msg_type = root.find("MsgType").text

    if msg_type == "file":
        # 接收文件
        file_id = root.find("FileId").text
        file_name = root.find("FileName").text

        # TODO: 下载文件
        # file_path = download_wechat_file(file_id, file_name)

        # 识别单据类型
        doc_type = identify_document_type(file_name)

        # 保存记录
        doc = WechatDocument(
            doc_type=doc_type,
            doc_id=file_id,
            file_name=file_name,
            receive_time=datetime.now(),
            parse_status='pending'
        )

        db = SessionLocal()
        try:
            db.add(doc)
            db.commit()
        finally:
            db.close()

        # 异步解析
        # parse_wechat_document.delay(doc.id)

        return {"errcode": 0, "errmsg": "ok", "doc_type": doc_type}

    return {"errcode": 0, "errmsg": "ok"}

@router.get("/documents")
async def list_wechat_documents(
    doc_type: str = None,
    parsed: bool = None,
    db: Session = Depends(get_db)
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
                "sender_name": d.sender_name,
                "receive_time": d.receive_time.isoformat() if d.receive_time else None,
                "parsed": d.parsed,
                "parse_status": d.parse_status,
                "price_id": d.price_id
            }
            for d in docs
        ]
    }

def identify_document_type(filename: str) -> str:
    """识别单据类型"""
    filename_lower = filename.lower()

    if '采购' in filename_lower or 'purchase' in filename_lower:
        return 'purchase_order'
    elif '提料' in filename_lower or 'requisition' in filename_lower:
        return 'requisition'
    else:
        return 'unknown'
