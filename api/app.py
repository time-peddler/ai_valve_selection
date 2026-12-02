"""
FastAPI 应用入口
"""
import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).parent.parent))

from api.routes.extract import router as extract_router
from api.routes.download import router as download_router

# 确保运行时目录存在
Path("/app/uploads").mkdir(parents=True, exist_ok=True)
Path("/app/output").mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="阀门信息智能提取系统",
    description="上传阀门规格文档 (PDF/Excel)，自动提取技术参数并输出结构化结果",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 健康检查
@app.get("/api/health")
async def health():
    return {"status": "ok"}

# API 路由
app.include_router(extract_router, prefix="/api")
app.include_router(download_router, prefix="/api")

# 前端静态文件 (最后挂载，避免覆盖 API 路由)
frontend_dir = Path(__file__).parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
