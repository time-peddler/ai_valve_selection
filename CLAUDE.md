# 阀门信息智能提取系统 — Claude 项目上下文

> 此文件由 Claude Code 自动加载。记录项目背景、架构决策和协作规范，随代码一起迁移。

---

## 开源许可

**AGPL-3.0** (见 `LICENSE`)。

---

## 项目定位

工业阀门业务智能选型系统，**当前阶段**：从多格式文档（PDF规格书、Excel清单）中自动提取阀门技术参数。
**长期规划**：接入大模型做阀门智能选型推荐（信息提取是基础）。

---

## 完整项目结构

```
ai_valve_selection/
├── raw_specification/          # 输入文档 (PDF / Excel)
├── src/
│   ├── extractors/             # 文档提取层
│   │   ├── base.py             # 抽象基类
│   │   ├── excel_extractor.py  # openpyxl，自动展开合并单元格
│   │   ├── pdf_extractor.py    # pdfplumber → unstructured 降级策略
│   │   └── factory.py          # 按后缀自动选择提取器
│   ├── desensitizer/
│   │   └── desensitizer.py     # 正则+关键词脱敏，含脱敏报告
│   ├── llm/
│   │   ├── client.py           # OpenAI 兼容客户端（支持多供应商）
│   │   └── prompts.py          # 阀门专用 Prompt + JSON Schema
│   ├── models/
│   │   └── valve.py            # ValveSpec (Pydantic)，覆盖所有阀门字段
│   ├── pipeline/
│   │   └── pipeline.py         # 提取→脱敏→LLM→验证，支持长文本分块
│   └── output/
│       ├── excel_writer.py     # 多Sheet汇总，动态列(107列定义,空列自动隐藏)
│       └── json_writer.py      # 含时间戳的 JSON 文件
├── api/                        # Web 服务层 (FastAPI)
│   ├── app.py                  # 应用入口，挂载路由+静态前端
│   ├── job_store.py            # 内存任务队列（线程安全）
│   ├── worker.py               # 后台 Worker，调用 pipeline
│   └── routes/
│       ├── extract.py          # POST /api/extract, GET /api/job/{id}
│       └── download.py         # GET /api/download/{id}/excel|json
├── frontend/
│   └── index.html              # 纯 HTML/CSS/JS 上传页面，无框架依赖
├── config/
│   └── settings.py             # LLM 供应商切换（读取 .env）
├── Dockerfile                  # 多阶段构建，python:3.12-slim
├── docker-compose.yml          # 单服务，Volume 持久化，健康检查
├── .env.example                # 环境变量模板
├── main.py                     # CLI 入口（非 Web 场景）
├── requirements.txt
└── tests/
    └── test_extractor.py       # 无需 API Key 的提取功能验证
```

---

## 数据流

```
上传文件 (PDF/Excel)
    ↓ ExtractorFactory
原始文本
    ↓ Desensitizer（脱敏）
脱敏文本
    ↓ LLMClient + PromptBuilder
JSON 结构
    ↓ ValveSpec.model_validate
结构化数据
    ↓ ExcelWriter / JsonWriter
输出文件（供用户下载）
```

---

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET`  | `/api/health` | 健康检查 |
| `POST` | `/api/extract` | 上传文件（multipart），返回 `job_id` |
| `GET`  | `/api/job/{id}` | 轮询任务状态和下载链接 |
| `GET`  | `/api/download/{id}/excel` | 下载 Excel 汇总表 |
| `GET`  | `/api/download/{id}/json/{filename}` | 下载 JSON 文件 |

---

## 支持的 LLM 供应商

所有供应商均通过 OpenAI 兼容接口对接，切换只需改 `.env`：

| 供应商 | BASE_URL | MODEL |
|--------|----------|-------|
| DeepSeek（默认）| `https://api.deepseek.com/v1` | `deepseek-v4-pro`（或 `deepseek-v4-flash`）|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-max` |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4` |
| Ollama（本地） | `http://localhost:11434/v1` | `qwen2.5:72b` |

---

## 脱敏规则

| 类型 | 示例 | 替换 |
|------|------|------|
| 项目编号 | `EX2099-0000-P-001-001` | `***项目编号***` |
| 文件编号 | `EX20990001` | `***文件编号***` |
| 公司/设计院 | `示例设计院` | `[设计院]` |
| 手机号 | `13812345678` | `***手机号***` |
| 邮箱 | `user@example.com` | `***邮箱***` |
| 项目名称 | `项目名称：某炼化项目` | `项目名称：[项目名称]` |
| 装置/单元名称 | `Unit Name: CDU` | `Unit Name: [装置/单元名称]` |
| 业主文件号 | `业主文件号：OWNER-001` | `业主文件号：[业主文件号]` |
| 专业文件号 | `专业文件号：INS-001` | `专业文件号：[专业文件号]` |
| 项目文件号 | `项目文件号：PRJ-001` | `项目文件号：[项目文件号]` |

人名脱敏已停用，以避免技术词、工况要求和品牌名称被误判；手机号、邮箱等联系方式仍会脱敏。

`config/settings.py` 中的 `EXTRA_COMPANY_NAMES` 可追加指定机构名。

---

## 输入文档

支持 PDF 规格书及 Excel 清单。真实业务文档、测试数据和提取结果仅保留在本地，不随代码发布。

**ValveSpec 核心字段**：位号、管道号、介质、温度（最低/正常/最高）、压力（最低/正常/最高）、阀体类型/材质、执行器类型、故障阀位（FC/FO/FL）、电磁阀配置、行程开关、附件。

---

## 快速启动

```bash
# 1. 配置
cp .env.example .env
# 编辑 .env 填入 LLM_API_KEY

# 2. Docker 启动（推荐）
docker compose up -d --build
# 访问 http://localhost:8098

# 3. 本地开发
pip install -r requirements.txt
uvicorn api.app:app --reload --port 8000

# 4. 仅测试提取（无需 API Key）
python tests/test_extractor.py
```

---

## 迁移注意事项

- 所有路径在容器内均为 `/app/...`，本地开发路径由 `config/settings.py` 自动处理
- `uploads/` 和 `output/` 目录通过 Docker Volume 持久化，迁移服务器时注意备份
- `raw_specification/` 不进入 Docker 镜像（见 `.dockerignore`），需手动挂载或通过前端上传
- 任务状态存于内存，容器重启后丢失（后期可接 Redis 持久化）
