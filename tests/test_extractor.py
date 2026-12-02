"""
提取器快速测试 - 不依赖 LLM API Key，仅验证文档提取功能
用法: python tests/test_extractor.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.extractors import ExtractorFactory
from src.desensitizer import Desensitizer


def inspect_excel(file_path: str):
    print(f"\n{'='*60}")
    print(f"测试 Excel 提取: {Path(file_path).name}")
    print('='*60)
    extractor = ExtractorFactory.create(file_path)
    text = extractor.extract_text()
    print(text[:2000])
    print(f"... (共 {len(text)} 字符)")


def inspect_pdf(file_path: str):
    print(f"\n{'='*60}")
    print(f"测试 PDF 提取: {Path(file_path).name}")
    print('='*60)
    extractor = ExtractorFactory.create(file_path)
    text = extractor.extract_text()
    print(text[:2000])
    print(f"... (共 {len(text)} 字符)")


def test_desensitizer():
    print(f"\n{'='*60}")
    print("测试脱敏功能")
    print('='*60)
    sample = """
    项目名称：某炼化一体化项目
    项目编号：EX2099-0000-P-001-001
    设计院：示例设计院有限公司
    联系人：张工
    手机：13812345678
    邮箱：user@example.com
    阀门位号：33XV-11253A
    管道号：3-N2-11253-A1A
    """
    desen = Desensitizer()
    result, report = desen.desensitize(sample)
    print("脱敏后文本:")
    print(result)
    print("\n脱敏报告:")
    print(report.summary())


if __name__ == "__main__":
    base = Path(__file__).parent.parent / "raw_specification"
    files = list(base.iterdir()) if base.exists() else []

    for f in files:
        try:
            if f.suffix.lower() == ".xlsx":
                inspect_excel(str(f))
            elif f.suffix.lower() == ".pdf":
                inspect_pdf(str(f))
        except Exception as e:
            print(f"[ERROR] {f.name}: {e}")

    test_desensitizer()
