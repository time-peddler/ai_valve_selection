"""
后台提取 Worker
在 FastAPI BackgroundTask 中执行，更新 JobStore 状态
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from api.job_store import job_store, JobStatus

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("/app/output")


def run_extraction(job_id: str, file_paths: list[Path]):
    """在后台线程中运行完整提取流水线"""
    total_files = len(file_paths)
    job_store.update(
        job_id,
        status=JobStatus.PROCESSING,
        progress_msg="正在初始化...",
        progress_percent=1,
        stage="initializing",
        total_files=total_files,
    )

    try:
        from config import settings
        from src.desensitizer import Desensitizer
        from src.llm import LLMClient
        from src.pipeline import ExtractionPipeline, ResultCache
        from src.output import ExcelWriter, JsonWriter

        # 初始化组件
        job_store.update(
            job_id,
            progress_msg="正在连接 LLM 服务...",
            progress_percent=3,
            stage="initializing",
        )
        llm_client = LLMClient(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
            model=settings.LLM_MODEL,
            temperature=settings.LLM_TEMPERATURE,
            max_tokens=settings.LLM_MAX_TOKENS,
            json_mode=settings.LLM_JSON_MODE,
        )
        desensitizer = Desensitizer(extra_company_names=settings.EXTRA_COMPANY_NAMES)
        result_cache = ResultCache(settings.CACHE_DIR, enabled=settings.CACHE_ENABLED)
        pipeline = ExtractionPipeline(
            llm_client=llm_client,
            desensitizer=desensitizer,
            result_cache=result_cache,
        )

        # 逐文件处理
        results = []
        for i, fp in enumerate(file_paths, start=1):
            file_start = 5 + (i - 1) * 85 / total_files
            file_end = 5 + i * 85 / total_files

            def report_progress(stage: str, current: int, total: int) -> None:
                """将单文件内部进度映射到整个任务的 5%~90% 区间。"""
                if stage == "extracting":
                    percent, message = file_start, "正在读取文档"
                elif stage == "desensitizing":
                    percent, message = file_start + (file_end - file_start) * 0.1, "正在脱敏文档内容"
                elif stage == "cache":
                    percent, message = file_end, "命中缓存，已复用提取结果"
                else:  # llm
                    ratio = current / total if total else 0
                    percent = file_start + (file_end - file_start) * (0.15 + 0.85 * ratio)
                    message = f"正在调用 LLM 提取（第 {current}/{total} 块）"
                job_store.update(
                    job_id,
                    progress_msg=f"文件 {i}/{total_files}：{fp.name}；{message}",
                    progress_percent=round(percent),
                    stage=stage,
                    current_file=i,
                    total_files=total_files,
                    current_chunk=current if stage == "llm" else 0,
                    total_chunks=total if stage == "llm" else 0,
                )

            job_store.update(
                job_id,
                progress_msg=f"正在处理第 {i}/{len(file_paths)} 个文件: {fp.name}",
                progress_percent=round(file_start),
                stage="extracting",
                current_file=i,
                total_files=total_files,
            )
            result = pipeline.run(fp, progress_callback=report_progress)
            results.append(result)
            job_store.update(
                job_id,
                progress_msg=f"文件 {i}/{total_files} 已完成，提取到 {len(result.valves)} 台阀门",
                progress_percent=round(file_end),
                stage="file_done",
                current_file=i,
                total_files=total_files,
                current_chunk=0,
                total_chunks=0,
            )

        total_valves = sum(len(r.valves) for r in results)

        # 输出 Excel
        job_store.update(
            job_id,
            progress_msg="正在生成 Excel 汇总表...",
            progress_percent=92,
            stage="writing_excel",
        )
        job_output_dir = OUTPUT_DIR / job_id
        job_output_dir.mkdir(parents=True, exist_ok=True)

        excel_writer = ExcelWriter(job_output_dir)
        excel_path = excel_writer.write(results)

        # 输出 JSON
        job_store.update(job_id, progress_msg="正在生成 JSON 结果...", progress_percent=96, stage="writing_json")
        json_writer = JsonWriter(job_output_dir)
        json_paths = [json_writer.write(r) for r in results]

        job_store.update(
            job_id,
            status=JobStatus.DONE,
            finished_at=datetime.now().isoformat(),
            progress_msg=f"提取完成，共 {total_valves} 台阀门",
            progress_percent=100,
            stage="done",
            valve_count=total_valves,
            excel_path=excel_path,
            json_paths=json_paths,
        )
        logger.info(f"[Worker] 任务 {job_id} 完成: {total_valves} 台阀门")

    except Exception as e:
        logger.exception(f"[Worker] 任务 {job_id} 失败: {e}")
        job_store.update(
            job_id,
            status=JobStatus.FAILED,
            finished_at=datetime.now().isoformat(),
            progress_msg="处理失败",
            error=str(e),
        )
