# Pepper-Agent

> 基于 LangGraph 的多智能体科研写作助手，支持基金申请书与长文档自动撰写，提供 FastAPI 异步服务接口与 Langfuse 全链路追踪。
>
> A multi-agent academic writing assistant built on LangGraph, supporting grant proposal and long-document generation with a FastAPI async API and Langfuse observability.

---

## 目录 / Table of Contents

- [项目架构 / Architecture](#项目架构--architecture)
- [快速开始 / Quick Start](#快速开始--quick-start)
- [CLI 使用 / CLI Usage](#cli-使用--cli-usage)
- [API 使用 / API Usage](#api-使用--api-usage)
- [Docker 部署 / Docker Deployment](#docker-部署--docker-deployment)
- [配置说明 / Configuration](#配置说明--configuration)
- [目录结构 / Project Structure](#目录结构--project-structure)

---

## 项目架构 / Architecture

### 智能体工作流 / Agent Workflow

Pepper-Agent 由三个专职智能体通过 LangGraph 状态图协同工作：

```
START
  │
  ▼
┌─────────────────┐
│  Orchestrator   │  规划大纲、扩展检索关键词
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│    Research     │  RAG 文献检索、生成综述与关键科学问题
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│     Labor       │  撰写正文章节、生成 Graphviz 配图
└────────┬────────┘
         │
    fund_writing ──→ END
    toc_writing  ──→ chapter_router ──→ research（下一章）
                                   └──→ END（全部完成）
```

| 智能体 | 职责 |
|--------|------|
| **Orchestrator** | 解析用户意图，生成基金大纲或章节规划，扩展 RAG 检索关键词 |
| **Research** | 从 FAISS 向量库检索相关文献片段，生成文献综述与关键科学问题 |
| **Labor** | 依据综述与大纲撰写正文，触发关键词章节时自动生成 Graphviz PNG 配图 |

### 两种写作模式 / Two Writing Modes

| 模式 | 触发方式 | 适用场景 |
|------|----------|----------|
| `fund_writing` | 默认模式 | 国家自然科学基金等标准化申请书，输出固定三章节 |
| `toc_writing` | 提供 `user_toc` 目录 | 任意长文档，按目录逐章循环撰写 |

### 技术栈 / Tech Stack

- **LangGraph** — 有状态多智能体工作流编排
- **LangChain + ChatOpenAI** — 兼容 DashScope（通义千问）/ DeepSeek / Ollama
- **FAISS + BGE-M3** — 本地中英文双语向量检索
- **FastAPI + SSE** — 异步任务队列与实时状态推送
- **Langfuse** — LLM 调用全链路追踪与成本分析
- **python-docx / LaTeX** — Word 与 LaTeX 双格式导出

---

## 快速开始 / Quick Start

### 环境要求 / Requirements

- Python 3.11+
- [Graphviz](https://graphviz.org/download/) 系统二进制（用于渲染配图）
- DashScope 或 DeepSeek API Key

### 安装 / Install

```bash
git clone <repo-url>
cd pepper-agent

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 配置 / Configure

```bash
cp .env.example .env
# 编辑 .env，填入 API Key
```

### 构建向量库 / Build Vector Store

将 PDF 文献放入 `data/pdfs/`，将 `.tex` 文件放入 `data/tex/`，然后：

```bash
python main.py build
```

---

## CLI 使用 / CLI Usage

### 基金撰写模式 / Grant Writing Mode

```bash
python main.py run "面向复杂地形的四足机器人自适应步态规划研究" \
    --lang zh \
    --format docx \
    -o output/grant.docx
```

### TOC 长文档模式 / TOC Document Mode

先准备目录文件 `toc.txt`（每行一个章节标题）：

```
研究背景与意义
国内外研究现状
核心技术方案
实验设计与验证
```

```bash
python main.py toc "四足机器人步态规划" toc.txt \
    --lang zh \
    --format both \
    -o output/paper
```

### 参数说明 / Options

| 参数 | 可选值 | 默认 | 说明 |
|------|--------|------|------|
| `--lang` | `zh` / `en` | `zh` | 输出语言 |
| `--format` | `md` / `docx` / `tex` | `md` | 导出格式 |
| `-o` | 文件路径 | 终端输出 | 输出路径 |

---

## API 使用 / API Usage

### 启动服务 / Start Server

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

### 接口生命周期 / Endpoint Lifecycle

```
POST /api/v1/tasks/submit          # 1. 提交任务，立即返回 task_id
GET  /api/v1/tasks/{id}/stream     # 2. SSE 监听实时进度
GET  /api/v1/tasks/{id}/download   # 3. 任务完成后下载文件
GET  /health                       # 健康检查
```

### 示例 / Example

**提交任务：**

```bash
curl -X POST http://localhost:8000/api/v1/tasks/submit \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "fund_writing",
    "output_language": "zh",
    "export_format": "both",
    "user_idea": "面向复杂地形的四足机器人自适应步态规划研究",
    "user_toc": []
  }'
```

响应：
```json
{"task_id": "a1b2c3d4-...", "status": "processing"}
```

**监听 SSE 进度（JavaScript）：**

```javascript
const es = new EventSource('/api/v1/tasks/a1b2c3d4-.../stream');
es.onmessage = e => {
  const { status, message } = JSON.parse(e.data);
  console.log(status, message);
  // "running"  "正在检索文献与生成综述..."
  // "completed" "任务完成"
};
```

SSE 推送格式：
```
data: {"task_id": "...", "status": "running", "message": "正在撰写正文与生成配图..."}

data: {"task_id": "...", "status": "completed", "message": "任务完成"}
```

**下载文件：**

```bash
curl -O http://localhost:8000/api/v1/tasks/a1b2c3d4-.../download?fmt=docx
curl -O http://localhost:8000/api/v1/tasks/a1b2c3d4-.../download?fmt=tex
```

---

## Docker 部署 / Docker Deployment

### 服务清单 / Services

| 服务 | 镜像 | 端口 | 说明 |
|------|------|------|------|
| `pepper-fastapi` | 本地构建 | 8000 | 核心 API 服务 |
| `ollama` | `ollama/ollama` | 11434 | 本地大模型推理 |
| `langfuse-web` | `langfuse/langfuse:3` | 3001 | Langfuse 控制台 |
| `langfuse-worker` | `langfuse/langfuse-worker:3` | — | 异步事件处理 |
| `langfuse-postgres` | `postgres:16-alpine` | — | Langfuse 元数据库 |
| `langfuse-redis` | `redis:7-alpine` | — | 任务队列 |
| `langfuse-minio` | `minio/minio` | 9001 | 对象存储（Trace 附件）|
| `clickhouse` | `clickhouse-server:24-alpine` | — | Trace 分析列存库 |

### 启动步骤 / Steps

```bash
# 1. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 DASHSCOPE_API_KEY 或 DEEPSEEK_API_KEY

# 2. 启动所有服务
docker compose up -d

# 3. 构建向量库（首次）
docker compose exec pepper-fastapi python main.py build

# 4. 拉取本地模型（可选）
docker compose exec ollama ollama pull qwen2.5:7b
```

### Langfuse 初始化 / Langfuse Setup

1. 访问 `http://localhost:3001`，注册账号
2. 进入 **Settings → API Keys**，创建密钥对
3. 将 `LANGFUSE_SECRET_KEY` 和 `LANGFUSE_PUBLIC_KEY` 填入 `.env`
4. 重启 `pepper-fastapi`：`docker compose restart pepper-fastapi`

之后每次 Agent 执行都会在 Langfuse 看板中记录完整的 LLM 调用链路、Token 用量和延迟。

### 国内镜像加速 / Registry Mirror (China)

在 Docker Desktop → Settings → Docker Engine 中添加：

```json
{
  "registry-mirrors": [
    "https://mirror.ccs.tencentyun.com",
    "https://hub-mirror.c.163.com"
  ]
}
```

---

## 配置说明 / Configuration

`.env` 完整字段说明：

```bash
# ── LLM ──────────────────────────────────────
DASHSCOPE_API_KEY=          # 阿里云通义千问 API Key（主）
DEEPSEEK_API_KEY=           # DeepSeek API Key（备用）
DEFAULT_LLM=dashscope       # dashscope | deepseek
DASHSCOPE_MODEL=qwen-plus
DEEPSEEK_MODEL=deepseek-chat

# ── Embedding ────────────────────────────────
EMBEDDING_MODEL=BAAI/bge-m3 # 本地中英文双语 Embedding

# ── 数据路径 ──────────────────────────────────
PDF_DIR=./data/pdfs
VECTOR_STORE_DIR=./data/vector_store

# ── Langfuse 链路追踪（留空则自动禁用）──────────
LANGFUSE_SECRET_KEY=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_HOST=http://langfuse-web:3001

# ── 本地模型 ──────────────────────────────────
OLLAMA_BASE_URL=http://ollama:11434
```

---

## 目录结构 / Project Structure

```
pepper-agent/
├── api.py                  # FastAPI 服务入口（任务提交 / SSE / 下载）
├── main.py                 # CLI 入口（build / run / toc）
├── Dockerfile
├── docker-compose.yml      # 全套服务编排（API + Langfuse + Ollama）
├── requirements.txt
├── .env.example
│
├── src/
│   ├── config.py           # pydantic-settings 统一配置
│   ├── state.py            # LangGraph 全局状态定义（PepperState）
│   ├── graph.py            # 工作流图组装与编译
│   │
│   ├── agents/
│   │   ├── llm_factory.py  # LLM 工厂（DashScope / DeepSeek / Ollama）
│   │   ├── orchestrator.py # Orchestrator 节点
│   │   ├── research.py     # Research 节点
│   │   └── labor.py        # Labor 节点
│   │
│   ├── tools/
│   │   ├── pdf_loader.py   # PDF 解析（PyMuPDF）
│   │   ├── tex_loader.py   # LaTeX 解析
│   │   ├── vector_store.py # FAISS 向量库构建与加载
│   │   ├── rag_retriever.py# RAG 检索
│   │   ├── figure_generator.py # Graphviz PNG 配图生成
│   │   ├── style_extractor.py  # 历史文档行文风格提取
│   │   └── exporter.py     # Word / LaTeX 双格式导出
│   │
│   └── prompts/            # 各节点 Prompt 模板
│
└── data/
    ├── pdfs/               # 放入参考文献 PDF
    ├── tex/                # 放入参考 .tex 文件（可选）
    └── vector_store/       # FAISS 索引（自动生成）
```

---

## License

MIT
