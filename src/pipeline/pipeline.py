"""
主处理流水线
步骤: 提取 → 脱敏 → LLM解析 → 模型验证 → 输出
"""
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from ..extractors import ExtractorFactory
from ..extractors.pdf_extractor import PAGE_DELIM
from ..desensitizer import Desensitizer
from ..llm import LLMClient, PromptBuilder
from ..llm.client import LLMJSONDecodeError
from ..models import ValveSpec, ExtractionResult
from .result_cache import ResultCache

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int, int], None]

# 单次发送给 LLM 的最大字符数 (避免超过上下文窗口)
# 提高到 24k: 现代 LLM 上下文足够, 且规格书单台阀门(单 Sheet)常达 16k,
# 阈值过低会把一台阀门从中间切断, 导致碎片化与重复提取。
MAX_CHUNK_SIZE = 24_000

# 每块最多容纳的"记录"(工作表/页) 数。数据表常一页一台阀门, 若一块塞太多台,
# LLM 输出会超过 max_tokens 被截断 → 整块解析失败丢阀门。故按记录数额外设上限。
# 默认一页/工作表一请求。规格书每页的字段很多，4 页合并输出很容易触及
# 某些供应商的实际输出上限（即使 max_tokens 设置更大），从而使整块结果丢失。
# 仍可通过环境变量调大，以优先速度。
MAX_RECORDS_PER_CHUNK = max(1, int(os.getenv("LLM_CHUNK_MAX_RECORDS", "1")))

# 多分块时并发调用 LLM 的线程数 (网络 I/O 密集, 并发可提速)。
# 上限受模型服务的并发/速率限制约束, 可用环境变量 LLM_CHUNK_CONCURRENCY 调整。
LLM_CHUNK_CONCURRENCY = max(1, int(os.getenv("LLM_CHUNK_CONCURRENCY", "4")))

# 原子记录边界标记: Excel 工作表 / PDF 页。分块时以此为最小不可分单位。
SHEET_DELIM = "=== 工作表:"
_ATOM_SPLIT_RE = re.compile(
    "(?=" + "|".join(re.escape(d) for d in (SHEET_DELIM, PAGE_DELIM)) + ")"
)


