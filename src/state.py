"""
全局 State 定义
LangGraph 工作流中各节点共享的状态结构。
使用 Annotated + operator.add 实现列表字段的累积追加语义。
"""
from typing import Annotated, Literal
import operator
from langgraph.graph import MessagesState



class PepperState(MessagesState):
    """
    工作流全局状态。

    基金撰写模式 (fund_writing) 字段：
    - research_idea: 用户输入的原始研究想法
    - keywords: Orchestrator 扩展出的检索关键词列表
    - outline: Orchestrator 规划的基金大纲（Markdown 格式）
    - retrieved_chunks: Research Agent 检索到的文本片段（累积追加）
    - literature_summary: Research Agent 输出的文献综述提纲
    - key_questions: Research Agent 发掘的关键科学问题列表
    - grant_sections: Labor Agent 撰写的各正文段落（key 为章节名）
    - mermaid_code: Labor Agent 生成的技术路线图 Mermaid.js 代码

    TOC 撰写模式 (toc_writing) 新增字段：
    - task_type: 任务类型，"fund_writing" 或 "toc_writing"
    - user_toc: 用户提供的目录大纲（章节标题列表）
    - current_chapter: 当前正在撰写的章节标题
    - completed_chapters: 已完成的章节内容（key 为章节标题）

    公共新增字段：
    - user_style_guide: 从历史文档中提取的行文风格指南（所有模式均注入）
    """
    # 任务类型
    task_type: Literal["fund_writing", "toc_writing"] = "fund_writing"

    # 基金撰写模式
    research_idea: str = ""
    keywords: list[str] = []
    outline: str = ""
    retrieved_chunks: Annotated[list[str], operator.add] = []
    literature_summary: str = ""
    key_questions: list[str] = []
    grant_sections: dict[str, str] = {}
    mermaid_code: str = ""

    # TOC 撰写模式
    user_toc: list[str] = []
    current_chapter: str = ""
    completed_chapters: dict[str, str] = {}

    # 风格指南（两种模式共用）
    user_style_guide: str = ""

    # 多语言支持
    language: Literal["zh", "en"] = "zh"

    # 生成的配图（section/chapter名 → PNG绝对路径）
    generated_figures: dict[str, str] = {}
