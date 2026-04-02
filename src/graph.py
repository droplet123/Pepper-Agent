"""
LangGraph 工作流图组装
支持两种模式的拓扑：

fund_writing（线性）：
  START → orchestrator → research → labor → END

toc_writing（循环）：
  START → orchestrator → research → labor → chapter_router
                                                ↓ 还有章节
                                            research（下一章）
                                                ↓ 全部完成
                                              END
"""
import logging
from langgraph.graph import StateGraph, START, END

from src.state import PepperState
from src.agents.orchestrator import orchestrator_node
from src.agents.research import research_node
from src.agents.labor import labor_node

logger = logging.getLogger(__name__)


async def chapter_router_node(state: PepperState) -> dict:
    """
    TOC 循环路由节点：找出下一个未完成章节，更新 current_chapter。
    若所有章节已完成，将 current_chapter 置为空字符串（触发结束条件）。

    Args:
        state: 当前工作流状态，需包含 user_toc 和 completed_chapters

    Returns:
        dict: 更新 current_chapter 字段
    """
    toc = state.get("user_toc", [])
    completed = state.get("completed_chapters", {})
    remaining = [ch for ch in toc if ch not in completed]

    if remaining:
        next_chapter = remaining[0]
        logger.info(f"[Router] 下一章节：{next_chapter}（剩余 {len(remaining)} 章）")
        return {"current_chapter": next_chapter}
    else:
        logger.info("[Router] 所有章节已完成，准备结束")
        return {"current_chapter": ""}


def _route_after_labor(state: PepperState) -> str:
    """
    Labor 节点后的条件路由函数。

    - fund_writing 模式：直接结束
    - toc_writing 模式：交给 chapter_router 决定是否继续循环

    Args:
        state: 当前工作流状态

    Returns:
        str: 路由目标节点名称（"chapter_router" 或 "__end__"）
    """
    if state.get("task_type") == "toc_writing":
        return "chapter_router"
    return END


def _route_after_chapter_router(state: PepperState) -> str:
    """
    chapter_router 节点后的条件路由函数。
    根据 current_chapter 是否为空决定继续循环还是结束。

    Args:
        state: 当前工作流状态

    Returns:
        str: "research"（继续下一章）或 "__end__"（全部完成）
    """
    if state.get("current_chapter"):
        return "research"
    return END


def build_graph():
    """
    构建并编译 pepper-agent 工作流图。

    Returns:
        CompiledGraph: 可直接调用 ainvoke 的编译图
    """
    workflow = StateGraph(PepperState)

    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("research", research_node)
    workflow.add_node("labor", labor_node)
    workflow.add_node("chapter_router", chapter_router_node)

    # 固定边
    workflow.add_edge(START, "orchestrator")
    workflow.add_edge("orchestrator", "research")
    workflow.add_edge("research", "labor")

    # labor 后：fund 模式 → END，toc 模式 → chapter_router
    workflow.add_conditional_edges(
        "labor",
        _route_after_labor,
        {"chapter_router": "chapter_router", END: END},
    )

    # chapter_router 后：还有章节 → research，全部完成 → END
    workflow.add_conditional_edges(
        "chapter_router",
        _route_after_chapter_router,
        {"research": "research", END: END},
    )

    return workflow.compile()


# 模块级单例，避免重复编译
graph = build_graph()
