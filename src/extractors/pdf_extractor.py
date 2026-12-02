"""
PDF 文档提取器
策略: pdfplumber (文本型首选) → PaddleOCR (扫描/CAD导出/图形型) → unstructured (兜底)

判定逻辑:
  用 pdfplumber 提取文本, 若「平均每页字符数」低于阈值, 说明文本层为空或为不可解析的
  矢量/图像 (如 CAD 打印导出、扫描件), 自动转 PaddleOCR 逐页 OCR。
"""
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from .base import BaseExtractor

logger = logging.getLogger(__name__)

# 平均每页文本字符数低于此值 → 判定文本层不可用, 转 OCR
# (实测: 正常文本型 PDF ~2000+ 字/页; CAD 导出型仅 ~47 字/页且为乱码)
OCR_TEXT_THRESHOLD = 100
# OCR 渲染分辨率; 实测 200 与 300 DPI 识别行数相同但快约 1.5 倍, 故用 200
OCR_RENDER_DPI = 200
# OCR 子进程超时(秒); 子进程内已页级并行, 6页扫描件约 3 分钟, 给大文档留足余量
OCR_TIMEOUT = 1800

# 页边界标记: 供 pipeline 分块器按页(数据表常为一页一台阀门)切分, 避免整块过大截断
PAGE_DELIM = "=== 第 "


class PDFExtractor(BaseExtractor):
    """PDF 提取器，支持文本型和扫描/图形型PDF"""

    def extract_text(self) -> str:
        """按文本层可用性自动在 pdfplumber / PaddleOCR 间路由"""
        text, num_pages = self._extract_with_pdfplumber()
        per_page = (len(text.strip()) / num_pages) if num_pages else 0

        if per_page >= OCR_TEXT_THRESHOLD:
            logger.info(
                f"[pdfplumber] 文本充足: {self.file_path.name}, "
                f"字符数={len(text)}, 每页≈{per_page:.0f}"
            )
            return text

        logger.warning(
            f"[pdfplumber] 文本层不可用({self.file_path.name}, 每页≈{per_page:.0f}字), "
            f"转 PaddleOCR"
        )
        ocr_text = self._extract_with_paddleocr()
        if ocr_text and len(ocr_text.strip()) > len(text.strip()):
            return ocr_text

        # OCR 不可用时兜底 unstructured, 再不行退回 pdfplumber 原始结果
        logger.warning(f"[PaddleOCR] 无有效结果, 兜底 unstructured: {self.file_path.name}")
        return self._extract_with_unstructured() or text

    def extract_tables(self) -> list[dict]:
        """使用 pdfplumber 提取 PDF 中的表格"""
        tables = []
        try:
            import pdfplumber
            with pdfplumber.open(self.file_path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    for table_idx, table in enumerate(page.extract_tables()):
                        if not table:
                            continue
                        # 第一行作为表头（如果看起来像表头）
                        headers = [str(c).strip() if c else "" for c in table[0]]
                        rows = [
                            [str(cell).strip() if cell else "" for cell in row]
                            for row in table[1:]
                        ]
                        tables.append({
                            "sheet_name": f"Page{page_num}_Table{table_idx + 1}",
                            "headers": headers,
                            "rows": rows,
                        })
        except ImportError:
            logger.error("pdfplumber 未安装，请执行: pip install pdfplumber")
        except Exception as e:
            logger.error(f"pdfplumber 表格提取失败: {e}")
        return tables

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _extract_with_pdfplumber(self) -> tuple[str, int]:
        """使用 pdfplumber 提取文本, 返回 (文本, 页数)"""
        try:
            import pdfplumber
            texts = []
            num_pages = 0
            with pdfplumber.open(self.file_path) as pdf:
                num_pages = len(pdf.pages)
                for page_num, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text()
                    if page_text:
                        # 插入页边界标记, 供分块器按页(常=一台阀门)切分, 避免整块过大
                        texts.append(f"{PAGE_DELIM}{page_num} ===\n{page_text}")
            return "\n\n".join(texts), num_pages
        except ImportError:
            logger.error("pdfplumber 未安装，请执行: pip install pdfplumber")
            return "", 0
        except Exception as e:
            logger.error(f"pdfplumber 提取失败: {e}")
            return "", 0

    def _extract_with_paddleocr(self) -> str:
        """在独立子进程中渲染并 OCR PDF, 返回识别文本。

        关键: OCR 放在子进程执行, 而非当前(可能是 uvicorn fork 出的 Web)进程内。
        paddlepaddle 原生库在 fork 环境下推理易段错误(SIGSEGV) 直接杀死服务进程;
        独立子进程可完全隔离此类崩溃 —— 崩了只是返回非零码, 主进程优雅降级。
        见 src/extractors/ocr_worker.py。
        """
        with tempfile.NamedTemporaryFile(
            mode="r", suffix=".txt", encoding="utf-8", delete=False
        ) as tf:
            out_path = tf.name

        cmd = [
            sys.executable, "-m", "src.extractors.ocr_worker",
            str(self.file_path), out_path, str(OCR_RENDER_DPI),
        ]
        # 子进程需能 import src 包, 以项目根为工作目录
        project_root = Path(__file__).resolve().parents[2]
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(project_root),
                capture_output=True,
                text=True,
                timeout=OCR_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            logger.error(f"[PaddleOCR] 子进程超时(>{OCR_TIMEOUT}s): {self.file_path.name}")
            self._safe_unlink(out_path)
            return ""
        except Exception as e:
            logger.error(f"[PaddleOCR] 子进程启动失败: {e}")
            self._safe_unlink(out_path)
            return ""

        if proc.returncode != 0:
            # 非零(含段错误 -11) → 隔离成功, 记录后降级, 不影响主进程
            tail = (proc.stderr or "").strip().splitlines()[-3:]
            logger.error(
                f"[PaddleOCR] 子进程异常退出(code={proc.returncode}): "
                f"{self.file_path.name}; stderr尾: {tail}"
            )
            self._safe_unlink(out_path)
            return ""

        try:
            text = Path(out_path).read_text(encoding="utf-8")
        except Exception as e:
            logger.error(f"[PaddleOCR] 读取结果失败: {e}")
            text = ""
        finally:
            self._safe_unlink(out_path)

        logger.info(f"[PaddleOCR] 完成: {self.file_path.name}, 字符数={len(text)}")
        return text

    @staticmethod
    def _safe_unlink(path: str) -> None:
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass

    def _extract_with_unstructured(self) -> str:
        """
        使用 unstructured 提取复杂/扫描PDF (最终兜底)
        """
        try:
            from unstructured.partition.pdf import partition_pdf
            elements = partition_pdf(
                filename=str(self.file_path),
                strategy="auto",          # auto: 自动判断是否需要OCR
                languages=["chi_sim", "eng"],  # 中英文OCR
            )
            text = "\n\n".join(str(el) for el in elements if str(el).strip())
            logger.info(f"[unstructured] 提取完成: {self.file_path.name}, 字符数={len(text)}")
            return text
        except ImportError:
            logger.error("unstructured 未安装，请执行: pip install unstructured[pdf]")
            return ""
        except Exception as e:
            logger.error(f"unstructured 提取失败: {e}")
            return ""
