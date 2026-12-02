"""提取器基类"""
from abc import ABC, abstractmethod
from pathlib import Path


class BaseExtractor(ABC):
    """所有文档提取器的抽象基类"""

    def __init__(self, file_path: str | Path):
        self.file_path = Path(file_path)
        if not self.file_path.exists():
            raise FileNotFoundError(f"文件不存在: {self.file_path}")

    @abstractmethod
    def extract_text(self) -> str:
        """提取文档中的所有文本内容"""
        ...

    @abstractmethod
    def extract_tables(self) -> list[dict]:
        """
        提取文档中的表格数据
        返回: List of {"sheet_name": str, "headers": list, "rows": list[list]}
        """
        ...

    def extract_all(self) -> dict:
        """提取文本和表格，合并返回"""
        return {
            "file": str(self.file_path.name),
            "text": self.extract_text(),
            "tables": self.extract_tables(),
        }
