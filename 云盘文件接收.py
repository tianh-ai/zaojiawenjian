#!/usr/bin/env python3
"""
云盘与邮箱文件接收服务
支持：
1. 坚果云 WebDAV 同步
2. 阿里云盘监控
3. 邮箱附件自动提取
4. 百度网盘（需要手动授权）
"""

import os
import sys
import json
import time
import email
import imaplib
import hashlib
import tempfile
import mimetypes
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional
from dataclasses import dataclass, field
import threading

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

# ============ 配置 ============
CONFIG_FILE = Path(__file__).parent / "云盘配置.json"

DEFAULT_CONFIG = {
    "download_dir": "./知识库文件",
    "auto_tag": True,
    "check_interval": 300,  # 5分钟检查一次
    
    # 坚果云 WebDAV 配置
    "jianguoyun": {
        "enabled": False,
        "username": "",  # 坚果云账号（邮箱）
        "password": "",  # 应用密码（非登录密码）
        "webdav_url": "https://dav.jianguoyun.com/dav/",
        "sync_folder": "知识库文件",  # 坚果云中的文件夹名
    },
    
    # 邮箱配置（支持多个）
    "email": {
        "enabled": False,
        "accounts": [
            {
                "name": "QQ邮箱",
                "imap_server": "imap.qq.com",
                "imap_port": 993,
                "username": "",
                "password": "",  # QQ邮箱需要授权码
                "folder": "INBOX",
                "filter_subject": "知识库",  # 只处理标题含此关键词的邮件
            }
        ]
    },
    
    # 阿里云盘配置
    "aliyundrive": {
        "enabled": False,
        "refresh_token": "",  # 需要通过OAuth获取
        "sync_folder": "知识库文件",
    },
    
    # 百度网盘配置（需要开发者资质）
    "baidupan": {
        "enabled": False,
        "app_key": "",
        "secret_key": "",
        "access_token": "",
        "sync_folder": "/知识库文件",
    }
}


def load_config() -> dict:
    """加载配置"""
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            config = json.load(f)
            # 合并默认配置
            for key, value in DEFAULT_CONFIG.items():
                if key not in config:
                    config[key] = value
            return config
    return DEFAULT_CONFIG.copy()


def save_config(config: dict):
    """保存配置"""
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


@dataclass
class DownloadedFile:
    """下载的文件信息"""
    filename: str
    local_path: Path
    source: str  # jianguoyun, email, aliyundrive, baidupan
    size: int
    download_time: datetime
    original_path: str = ""
    tags: list = field(default_factory=list)


class FileReceiver:
    """文件接收器基类"""
    
    def __init__(self, config: dict, download_dir: Path):
        self.config = config
        self.download_dir = download_dir
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
    def check_new_files(self) -> list[DownloadedFile]:
        """检查新文件（子类实现）"""
        raise NotImplementedError
        
    def _get_safe_filename(self, filename: str) -> str:
        """获取安全的文件名"""
        # 移除不安全字符
        unsafe_chars = '<>:"/\\|?*'
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        return filename


