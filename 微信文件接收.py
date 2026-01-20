"""
📱 微信文件接收服务
支持通过企业微信/Webhook 发送文件到知识库

使用方式：
1. 企业微信机器人：直接发送文件给机器人
2. HTTP API：POST 文件到 /upload
3. 微信文件助手：配合 NAS 同步

启动命令：
    python 微信文件接收.py

访问地址：
    http://localhost:8502
"""

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import os
import sys
import json
import hashlib
import aiofiles
from pathlib import Path
from datetime import datetime
from typing import Optional, List
import shutil

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from 生成配置.标签管理 import TagManager, AutoTagger

# ========== 配置 ==========

WORKSPACE = Path("/Users/tianmac/vscode/造价投标文件生成")
UPLOAD_DIR = WORKSPACE / "uploads"  # 临时上传目录
INPUT_DIR = WORKSPACE / "ragtest" / "input"  # 知识库输入目录
TAG_STORAGE = WORKSPACE / "ragtest" / "tags"  # 标签存储目录

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
INPUT_DIR.mkdir(parents=True, exist_ok=True)

# 支持的文件类型
ALLOWED_EXTENSIONS = {'.txt', '.pdf', '.docx', '.doc', '.xlsx', '.xls'}

# ========== FastAPI 应用 ==========

