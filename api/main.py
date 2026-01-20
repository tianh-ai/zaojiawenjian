"""
报价数据库 FastAPI 服务
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import knowledge, indexing, graph

# 尝试导入价格数据库路由（可选）
try:
    from database.database import engine
    from api.routes import prices, projects, rules, wechat
    PRICES_AVAILABLE = True
except ImportError:
    PRICES_AVAILABLE = False
    print("⚠️ 价格数据库模块未安装，仅提供知识库功能")

# 创建FastAPI应用
app = FastAPI(
    title="知识库管理系统 API",
    description="提供知识库管理、搜索、索引、图谱等功能",
    version="1.0.0"
)

# CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:13000", "http://localhost:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 启动时创建表（仅价格数据库）
@app.on_event("startup")
async def startup_event():
    """启动时初始化数据库"""
    if PRICES_AVAILABLE:
        try:
            from database.database import init_db
            init_db()
        except Exception as e:
            print(f"⚠️ 数据库初始化失败: {e}")

# 路由
# 知识库管理（核心功能）
app.include_router(knowledge.router, prefix="/api/knowledge", tags=["知识库管理"])
app.include_router(indexing.router, prefix="/api/indexing", tags=["索引管理"])
app.include_router(graph.router, prefix="/api/graph", tags=["知识图谱"])

# 价格数据库（扩展功能，可选）
if PRICES_AVAILABLE:
    app.include_router(prices.router, prefix="/api/prices", tags=["价格管理"])
    app.include_router(projects.router, prefix="/api/projects", tags=["项目管理"])
    app.include_router(rules.router, prefix="/api/rules", tags=["定额规则"])
    app.include_router(wechat.router, prefix="/api/wechat", tags=["企业微信"])

# 根路径
@app.get("/")
async def root():
    return {
        "name": "知识库管理系统 API",
        "version": "1.0.0",
        "modules": {
            "knowledge": "知识库管理",
            "indexing": "索引管理",
            "graph": "知识图谱",
            "prices": "价格数据库"
        },
        "docs": "/docs",
        "redoc": "/redoc"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