# ============ 坚果云 WebDAV ============
class JianGuoYunReceiver(FileReceiver):
    """坚果云 WebDAV 接收器"""
    
    def __init__(self, config: dict, download_dir: Path):
        super().__init__(config, download_dir)
        self.webdav_url = config.get("webdav_url", "https://dav.jianguoyun.com/dav/")
        self.username = config.get("username", "")
        self.password = config.get("password", "")
        self.sync_folder = config.get("sync_folder", "知识库文件")
        self._processed_files = self._load_processed_files()
        
    def _load_processed_files(self) -> set:
        """加载已处理的文件列表"""
        cache_file = self.download_dir / ".jianguoyun_processed.json"
        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return set(json.load(f))
        return set()
        
    def _save_processed_files(self):
        """保存已处理的文件列表"""
        cache_file = self.download_dir / ".jianguoyun_processed.json"
        with open(cache_file, 'w') as f:
            json.dump(list(self._processed_files), f)
    
    def check_new_files(self) -> list[DownloadedFile]:
        """检查坚果云新文件"""
        if not self.username or not self.password:
            return []
            
        try:
            from webdavlib import WebDAVClient
        except ImportError:
            # 使用 requests 直接访问 WebDAV
            return self._check_with_requests()
            
        return []
    
    def _check_with_requests(self) -> list[DownloadedFile]:
        """使用 requests 访问 WebDAV"""
        try:
            import requests
            from requests.auth import HTTPBasicAuth
            import xml.etree.ElementTree as ET
        except ImportError:
            print("需要安装 requests: pip install requests")
            return []
        
        downloaded = []
        folder_url = f"{self.webdav_url}{self.sync_folder}/"
        
        try:
            # PROPFIND 请求获取文件列表
            response = requests.request(
                "PROPFIND",
                folder_url,
                auth=HTTPBasicAuth(self.username, self.password),
                headers={"Depth": "1"},
                timeout=30
            )
            
            if response.status_code == 404:
                print(f"坚果云文件夹不存在: {self.sync_folder}")
                return []
            elif response.status_code != 207:
                print(f"坚果云访问失败: {response.status_code}")
                return []
                
            # 解析 XML 响应
            root = ET.fromstring(response.content)
            ns = {'d': 'DAV:'}
            
            for response_elem in root.findall('.//d:response', ns):
                href = response_elem.find('d:href', ns)
                if href is None:
                    continue
                    
                path = href.text
                if path.endswith('/'):  # 跳过目录
                    continue
                    
                filename = os.path.basename(path)
                if not self._is_supported_file(filename):
                    continue
                    
                # 获取文件属性
                propstat = response_elem.find('d:propstat', ns)
                if propstat is None:
                    continue
                    
                prop = propstat.find('d:prop', ns)
                if prop is None:
                    continue
                
                # 获取 etag 或 lastmodified 作为唯一标识
                etag = prop.find('d:getetag', ns)
                file_id = etag.text if etag is not None else path
                
                if file_id in self._processed_files:
                    continue
                
                # 下载文件
                file_url = f"{self.webdav_url.rstrip('/')}{path}"
                file_response = requests.get(
                    file_url,
                    auth=HTTPBasicAuth(self.username, self.password),
                    timeout=60
                )
                
                if file_response.status_code == 200:
                    safe_filename = self._get_safe_filename(filename)
                    local_path = self.download_dir / safe_filename
                    
                    # 避免覆盖
                    if local_path.exists():
                        stem = local_path.stem
                        suffix = local_path.suffix
                        local_path = self.download_dir / f"{stem}_{int(time.time())}{suffix}"
                    
                    with open(local_path, 'wb') as f:
                        f.write(file_response.content)
                    
                    self._processed_files.add(file_id)
                    
                    downloaded.append(DownloadedFile(
                        filename=filename,
                        local_path=local_path,
                        source="jianguoyun",
                        size=len(file_response.content),
                        download_time=datetime.now(),
                        original_path=path
                    ))
                    
                    print(f"✅ 从坚果云下载: {filename}")
            
            self._save_processed_files()
            
        except Exception as e:
            print(f"坚果云同步错误: {e}")
            
        return downloaded
    
    def _is_supported_file(self, filename: str) -> bool:
        """检查是否支持的文件类型"""
        supported = {'.pdf', '.docx', '.doc', '.txt', '.md', '.xlsx', '.xls', '.pptx', '.ppt'}
        return Path(filename).suffix.lower() in supported


