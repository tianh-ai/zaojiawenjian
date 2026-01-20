#!/usr/bin/env python3
"""
知识库 MCP 客户端
用于本地程序调用知识库服务
"""

import asyncio
import json
import subprocess
import sys
from pathlib import Path

# 配置
MCP_SERVER = Path(__file__).parent / "mcp_server.py"
PYTHON = Path(__file__).parent / ".venv312" / "bin" / "python"


class KnowledgeBaseClient:
    """知识库客户端"""
    
    def __init__(self):
        self.process = None
        self._id = 0
    
    async def start(self):
        """启动 MCP 服务器"""
        self.process = await asyncio.create_subprocess_exec(
            str(PYTHON), str(MCP_SERVER),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        # 初始化
        await self._send({
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "local-client", "version": "1.0.0"}
            }
        })
        
        # 发送 initialized 通知
        await self._send({
            "jsonrpc": "2.0",
            "method": "notifications/initialized"
        })
    
    async def stop(self):
        """停止服务器"""
        if self.process:
            self.process.terminate()
            await self.process.wait()
    
    def _next_id(self):
        self._id += 1
        return self._id
    
    async def _send(self, message: dict) -> dict:
        """发送消息并接收响应"""
        data = json.dumps(message) + "\n"
        self.process.stdin.write(data.encode())
        await self.process.stdin.drain()
        
        # 如果是通知，不等待响应
        if "id" not in message:
            return {}
        
        # 读取响应
        response = await self.process.stdout.readline()
        if response:
            return json.loads(response.decode())
        return {}
    
    async def call_tool(self, name: str, arguments: dict = None) -> str:
        """调用工具"""
        response = await self._send({
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "tools/call",
            "params": {
                "name": name,
                "arguments": arguments or {}
            }
        })
        
        if "result" in response:
            content = response["result"].get("content", [])
            if content:
                return content[0].get("text", "")
        elif "error" in response:
            return f"错误: {response['error']}"
        return ""
    
    # ============ 便捷方法 ============
    
    async def search(self, query: str, mode: str = "auto") -> str:
        """搜索知识库
        
        Args:
            query: 搜索内容
            mode: 模式 - auto(自动), fast(快速), deep(深度)
        """
        return await self.call_tool("search_knowledge", {
            "query": query,
            "mode": mode
        })
    
    async def list_docs(self, pattern: str = "") -> str:
        """列出文档"""
        return await self.call_tool("list_documents", {"pattern": pattern})
    
    async def get_doc(self, filename: str) -> str:
        """获取文档内容"""
        return await self.call_tool("get_document_content", {"filename": filename})
    
    async def add_doc(self, filename: str, content: str) -> str:
        """添加文档"""
        return await self.call_tool("add_document", {
            "filename": filename,
            "content": content
        })
    
    async def get_status(self) -> str:
        """获取索引状态"""
        return await self.call_tool("get_index_status")
    
    async def rebuild_index(self) -> str:
        """重建快速搜索索引"""
        return await self.call_tool("rebuild_fts_index")
    
    async def get_archives(self, file_type: str = "") -> str:
        """获取存档文件"""
        return await self.call_tool("get_archive_files", {"file_type": file_type})


# ============ 同步包装器（方便调用） ============

class KnowledgeBase:
    """同步版本的知识库客户端"""
    
    def __init__(self):
        self._client = None
        self._loop = None
    
    def _ensure_started(self):
        if self._client is None:
            self._loop = asyncio.new_event_loop()
            self._client = KnowledgeBaseClient()
            self._loop.run_until_complete(self._client.start())
    
    def search(self, query: str, mode: str = "auto") -> str:
        """搜索知识库"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.search(query, mode))
    
    def list_docs(self, pattern: str = "") -> str:
        """列出文档"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.list_docs(pattern))
    
    def get_doc(self, filename: str) -> str:
        """获取文档内容"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.get_doc(filename))
    
    def add_doc(self, filename: str, content: str) -> str:
        """添加文档"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.add_doc(filename, content))
    
    def get_status(self) -> str:
        """获取索引状态"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.get_status())
    
    def get_archives(self, file_type: str = "") -> str:
        """获取存档文件"""
        self._ensure_started()
        return self._loop.run_until_complete(self._client.get_archives(file_type))
    
    def close(self):
        """关闭连接"""
        if self._client and self._loop:
            self._loop.run_until_complete(self._client.stop())
            self._loop.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, *args):
        self.close()


# ============ 使用示例 ============

if __name__ == "__main__":
    # 示例：使用同步客户端
    print("=== 知识库客户端示例 ===\n")
    
    with KnowledgeBase() as kb:
        # 查看状态
        print("📊 索引状态:")
        print(kb.get_status())
        print()
        
        # 列出文档
        print("📚 文档列表:")
        print(kb.list_docs())
        print()
        
        # 搜索
        print("🔍 搜索 '投标':")
        result = kb.search("投标", mode="fast")
        print(result[:500] if result else "无结果")
