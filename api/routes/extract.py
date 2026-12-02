"""
提取任务路由
POST /api/extract  - 上传文件，创建任务
GET  /api/job/{id} - 查询任务状态
"""
import logging
import shutil
import sys
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File, Request
from fastapi.responses import JSONResponse

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from config import settings
from api.job_store import job_store, JobStatus
from api.worker import run_extraction
from api.rate_limiter import SlidingWindowRateLimiter

logger = logging.getLogger(__name__)
router = APIRouter()

UPLOAD_DIR = Path("/app/uploads")
ALLOWED_SUFFIXES = {".pdf", ".xlsx", ".xls"}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB

# 单 IP 提交限流器
_rate_limiter = SlidingWindowRateLimiter(
    max_requests=settings.RATE_LIMIT_MAX_REQUESTS,
    window_seconds=settings.RATE_LIMIT_WINDOW_SEC,
)


def _client_ip(request: Request) -> str:
    """取真实客户端 IP (兼容 nginx 反代的 X-Forwarded-For)"""
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/extract")
async def create_extract_job(
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(..., description="阀门文档 (PDF/Excel)，可多选"),
):
    """上传文件并启动提取任务"""
    if not files:
        raise HTTPException(status_code=400, detail="请至少上传一个文件")

    # 限流 1: 单 IP 请求频率
    ip = _client_ip(request)
    allowed, retry_after = _rate_limiter.check(ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"请求过于频繁，请 {int(retry_after) + 1} 秒后重试",
            headers={"Retry-After": str(int(retry_after) + 1)},
        )

    # 限流 2: 单次请求文件数上限
    if len(files) > settings.MAX_FILES_PER_REQUEST:
        raise HTTPException(
            status_code=400,
            detail=f"单次最多上传 {settings.MAX_FILES_PER_REQUEST} 个文件，当前 {len(files)} 个",
        )

    # 限流 3: 全局并发任务数上限
    if job_store.active_count() >= settings.MAX_ACTIVE_JOBS:
        raise HTTPException(
            status_code=429,
            detail=f"服务繁忙，处理中的任务已达上限 ({settings.MAX_ACTIVE_JOBS})，请稍后重试",
            headers={"Retry-After": "30"},
        )

    saved_paths: list[Path] = []
    filenames: list[str] = []

    for upload in files:
        suffix = Path(upload.filename).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的文件类型 '{suffix}'，仅支持: {', '.join(ALLOWED_SUFFIXES)}",
            )
        dest = UPLOAD_DIR / upload.filename
        # 防止文件名冲突
        counter = 1
        while dest.exists():
            dest = UPLOAD_DIR / f"{Path(upload.filename).stem}_{counter}{suffix}"
            counter += 1

        content = await upload.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail=f"文件过大: {upload.filename} (限50MB)")

        dest.write_bytes(content)
        saved_paths.append(dest)
        filenames.append(upload.filename)
        logger.info(f"已保存上传文件: {dest}")

    job = job_store.create(filenames=filenames)
    background_tasks.add_task(run_extraction, job.id, saved_paths)

    return {"job_id": job.id, "filenames": filenames, "status": job.status}


@router.get("/job/{job_id}")
async def get_job_status(job_id: str):
    """查询任务状态"""
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")

    return {
        "job_id": job.id,
        "status": job.status,
        "filenames": job.filenames,
        "progress_msg": job.progress_msg,
        "progress_percent": job.progress_percent,
        "stage": job.stage,
        "current_file": job.current_file,
        "total_files": job.total_files,
        "current_chunk": job.current_chunk,
        "total_chunks": job.total_chunks,
        "valve_count": job.valve_count,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
        "error": job.error,
        "downloads": _build_download_links(job) if job.status == JobStatus.DONE else [],
    }


def _build_download_links(job) -> list[dict]:
    links = []
    if job.excel_path and job.excel_path.exists():
        links.append({
            "label": "下载 Excel 汇总表",
            "url": f"/api/download/{job.id}/excel",
            "filename": job.excel_path.name,
        })
    for p in job.json_paths:
        if p.exists():
            links.append({
                "label": f"下载 JSON ({p.stem})",
                "url": f"/api/download/{job.id}/json/{p.name}",
                "filename": p.name,
            })
    return links
