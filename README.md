# 阀门信息智能提取系统

工业阀门业务智能选型系统。从多格式文档（PDF 规格书、Excel 清单）中自动提取阀门技术参数，
并规划接入大模型做阀门智能选型推荐。

> 项目背景、架构与开发规范见 [CLAUDE.md](CLAUDE.md)。快速启动见文末。

---

## License

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)

本项目以 **AGPL-3.0** 授权，详见 [LICENSE](LICENSE)。

---

## 快速启动

```bash
# 1. 配置
cp .env.example .env          # 编辑 .env 填入 LLM_API_KEY

# 2. Docker 启动（推荐）
docker compose up -d --build  # 访问 http://localhost:8098

# 3. 本地开发
pip install -r requirements.txt
uvicorn api.app:app --reload --port 8000
```

## 数据与隐私

真实规格书、询价清单、上传文件、提取结果及缓存不得提交到仓库。请在本地使用 `uploads/`、`raw_specification/`、`output/`，并通过本地 `.env` 配置 API 凭据。示例配置不包含真实密钥。
