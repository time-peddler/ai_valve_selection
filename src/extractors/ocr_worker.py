"""
独立 OCR 子进程(内部页级并行)

渲染 PDF 每页为图像并用 PaddleOCR 识别, 结果写入指定输出文件(UTF-8)。

之所以独立成子进程运行(而非在 Web worker 进程内直接调用):
  paddlepaddle 的原生库在 uvicorn fork 出的多进程/多线程环境中不稳定, 推理时
  可能段错误(SIGSEGV) 直接杀死整个服务进程; 放到全新 spawn 的独立进程里可隔离
  此类崩溃, 崩了父进程只拿到非零退出码, 可优雅降级, 不波及 Web 服务。

性能: 单次推理约吃满 4 核(实测 8 线程无额外增益), 故用 2 个并行进程 ×
  每进程 4 线程吃满 8 核; DPI 用 200(实测与 300 准确率相同但快约 1.5 倍)。
  paddlepaddle 当前构建的 oneDNN(mkldnn) 推理有 PIR bug, 必须禁用。

用法(由 pdf_extractor 通过 subprocess 调用):
    python -m src.extractors.ocr_worker <pdf_path> <out_txt_path> [dpi]
stdout/stderr 仅承载 paddle 日志; 识别结果只写入 out_txt_path。
"""
import sys
from concurrent.futures import ProcessPoolExecutor

# 并行 OCR 的进程数与每进程线程数 (2×4=8 核; 单推理约 4 核最优)
OCR_WORKERS = 2
OCR_CPU_THREADS = 4

_OCR = None  # 每个 worker 进程内复用的 PaddleOCR 实例


def _init_worker(cpu_threads: int) -> None:
    """进程池 worker 初始化: 各自加载一份 PaddleOCR。"""
    global _OCR
    from paddleocr import PaddleOCR
    _OCR = PaddleOCR(
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        lang="ch",
        enable_mkldnn=False,   # 规避当前 paddle 构建的 oneDNN(PIR) 推理 bug
        cpu_threads=cpu_threads,
    )


def _ocr_one_page(args) -> tuple[int, str]:
    """识别单页, 返回 (页序, 文本)。worker 自行渲染以避免跨进程传大图。"""
    pdf_path, page_index, dpi = args
    import fitz
    import numpy as np

    with fitz.open(pdf_path) as doc:
        pix = doc[page_index].get_pixmap(dpi=dpi)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, pix.n
        )
        if pix.n == 4:
            img = img[:, :, :3]
        img = img[:, :, ::-1]

    lines = []
    for r in _OCR.predict(img):
        data = r if isinstance(r, dict) else getattr(r, "json", {}).get("res", {})
        lines.extend(data.get("rec_texts", []))
    return page_index, "\n".join(lines)


def run_ocr(pdf_path: str, out_path: str, dpi: int = 200) -> None:
    import fitz

    with fitz.open(pdf_path) as doc:
        page_count = doc.page_count

    tasks = [(pdf_path, i, dpi) for i in range(page_count)]
    workers = max(1, min(OCR_WORKERS, page_count))

    results: dict[int, str] = {}
    if workers == 1:
        _init_worker(OCR_CPU_THREADS)
        for t in tasks:
            idx, text = _ocr_one_page(t)
            results[idx] = text
    else:
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_worker,
            initargs=(OCR_CPU_THREADS,),
        ) as ex:
            for idx, text in ex.map(_ocr_one_page, tasks):
                results[idx] = text

    # 插入页边界标记(与 pdf_extractor.PAGE_DELIM 保持一致), 供分块器按页切分
    ordered = [f"=== 第 {i + 1} ===\n{results[i]}" for i in range(page_count)]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(ordered))


def main() -> int:
    if len(sys.argv) < 3:
        print("用法: python -m src.extractors.ocr_worker <pdf_path> <out_txt_path> [dpi]",
              file=sys.stderr)
        return 2
    pdf_path = sys.argv[1]
    out_path = sys.argv[2]
    dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    run_ocr(pdf_path, out_path, dpi)
    return 0


if __name__ == "__main__":
    sys.exit(main())
