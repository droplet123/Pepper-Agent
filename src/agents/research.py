"""
Research Agent 节点
功能：
  - fund_writing 模式：对关键词批量检索，分析文献提炼科学问题（原有逻辑）
  - toc_writing 模式：根据 current_chapter 标题生成检索词，检索支撑材料
    若向量库为空或无结果，返回空 chunks，Labor Agent 将基于 LLM 知识撰写
输入 State 字段：task_type, language, research_idea, keywords（fund）/ current_chapter（toc）
输出 State 字段：retrieved_chunks, literature_summary, key_questions
"""
import json
import logging
from langchain_core.messages import SystemMessage, HumanMessage

from src.state import PepperState
from src.agents.llm_factory import get_llm
from src.tools.rag_retriever import rag_retrieve
from src.prompts.research_prompts import (
    RESEARCH_SYSTEM,
    LITERATURE_ANALYSIS_PROMPT,
    EXTRACT_KEY_QUESTIONS_PROMPT,
)
from src.prompts.orchestrator_prompts import TOC_CHAPTER_KEYWORDS_PROMPT

logger = logging.getLogger(__name__)


def _do_retrieve(queries: list[str], k: int = 4) -> list[str]:
    """
    对查询列表执行 RAG 检索，去重后返回结果列表。
    向量库不存在时静默返回空列表。

    Args:
        queries: 检索查询列表
        k: 每次检索返回的片段数

    Returns:
        list[str]: 去重后的检索结果列表
    """
    chunks, seen = [], set()
    for q in queries:
        try:
            result = rag_retrieve.invoke({"query": q, "k": k})
            if result and result not in seen and "未检索到" not in result:
                chunks.append(result)
                seen.add(result)
        except Exception as e:
            logger.warning(f"[Research] 检索失败（{q}）：{e}")
    return chunks


async def research_node(state: PepperState) -> dict:
    """
    Research Agent 节点函数。

    Args:
        state: 当前工作流状态

    Returns:
        dict: 更新 retrieved_chunks, literature_summary, key_questions 字段
    """
    llm = get_llm()
    task_type = state.get("task_type", "fund_writing")
    idea = state.get("research_idea", "")
    language = state.get("language", "zh")
    lang_instruction = "请用中文回复。" if language == "zh" else "Please respond in English."

    if task_type == "toc_writing":
        chapter = state.get("current_chapter", "")
        logger.info(f"[Research] TOC 模式，检索章节：{chapter}")

        kw_response = await llm.ainvoke([
            SystemMessage(content=RESEARCH_SYSTEM),
            HumanMessage(content=TOC_CHAPTER_KEYWORDS_PROMPT.format(
                chapter_title=chapter,
                research_idea=idea,
                language_instruction=lang_instruction,
            )),
        ])
        try:
            chapter_keywords = json.loads(kw_response.content)
        except json.JSONDecodeError:
            chapter_keywords = [chapter]

        chunks = _do_retrieve(chapter_keywords, k=4)
        logger.info(f"[Research] 章节「{chapter}」检索到 {len(chunks)} 条结果")
        return {
            "retrieved_chunks": chunks,
            "literature_summary": "",
            "key_questions": [],
        }

    else:
        keywords = state.get("keywords", [idea])
        logger.info(f"[Research] 基金模式，检索关键词数量：{len(keywords)}")

        chunks = _do_retrieve(keywords[:6], k=4)
        retrieved_text = "\n\n===\n\n".join(chunks) if chunks else "暂无检索结果。"

        analysis_response = await llm.ainvoke([
            SystemMessage(content=RESEARCH_SYSTEM),
            HumanMessage(content=LITERATURE_ANALYSIS_PROMPT.format(
                research_idea=idea,
                keywords=", ".join(keywords[:8]),
                retrieved_chunks=retrieved_text[:6000],
                language_instruction=lang_instruction,
            )),
        ])
        literature_summary = analysis_response.content

        questions_response = await llm.ainvoke([
            SystemMessage(content=RESEARCH_SYSTEM),
            HumanMessage(content=EXTRACT_KEY_QUESTIONS_PROMPT.format(
                literature_summary=literature_summary,
                language_instruction=lang_instruction,
            )),
        ])
        try:
            key_questions = json.loads(questions_response.content)
        except json.JSONDecodeError:
            key_questions = [questions_response.content]

        logger.info(f"[Research] 文献分析完成，提炼科学问题 {len(key_questions)} 个")
        return {
            "retrieved_chunks": chunks,
            "literature_summary": literature_summary,
            "key_questions": key_questions,
        }