# ============ 邮箱接收 ============
class EmailReceiver(FileReceiver):
    """邮箱附件接收器"""
    
    def __init__(self, config: dict, download_dir: Path):
        super().__init__(config, download_dir)
        self.accounts = config.get("accounts", [])
        self._processed_emails = self._load_processed_emails()
        
    def _load_processed_emails(self) -> set:
        """加载已处理的邮件ID"""
        cache_file = self.download_dir / ".email_processed.json"
        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return set(json.load(f))
        return set()
        
    def _save_processed_emails(self):
        """保存已处理的邮件ID"""
        cache_file = self.download_dir / ".email_processed.json"
        with open(cache_file, 'w') as f:
            json.dump(list(self._processed_emails), f)
    
    def check_new_files(self) -> list[DownloadedFile]:
        """检查邮箱新附件"""
        downloaded = []
        
        for account in self.accounts:
            if not account.get("username") or not account.get("password"):
                continue
            try:
                files = self._check_account(account)
                downloaded.extend(files)
            except Exception as e:
                print(f"邮箱 {account.get('name', '')} 检查失败: {e}")
        
        self._save_processed_emails()
        return downloaded
    
    def _check_account(self, account: dict) -> list[DownloadedFile]:
        """检查单个邮箱账户"""
        downloaded = []
        
        # 连接 IMAP 服务器
        mail = imaplib.IMAP4_SSL(
            account["imap_server"],
            account.get("imap_port", 993)
        )
        mail.login(account["username"], account["password"])
        mail.select(account.get("folder", "INBOX"))
        
        # 搜索邮件
        filter_subject = account.get("filter_subject", "")
        if filter_subject:
            # 搜索标题包含关键词的未读邮件
            search_criteria = f'(UNSEEN SUBJECT "{filter_subject}")'
        else:
            search_criteria = 'UNSEEN'
        
        # 只搜索最近7天的邮件
        since_date = (datetime.now() - timedelta(days=7)).strftime("%d-%b-%Y")
        search_criteria = f'({search_criteria} SINCE {since_date})'
        
        _, message_numbers = mail.search(None, search_criteria)
        
        for num in message_numbers[0].split():
            email_id = f"{account['username']}_{num.decode()}"
            
            if email_id in self._processed_emails:
                continue
            
            _, msg_data = mail.fetch(num, '(RFC822)')
            email_body = msg_data[0][1]
            msg = email.message_from_bytes(email_body)
            
            # 提取附件
            for part in msg.walk():
                if part.get_content_maintype() == 'multipart':
                    continue
                    
                filename = part.get_filename()
                if not filename:
                    continue
                
                # 解码文件名
                if isinstance(filename, bytes):
                    filename = filename.decode('utf-8', errors='ignore')
                else:
                    # 处理编码的文件名
                    decoded = email.header.decode_header(filename)
                    filename = ''.join([
                        t[0].decode(t[1] or 'utf-8') if isinstance(t[0], bytes) else t[0]
                        for t in decoded
                    ])
                
                if not self._is_supported_file(filename):
                    continue
                
                # 保存附件
                safe_filename = self._get_safe_filename(filename)
                local_path = self.download_dir / safe_filename
                
                if local_path.exists():
                    stem = local_path.stem
                    suffix = local_path.suffix
                    local_path = self.download_dir / f"{stem}_{int(time.time())}{suffix}"
                
                with open(local_path, 'wb') as f:
                    f.write(part.get_payload(decode=True))
                
                downloaded.append(DownloadedFile(
                    filename=filename,
                    local_path=local_path,
                    source=f"email:{account.get('name', account['username'])}",
                    size=local_path.stat().st_size,
                    download_time=datetime.now(),
                    original_path=f"邮件: {msg.get('Subject', '无标题')}"
                ))
                
                print(f"✅ 从邮箱下载: {filename}")
            
            self._processed_emails.add(email_id)
        
        mail.close()
        mail.logout()
        
        return downloaded
    
    def _is_supported_file(self, filename: str) -> bool:
        """检查是否支持的文件类型"""
        supported = {'.pdf', '.docx', '.doc', '.txt', '.md', '.xlsx', '.xls', '.pptx', '.ppt', '.zip', '.rar'}
        return Path(filename).suffix.lower() in supported


# ============ 阿里云盘 ============
class AliyunDriveReceiver(FileReceiver):
    """阿里云盘接收器"""
    
    def __init__(self, config: dict, download_dir: Path):
        super().__init__(config, download_dir)
        self.refresh_token = config.get("refresh_token", "")
        self.sync_folder = config.get("sync_folder", "知识库文件")
        self.access_token = None
        self._processed_files = self._load_processed_files()
        
    def _load_processed_files(self) -> set:
        cache_file = self.download_dir / ".aliyundrive_processed.json"
        if cache_file.exists():
            with open(cache_file, 'r') as f:
                return set(json.load(f))
        return set()
        
    def _save_processed_files(self):
        cache_file = self.download_dir / ".aliyundrive_processed.json"
        with open(cache_file, 'w') as f:
            json.dump(list(self._processed_files), f)
    
    def _refresh_access_token(self) -> bool:
        """刷新访问令牌"""
        if not self.refresh_token:
            return False
            
        try:
            import requests
            
            response = requests.post(
                "https://auth.aliyundrive.com/v2/account/token",
                json={
                    "grant_type": "refresh_token",
                    "refresh_token": self.refresh_token
                },
                timeout=30
            )
            
            if response.status_code == 200:
                data = response.json()
                self.access_token = data.get("access_token")
                return True
        except Exception as e:
            print(f"阿里云盘令牌刷新失败: {e}")
            
        return False
    
    def check_new_files(self) -> list[DownloadedFile]:
        """检查阿里云盘新文件"""
        if not self.refresh_token:
            return []
            
        if not self._refresh_access_token():
            return []
        
        # 实现文件列表获取和下载逻辑
        # 阿里云盘 API 文档: https://www.yuque.com/aliyundrive/zpfszx
        
        downloaded = []
        # TODO: 实现具体的文件同步逻辑
        
        return downloaded


