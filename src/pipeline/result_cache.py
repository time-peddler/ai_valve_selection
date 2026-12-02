"""
提取结果缓存

按文件内容 SHA-256 缓存 ExtractionResult, 避免同一文件被重复 OCR / 调 LLM。
缓存以 JSON 落盘, 容器重启后仍有效。

缓存键 = CACHE_VERSION + 文件内容 hash。当提取 schema / prompt 发生变更、
旧缓存不再可信时, 提升 CACHE_VERSION 即可整体失效。
"""
import hashlib
import logging
from pathlib import Path

from ..models import ExtractionResult

logger = logging.getLogger(__name__)

# 提取 schema / prompt / 分块逻辑变更时提升此版本, 使旧缓存整体失效。
# v2: 页边界分块 + 记录数上限 + max_tokens 修复 + 数值字段强转字符串
# v3: 单记录分块 + JSON 截断自动拆分重试，旧的非空但不完整结果不可复用
CACHE_VERSION = "v3"


class ResultCache:
    def __init__(self, cache_dir: str | Path, enabled: bool = True):
        self.dir = Path(cache_dir)
        self.enabled = enabled
        if self.enabled:
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                logger.warning(f"缓存目录创建失败, 禁用缓存: {e}")
                self.enabled = False

    @staticmethod
    def hash_file(path: str | Path) -> str:
        """流式计算文件内容 SHA-256"""
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    def _path(self, file_hash: str) -> Path:
        return self.dir / f"{CACHE_VERSION}_{file_hash}.json"

    def get(self, file_hash: str) -> ExtractionResult | None:
        """命中返回缓存的 ExtractionResult, 未命中/损坏返回 None"""
        if not self.enabled:
            return None
        p = self._path(file_hash)
        if not p.exists():
            return None
        try:
            return ExtractionResult.model_validate_json(p.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"缓存读取失败({p.name}), 忽略: {e}")
            return None

    def put(self, file_hash: str, result: ExtractionResult) -> None:
        if not self.enabled:
            return
        try:
            self._path(file_hash).write_text(
                result.model_dump_json(exclude_none=False), encoding="utf-8"
            )
        except Exception as e:
            logger.warning(f"缓存写入失败: {e}")