app = FastAPI(
    title="📚 知识库文件接收服务",
    description="通过微信/API发送文件到知识库",
    version="1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 标签管理器
tag_manager = TagManager(str(TAG_STORAGE))


# ========== 工具函数 ==========

def convert_to_txt(file_path: Path) -> Optional[Path]:
    """将文件转换为txt格式"""
    suffix = file_path.suffix.lower()
    
    if suffix == '.txt':
        return file_path
    
    txt_path = INPUT_DIR / (file_path.stem + '.txt')
    
    try:
        if suffix == '.pdf':
            import fitz
            doc = fitz.open(file_path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(text)
            return txt_path
            
        elif suffix in ['.docx', '.doc']:
            from docx import Document
            doc = Document(file_path)
            text = '\n'.join([p.text for p in doc.paragraphs])
            
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(text)
            return txt_path
            
        elif suffix in ['.xlsx', '.xls']:
            import pandas as pd
            df = pd.read_excel(file_path)
            text = df.to_string()
            
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(text)
            return txt_path
            
    except Exception as e:
        print(f"转换失败: {e}")
        return None
    
    return None


async def process_uploaded_file(
    file_path: Path,
    filename: str,
    project_name: str = "",
    tags: List[str] = None
):
    """处理上传的文件"""
    
    # 1. 读取内容（用于自动标签和元数据）
    try:
        if file_path.suffix.lower() == '.txt':
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
        else:
            # 先转换再读取
            txt_path = convert_to_txt(file_path)
            if txt_path and txt_path.exists():
                with open(txt_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
            else:
                content = ""
    except:
        content = ""
    
    # 2. 自动识别标签
    auto_tags = AutoTagger.auto_tag(content, filename)
    
    # 3. 转换并复制到知识库
    if file_path.suffix.lower() == '.txt':
        dest_path = INPUT_DIR / filename
        shutil.copy(file_path, dest_path)
    else:
        dest_path = convert_to_txt(file_path)
    
    # 4. 注册到标签管理器
    if dest_path and dest_path.exists():
        metadata = tag_manager.add_document(
            filename=filename,
            content=content,
            domain=auto_tags.get("domain", ""),
            doc_type=auto_tags.get("doc_type", ""),
            topics=auto_tags.get("topics", []) + (tags or []),
            project_name=project_name,
            source="微信上传"
        )
        return {
            "success": True,
            "doc_id": metadata.doc_id,
            "filename": filename,
            "dest_path": str(dest_path),
            "auto_tags": auto_tags,
            "char_count": len(content)
        }
    
    return {"success": False, "error": "文件处理失败"}


# ========== API 路由 ==========

@app.get("/", response_class=HTMLResponse)
async def home():
    """首页 - 上传界面"""
    html = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>📚 知识库文件上传</title>
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
            background: #f5f5f5;
        }
        .card {
            background: white;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        h1 { color: #333; margin-bottom: 8px; }
        .subtitle { color: #666; margin-bottom: 24px; }
        
        .upload-zone {
            border: 2px dashed #ddd;
            border-radius: 8px;
            padding: 40px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s;
        }
        .upload-zone:hover { border-color: #007bff; background: #f8f9fa; }
        .upload-zone.dragover { border-color: #28a745; background: #e8f5e9; }
        
        input[type="file"] { display: none; }
        
        .form-group { margin-bottom: 16px; }
        label { display: block; margin-bottom: 4px; font-weight: 500; }
        input[type="text"], select {
            width: 100%;
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 6px;
            font-size: 14px;
        }
        
        .btn {
            background: #007bff;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 16px;
            width: 100%;
        }
        .btn:hover { background: #0056b3; }
        .btn:disabled { background: #ccc; cursor: not-allowed; }
        
        .file-list { margin-top: 16px; }
        .file-item {
            display: flex;
            justify-content: space-between;
            padding: 8px 12px;
            background: #f8f9fa;
            border-radius: 4px;
            margin-bottom: 8px;
        }
        .file-item .remove { color: #dc3545; cursor: pointer; }
        
        .result {
            margin-top: 16px;
            padding: 12px;
            border-radius: 6px;
        }
        .result.success { background: #d4edda; color: #155724; }
        .result.error { background: #f8d7da; color: #721c24; }
        
        .stats { display: flex; gap: 16px; margin-bottom: 16px; }
        .stat-item {
            flex: 1;
            text-align: center;
            padding: 12px;
            background: #e3f2fd;
            border-radius: 8px;
        }
        .stat-value { font-size: 24px; font-weight: bold; color: #1976d2; }
        .stat-label { font-size: 12px; color: #666; }
        
        .tag-input { display: flex; gap: 8px; }
        .tag-input input { flex: 1; }
        .tag-input button { padding: 10px 16px; }
        .tags { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
        .tag {
            background: #e3f2fd;
            padding: 4px 12px;
            border-radius: 16px;
            font-size: 12px;
            display: flex;
            align-items: center;
            gap: 4px;
        }
        .tag .remove { cursor: pointer; color: #666; }
    </style>
</head>
<body>
    <div class="card">
        <h1>📚 知识库文件上传</h1>
        <p class="subtitle">通过微信发送文件或直接上传</p>
        
        <div id="stats" class="stats">
            <div class="stat-item">
                <div class="stat-value" id="doc-count">-</div>
                <div class="stat-label">文档数</div>
            </div>
            <div class="stat-item">
                <div class="stat-value" id="tag-count">-</div>
                <div class="stat-label">标签数</div>
            </div>
        </div>
    </div>
    
    <div class="card">
        <form id="uploadForm">
            <div class="upload-zone" id="dropZone">
                <div>📄 点击或拖拽文件到这里</div>
                <div style="font-size: 12px; color: #999; margin-top: 8px;">
                    支持 PDF、Word、Excel、TXT
                </div>
                <input type="file" id="fileInput" multiple accept=".pdf,.doc,.docx,.txt,.xls,.xlsx">
            </div>
            
            <div class="file-list" id="fileList"></div>
            
            <div class="form-group">
                <label>项目名称（可选）</label>
                <input type="text" id="projectName" placeholder="例如：某市政道路工程">
            </div>
            
            <div class="form-group">
                <label>标签（可选）</label>
                <div class="tag-input">
                    <input type="text" id="tagInput" placeholder="输入标签后按回车">
                    <button type="button" onclick="addTag()">添加</button>
                </div>
                <div class="tags" id="tagList"></div>
            </div>
            
            <button type="submit" class="btn" id="submitBtn" disabled>
                📤 上传到知识库
            </button>
        </form>
        
        <div id="result"></div>
    </div>
    
    <div class="card">
        <h3>📱 微信快捷上传</h3>
        <p style="font-size: 14px; color: #666;">
            1. 复制此链接发送到微信<br>
            2. 在微信中打开链接<br>
            3. 直接上传文件
        </p>
        <input type="text" id="shareLink" readonly style="background: #f5f5f5;">
        <button onclick="copyLink()" style="margin-top: 8px; padding: 8px 16px;">复制链接</button>
    </div>

<script>
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const fileList = document.getElementById('fileList');
    const submitBtn = document.getElementById('submitBtn');
    const result = document.getElementById('result');
    
    let selectedFiles = [];
    let tags = [];
    
    // 获取统计
    fetch('/api/stats').then(r => r.json()).then(data => {
        document.getElementById('doc-count').textContent = data.total_documents;
        document.getElementById('tag-count').textContent = data.total_tags;
    });
    
    // 设置分享链接
    document.getElementById('shareLink').value = window.location.href;
    
    function copyLink() {
        navigator.clipboard.writeText(window.location.href);
        alert('链接已复制！');
    }
    
    // 拖拽上传
    dropZone.addEventListener('click', () => fileInput.click());
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });
    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');
        handleFiles(e.dataTransfer.files);
    });
    
    fileInput.addEventListener('change', (e) => {
        handleFiles(e.target.files);
    });
    
    function handleFiles(files) {
        for (let file of files) {
            if (!selectedFiles.some(f => f.name === file.name)) {
                selectedFiles.push(file);
            }
        }
        renderFileList();
    }
    
    function renderFileList() {
        fileList.innerHTML = selectedFiles.map((f, i) => `
            <div class="file-item">
                <span>📄 ${f.name} (${(f.size/1024).toFixed(1)} KB)</span>
                <span class="remove" onclick="removeFile(${i})">✕</span>
            </div>
        `).join('');
        submitBtn.disabled = selectedFiles.length === 0;
    }
    
    function removeFile(index) {
        selectedFiles.splice(index, 1);
        renderFileList();
    }
    
    // 标签
    document.getElementById('tagInput').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            addTag();
        }
    });
    
    function addTag() {
        const input = document.getElementById('tagInput');
        const tag = input.value.trim();
        if (tag && !tags.includes(tag)) {
            tags.push(tag);
            renderTags();
        }
        input.value = '';
    }
    
    function removeTag(index) {
        tags.splice(index, 1);
        renderTags();
    }
    
    function renderTags() {
        document.getElementById('tagList').innerHTML = tags.map((t, i) => `
            <span class="tag">${t} <span class="remove" onclick="removeTag(${i})">✕</span></span>
        `).join('');
    }
    
    // 提交
    document.getElementById('uploadForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const formData = new FormData();
        selectedFiles.forEach(f => formData.append('files', f));
        formData.append('project_name', document.getElementById('projectName').value);
        formData.append('tags', JSON.stringify(tags));
        
        submitBtn.disabled = true;
        submitBtn.textContent = '上传中...';
        
        try {
            const response = await fetch('/api/upload', {
                method: 'POST',
                body: formData
            });
            const data = await response.json();
            
            if (data.success) {
                result.className = 'result success';
                result.innerHTML = `✅ 成功上传 ${data.results.length} 个文件到知识库！`;
                selectedFiles = [];
                renderFileList();
                
                // 刷新统计
                fetch('/api/stats').then(r => r.json()).then(data => {
                    document.getElementById('doc-count').textContent = data.total_documents;
                });
            } else {
                result.className = 'result error';
                result.innerHTML = `❌ 上传失败: ${data.error}`;
            }
        } catch (err) {
            result.className = 'result error';
            result.innerHTML = `❌ 网络错误: ${err.message}`;
        }
        
        submitBtn.disabled = false;
        submitBtn.textContent = '📤 上传到知识库';
    });
</script>
</body>
</html>
    """
    return html


@app.post("/api/upload")
async def upload_files(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    project_name: str = Form(""),
    tags: str = Form("[]")
):
    """上传文件API"""
    try:
        tag_list = json.loads(tags)
    except:
        tag_list = []
    
    results = []
    
    for file in files:
        # 检查文件类型
        suffix = Path(file.filename).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            results.append({
                "filename": file.filename,
                "success": False,
                "error": f"不支持的文件类型: {suffix}"
            })
            continue
        
        # 保存临时文件
        temp_path = UPLOAD_DIR / file.filename
        async with aiofiles.open(temp_path, 'wb') as f:
            content = await file.read()
            await f.write(content)
        
        # 处理文件
        result = await process_uploaded_file(
            file_path=temp_path,
            filename=file.filename,
            project_name=project_name,
            tags=tag_list
        )
        results.append(result)
        
        # 清理临时文件
        if temp_path.exists():
            temp_path.unlink()
    
    return {
        "success": all(r.get("success", False) for r in results),
        "results": results
    }


@app.get("/api/stats")
async def get_stats():
    """获取统计信息"""
    return tag_manager.get_statistics()


@app.get("/api/documents")
async def list_documents(
    domain: str = None,
    project_name: str = None,
    doc_type: str = None
):
    """列出文档"""
    docs = tag_manager.search_by_tags(
        domain=domain,
        project_name=project_name,
        doc_type=doc_type
    )
    return {
        "count": len(docs),
        "documents": [
            {
                "doc_id": d.doc_id,
                "filename": d.filename,
                "domain": d.domain,
                "project_name": d.project_name,
                "doc_type": d.doc_type,
                "topics": d.topics,
                "char_count": d.char_count,
                "created_date": d.created_date
            }
            for d in docs
        ]
    }


@app.get("/api/tags")
async def list_tags():
    """列出所有标签"""
    return {
        "domains": tag_manager.get_all_domains(),
        "projects": tag_manager.get_all_projects(),
        "doc_types": tag_manager.get_all_doc_types(),
        "topics": list(tag_manager.get_all_topics()),
        "tree": tag_manager.get_tag_tree()
    }


# ========== 企业微信 Webhook ==========

@app.post("/webhook/wecom")
async def wecom_webhook(request_data: dict):
    """
    企业微信机器人 Webhook
    配置方式：
    1. 在企业微信后台创建应用
    2. 配置「接收消息」服务器地址为此URL
    3. 用户发送文件给应用后会回调此接口
    """
    # 这里需要根据企业微信的实际回调格式处理
    # 文档：https://developer.work.weixin.qq.com/document/path/90930
    
    msg_type = request_data.get("MsgType")
    
    if msg_type == "file":
        # 收到文件消息
        media_id = request_data.get("MediaId")
        filename = request_data.get("FileName", "unknown")
        
        # TODO: 通过 media_id 下载文件
        # 需要配置企业微信的 corpid 和 secret
        
        return {"errcode": 0, "errmsg": "ok"}
    
    return {"errcode": 0, "errmsg": "ignored"}


# ========== 启动 ==========

def main():
    """启动服务"""
    print("=" * 50)
    print("📚 知识库文件接收服务")
    print("=" * 50)
    print(f"本地访问: http://localhost:8502")
    print(f"局域网访问: http://YOUR_IP:8502")
    print("")
    print("📱 微信快捷上传:")
    print("   1. 手机打开上面的链接")
    print("   2. 直接选择文件上传")
    print("=" * 50)
    
    uvicorn.run(app, host="0.0.0.0", port=8502)


if __name__ == "__main__":
    main()
