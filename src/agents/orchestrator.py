"""
Orchestrator Agent 节点
功能：
  1. 提取用户行文风格指南（调用 style_extractor，带缓存）
  2. fund_writing 模式：扩展检索关键词 + 规划基金大纲
  3. toc_writing 模式：解析 user_toc，设置第一个待写章节
输入 State 字段：task_type, language, research_idea, user_toc
输出 State 字段：user_style_guide, keywords, outline（fund）/ current_chapter（toc）
"""
import json
import logging
from langchain_core.messages import SystemMessage, HumanMessage

from src.state import PepperState
from src.agents.llm_factory import get_llm
from src.tools.style_extractor import extract_style_guide
from src.prompts.orchestrator_prompts import (
    ORCHESTRATOR_SYSTEM,
    EXPAND_KEYWORDS_PROMPT,
    PLAN_OUTLINE_PROMPT,
)

logger = logging.getLogger(__name__)


async def orchestrator_node(state: PepperState) -> dict:
    """
    Orchestrator Agent 节点函数。

    Args:
        state: 当前工作流状态

    Returns:
        dict: 根据 task_type 返回不同字段的更新
    """
    llm = get_llm()
    task_type = state.get("task_type", "fund_writing")
    idea = state.get("research_idea", "")
    language = state.get("language", "zh")
    lang_instruction = "请用中文回复。" if language == "zh" else "Please respond in English."

    # Step 1: 提取风格指南（带缓存，style_docs/ 为空时返回空字符串）
    logger.info("[Orchestrator] 提取用户行文风格指南...")
    style_guide = extract_style_guide(llm=llm)

    updates: dict = {"user_style_guide": style_guide}

    if task_type == "toc_writing":
        toc = state.get("user_toc", [])
        completed = state.get("completed_chapters", {})
        remaining = [ch for ch in toc if ch not in completed]
        if remaining:
            updates["current_chapter"] = remaining[0]
            logger.info(f"[Orchestrator] TOC 模式，首章节：{remaining[0]}，共 {len(toc)} 章")
        else:
            logger.warning("[Orchestrator] TOC 为空或已全部完成")

    else:
        logger.info(f"[Orchestrator] 基金模式，处理研究想法：{idea[:50]}...")

        kw_response = await llm.ainvoke([
            SystemMessage(content=ORCHESTRATOR_SYSTEM),
            HumanMessage(content=EXPAND_KEYWORDS_PROMPT.format(
                research_idea=idea,
                language_instruction=lang_instruction,
            )),
        ])
        try:
            kw_data = json.loads(kw_response.content)
            keywords = kw_data.get("chinese", []) + kw_data.get("english", [])
        except json.JSONDecodeError:
            logger.warning("[Orchestrator] 关键词解析失败，使用原始文本")
            keywords = [idea]

        outline_response = await llm.ainvoke([
            SystemMessage(content=ORCHESTRATOR_SYSTEM),
            HumanMessage(content=PLAN_OUTLINE_PROMPT.format(
                research_idea=idea,
                keywords=", ".join(keywords[:8]),
                language_instruction=lang_instruction,
            )),
        ])
        updates["keywords"] = keywords
        updates["outline"] = outline_response.content
        logger.info(f"[Orchestrator] 生成关键词 {len(keywords)} 个，大纲已完成")

    return updates