# ============ 云盘服务管理器 ============
class CloudStorageManager:
    """云存储管理器"""
    
    def __init__(self):
        self.config = load_config()
        self.download_dir = Path(self.config.get("download_dir", "./知识库文件"))
        self.download_dir.mkdir(parents=True, exist_ok=True)
        
        self.receivers: list[FileReceiver] = []
        self._init_receivers()
        
        # 自动标签器（如果启用）
        self.auto_tagger = None
        if self.config.get("auto_tag"):
            try:
                from 生成配置.标签管理 import AutoTagger
                self.auto_tagger = AutoTagger()
            except ImportError:
                pass
    
    def _init_receivers(self):
        """初始化各个接收器"""
        # 坚果云
        jgy_config = self.config.get("jianguoyun", {})
        if jgy_config.get("enabled"):
            self.receivers.append(JianGuoYunReceiver(jgy_config, self.download_dir))
        
        # 邮箱
        email_config = self.config.get("email", {})
        if email_config.get("enabled"):
            self.receivers.append(EmailReceiver(email_config, self.download_dir))
        
        # 阿里云盘
        aly_config = self.config.get("aliyundrive", {})
        if aly_config.get("enabled"):
            self.receivers.append(AliyunDriveReceiver(aly_config, self.download_dir))
    
    def check_all(self) -> list[DownloadedFile]:
        """检查所有来源的新文件"""
        all_files = []
        
        for receiver in self.receivers:
            try:
                files = receiver.check_new_files()
                
                # 自动打标签
                if self.auto_tagger and files:
                    for f in files:
                        tags = self.auto_tagger.auto_tag(f.filename, str(f.local_path))
                        f.tags = tags
                
                all_files.extend(files)
            except Exception as e:
                print(f"检查失败 {receiver.__class__.__name__}: {e}")
        
        return all_files
    
    def start_background_sync(self, interval: int = None):
        """启动后台同步"""
        if interval is None:
            interval = self.config.get("check_interval", 300)
        
        def sync_loop():
            while True:
                try:
                    files = self.check_all()
                    if files:
                        print(f"\n📥 同步了 {len(files)} 个新文件")
                        for f in files:
                            print(f"   - {f.filename} ({f.source})")
                except Exception as e:
                    print(f"同步错误: {e}")
                    
                time.sleep(interval)
        
        thread = threading.Thread(target=sync_loop, daemon=True)
        thread.start()
        print(f"🔄 后台同步已启动，每 {interval} 秒检查一次")


