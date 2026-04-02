"""
Pepper-Agent FastAPI 服务
架构：POST 提交任务 → 后台异步执行 LangGraph → GET SSE 实时推送状态 → GET 下载产出文件

启动方式：
    uvicorn api:app --host 0.0.0.0 --port 8000 --reload
"""
import asyncio
import json
import logging
import os
import uuid
from pathlib import Path
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

app = FastAPI(title="Pepper-Agent API", version="1.0.0")

# ─────────────────────────────────────────────
# 内存任务存储（MVP 阶段，生产环境替换为 Redis）
# 结构：{ task_id: { "status": str, "message": str, "outputs": dict } }
# ─────────────────────────────────────────────
task_store: dict[str, dict] = {}


# ─────────────────────────────────────────────
# 请求体模型
# ─────────────────────────────────────────────
class AgentRequest(BaseModel):
    task_type: Literal["fund_writing", "toc_writing"] = "fund_writing"
    output_language: Literal["zh", "en"] = "zh"
    export_format: Literal["docx", "tex", "both"] = "both"
    user_idea: str
    user_toc: list[str] = []


# ─────────────────────────────────────────────
# 第三步：LangGraph 后台执行函数
# ─────────────────────────────────────────────
async def run_agent_graph(task_id: str, req: AgentRequest) -> None:
    """
    在 BackgroundTasks 中异步执行 LangGraph 工作流。

    执行过程中持续更新 task_store[task_id]，SSE 接口轮询该字典并推送给前端。
    任何异常均被捕获，状态置为 "failed"，防止后台任务永久卡死。
    """
    # 导入放在函数内部，避免启动时触发模型加载
    from src.graph import graph
    from src.agents.labor import FUND_SECTIONS
    from src.tools.exporter import export_docx, export_tex

    def _set(status: str, message: str = "") -> None:
        task_store[task_id]["status"] = status
        task_store[task_id]["message"] = message

    try:
        _set("running", "正在初始化工作流...")

        # ── Langfuse 链路追踪（优雅降级：未配置密钥则跳过）────────────────
        # CallbackHandler 会自动将每个 LLM 调用、节点执行记录到 Langfuse 看板
        langfuse_callbacks = []
        if os.getenv("LANGFUSE_SECRET_KEY") and os.getenv("LANGFUSE_PUBLIC_KEY"):
            from langfuse.callback import CallbackHandler
            langfuse_callbacks = [CallbackHandler(
                secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
                public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
                host=os.getenv("LANGFUSE_HOST", "http://langfuse-web:3001"),
                session_id=task_id,   # 用 task_id 作为 session，方便在看板按任务过滤
            )]

        # LangGraph 调用时通过 config["callbacks"] 注入追踪器
        lc_config = {"callbacks": langfuse_callbacks} if langfuse_callbacks else {}

        # 构造 LangGraph 输入 state
        inputs: dict = {
            "task_type": req.task_type,
            "research_idea": req.user_idea,
            "language": req.output_language,
            "messages": [],
        }
        if req.task_type == "toc_writing":
            inputs["user_toc"] = req.user_toc

        # ── 使用 astream_events 逐事件推送进度 ──────────────────────────
        # astream_events 会在每个节点开始/结束时触发事件，
        # 我们监听 "on_chain_start" 事件来更新当前执行节点名称。
        result = None
        async for event in graph.astream_events(inputs, config=lc_config, version="v2"):
            kind = event.get("event", "")
            name = event.get("name", "")

            if kind == "on_chain_start" and name in ("orchestrator", "research", "labor", "chapter_router"):
                node_label = {
                    "orchestrator": "正在规划大纲与关键词...",
                    "research":     "正在检索文献与生成综述...",
                    "labor":        "正在撰写正文与生成配图...",
                    "chapter_router": "正在切换章节...",
                }.get(name, f"正在执行节点：{name}")
                _set("running", node_label)

            # astream_events 最后一个 on_chain_end 事件携带完整输出
            if kind == "on_chain_end" and name == "LangGraph":
                result = event.get("data", {}).get("output")

        if result is None:
            # 兜底：若 astream_events 未携带输出，回退到 ainvoke
            result = await graph.ainvoke(inputs, config=lc_config)

        # ── 导出文件 ─────────────────────────────────────────────────────
        _set("running", "正在导出文档...")

        output_dir = Path("outputs") / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        ordered_sections = req.user_toc if req.task_type == "toc_writing" else FUND_SECTIONS
        outputs: dict[str, str] = {}

        if req.export_format in ("docx", "both"):
            docx_path = output_dir / "output.docx"
            export_docx(result, ordered_sections, docx_path)
            outputs["docx"] = str(docx_path.resolve())

        if req.export_format in ("tex", "both"):
            tex_path = output_dir / "output.tex"
            export_tex(result, ordered_sections, tex_path)
            outputs["tex"] = str(tex_path.resolve())

        task_store[task_id]["outputs"] = outputs
        _set("completed", "任务完成")

    except Exception as exc:
        logger.exception(f"[task={task_id}] 执行失败")
        _set("failed", str(exc))


