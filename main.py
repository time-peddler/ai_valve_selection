"""
阀门信息智能提取系统 - 主入口
用法:
    python main.py                          # 处理 raw_specification/ 下所有文件
    python main.py path/to/file.xlsx        # 处理指定文件
    python main.py --dir path/to/dir        # 处理指定目录
    python main.py --format json            # 仅输出 JSON (默认同时输出 Excel + JSON)
"""
import argparse
import logging
import sys
from pathlib import Path

# 将项目根目录加入 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

from config import settings
from src.extractors import ExtractorFactory
from src.desensitizer import Desensitizer
from src.llm import LLMClient
from src.pipeline import ExtractionPipeline
from src.output import ExcelWriter, JsonWriter


def setup_logging():
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
        format=settings.LOG_FORMAT,
    )


def collect_files(path: Path) -> list[Path]:
    """收集目标路径下所有支持的文件"""
    supported = ExtractorFactory.supported_extensions()
    if path.is_file():
        return [path] if path.suffix.lower() in supported else []
    return [
        f for f in path.iterdir()
        if f.is_file() and f.suffix.lower() in supported
    ]


def main():
    setup_logging()
    logger = logging.getLogger(__name__)

    parser = argparse.ArgumentParser(description="阀门信息智能提取系统")
    parser.add_argument("file", nargs="?", help="指定单个文件路径")
    parser.add_argument("--dir", help="指定输入目录 (默认: raw_specification/)")
    parser.add_argument(
        "--format",
        choices=["excel", "json", "all"],
        default="all",
        help="输出格式 (默认: all)",
    )
    parser.add_argument(
        "--output",
        default=str(settings.OUTPUT_DIR),
        help="输出目录 (默认: output/)",
    )
    args = parser.parse_args()

    # 确定输入路径
    if args.file:
        input_path = Path(args.file)
    elif args.dir:
        input_path = Path(args.dir)
    else:
        input_path = settings.INPUT_DIR

    files = collect_files(input_path)
    if not files:
        logger.error(f"未找到可处理的文件: {input_path}")
        sys.exit(1)

    logger.info(f"发现 {len(files)} 个文件: {[f.name for f in files]}")

    # 初始化组件
    llm_client = LLMClient(
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        model=settings.LLM_MODEL,
        temperature=settings.LLM_TEMPERATURE,
        max_tokens=settings.LLM_MAX_TOKENS,
        json_mode=settings.LLM_JSON_MODE,
    )
    desensitizer = Desensitizer(extra_company_names=settings.EXTRA_COMPANY_NAMES)
    pipeline = ExtractionPipeline(llm_client=llm_client, desensitizer=desensitizer)

    # 执行提取
    results = pipeline.run_batch(files)

    # 统计
    total_valves = sum(len(r.valves) for r in results)
    logger.info(f"提取完成: {len(results)} 个文件, 共 {total_valves} 台阀门")

    # 输出
    output_dir = Path(args.output)
    if args.format in ("excel", "all"):
        writer = ExcelWriter(output_dir)
        out = writer.write(results)
        print(f"Excel 输出: {out}")

    if args.format in ("json", "all"):
        writer = JsonWriter(output_dir)
        for result in results:
            out = writer.write(result)
            print(f"JSON 输出: {out}")

    print(f"\n共提取 {total_valves} 台阀门，结果已保存至 {output_dir}/")


if __name__ == "__main__":
    main()