# ============ 配置向导 ============
def setup_wizard():
    """配置向导"""
    print("\n" + "="*50)
    print("📁 云盘文件接收 - 配置向导")
    print("="*50)
    
    config = load_config()
    
    while True:
        print("\n请选择要配置的服务:")
        print("1. 坚果云 WebDAV（推荐）")
        print("2. 邮箱附件接收")
        print("3. 阿里云盘")
        print("4. 查看当前配置")
        print("5. 测试连接")
        print("0. 保存并退出")
        
        choice = input("\n请选择 [0-5]: ").strip()
        
        if choice == "1":
            print("\n--- 坚果云 WebDAV 配置 ---")
            print("说明: 需要先在坚果云网页版设置中添加应用密码")
            print("步骤: 坚果云网页版 → 设置 → 安全选项 → 添加应用密码")
            
            config["jianguoyun"]["enabled"] = True
            config["jianguoyun"]["username"] = input("坚果云账号（邮箱）: ").strip()
            config["jianguoyun"]["password"] = input("应用密码: ").strip()
            config["jianguoyun"]["sync_folder"] = input("同步文件夹名 [知识库文件]: ").strip() or "知识库文件"
            print("✅ 坚果云配置完成")
            
        elif choice == "2":
            print("\n--- 邮箱配置 ---")
            print("支持: QQ邮箱、163邮箱、Gmail等")
            
            account = {
                "name": input("邮箱名称（如 QQ邮箱）: ").strip(),
                "username": input("邮箱地址: ").strip(),
                "password": input("授权码/密码: ").strip(),
                "filter_subject": input("标题过滤词 [知识库]: ").strip() or "知识库"
            }
            
            # 自动检测 IMAP 服务器
            if "@qq.com" in account["username"]:
                account["imap_server"] = "imap.qq.com"
            elif "@163.com" in account["username"]:
                account["imap_server"] = "imap.163.com"
            elif "@gmail.com" in account["username"]:
                account["imap_server"] = "imap.gmail.com"
            else:
                account["imap_server"] = input("IMAP服务器: ").strip()
            
            account["imap_port"] = 993
            
            config["email"]["enabled"] = True
            config["email"]["accounts"] = [account]
            print("✅ 邮箱配置完成")
            
        elif choice == "3":
            print("\n--- 阿里云盘配置 ---")
            print("说明: 需要获取 refresh_token")
            print("获取方法: 浏览器登录阿里云盘网页版，F12打开开发者工具")
            print("         在 Application → Local Storage 中找到 token")
            
            config["aliyundrive"]["enabled"] = True
            config["aliyundrive"]["refresh_token"] = input("refresh_token: ").strip()
            config["aliyundrive"]["sync_folder"] = input("同步文件夹名 [知识库文件]: ").strip() or "知识库文件"
            print("✅ 阿里云盘配置完成")
            
        elif choice == "4":
            print("\n--- 当前配置 ---")
            print(f"下载目录: {config.get('download_dir')}")
            print(f"自动标签: {'开启' if config.get('auto_tag') else '关闭'}")
            
            jgy = config.get("jianguoyun", {})
            print(f"\n坚果云: {'✅ 已启用' if jgy.get('enabled') else '❌ 未启用'}")
            if jgy.get("enabled"):
                print(f"  账号: {jgy.get('username', '')}")
                print(f"  文件夹: {jgy.get('sync_folder', '')}")
            
            email_cfg = config.get("email", {})
            print(f"\n邮箱: {'✅ 已启用' if email_cfg.get('enabled') else '❌ 未启用'}")
            if email_cfg.get("enabled"):
                for acc in email_cfg.get("accounts", []):
                    print(f"  - {acc.get('name', '')}: {acc.get('username', '')}")
            
            aly = config.get("aliyundrive", {})
            print(f"\n阿里云盘: {'✅ 已启用' if aly.get('enabled') else '❌ 未启用'}")
            
        elif choice == "5":
            print("\n--- 测试连接 ---")
            save_config(config)
            manager = CloudStorageManager()
            files = manager.check_all()
            print(f"\n测试完成，发现 {len(files)} 个新文件")
            
        elif choice == "0":
            save_config(config)
            print("\n✅ 配置已保存")
            break
        else:
            print("无效选择")


# ============ 主程序 ============
def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="云盘文件接收服务")
    parser.add_argument("--setup", action="store_true", help="运行配置向导")
    parser.add_argument("--check", action="store_true", help="检查一次新文件")
    parser.add_argument("--daemon", action="store_true", help="后台持续同步")
    parser.add_argument("--interval", type=int, default=300, help="检查间隔（秒）")
    
    args = parser.parse_args()
    
    if args.setup:
        setup_wizard()
    elif args.check:
        manager = CloudStorageManager()
        files = manager.check_all()
        print(f"\n同步完成，共 {len(files)} 个新文件")
        for f in files:
            print(f"  - {f.filename} [{f.source}]")
            if f.tags:
                print(f"    标签: {f.tags}")
    elif args.daemon:
        manager = CloudStorageManager()
        manager.start_background_sync(args.interval)
        print("按 Ctrl+C 停止服务...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n服务已停止")
    else:
        # 默认显示帮助
        parser.print_help()
        print("\n快速开始:")
        print("  1. 运行配置向导: python 云盘文件接收.py --setup")
        print("  2. 检查新文件:   python 云盘文件接收.py --check")
        print("  3. 后台同步:     python 云盘文件接收.py --daemon")


if __name__ == "__main__":
    main()
