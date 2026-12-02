"""
内存任务队列
线程安全，存储提取任务的状态和结果文件路径
"""
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


@dataclass
class Job:
    id: str
    filenames: list[str]
    status: JobStatus = JobStatus.PENDING
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    finished_at: str | None = None
    error: str | None = None
    # 生成的输出文件路径
    excel_path: Path | None = None
    json_paths: list[Path] = field(default_factory=list)
    # 进度信息
    progress_msg: str = "等待处理..."
    progress_percent: int = 0
    stage: str = "pending"
    current_file: int = 0
    total_files: int = 0
    current_chunk: int = 0
    total_chunks: int = 0
    valve_count: int = 0


class JobStore:
    def __init__(self):
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, filenames: list[str]) -> Job:
        job = Job(id=str(uuid.uuid4()), filenames=filenames)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def update(self, job_id: str, **kwargs):
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                for k, v in kwargs.items():
                    setattr(job, k, v)

    def active_count(self) -> int:
        """处于 pending/processing 的任务数 (用于全局并发限流)"""
        with self._lock:
            return sum(
                1 for j in self._jobs.values()
                if j.status in (JobStatus.PENDING, JobStatus.PROCESSING)
            )


# 全局单例
job_store = JobStore()
