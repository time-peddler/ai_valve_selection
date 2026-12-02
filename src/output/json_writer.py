"""JSON 格式输出"""
import json
import logging
from pathlib import Path
from datetime import datetime

from ..models import ExtractionResult

logger = logging.getLogger(__name__)


class JsonWriter:
    def __init__(self, output_dir: str | Path = "output"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def write(self, result: ExtractionResult, filename: str | None = None) -> Path:
        if filename is None:
            stem = Path(result.source_file).stem
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{stem}_{ts}.json"

        out_path = self.output_dir / filename
        data = result.model_dump(exclude={"raw_text"})  # 不输出原始文本
        out_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(f"JSON 已输出: {out_path}")
        return out_path

    def write_batch(self, results: list[ExtractionResult]) -> list[Path]:
        return [self.write(r) for r in results]
