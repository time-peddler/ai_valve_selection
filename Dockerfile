# ============================================================
# 构建阶段（builder）
# ============================================================
FROM python:3.12-slim AS builder
WORKDIR /build

# pip 使用国内源（清华 TUNA）
ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
    PIP_TRUSTED_HOST=pypi.tuna.tsinghua.edu.cn

# apt 使用国内源（清华 TUNA），兼容 deb822(.sources) 与旧版(sources.list) 两种格式
RUN sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; s|security.debian.org|mirrors.tuna.tsinghua.edu.cn|g' \
        /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; s|security.debian.org|mirrors.tuna.tsinghua.edu.cn|g' \
        /etc/apt/sources.list

# 系统依赖：
#   poppler-utils → pdfplumber 需要解析 PDF
#   libgl1        → 部分 CV 库需要（如 paddleocr）
#   libglib2.0-0  → GLib 运行时依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# 安装 Python 依赖到 /install 前缀目录
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt \
    # Web 层额外依赖
    && pip install --no-cache-dir --prefix=/install \
        fastapi \
        "uvicorn[standard]" \
        python-multipart

# ============================================================
# 运行阶段（runtime）
# ============================================================
FROM python:3.12-slim
WORKDIR /app

# apt 使用国内源（清华 TUNA），兼容两种格式
RUN sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; s|security.debian.org|mirrors.tuna.tsinghua.edu.cn|g' \
        /etc/apt/sources.list.d/debian.sources 2>/dev/null || \
    sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g; s|security.debian.org|mirrors.tuna.tsinghua.edu.cn|g' \
        /etc/apt/sources.list

# 复制系统依赖（运行时同样需要）
RUN apt-get update && apt-get install -y --no-install-recommends \
        poppler-utils \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# 复制 Python 包（从构建阶段）
COPY --from=builder /install /usr/local

# 复制项目源码
COPY src/       ./src/
COPY api/       ./api/
COPY config/    ./config/
COPY frontend/  ./frontend/

# 运行时目录（挂载卷时自动存在）
RUN mkdir -p /app/uploads /app/output /app/raw_specification

# 非 root 用户运行（安全）
RUN useradd -m appuser && chown -R appuser /app
USER appuser

# PaddleOCR 模型源：从 modelscope 下载（国内可达），跳过联网可用性预检
ENV PADDLE_PDX_MODEL_SOURCE=modelscope \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True

# 预下载 OCR 模型进镜像（与运行时同配置），避免首次请求等待 ~30s 下模型
RUN python -c "from paddleocr import PaddleOCR; \
    PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False, \
    use_textline_orientation=False, lang='ch', enable_mkldnn=False)"

EXPOSE 8000

# 单 worker 启动：
#   任务状态（job_store）存于进程内存，多 worker 会各自独立、导致轮询 404（脑裂）。
#   如需多 worker / 多实例，须先把 job_store 换成共享存储（如 Redis）。
CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
