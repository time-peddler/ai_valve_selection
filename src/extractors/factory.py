"""提取器工厂 - 根据文件后缀自动选择提取器"""
from pathlib import Path

from .base import BaseExtractor
from .pdf_extractor import PDFExtractor
from .excel_extractor import ExcelExtractor

_EXTRACTOR_MAP = {
    ".pdf": PDFExtractor,
    ".xlsx": ExcelExtractor,
    ".xls": ExcelExtractor,
}


class ExtractorFactory:
    @staticmethod
    def create(file_path: str | Path) -> BaseExtractor:
        suffix = Path(file_path).suffix.lower()
        cls = _EXTRACTOR_MAP.get(suffix)
        if cls is None:
            supported = ", ".join(_EXTRACTOR_MAP.keys())
            raise ValueError(
                f"不支持的文件类型 '{suffix}'，当前支持: {supported}"
            )
        return cls(file_path)

    @staticmethod
    def supported_extensions() -> list[str]:
        return list(_EXTRACTOR_MAP.keys())
