"""
系统配置
修改此文件或通过环境变量 (.env) 来切换 LLM 供应商
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件（如存在）
load_dotenv(Path(__file__).parent.parent / ".env")


# ------------------------------------------------------------------ #
# LLM 配置 - 修改以下变量来切换供应商
# ------------------------------------------------------------------ #

# OpenAI 官方
# LLM_BASE_URL = "https://api.openai.com/v1"
# LLM_MODEL    = "gpt-4o"

# DeepSeek (推荐: 中文能力强、价格低)
# LLM_BASE_URL = "https://api.deepseek.com/v1"
# LLM_MODEL    = "deepseek-v4-pro"  # 或 deepseek-v4-flash(更快更省)

# 通义千问 (阿里云)
# LLM_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
# LLM_MODEL    = "qwen-max"

# 智谱 GLM
# LLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4"
# LLM_MODEL    = "glm-4"

# 本地 Ollama (无需 API Key)
# LLM_BASE_URL = "http://localhost:11434/v1"
# LLM_MODEL    = "qwen2.5:72b"

LLM_API_KEY: str = os.getenv("LLM_API_KEY", "your-api-key-here")
LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek-v4-pro")
LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.1"))
# 注意: deepseek-v4 系列为推理模型, 推理过程会消耗 completion 预算, 若过小(如8192)
# 会被推理占满、正式输出为空。默认给足 32768; 换非推理模型(如 gpt-4o)时可按其上限调小。
LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "32768"))
# 使用 OpenAI 兼容接口的 JSON mode；不支持的服务会在客户端自动回退。
LLM_JSON_MODE: bool = os.getenv("LLM_JSON_MODE", "true").lower() == "true"

# ------------------------------------------------------------------ #
# 路径配置
# ------------------------------------------------------------------ #
BASE_DIR = Path(__file__).parent.parent
INPUT_DIR = BASE_DIR / "raw_specification"
OUTPUT_DIR = BASE_DIR / "output"
# 提取结果缓存目录 (按文件内容 hash 缓存, 避免重复识别)
CACHE_DIR = Path(os.getenv("CACHE_DIR", str(OUTPUT_DIR / ".extract_cache")))

# ------------------------------------------------------------------ #
# 结果缓存 & 限流配置
# ------------------------------------------------------------------ #
# 是否启用按文件 hash 的结果缓存
CACHE_ENABLED: bool = os.getenv("CACHE_ENABLED", "true").lower() == "true"

# 单次请求最多上传文件数
MAX_FILES_PER_REQUEST: int = int(os.getenv("MAX_FILES_PER_REQUEST", "20"))
# 单 IP 限流: 时间窗口(秒) 内最多提交多少次 extract 请求
RATE_LIMIT_WINDOW_SEC: int = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))
RATE_LIMIT_MAX_REQUESTS: int = int(os.getenv("RATE_LIMIT_MAX_REQUESTS", "10"))
# 全局并发上限: 同时处于 pending/processing 的任务数
MAX_ACTIVE_JOBS: int = int(os.getenv("MAX_ACTIVE_JOBS", "5"))

# ------------------------------------------------------------------ #
# 脱敏配置
# ------------------------------------------------------------------ #
# 额外需要脱敏的公司/机构名称（在此追加）
EXTRA_COMPANY_NAMES: list[str] = [
    # "某某化工设计院",
    # "某某建设集团",
]

# ------------------------------------------------------------------ #
# 日志配置
# ------------------------------------------------------------------ #
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT: str = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
