"""
Graphviz 配图生成工具
调用 LLM 生成 Graphviz DOT 代码，渲染为 PNG 并保存到 data/figures/。
Graphviz 系统二进制未安装时静默跳过，不中断工作流。
"""
import logging
import re
from pathlib import Path
from langchain_core.messages import SystemMessage, HumanMessage

logger = logging.getLogger(__name__)

# 触发生成配图的章节关键词（中英文）
FIGURE_TRIGGER_KEYWORDS = ("技术路线", "研究方案", "Technical", "Roadmap", "Methodology")

GENERATE_DOT_PROMPT = """Please generate a Graphviz DOT diagram for the following section.

Section title: {section_name}
Section content summary:
{content_summary}
Language: {language_hint}

Requirements:
- Use `digraph` type
- 8-14 nodes, hierarchical layout (rankdir=TB)
- Node shapes: box (tasks), diamond (decisions), ellipse (inputs/outputs)
- Use concise labels (≤6 words per node)
- Show the logical flow from problem → method → result

Return ONLY the raw DOT code (starting with `digraph`), no markdown fences, no explanation."""


def _get_figures_dir() -> Path:
    """返回 data/figures/ 的绝对路径，自动创建目录。"""
    from src.config import get_settings
    figures_dir = Path(get_settings().pdf_dir).parent / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)
    return figures_dir


def should_generate_figure(section_name: str) -> bool:
    """
    判断该章节是否需要生成配图。

    Args:
        section_name: 章节标题

    Returns:
        bool: True 表示需要生成配图
    """
    return any(kw in section_name for kw in FIGURE_TRIGGER_KEYWORDS)


def generate_dot_code(llm, section_name: str, content: str, language: str = "zh") -> str:
    """
    调用 LLM 为指定章节生成 Graphviz DOT 代码。

    Args:
        llm: LangChain LLM 实例
        section_name: 章节标题
        content: 章节正文（用于提炼摘要）
        language: 输出语言，"zh" 或 "en"

    Returns:
        str: Graphviz DOT 代码字符串
    """
    language_hint = "Chinese node labels" if language == "zh" else "English node labels"
    # 截取前 800 字作为摘要，避免超出上下文
    content_summary = content[:800]

    response = llm.invoke([
        SystemMessage(content="You are a technical diagram expert. Output only valid Graphviz DOT code."),
        HumanMessage(content=GENERATE_DOT_PROMPT.format(
            section_name=section_name,
            content_summary=content_summary,
            language_hint=language_hint,
        )),
    ])

    # 清理可能的 markdown 代码块包裹
    dot_code = response.content.strip()
    dot_code = re.sub(r'^```[a-z]*\n?', '', dot_code)
    dot_code = re.sub(r'\n?```$', '', dot_code)
    return dot_code.strip()


def render_dot_to_png(dot_code: str, filename: str) -> str | None:
    """
    将 DOT 代码渲染为 PNG 文件。

    Args:
        dot_code: Graphviz DOT 代码
        filename: 输出文件名（不含扩展名）

    Returns:
        str | None: PNG 文件的绝对路径；Graphviz 未安装或渲染失败时返回 None
    """
    try:
        import graphviz
    except ImportError:
        logger.warning("[FigureGen] graphviz Python 包未安装，跳过配图生成")
        return None

    figures_dir = _get_figures_dir()
    output_path = figures_dir / filename

    try:
        src = graphviz.Source(dot_code, filename=str(output_path), format="png")
        rendered = src.render(cleanup=True)  # 生成 filename.png，删除中间 .gv 文件
        logger.info(f"[FigureGen] 配图已生成：{rendered}")
        return str(rendered)
    except Exception as e:
        # 捕获 ExecutableNotFound 和其他渲染错误
        logger.warning(f"[FigureGen] 配图渲染失败（{filename}）：{e}")
        return None