# ─────────────────────────────────────────────
# 第二步-①：POST /api/v1/tasks/submit
# ─────────────────────────────────────────────
@app.post("/api/v1/tasks/submit")
async def submit_task(req: AgentRequest, background_tasks: BackgroundTasks):
    """
    接收任务请求，立即返回 task_id，后台异步执行 LangGraph。

    前端拿到 task_id 后，连接 /stream 接口监听进度。
    """
    task_id = str(uuid.uuid4())
    task_store[task_id] = {"status": "pending", "message": "任务已提交，等待执行", "outputs": {}}

    # BackgroundTasks 在响应返回后才启动，不阻塞当前请求
    background_tasks.add_task(run_agent_graph, task_id, req)

    return {"task_id": task_id, "status": "processing"}


# ─────────────────────────────────────────────
# 第二步-②：GET /api/v1/tasks/{task_id}/stream
# ─────────────────────────────────────────────
@app.get("/api/v1/tasks/{task_id}/stream")
async def stream_task(task_id: str):
    """
    SSE（Server-Sent Events）接口，实时推送任务状态给前端。

    SSE 协议要求：
      - Content-Type: text/event-stream
      - 每条消息格式：data: <JSON字符串>\\n\\n
      - 连接保持直到任务完成或失败

    前端示例（JavaScript）：
        const es = new EventSource('/api/v1/tasks/<id>/stream');
        es.onmessage = e => console.log(JSON.parse(e.data));
    """
    if task_id not in task_store:
        raise HTTPException(status_code=404, detail="task_id 不存在")

    async def event_generator():
        """
        异步生成器：每 0.5 秒轮询一次 task_store，将最新状态序列化为 SSE 帧推送。
        当状态变为 completed 或 failed 时，发送最终帧后退出，前端连接自动关闭。
        """
        last_message = None
        while True:
            task = task_store.get(task_id, {})
            status = task.get("status", "unknown")
            message = task.get("message", "")

            # 仅在状态有变化时推送，减少无效流量
            current_message = f"{status}:{message}"
            if current_message != last_message:
                payload = json.dumps(
                    {"task_id": task_id, "status": status, "message": message},
                    ensure_ascii=False,
                )
                # SSE 标准格式：data: <内容>\n\n
                yield f"data: {payload}\n\n"
                last_message = current_message

            if status in ("completed", "failed"):
                break  # 终止生成器，StreamingResponse 自动关闭连接

            await asyncio.sleep(0.5)  # 轮询间隔

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲，确保实时推送
        },
    )


# ─────────────────────────────────────────────
# 第二步-③：GET /api/v1/tasks/{task_id}/download
# ─────────────────────────────────────────────
@app.get("/api/v1/tasks/{task_id}/download")
async def download_task(task_id: str, fmt: Literal["docx", "tex"] = "docx"):
    """
    任务完成后，按格式下载生成的文档文件。

    参数：
        fmt: "docx"（默认）或 "tex"
    """
    if task_id not in task_store:
        raise HTTPException(status_code=404, detail="task_id 不存在")

    task = task_store[task_id]
    if task["status"] != "completed":
        raise HTTPException(status_code=409, detail=f"任务尚未完成，当前状态：{task['status']}")

    file_path = task.get("outputs", {}).get(fmt)
    if not file_path or not Path(file_path).exists():
        raise HTTPException(status_code=404, detail=f"未找到 {fmt} 格式的输出文件")

    return FileResponse(
        path=file_path,
        filename=Path(file_path).name,
        media_type="application/octet-stream",
    )


# ─────────────────────────────────────────────
# 健康检查
# ─────────────────────────────────────────────
@app.get("/health")
async def health():
    return {"status": "ok"}