class ExtractionPipeline:
    """
    阀门信息提取主流水线

    使用方式:
        pipeline = ExtractionPipeline(llm_client, desensitizer)
        result = pipeline.run("path/to/valve_spec.xlsx")
    """

    def __init__(
        self,
        llm_client: LLMClient,
        desensitizer: Desensitizer | None = None,
        result_cache: ResultCache | None = None,
    ):
        self.llm = llm_client
        self.desensitizer = desensitizer or Desensitizer()
        self.cache = result_cache

    def run(
        self,
        file_path: str | Path,
        progress_callback: ProgressCallback | None = None,
    ) -> ExtractionResult:
        """
        对单个文件执行完整提取流程

        Returns:
            ExtractionResult: 包含所有提取到的阀门规格
        """
        file_path = Path(file_path)
        file_type = file_path.suffix.lstrip(".").lower()

        logger.info(f"[Pipeline] 开始处理: {file_path.name}")
        if progress_callback:
            progress_callback("extracting", 0, 0)

        # Step 0: 按文件内容 hash 查缓存, 命中则直接复用, 跳过 OCR/LLM
        file_hash = None
        if self.cache and self.cache.enabled:
            try:
                file_hash = ResultCache.hash_file(file_path)
            except Exception as e:
                logger.warning(f"[Pipeline] 计算文件 hash 失败, 跳过缓存: {e}")
            if file_hash:
                cached = self.cache.get(file_hash)
                # 仅复用"非空"缓存; 空结果(0 台)视为失败缓存, 忽略并重新处理
                if cached is not None and cached.valves:
                    # 复用提取结果, 但保留当前文件名(可能被重命名上传)
                    cached.source_file = file_path.name
                    logger.info(
                        f"[Pipeline] 命中缓存, 复用结果: {file_path.name} "
                        f"({len(cached.valves)} 台阀门, hash={file_hash[:12]})"
                    )
                    if progress_callback:
                        progress_callback("cache", 1, 1)
                    return cached
                if cached is not None:
                    logger.info(
                        f"[Pipeline] 缓存为空(0 台), 忽略并重新处理: {file_path.name}"
                    )

        # Step 1: 文档提取
        raw_text = self._step_extract(file_path)
        if not raw_text.strip():
            logger.warning(f"[Pipeline] 文档内容为空: {file_path.name}")
            return ExtractionResult(
                source_file=file_path.name,
                file_type=file_type,
                extraction_notes="文档内容为空，无法提取",
            )

        # Step 2: 脱敏
        if progress_callback:
            progress_callback("desensitizing", 0, 0)
        desensitized_text, report = self._step_desensitize(raw_text)
        logger.info(f"[Pipeline] 脱敏完成: {report.summary()}")

        # Step 3: LLM 提取
        valves = self._step_llm_extract(
            desensitized_text,
            file_path.name,
            file_type,
            progress_callback,
        )

        # Step 4: 构建结果
        result = ExtractionResult(
            source_file=file_path.name,
            file_type=file_type,
            valves=valves,
            desensitized_text=desensitized_text,
            extraction_notes=f"脱敏{len(report.replacements)}处; 提取{len(valves)}台阀门",
            llm_model=self.llm.model,
        )

        # 写入缓存 (下次相同文件直接复用); 仅缓存非空结果, 避免毒化缓存
        if self.cache and self.cache.enabled and file_hash and result.valves:
            self.cache.put(file_hash, result)

        logger.info(
            f"[Pipeline] 完成: {file_path.name} → {len(valves)} 台阀门"
        )
        return result

    def run_batch(self, file_paths: list[str | Path]) -> list[ExtractionResult]:
        """批量处理多个文件"""
        results = []
        for fp in file_paths:
            try:
                results.append(self.run(fp))
            except Exception as e:
                logger.error(f"[Pipeline] 处理失败 [{fp}]: {e}")
                results.append(
                    ExtractionResult(
                        source_file=Path(fp).name,
                        file_type=Path(fp).suffix.lstrip("."),
                        extraction_notes=f"处理失败: {e}",
                    )
                )
        return results

    # ------------------------------------------------------------------
    # 内部步骤
    # ------------------------------------------------------------------

    def _step_extract(self, file_path: Path) -> str:
        """Step 1: 使用对应提取器获取文档文本"""
        extractor = ExtractorFactory.create(file_path)
        return extractor.extract_text()

    def _step_desensitize(self, text: str):
        """Step 2: 脱敏处理"""
        return self.desensitizer.desensitize(text)

    def _step_llm_extract(
        self,
        text: str,
        file_name: str,
        file_type: str,
        progress_callback: ProgressCallback | None = None,
    ) -> list[ValveSpec]:
        """Step 3: 调用 LLM 提取结构化信息。

        多分块时用线程池并发请求模型(网络 I/O 密集), 结果按分块顺序回填,
        保证 _merge_by_tag 的合并行为与串行一致。
        """
        chunks = self._split_text(text, MAX_CHUNK_SIZE)
        n = len(chunks)
        if progress_callback:
            progress_callback("llm", 0, n)

        # 每块结果按索引回填, 保持顺序确定
        per_chunk: list[list[ValveSpec]] = [[] for _ in range(n)]
        if n == 1:
            per_chunk[0] = self._extract_chunk(chunks[0], 0, n, file_name, file_type)
            if progress_callback:
                progress_callback("llm", 1, n)
        else:
            workers = min(n, LLM_CHUNK_CONCURRENCY)
            logger.info(f"[LLM] {n} 块并发处理 (并发数={workers})")
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futures = {
                    ex.submit(self._extract_chunk, c, i, n, file_name, file_type): i
                    for i, c in enumerate(chunks)
                }
                completed = 0
                for fut in as_completed(futures):
                    i = futures[fut]
                    per_chunk[i] = fut.result()  # _extract_chunk 内已捕获异常, 不抛
                    completed += 1
                    if progress_callback:
                        progress_callback("llm", completed, n)

        all_valves: list[ValveSpec] = [v for chunk_valves in per_chunk for v in chunk_valves]

        # 按位号去重合并: 主表与各详表常覆盖同一批阀门, 合并成一条(取更全的)
        merged = self._merge_by_tag(all_valves)
        if len(merged) != len(all_valves):
            logger.info(f"[LLM] 按位号去重: {len(all_valves)} → {len(merged)} 台")
        return merged

    def _extract_chunk(
        self,
        chunk: str,
        idx: int,
        total: int,
        file_name: str,
        file_type: str,
        retry_depth: int = 0,
    ) -> list[ValveSpec]:
        """单个分块的 LLM 提取 (供串行/并发共用); 失败返回空列表, 不影响其他块。"""
        if total > 1:
            logger.info(f"[LLM] 处理第 {idx + 1}/{total} 块")
        user_msg = PromptBuilder.build_extraction_prompt(chunk, file_name, file_type)
        try:
            data = self.llm.chat_json(PromptBuilder.system_prompt(), user_msg)
            return self._parse_llm_response(data)
        except LLMJSONDecodeError as e:
            # 不要因为一个不完整的 JSON 丢掉整块阀门。优先按页/工作表拆成
            # 最小记录重试；对于没有边界标记的大文本，再按自然段二分。
            retry_chunks = self._split_failed_chunk(chunk)
            if retry_depth >= 3 or len(retry_chunks) <= 1:
                logger.error(
                    "[LLM] 第 %s 块 JSON 不完整且无法继续拆分 (重试层级=%s, 响应=%s字)",
                    idx + 1,
                    retry_depth,
                    len(e.raw),
                )
                return []
            logger.warning(
                "[LLM] 第 %s 块 JSON 不完整（%s字），拆为 %s 个更小记录重试",
                idx + 1,
                len(e.raw),
                len(retry_chunks),
            )
            valves: list[ValveSpec] = []
            for retry_idx, retry_chunk in enumerate(retry_chunks, start=1):
                logger.info(
                    "[LLM] 第 %s 块重试 %s/%s（层级=%s）",
                    idx + 1,
                    retry_idx,
                    len(retry_chunks),
                    retry_depth + 1,
                )
                valves.extend(
                    self._extract_chunk(
                        retry_chunk,
                        idx,
                        total,
                        file_name,
                        file_type,
                        retry_depth + 1,
                    )
                )
            return valves
        except Exception as e:
            logger.error(f"[LLM] 第 {idx + 1} 块提取失败: {e}")
            return []

    @staticmethod
    def _split_failed_chunk(chunk: str) -> list[str]:
        """把失败块降级为更小的可独立提取单元。"""
        records = [b for b in _ATOM_SPLIT_RE.split(chunk) if b.strip()]
        if len(records) > 1:
            return records

        # 没有 PDF 页/Excel 工作表边界时，尽可能在空行或行边界处二分，避免
        # 重试时把同一段超长文本原样再发一次。
        split_at = chunk.rfind("\n\n", 0, len(chunk) // 2)
        if split_at <= 0:
            split_at = chunk.rfind("\n", 0, len(chunk) // 2)
        if split_at <= 0:
            return [chunk]
        return [chunk[:split_at], chunk[split_at:].lstrip()]

    def _parse_llm_response(self, data: dict) -> list[ValveSpec]:
        """将 LLM 返回的 JSON 解析为 ValveSpec 列表"""
        valves_data = data.get("valves", [])
        valves = []
        for v in valves_data:
            try:
                valves.append(ValveSpec.model_validate(v))
            except Exception as e:
                logger.warning(f"ValveSpec 验证失败: {e}, 数据: {v}")
        return valves

    @staticmethod
    def _split_text(
        text: str,
        max_size: int,
        max_records: int = MAX_RECORDS_PER_CHUNK,
    ) -> list[str]:
        """将文本按"原子记录"(Excel 工作表 / PDF 页) 边界分块。

        每块受双重上限约束: 字符数 ≤ max_size 且记录数 ≤ max_records。
        记录数上限是关键 —— 数据表常一页一台阀门, 若一块塞入过多台, LLM 的 JSON
        输出会超过 max_tokens 被截断, 导致整块解析失败、整批阀门丢失。
        单个记录(工作表/页) 绝不从中间切断; 无记录标记的文本才退化为按段落切。
        """
        record_blocks = [b for b in _ATOM_SPLIT_RE.split(text) if b.strip()]

        if len(record_blocks) > 1:
            blocks, cap_records = record_blocks, max_records
        else:
            # 无记录边界: 小文本单块; 大文本按段落切(段落不适用记录数上限)
            if len(text) <= max_size:
                return [text]
            blocks, cap_records = [b for b in text.split("\n\n") if b.strip()], None

        chunks: list[str] = []
        current: list[str] = []
        current_len = 0
        for b in blocks:
            over_size = current and current_len + len(b) > max_size
            over_recs = cap_records is not None and len(current) >= cap_records
            if current and (over_size or over_recs):
                chunks.append("\n\n".join(current))
                current, current_len = [b], len(b)
            else:
                current.append(b)
                current_len += len(b)

        if current:
            chunks.append("\n\n".join(current))

        return chunks

    # ------------------------------------------------------------------
    # 去重合并
    # ------------------------------------------------------------------

    @classmethod
    def _merge_by_tag(cls, valves: list[ValveSpec]) -> list[ValveSpec]:
        """按位号(tag_number) 去重合并。

        同一位号的多条记录(如主表概览 + 详表明细) 合并为一条, 以字段更完整的
        为主、用另一条补齐空字段。无位号的记录原样保留(不参与合并)。
        """
        merged: dict[str, ValveSpec] = {}
        order: list[str] = []
        passthrough: list[ValveSpec] = []

        for v in valves:
            raw = (v.tag_number or "").strip()
            if not raw:
                passthrough.append(v)
                continue
            # 归一化键: 去除内部空白并大写, 容忍 "33XV-11253 A" / 大小写差异
            key = re.sub(r"\s+", "", raw).upper()
            if key not in merged:
                merged[key] = v
                order.append(key)
            else:
                merged[key] = cls._merge_two(merged[key], v)

        return [merged[t] for t in order] + passthrough

    @classmethod
    def _merge_two(cls, a: ValveSpec, b: ValveSpec) -> ValveSpec:
        """合并两条同位号记录: 以填充字段更多者为基, 用另一条补齐空缺。"""
        da = a.model_dump()
        db = b.model_dump()
        # 字段更全的做基底, 冲突时保留基底值
        base, extra = (da, db) if cls._fill_count(da) >= cls._fill_count(db) else (db, da)
        cls._deep_fill(base, extra)
        return ValveSpec.model_validate(base)

    @classmethod
    def _deep_fill(cls, base: dict, extra: dict) -> None:
        """用 extra 的非空值递归补齐 base 中为空(None/'') 的字段。"""
        for k, ev in extra.items():
            if ev is None or ev == "":
                continue
            bv = base.get(k)
            if isinstance(ev, dict) and isinstance(bv, dict):
                cls._deep_fill(bv, ev)
            elif bv is None or bv == "":
                base[k] = ev

    @classmethod
    def _fill_count(cls, d: dict) -> int:
        """统计字典(含嵌套) 中非空字段数, 用于判断哪条记录更完整。"""
        n = 0
        for v in d.values():
            if isinstance(v, dict):
                n += cls._fill_count(v)
            elif v not in (None, ""):
                n += 1
        return n
