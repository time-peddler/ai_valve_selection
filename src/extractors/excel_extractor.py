"""
Excel 文档提取器
使用 openpyxl 处理 .xlsx 文件，支持多 Sheet、合并单元格展开
"""
import logging
from pathlib import Path

from .base import BaseExtractor

logger = logging.getLogger(__name__)


class ExcelExtractor(BaseExtractor):
    """Excel (.xlsx) 提取器"""

    def extract_text(self) -> str:
        """将所有 Sheet 的内容序列化为纯文本"""
        lines = []
        for table in self.extract_tables():
            lines.append(f"=== 工作表: {table['sheet_name']} ===")
            if table["headers"]:
                lines.append(" | ".join(table["headers"]))
                lines.append("-" * 60)
            for row in table["rows"]:
                # 过滤全空行
                if any(cell.strip() for cell in row):
                    lines.append(" | ".join(row))
            lines.append("")
        return "\n".join(lines)

    def extract_tables(self) -> list[dict]:
        """提取所有工作表的表格数据，自动展开合并单元格。

        按后缀分派: .xls 用 xlrd (openpyxl 不支持老格式)，.xlsx 用 openpyxl。
        """
        if self.file_path.suffix.lower() == ".xls":
            return self._extract_tables_xls()
        return self._extract_tables_xlsx()

    def _extract_tables_xlsx(self) -> list[dict]:
        """提取 .xlsx 所有工作表，自动展开合并单元格 (openpyxl)"""
        try:
            import openpyxl
        except ImportError:
            logger.error("openpyxl 未安装，请执行: pip install openpyxl")
            return []

        tables = []
        try:
            wb = openpyxl.load_workbook(self.file_path, data_only=True)
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                # 展开合并单元格（将合并单元格的值填入每个子单元格）
                self._expand_merged_cells(ws)

                all_rows = []
                for row in ws.iter_rows():
                    row_data = []
                    for cell in row:
                        val = cell.value
                        row_data.append(str(val).strip() if val is not None else "")
                    all_rows.append(row_data)

                if not all_rows:
                    continue

                # 智能表头检测: 找第一个非空行作为表头
                header_idx = 0
                for i, row in enumerate(all_rows):
                    if any(cell.strip() for cell in row):
                        header_idx = i
                        break

                headers = all_rows[header_idx]
                rows = all_rows[header_idx + 1:]

                tables.append({
                    "sheet_name": sheet_name,
                    "headers": headers,
                    "rows": rows,
                })
                logger.info(
                    f"Sheet '{sheet_name}': {len(rows)} 行, {len(headers)} 列"
                )
        except Exception as e:
            logger.error(f"Excel 提取失败 [{self.file_path.name}]: {e}")

        return tables

    def _extract_tables_xls(self) -> list[dict]:
        """提取 .xls 所有工作表，自动展开合并单元格 (xlrd)"""
        try:
            import xlrd
        except ImportError:
            logger.error("xlrd 未安装，无法读取 .xls，请执行: pip install xlrd")
            return []

        tables = []
        try:
            # formatting_info=True 才能拿到 merged_cells (仅 .xls 支持)
            book = xlrd.open_workbook(self.file_path, formatting_info=True)
        except Exception as e:
            # 部分 .xls 无格式信息时降级为不读合并单元格
            logger.warning(f".xls 带格式打开失败({e})，降级为无合并单元格模式")
            try:
                book = xlrd.open_workbook(self.file_path)
            except Exception as e2:
                logger.error(f"xlrd 读取失败 [{self.file_path.name}]: {e2}")
                return []

        try:
            for sheet in book.sheets():
                if sheet.nrows == 0:
                    continue
                # 读为字符串矩阵
                all_rows = [
                    [self._xls_cell_str(book, sheet.cell(r, c)) for c in range(sheet.ncols)]
                    for r in range(sheet.nrows)
                ]
                # 展开合并单元格: (rlo, rhi, clo, chi) 区间的值填为左上角
                for rlo, rhi, clo, chi in getattr(sheet, "merged_cells", []):
                    top_left = all_rows[rlo][clo]
                    for r in range(rlo, rhi):
                        for c in range(clo, chi):
                            all_rows[r][c] = top_left

                # 智能表头检测: 第一个非空行作为表头
                header_idx = 0
                for i, row in enumerate(all_rows):
                    if any(cell.strip() for cell in row):
                        header_idx = i
                        break

                tables.append({
                    "sheet_name": sheet.name,
                    "headers": all_rows[header_idx],
                    "rows": all_rows[header_idx + 1:],
                })
                logger.info(
                    f"Sheet '{sheet.name}': {len(all_rows) - header_idx - 1} 行, "
                    f"{sheet.ncols} 列 (xls)"
                )
        except Exception as e:
            logger.error(f".xls 提取失败 [{self.file_path.name}]: {e}")

        return tables

    @staticmethod
    def _xls_cell_str(book, cell) -> str:
        """将 xlrd 单元格转为字符串，处理数字/日期/布尔/错误类型"""
        import xlrd

        ctype, value = cell.ctype, cell.value
        if ctype == xlrd.XL_CELL_EMPTY or ctype == xlrd.XL_CELL_BLANK or value is None:
            return ""
        if ctype == xlrd.XL_CELL_NUMBER:
            # 整数值去掉多余的 .0 (如 25.0 → 25)，与 openpyxl 表现一致
            return str(int(value)) if float(value).is_integer() else str(value)
        if ctype == xlrd.XL_CELL_DATE:
            try:
                y, mo, d, h, mi, s = xlrd.xldate_as_tuple(value, book.datemode)
                if (h, mi, s) == (0, 0, 0):
                    return f"{y:04d}-{mo:02d}-{d:02d}"
                return f"{y:04d}-{mo:02d}-{d:02d} {h:02d}:{mi:02d}:{s:02d}"
            except Exception:
                return str(value)
        if ctype == xlrd.XL_CELL_BOOLEAN:
            return "TRUE" if value else "FALSE"
        return str(value).strip()

    @staticmethod
    def _expand_merged_cells(ws) -> None:
        """展开合并单元格，将值复制到每个被合并的单元格中"""
        import openpyxl
        merged_ranges = list(ws.merged_cells.ranges)
        for merged_range in merged_ranges:
            # 获取合并区域左上角的值
            min_row, min_col = merged_range.min_row, merged_range.min_col
            top_left_value = ws.cell(row=min_row, column=min_col).value

            # 先取消合并
            ws.unmerge_cells(str(merged_range))

            # 将值填入所有子单元格
            for row in ws.iter_rows(
                min_row=min_row,
                max_row=merged_range.max_row,
                min_col=min_col,
                max_col=merged_range.max_col,
            ):
                for cell in row:
                    cell.value = top_left_value
