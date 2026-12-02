"""
文件下载路由
GET /api/download/{job_id}/excel          - 下载 Excel
GET /api/download/{job_id}/json/{filename} - 下载指定 JSON
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from api.job_store import job_store, JobStatus

router = APIRouter()


@router.get("/download/{job_id}/excel")
async def download_excel(job_id: str):
    job = _get_done_job(job_id)
    if not job.excel_path or not job.excel_path.exists():
        raise HTTPException(status_code=404, detail="Excel 文件不存在")
    return FileResponse(
        path=job.excel_path,
        filename=job.excel_path.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/download/{job_id}/json/{filename}")
async def download_json(job_id: str, filename: str):
    job = _get_done_job(job_id)
    target = next((p for p in job.json_paths if p.name == filename), None)
    if not target or not target.exists():
        raise HTTPException(status_code=404, detail="JSON 文件不存在")
    return FileResponse(
        path=target,
        filename=filename,
        media_type="application/json",
    )


def _get_done_job(job_id: str):
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="任务不存在")
    if job.status != JobStatus.DONE:
        raise HTTPException(status_code=400, detail=f"任务尚未完成 (当前状态: {job.status})")
    return job
