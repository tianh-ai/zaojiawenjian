#!/usr/bin/env python3
"""
📁 知识库文件管理器
功能：
- 文件上传与导入
- 自动标签识别
- 文件分类管理
- 知识库状态监控
- 云盘同步配置
"""

import streamlit as st
import os
import sys
import json
import shutil
from pathlib import Path
from datetime import datetime
import hashlib
import subprocess
import re

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# 页面配置
st.set_page_config(
    page_title="📁 知识库文件管理器",
    page_icon="📁",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ========== 配置 ==========
BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "知识库文件"
RAGTEST_DIR = BASE_DIR / "ragtest"
INPUT_DIR = RAGTEST_DIR / "input"
OUTPUT_DIR = RAGTEST_DIR / "output"

# 确保目录存在
UPLOAD_DIR.mkdir(exist_ok=True)

# 支持的文件类型
SUPPORTED_EXTENSIONS = {'.pdf', '.docx', '.doc', '.txt', '.md', '.xlsx', '.xls'}


# ========== 工具函数 ==========
def get_file_hash(filepath: Path) -> str:
    """计算文件哈希"""
    with open(filepath, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()[:12]

def get_file_size_str(size_bytes: int) -> str:
    """格式化文件大小"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / 1024 / 1024:.1f} MB"

def get_auto_tags(filename: str) -> dict:
    """自动识别标签"""
    try:
        from 生成配置.标签管理 import AutoTagger
        tagger = AutoTagger()
        return tagger.auto_tag(filename)
    except:
        # 简单的关键词识别
        tags = {"domain": "", "doc_type": "", "topics": []}
        filename_lower = filename.lower()
        
        # 领域识别
        if any(k in filename_lower for k in ['造价', '咨询', '预算', '结算', '清单']):
            tags["domain"] = "造价咨询"
        elif any(k in filename_lower for k in ['招标', '采购', '投标']):
            tags["domain"] = "招标采购"
        elif any(k in filename_lower for k in ['合同', '协议']):
            tags["domain"] = "合同管理"
        
        # 文档类型识别
        if '方案' in filename_lower:
            tags["doc_type"] = "方案"
        elif '报告' in filename_lower:
            tags["doc_type"] = "报告"
        elif '清单' in filename_lower:
            tags["doc_type"] = "清单"
        elif '文件' in filename_lower:
            tags["doc_type"] = "文件"
            
        return tags

def get_index_progress() -> dict:
    """获取索引进度"""
    log_file = RAGTEST_DIR / "logs" / "indexing-engine.log"
    startup_log = BASE_DIR / "graphrag_output.log"
    if not log_file.exists():
        if startup_log.exists():
            startup_mtime = datetime.fromtimestamp(startup_log.stat().st_mtime)
            if (datetime.now() - startup_mtime).total_seconds() <= 600:
                return {"status": "进行中", "progress": 0, "stage": "启动中（等待日志）"}
        return {"status": "未开始", "progress": 0, "stage": ""}
    
    try:
        with open(log_file, 'r') as f:
            lines = f.readlines()

        if not lines:
            if startup_log.exists():
                startup_mtime = datetime.fromtimestamp(startup_log.stat().st_mtime)
                if (datetime.now() - startup_mtime).total_seconds() <= 600:
                    return {"status": "进行中", "progress": 0, "stage": "启动中（等待日志）"}
            return {"status": "未开始", "progress": 0, "stage": ""}

        tail_lines = lines[-80:]
        has_error = any("error" in line.lower() or "errors occurred" in line.lower() for line in tail_lines)
        
        # 查找最后的进度行（文本切分/嵌入等）
        last_progress = None
        for line in reversed(tail_lines):
            chunk_match = re.search(r"chunker progress:\s*(\d+)\s*/\s*(\d+)", line)
            if chunk_match:
                current = int(chunk_match.group(1))
                total = int(chunk_match.group(2)) or 1
                last_progress = {
                    "status": "进行中",
                    "progress": current / total * 100,
                    "current": current,
                    "total": total,
                    "stage": "切分文档"
                }
                break

            if "progress:" in line:
                # 解析进度
                parts = line.split("progress:")
                if len(parts) > 1:
                    progress_str = parts[1].strip()
                    if "/" in progress_str:
                        current, total = progress_str.split("/")
                        current = int(current.strip())
                        total = int(total.strip()) or 1

                        # 解析阶段名
                        stage = ""
                        if "Summarize" in line:
                            stage = "实体描述摘要"
                        elif "Extract" in line:
                            stage = "提取图谱"
                        elif "Embed" in line or "Embedding" in line or "generate embeddings" in line.lower():
                            stage = "生成嵌入"
                        elif "Community" in line:
                            stage = "社区检测"

                        last_progress = {
                            "status": "进行中",
                            "progress": current / total * 100,
                            "current": current,
                            "total": total,
                            "stage": stage
                        }
                        break

        if not last_progress:
            for line in reversed(tail_lines):
                files_match = re.search(r"Found\s+(\d+)\s+InputFileType", line, re.IGNORECASE)
                if files_match:
                    total = int(files_match.group(1)) or 1
                    last_progress = {
                        "status": "进行中",
                        "progress": 0,
                        "current": 0,
                        "total": total,
                        "stage": "等待切分"
                    }
                    break
                if "workflow started: generate_text_embeddings" in line.lower():
                    last_progress = {
                        "status": "进行中",
                        "progress": 0,
                        "current": 0,
                        "total": 0,
                        "stage": "生成嵌入"
                    }
                    break
        
        if has_error:
            if last_progress:
                last_progress["status"] = "错误"
                last_progress["stage"] = "失败"
                return last_progress
            return {"status": "错误", "progress": 0, "stage": "失败"}

        if any("workflow completed: generate_text_embeddings" in line.lower() for line in tail_lines):
            return {"status": "已完成", "progress": 100, "stage": "完成"}

        # 无法可靠读取进程时，用日志更新时间做推断
        log_mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
        if last_progress and last_progress.get("stage") in {"切分文档", "生成嵌入"}:
            ratio = (last_progress.get("progress", 0) or 0) / 100
            current_file = _estimate_current_file_by_ratio(ratio)
            if current_file:
                last_progress["current_file"] = current_file

        if (datetime.now() - log_mtime).total_seconds() <= 600:
            return last_progress or {"status": "进行中", "progress": 0, "stage": "运行中（日志更新）"}
        return last_progress or {"status": "未知", "progress": 0, "stage": "等待日志更新"}
    except Exception as e:
        return {"status": f"错误: {e}", "progress": 0, "stage": ""}

    # 兜底：解析控制台输出日志
    try:
        if startup_log.exists():
            with open(startup_log, "r") as f:
                out_lines = f.readlines()[-80:]
            if any("Pipeline complete" in line for line in out_lines):
                return {"status": "已完成", "progress": 100, "stage": "完成"}
            if any("Starting workflow: generate_text_embeddings" in line for line in out_lines):
                return {"status": "进行中", "progress": 0, "stage": "生成嵌入"}
            if any("Starting workflow: create_base_text_units" in line for line in out_lines):
                return {"status": "进行中", "progress": 0, "stage": "切分文档"}
    except Exception:
        pass

def _is_indexing_running() -> bool:
    """是否存在 graphrag 索引进程（受限环境下不保证可用）"""
    try:
        result = subprocess.run(
            ["pgrep", "-f", "graphrag index"],
            capture_output=True,
            text=True,
        )
        return bool(result.stdout.strip())
    except Exception:
        return False

def _estimate_current_file_by_ratio(ratio: float) -> str:
    """基于文件大小估算当前处理的文件名（近似）"""
    if not INPUT_DIR.exists():
        return ""
    files = [f for f in INPUT_DIR.iterdir() if f.is_file() and f.suffix.lower() == ".txt"]
    if not files:
        return ""
    files = sorted(files, key=lambda p: p.name)
    sizes = [(f, f.stat().st_size) for f in files]
    total = sum(size for _, size in sizes)
    if total <= 0:
        return ""
    target = max(0, min(total, int(total * ratio)))
    acc = 0
    for f, size in sizes:
        acc += size
        if acc >= target:
            return f.name
    return files[-1].name

def list_files(directory: Path) -> list:
    """列出目录中的文件"""
    files = []
    if directory.exists():
        for f in directory.iterdir():
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS:
                stat = f.stat()
                tags = get_auto_tags(f.name)
                files.append({
                    "name": f.name,
                    "path": str(f),
                    "size": stat.st_size,
                    "size_str": get_file_size_str(stat.st_size),
                    "modified": datetime.fromtimestamp(stat.st_mtime),
                    "domain": tags.get("domain", ""),
                    "doc_type": tags.get("doc_type", ""),
                })
    return sorted(files, key=lambda x: x["modified"], reverse=True)


# ========== 主界面 ==========
def main():
    st.title("📁 知识库文件管理器")
    
    # 侧边栏 - 状态概览
    with st.sidebar:
        st.header("📊 知识库状态")
        
        # 索引进度
        progress = get_index_progress()
        if progress["status"] == "进行中":
            st.metric("索引状态", f"🔄 {progress['stage']}")
            st.progress(progress["progress"] / 100)
            st.caption(f"{progress.get('current', 0):,} / {progress.get('total', 0):,} ({progress['progress']:.1f}%)")
            if progress.get("current_file"):
                st.caption(f"当前文件（估算）：{progress['current_file']}")
        elif progress["status"] == "已完成":
            st.metric("索引状态", "✅ 已完成")
        elif progress["status"] == "错误":
            st.metric("索引状态", "❌ 失败")
            st.caption("请查看日志定位错误")
        elif progress["status"] == "未知":
            st.metric("索引状态", "⏸️ 待检查")
            if progress.get("stage"):
                st.caption(progress["stage"])
        else:
            st.metric("索引状态", "⏸️ 未运行")
        
        st.divider()
        
        # 文件统计
        upload_files = list_files(UPLOAD_DIR)
        input_files = list_files(INPUT_DIR) if INPUT_DIR.exists() else []
        
        st.metric("待处理文件", len(upload_files))
        st.metric("知识库文件", len(input_files))
        
        # 按领域统计
        if upload_files:
            domains = {}
            for f in upload_files:
                d = f["domain"] or "未分类"
                domains[d] = domains.get(d, 0) + 1
            
            st.divider()
            st.subheader("📊 领域分布")
            for domain, count in domains.items():
                st.write(f"- {domain}: {count} 个文件")
    
    # 主页面标签
    tab1, tab2, tab3, tab4 = st.tabs(["📤 上传文件", "📂 文件列表", "🔧 导入知识库", "☁️ 云盘同步"])
    
    # ========== Tab 1: 上传文件 ==========
    with tab1:
        st.subheader("上传新文件")
        
        uploaded_files = st.file_uploader(
            "拖拽或点击上传文件",
            type=["pdf", "docx", "doc", "txt", "md", "xlsx", "xls"],
            accept_multiple_files=True,
            help="支持 PDF、Word、文本、Markdown、Excel 文件"
        )
        
        if uploaded_files:
            st.write(f"已选择 {len(uploaded_files)} 个文件：")
            
            for uploaded_file in uploaded_files:
                col1, col2, col3 = st.columns([3, 1, 1])
                
                with col1:
                    st.write(f"📄 {uploaded_file.name}")
                with col2:
                    st.write(get_file_size_str(uploaded_file.size))
                with col3:
                    tags = get_auto_tags(uploaded_file.name)
                    if tags["domain"]:
                        st.write(f"🏷️ {tags['domain']}")
            
            if st.button("📥 保存全部文件", type="primary"):
                saved_count = 0
                for uploaded_file in uploaded_files:
                    save_path = UPLOAD_DIR / uploaded_file.name
                    
                    # 避免覆盖
                    if save_path.exists():
                        stem = save_path.stem
                        suffix = save_path.suffix
                        save_path = UPLOAD_DIR / f"{stem}_{int(datetime.now().timestamp())}{suffix}"
                    
                    with open(save_path, "wb") as f:
                        f.write(uploaded_file.getbuffer())
                    saved_count += 1
                
                st.success(f"✅ 已保存 {saved_count} 个文件到 `知识库文件/` 目录")
                st.rerun()
        
        # 从目录导入
        st.divider()
        st.subheader("从本地目录导入")
        
        import_path = st.text_input(
            "输入目录路径",
            placeholder="/path/to/your/documents",
            help="输入包含文档的本地目录路径"
        )
        
        if import_path and st.button("🔍 扫描目录"):
            import_dir = Path(import_path)
            if import_dir.exists() and import_dir.is_dir():
                found_files = []
                for ext in SUPPORTED_EXTENSIONS:
                    found_files.extend(import_dir.glob(f"*{ext}"))
                    found_files.extend(import_dir.glob(f"**/*{ext}"))
                
                st.write(f"找到 {len(found_files)} 个支持的文件")
                
                if found_files and st.button("📥 导入全部"):
                    for f in found_files:
                        dest = UPLOAD_DIR / f.name
                        if not dest.exists():
                            shutil.copy(f, dest)
                    st.success(f"✅ 已导入 {len(found_files)} 个文件")
                    st.rerun()
            else:
                st.error("目录不存在")
    
    # ========== Tab 2: 文件列表 ==========
    with tab2:
        st.subheader("📂 待处理文件")
        
        files = list_files(UPLOAD_DIR)
        
        if not files:
            st.info("暂无文件，请先上传")
        else:
            # 过滤器
            col1, col2 = st.columns(2)
            with col1:
                domain_filter = st.selectbox(
                    "按领域筛选",
                    ["全部"] + list(set(f["domain"] for f in files if f["domain"]))
                )
            with col2:
                doctype_filter = st.selectbox(
                    "按类型筛选",
                    ["全部"] + list(set(f["doc_type"] for f in files if f["doc_type"]))
                )
            
            # 应用过滤
            filtered = files
            if domain_filter != "全部":
                filtered = [f for f in filtered if f["domain"] == domain_filter]
            if doctype_filter != "全部":
                filtered = [f for f in filtered if f["doc_type"] == doctype_filter]
            
            st.write(f"共 {len(filtered)} 个文件")
            
            # 文件列表
            for i, f in enumerate(filtered):
                with st.expander(f"📄 {f['name']}", expanded=False):
                    col1, col2, col3 = st.columns([2, 1, 1])
                    
                    with col1:
                        st.write(f"**大小**: {f['size_str']}")
                        st.write(f"**修改时间**: {f['modified'].strftime('%Y-%m-%d %H:%M')}")
                    
                    with col2:
                        st.write(f"**领域**: {f['domain'] or '未识别'}")
                        st.write(f"**类型**: {f['doc_type'] or '未识别'}")
                    
                    with col3:
                        if st.button("🗑️ 删除", key=f"del_{i}"):
                            os.remove(f["path"])
                            st.success("已删除")
                            st.rerun()
    
    # ========== Tab 3: 导入知识库 ==========
    with tab3:
        st.subheader("🔧 导入到 GraphRAG 知识库")
        
        files = list_files(UPLOAD_DIR)
        
        if not files:
            st.info("没有待导入的文件")
        else:
            st.write(f"📁 待导入文件: {len(files)} 个")
            
            # 显示文件预览
            for f in files[:10]:
                st.write(f"  • {f['name']} ({f['size_str']})")
            
            if len(files) > 10:
                st.write(f"  ... 还有 {len(files) - 10} 个文件")
            
            st.divider()
            
            # 转换选项
            st.write("**转换选项**")
            convert_to_txt = st.checkbox("转换为纯文本 (推荐)", value=True, help="PDF/Word 转换为 txt 便于索引")
            
            if st.button("🚀 开始导入", type="primary"):
                INPUT_DIR.mkdir(parents=True, exist_ok=True)
                
                imported = 0
                errors = []
                
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                for i, f in enumerate(files):
                    status_text.text(f"处理中: {f['name']}")
                    progress_bar.progress((i + 1) / len(files))
                    
                    src = Path(f["path"])
                    
                    try:
                        if convert_to_txt and src.suffix.lower() in {'.pdf', '.docx', '.doc'}:
                            # 转换为文本
                            if src.suffix.lower() == '.pdf':
                                from pdfminer.high_level import extract_text
                                text = extract_text(str(src))
                            elif src.suffix.lower() in {'.docx', '.doc'}:
                                import subprocess
                                result = subprocess.run(
                                    ["textutil", "-convert", "txt", "-stdout", str(src)],
                                    capture_output=True, text=True
                                )
                                text = result.stdout
                            
                            # 保存为 txt
                            dest = INPUT_DIR / f"{src.stem}.txt"
                            with open(dest, 'w', encoding='utf-8') as out:
                                out.write(text)
                        else:
                            # 直接复制
                            dest = INPUT_DIR / src.name
                            shutil.copy(src, dest)
                        
                        imported += 1
                    except Exception as e:
                        errors.append(f"{f['name']}: {e}")
                
                progress_bar.progress(1.0)
                status_text.text("完成!")
                
                st.success(f"✅ 成功导入 {imported} 个文件到知识库")
                
                if errors:
                    st.warning(f"⚠️ {len(errors)} 个文件导入失败")
                    for err in errors:
                        st.write(f"  • {err}")
                
                st.divider()
                st.write("**下一步**: 运行以下命令构建索引")
                st.code("cd ragtest && ../.venv312/bin/python -m graphrag index --root .", language="bash")
    
    # ========== Tab 4: 云盘同步 ==========
    with tab4:
        st.subheader("☁️ 云盘同步配置")
        
        config_file = BASE_DIR / "云盘配置.json"
        
        # 加载配置
        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        else:
            config = {
                "jianguoyun": {"enabled": False},
                "email": {"enabled": False, "accounts": []},
                "aliyundrive": {"enabled": False}
            }
        
        # 坚果云配置
        st.write("### 🥜 坚果云 WebDAV")
        jgy_enabled = st.checkbox("启用坚果云同步", value=config.get("jianguoyun", {}).get("enabled", False))
        
        if jgy_enabled:
            col1, col2 = st.columns(2)
            with col1:
                jgy_user = st.text_input("账号 (邮箱)", value=config.get("jianguoyun", {}).get("username", ""))
            with col2:
                jgy_pass = st.text_input("应用密码", type="password", value=config.get("jianguoyun", {}).get("password", ""))
            
            jgy_folder = st.text_input("同步文件夹", value=config.get("jianguoyun", {}).get("sync_folder", "知识库文件"))
            
            st.caption("💡 应用密码获取: 坚果云网页版 → 设置 → 安全选项 → 添加应用密码")
        
        st.divider()
        
        # 邮箱配置
        st.write("### 📧 邮箱附件接收")
        email_enabled = st.checkbox("启用邮箱接收", value=config.get("email", {}).get("enabled", False))
        
        if email_enabled:
            accounts = config.get("email", {}).get("accounts", [{}])
            if not accounts:
                accounts = [{}]
            acc = accounts[0]
            
            col1, col2 = st.columns(2)
            with col1:
                email_addr = st.text_input("邮箱地址", value=acc.get("username", ""))
            with col2:
                email_pass = st.text_input("授权码", type="password", value=acc.get("password", ""))
            
            email_filter = st.text_input("标题过滤词", value=acc.get("filter_subject", "知识库"), 
                                         help="只接收标题包含此关键词的邮件附件")
            
            st.caption("💡 QQ邮箱授权码: 设置 → 账户 → POP3/IMAP/SMTP/Exchange/CardDAV 服务 → 获取授权码")
        
        st.divider()
        
        # 保存配置
        if st.button("💾 保存配置", type="primary"):
            new_config = {
                "download_dir": "./知识库文件",
                "auto_tag": True,
                "check_interval": 300,
                "jianguoyun": {
                    "enabled": jgy_enabled,
                    "username": jgy_user if jgy_enabled else "",
                    "password": jgy_pass if jgy_enabled else "",
                    "webdav_url": "https://dav.jianguoyun.com/dav/",
                    "sync_folder": jgy_folder if jgy_enabled else "知识库文件"
                },
                "email": {
                    "enabled": email_enabled,
                    "accounts": [{
                        "name": "默认邮箱",
                        "username": email_addr if email_enabled else "",
                        "password": email_pass if email_enabled else "",
                        "imap_server": "imap.qq.com" if "@qq.com" in (email_addr or "") else "imap.163.com",
                        "imap_port": 993,
                        "filter_subject": email_filter if email_enabled else "知识库"
                    }] if email_enabled else []
                },
                "aliyundrive": {"enabled": False, "refresh_token": "", "sync_folder": "知识库文件"},
                "baidupan": {"enabled": False}
            }
            
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(new_config, f, ensure_ascii=False, indent=2)
            
            st.success("✅ 配置已保存")
        
        # 手动同步
        st.divider()
        if st.button("🔄 立即同步"):
            try:
                from 云盘文件接收 import CloudStorageManager
                manager = CloudStorageManager()
                files = manager.check_all()
                if files:
                    st.success(f"✅ 同步了 {len(files)} 个新文件")
                    for f in files:
                        st.write(f"  • {f.filename}")
                else:
                    st.info("没有新文件")
            except Exception as e:
                st.error(f"同步失败: {e}")


if __name__ == "__main__":
    main()
