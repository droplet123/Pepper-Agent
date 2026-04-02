"""
文档导出工具
支持将工作流输出结果导出为 .docx（Word）或 .tex（LaTeX）格式。
两种格式均支持内嵌/引用 generated_figures 中的 PNG 配图。
"""
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def export_docx(result: dict, ordered_sections: list[str], output_path: str | Path) -> None:
    """
    将工作流结果导出为 Word (.docx) 文件。
    各章节按 ordered_sections 顺序排列，触发关键词章节后内嵌对应 PNG 配图。

    Args:
        result: graph.ainvoke 返回的完整 state dict
        ordered_sections: 章节标题的有序列表（决定输出顺序）
        output_path: 输出 .docx 文件路径
    """
    from docx import Document
    from docx.shared import Inches

    doc = Document()
    task_type = result.get("task_type", "fund_writing")
    idea = result.get("research_idea", "")
    figures = result.get("generated_figures", {})

    # 封面标题
    doc.add_heading(idea, level=0)

    # 根据模式选择章节内容来源
    if task_type == "toc_writing":
        sections_content = result.get("completed_chapters", {})
    else:
        sections_content = result.get("grant_sections", {})

    for section in ordered_sections:
        content = sections_content.get(section, "")
        if not content:
            continue

        doc.add_heading(section, level=1)
        # 按段落分割，保留段落结构
        for para in content.split("\n\n"):
            para = para.strip()
            if para:
                doc.add_paragraph(para)

        # 内嵌配图（若存在）
        png_path = figures.get(section)
        if png_path and Path(png_path).exists():
            doc.add_paragraph()  # 空行
            doc.add_picture(png_path, width=Inches(5.5))
            doc.add_paragraph(f"图：{section}技术路线图").alignment = 1  # 居中
            logger.info(f"[Exporter] 内嵌配图：{section} → {png_path}")

    # fund 模式附加 Mermaid 代码（作为附录文本）
    if task_type == "fund_writing" and result.get("mermaid_code"):
        doc.add_heading("附：技术路线图（Mermaid 代码）", level=1)
        doc.add_paragraph(result["mermaid_code"])

    doc.save(str(output_path))
    logger.info(f"[Exporter] .docx 已保存：{output_path}")


def export_tex(result: dict, ordered_sections: list[str], output_path: str | Path) -> None:
    """
    将工作流结果导出为 LaTeX (.tex) 源文件，包含完整导言区。
    PNG 配图通过 \\includegraphics 引用（相对路径）。

    Args:
        result: graph.ainvoke 返回的完整 state dict
        ordered_sections: 章节标题的有序列表
        output_path: 输出 .tex 文件路径
    """
    output_path = Path(output_path)
    output_dir = output_path.parent
    task_type = result.get("task_type", "fund_writing")
    idea = result.get("research_idea", "")
    language = result.get("language", "zh")
    figures = result.get("generated_figures", {})

    # 根据语言选择文档类和字体包
    if language == "zh":
        preamble = r"""\documentclass[12pt, a4paper]{article}
\usepackage{ctex}
\usepackage{graphicx}
\usepackage{geometry}
\usepackage{hyperref}
\geometry{margin=2.5cm}
"""
    else:
        preamble = r"""\documentclass[12pt, a4paper]{article}
\usepackage{graphicx}
\usepackage{geometry}
\usepackage{hyperref}
\geometry{margin=2.5cm}
"""

    # 转义 LaTeX 特殊字符（仅处理正文内容）
    def _escape(text: str) -> str:
        replacements = [
            ("\\", r"\textbackslash{}"),
            ("&", r"\&"), ("%", r"\%"), ("$", r"\$"),
            ("#", r"\#"), ("_", r"\_"), ("{", r"\{"), ("}", r"\}"),
            ("~", r"\textasciitilde{}"), ("^", r"\textasciicircum{}"),
        ]
        for old, new in replacements:
            text = text.replace(old, new)
        return text

    if task_type == "toc_writing":
        sections_content = result.get("completed_chapters", {})
    else:
        sections_content = result.get("grant_sections", {})

    lines = [
        preamble,
        f"\\title{{{_escape(idea)}}}",
        "\\date{\\today}",
        "\\begin{document}",
        "\\maketitle",
        "\\tableofcontents",
        "\\newpage",
        "",
    ]

    for section in ordered_sections:
        content = sections_content.get(section, "")
        if not content:
            continue

        lines.append(f"\\section{{{_escape(section)}}}")
        lines.append("")

        for para in content.split("\n\n"):
            para = para.strip()
            if para:
                lines.append(_escape(para))
                lines.append("")

        # 插入配图
        png_path = figures.get(section)
        if png_path and Path(png_path).exists():
            # 转为相对路径，使用正斜杠（LaTeX 兼容）
            rel_path = os.path.relpath(png_path, output_dir).replace("\\", "/")
            lines += [
                "\\begin{figure}[htbp]",
                "\\centering",
                f"\\includegraphics[width=0.85\\textwidth]{{{rel_path}}}",
                f"\\caption{{{_escape(section)}技术路线图}}",
                "\\end{figure}",
                "",
            ]

    # fund 模式附加 Mermaid 代码（verbatim 环境）
    if task_type == "fund_writing" and result.get("mermaid_code"):
        lines += [
            "\\section*{附：技术路线图（Mermaid 代码）}",
            "\\begin{verbatim}",
            result["mermaid_code"],
            "\\end{verbatim}",
            "",
        ]

    lines.append("\\end{document}")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info(f"[Exporter] .tex 已保存：{output_path}")
