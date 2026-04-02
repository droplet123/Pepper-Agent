"""
Labor Agent 节点
功能：
  - fund_writing 模式：按大纲撰写基金核心章节 + 生成 Mermaid 路线图
  - toc_writing 模式：撰写 current_chapter 对应的单章内容，存入 completed_chapters
两种模式均在 System Prompt 中动态注入 user_style_guide 和 language_instruction。
触发关键词章节（技术路线/研究方案/Technical/Roadmap）自动生成 Graphviz PNG 配图。
输入 State 字段：task_type, language, user_style_guide, research_idea,
                 outline/literature_summary/key_questions（fund）
                 current_chapter/retrieved_chunks（toc）
输出 State 字段：grant_sections + mermaid_code（fund）/ completed_chapters（toc）
                 generated_figures（两种模式，合并追加）
"""
import logging
from langchain_core.messages import SystemMessage, HumanMessage

from src.state import PepperState
from src.agents.llm_factory import get_llm
from src.tools.figure_generator import should_generate_figure, generate_dot_code, render_dot_to_png
from src.prompts.labor_prompts import (
    LABOR_SYSTEM,
    WRITE_SECTION_PROMPT,
    WRITE_CHAPTER_PROMPT,
    WRITE_MERMAID_PROMPT,
)

logger = logging.getLogger(__name__)

FUND_SECTIONS = ["立项依据与研究意义", "研究内容", "研究方案与技术路线"]


def _lang_instruction(language: str) -> str:
    """返回语言指令字符串。"""
    return "请用中文撰写。" if language == "zh" else "Please write in English."


def _build_style_instruction(style_guide: str) -> str:
    """将风格指南格式化为 Prompt 指令段落，为空时返回空字符串。"""
    if not style_guide.strip():
        return ""
    return f"\n用户行文风格指南（请严格遵循）：\n{style_guide}\n"


async def labor_node(state: PepperState) -> dict:
    """
    Labor Agent 节点函数。

    Args:
        state: 当前工作流状态

    Returns:
        dict: fund 模式返回 grant_sections + mermaid_code；
              toc 模式返回更新后的 completed_chapters；
              两种模式均返回合并后的 generated_figures
    """
    llm = get_llm(temperature=0.2)
    task_type = state.get("task_type", "fund_writing")
    idea = state.get("research_idea", "")
    language = state.get("language", "zh")
    style_instruction = _build_style_instruction(state.get("user_style_guide", ""))
    lang_instruction = _lang_instruction(language)

    # 用于累积本次调用新生成的配图
    new_figures: dict[str, str] = {}

    async def _maybe_generate_figure(section_name: str, content: str):
        """若章节触发关键词，生成 Graphviz PNG 并记录路径。"""
        if not should_generate_figure(section_name):
            return
        logger.info(f"[Labor] 为章节「{section_name}」生成配图...")
        dot_code = generate_dot_code(llm, section_name, content, language)
        safe_name = section_name.replace(" ", "_").replace("/", "_")[:40]
        png_path = render_dot_to_png(dot_code, safe_name)
        if png_path:
            new_figures[section_name] = png_path

    if task_type == "toc_writing":
        chapter = state.get("current_chapter", "")
        chunks = state.get("retrieved_chunks", [])
        retrieved_context = "\n\n---\n\n".join(chunks) if chunks else "（无检索结果，请基于领域知识撰写）"

        logger.info(f"[Labor] TOC 模式，撰写章节：{chapter}")
        response = await llm.ainvoke([
            SystemMessage(content=LABOR_SYSTEM),
            HumanMessage(content=WRITE_CHAPTER_PROMPT.format(
                chapter_title=chapter,
                research_idea=idea,
                retrieved_context=retrieved_context[:4000],
                style_instruction=style_instruction,
                language_instruction=lang_instruction,
            )),
        ])
        content = response.content
        await _maybe_generate_figure(chapter, content)

        completed = dict(state.get("completed_chapters", {}))
        completed[chapter] = content
        logger.info(f"[Labor] 章节「{chapter}」撰写完成，已完成 {len(completed)} 章")

        figures = dict(state.get("generated_figures", {})) | new_figures
        return {"completed_chapters": completed, "generated_figures": figures}

    else:
        # fund_writing 模式
        outline = state.get("outline", "")
        literature_summary = state.get("literature_summary", "")
        key_questions = state.get("key_questions", [])
        key_questions_str = "\n".join(f"- {q}" for q in key_questions)

        grant_sections = {}
        for section in FUND_SECTIONS:
            logger.info(f"[Labor] 撰写基金章节：{section}")
            response = await llm.ainvoke([
                SystemMessage(content=LABOR_SYSTEM),
                HumanMessage(content=WRITE_SECTION_PROMPT.format(
                    section_name=section,
                    research_idea=idea,
                    outline=outline,
                    literature_summary=literature_summary[:3000],
                    key_questions=key_questions_str,
                    style_instruction=style_instruction,
                    language_instruction=lang_instruction,
                )),
            ])
            content = response.content
            grant_sections[section] = content
            await _maybe_generate_figure(section, content)

        logger.info("[Labor] 生成技术路线图 Mermaid 代码")
        mermaid_response = await llm.ainvoke([
            SystemMessage(content=LABOR_SYSTEM),
            HumanMessage(content=WRITE_MERMAID_PROMPT.format(
                research_idea=idea,
                research_content=grant_sections.get("研究内容", ""),
                key_questions=key_questions_str,
                language_instruction=lang_instruction,
            )),
        ])

        figures = dict(state.get("generated_figures", {})) | new_figures
        logger.info(f"[Labor] 基金模式完成，{len(grant_sections)} 章节，{len(new_figures)} 张配图")
        return {
            "grant_sections": grant_sections,
            "mermaid_code": mermaid_response.content,
            "generated_figures": figures,
        }
