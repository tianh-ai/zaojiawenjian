"""
知识库管理 API
提供文档管理、搜索等功能
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks
from pydantic import BaseModel
from typing import Optional, List
import json
from pathlib import Path

router = APIRouter()

# ========== 数据模型 ==========

class SearchRequest(BaseModel):
    query: str
    mode: str = "auto"  # auto, fts5, graphrag, both
    limit: int = 10

class DocumentListItem(BaseModel):
    id: str
    filename: str
    size: int
    upload_time: str
    status: str  # pending, processing, completed, failed

class SearchResponse(BaseModel):
    query: str
    mode: str
    results: List[dict]
    total: int
    elapsed_ms: float

# ========== 搜索接口 ==========

@router.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    """
    混合搜索（FTS5 + GraphRAG）

    模式说明：
    - auto: 自动选择（默认 FTS5，复杂查询用 GraphRAG）
    - fts5: 快速全文搜索
    - graphrag: 深度知识图谱推理
    - both: 同时使用两种搜索
    """
    import time
    from hybrid_search import HybridSearchEngine

    start = time.time()

    try:
        engine = HybridSearchEngine()
        result = engine.search(req.query, req.mode)

        elapsed = (time.time() - start) * 1000

        return SearchResponse(
            query=req.query,
            mode=req.mode,
            results=result.get("results", []),
            total=result.get("total", 0),
            elapsed_ms=elapsed
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")

# ========== 文档管理接口 ==========

@router.get("/documents", response_model=List[DocumentListItem])
async def list_documents(
    status: Optional[str] = None,
    limit: int = 100
):
    """获取文档列表"""
    try:
        import sqlite3

        db_path = Path("/Volumes/SSD/知识库/fts_index.db")
        if not db_path.exists():
            return []

        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        query = "SELECT * FROM documents"
        params = []

        if status:
            query += " WHERE status = ?"
            params.append(status)

        query += " ORDER BY upload_time DESC LIMIT ?"
        params.append(limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [DocumentListItem(**dict(row)) for row in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文档列表失败: {str(e)}")

@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    """删除文档"""
    try:
        import sqlite3

        db_path = Path("/Volumes/SSD/知识库/fts_index.db")
        if not db_path.exists():
            raise HTTPException(status_code=404, detail="数据库不存在")

        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 检查文档是否存在
        cursor.execute("SELECT filename FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()

        if not row:
            conn.close()
            raise HTTPException(status_code=404, detail="文档不存在")

        filename = row[0]

        # 删除数据库记录
        cursor.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        cursor.execute("DELETE FROM fts_docs WHERE docid = ?", (doc_id,))
        conn.commit()
        conn.close()

        # 删除文件
        input_path = Path("/Volumes/SSD/知识库/input") / filename
        if input_path.exists():
            input_path.unlink()

        return {"message": "文档已删除", "doc_id": doc_id}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除文档失败: {str(e)}")

@router.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None
):
    """
    上传文档并加入索引队列

    支持格式：PDF, DOCX, TXT, 图片（OCR）
    """
    try:
        from datetime import datetime

        # 保存文件到 upload 目录
        upload_dir = Path("/Users/tianmac/vscode/造价投标文件生成/upload")
        upload_dir.mkdir(parents=True, exist_ok=True)

        file_path = upload_dir / file.filename

        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # 加入导入队列
        queue_file = Path("/Users/tianmac/vscode/造价投标文件生成/import_queue.json")

        if queue_file.exists():
            with open(queue_file, 'r', encoding='utf-8') as f:
                queue_data = json.load(f)
        else:
            queue_data = {"tasks": [], "current": None}

        # 添加任务
        task_id = f"{int(datetime.now().timestamp())}"
        queue_data["tasks"].append({
            "id": task_id,
            "file_path": str(file_path),
            "filename": file.filename,
            "status": "pending",
            "created_at": datetime.now().isoformat()
        })

        with open(queue_file, 'w', encoding='utf-8') as f:
            json.dump(queue_data, f, ensure_ascii=False, indent=2)

        return {
            "message": "文件已上传，等待处理",
            "doc_id": task_id,
            "filename": file.filename,
            "status": "queued"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"上传失败: {str(e)}")

@router.get("/documents/{doc_id}/content")
async def get_document_content(doc_id: str):
    """获取文档内容"""
    try:
        import sqlite3

        db_path = Path("/Volumes/SSD/知识库/fts_index.db")
        if not db_path.exists():
            raise HTTPException(status_code=404, detail="数据库不存在")

        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM documents WHERE id = ?", (doc_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            raise HTTPException(status_code=404, detail="文档不存在")

        return dict(row)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文档内容失败: {str(e)}")
