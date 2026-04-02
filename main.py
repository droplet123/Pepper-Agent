"""
pepper-agent 入口
提供三个命令：
  build  - 解析 data/pdfs/ 下的 PDF 和 data/tex/ 下的 .tex 文件，构建/更新向量库
  run    - 基金撰写模式：输入研究想法，运行完整工作流
  toc    - TOC 撰写模式：输入研究主题 + 目录文件，逐章节撰写

通用选项（run / toc）：
  --lang zh|en          输出语言（默认 zh）
  --format md|docx|tex  导出格式（默认 md）
  -o OUTPUT             输出文件路径
"""
import asyncio
import argparse
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

from src.config import get_settings


def cmd_build():
    """构建向量库：解析 PDF 目录和 .tex 目录，合并索引到 FAISS。"""
    from src.tools.pdf_loader import load_pdfs_from_dir
    from src.tools.tex_loader import load_tex_from_dir
    from src.tools.vector_store import build_vector_store

    settings = get_settings()
    all_docs = []

    # 加载 PDF
    pdf_dir = Path(settings.pdf_dir)
    if any(pdf_dir.glob("*.pdf")):
        print(f"[*] 正在解析 {pdf_dir} 下的 PDF...")
        pdf_docs = load_pdfs_from_dir(pdf_dir)
        all_docs.extend(pdf_docs)
        print(f"    → 解析 {len(pdf_docs)} 个页面")
    else:
        print(f"[!] {pdf_dir} 下没有 PDF 文件，跳过")

    # 加载 .tex 文件（data/tex/ 目录，不存在则跳过）
    tex_dir = Path(settings.pdf_dir).parent / "tex"
    if tex_dir.exists() and any(tex_dir.glob("*.tex")):
        print(f"[*] 正在解析 {tex_dir} 下的 .tex 文件...")
        tex_docs = load_tex_from_dir(tex_dir)
        all_docs.extend(tex_docs)
        print(f"    → 解析 {len(tex_docs)} 个 section")
    elif tex_dir.exists():
        print(f"[!] {tex_dir} 下没有 .tex 文件，跳过")

    if not all_docs:
        print("[!] 没有可索引的文档，请先放入 PDF 或 .tex 文件。")
        return

    print(f"[*] 共 {len(all_docs)} 个文档片段，正在构建向量库（首次加载 BGE-M3 较慢）...")
    build_vector_store(all_docs, settings.vector_store_dir)
    print(f"[✓] 向量库已保存至 {settings.vector_store_dir}")


def _dispatch_output(result: dict, ordered_sections: list[str], fmt: str, output_file: str | None):
    """
    根据 fmt 将结果分发到对应的输出函数。

    Args:
        result: graph.ainvoke 返回的 state dict
        ordered_sections: 章节标题有序列表
        fmt: 输出格式，"md" | "docx" | "tex"
        output_file: 输出文件路径（None 时打印到终端，仅 md 模式有效）
    """
    if fmt == "docx":
        from src.tools.exporter import export_docx
        out = output_file or "output.docx"
        export_docx(result, ordered_sections, out)
        print(f"\n[✓] .docx 已保存至 {out}")

    elif fmt == "tex":
        from src.tools.exporter import export_tex
        out = output_file or "output.tex"
        export_tex(result, ordered_sections, out)
        print(f"\n[✓] .tex 已保存至 {out}")

    else:
        # Markdown 输出
        task_type = result.get("task_type", "fund_writing")
        idea = result.get("research_idea", "")
        lines = [f"# {idea}\n"]

        if task_type == "toc_writing":
            completed = result.get("completed_chapters", {})
            for section in ordered_sections:
                content = completed.get(section, "")
                if content:
                    lines.append(f"## {section}\n\n{content}\n")
        else:
            lines += [
                f"## 检索关键词\n{', '.join(result.get('keywords', []))}\n",
                f"## 基金大纲\n{result.get('outline', '')}\n",
                f"## 文献综述提纲\n{result.get('literature_summary', '')}\n",
                "## 关键科学问题\n" + "\n".join(f"- {q}" for q in result.get("key_questions", [])) + "\n",
            ]
            for section, content in result.get("grant_sections", {}).items():
                lines.append(f"## {section}\n{content}\n")
            lines.append(f"## 技术路线图（Mermaid）\n{result.get('mermaid_code', '')}\n")

        # 配图路径汇总
        figures = result.get("generated_figures", {})
        if figures:
            lines.append("## 生成配图\n")
            for sec, path in figures.items():
                lines.append(f"- {sec}：`{path}`")

        output = "\n".join(lines)
        if output_file:
            Path(output_file).write_text(output, encoding="utf-8")
            print(f"\n[✓] 已保存至 {output_file}")
        else:
            print("\n" + "=" * 60)
            print(output)


async def cmd_run(idea: str, lang: str, fmt: str, output_file: str | None):
    """基金撰写模式：运行工作流，生成基金草稿。"""
    from src.graph import graph
    from src.agents.labor import FUND_SECTIONS

    print(f"\n[*] 研究想法：{idea}  语言：{lang}  格式：{fmt}")
    print("[*] 启动工作流（Orchestrator → Research → Labor）...\n")

    result = await graph.ainvoke({
        "task_type": "fund_writing",
        "research_idea": idea,
        "language": lang,
        "messages": [],
    })

    _dispatch_output(result, FUND_SECTIONS, fmt, output_file)


async def cmd_toc(idea: str, toc_file: str, lang: str, fmt: str, output_file: str | None):
    """TOC 撰写模式：按目录逐章节撰写内容。"""
    from src.graph import graph

    toc_path = Path(toc_file)
    if not toc_path.exists():
        print(f"[!] 目录文件不存在：{toc_file}")
        return

    raw_lines = toc_path.read_text(encoding="utf-8").splitlines()
    toc = [
        line.lstrip("#").strip()
        for line in raw_lines
        if line.strip() and not line.strip().startswith("//")
    ]

    if not toc:
        print("[!] 目录文件为空，请检查格式。")
        return

    print(f"\n[*] 文档主题：{idea}  语言：{lang}  格式：{fmt}")
    print(f"[*] 共 {len(toc)} 个章节：{', '.join(toc[:3])}{'...' if len(toc) > 3 else ''}")
    print("[*] 启动 TOC 工作流...\n")

    result = await graph.ainvoke({
        "task_type": "toc_writing",
        "research_idea": idea,
        "user_toc": toc,
        "language": lang,
        "messages": [],
    })

    _dispatch_output(result, toc, fmt, output_file)


def main():
    parser = argparse.ArgumentParser(description="pepper-agent：科研写作辅助工具")
    subparsers = parser.add_subparsers(dest="command")

    # build 命令
    subparsers.add_parser("build", help="解析 PDF/.tex 并构建向量库")

    # 公共参数（run / toc 共用）
    def _add_common_args(p):
        p.add_argument("--lang", choices=["zh", "en"], default="zh", help="输出语言（默认 zh）")
        p.add_argument("--format", dest="fmt", choices=["md", "docx", "tex"], default="md",
                       help="导出格式（默认 md）")
        p.add_argument("-o", "--output", default=None, help="输出文件路径")

    # run 命令（基金模式）
    run_parser = subparsers.add_parser("run", help="基金撰写模式")
    run_parser.add_argument("idea", type=str, help="研究想法（一句话描述）")
    _add_common_args(run_parser)

    # toc 命令（TOC 模式）
    toc_parser = subparsers.add_parser("toc", help="按目录撰写模式")
    toc_parser.add_argument("idea", type=str, help="文档主题（一句话描述）")
    toc_parser.add_argument("toc_file", type=str, help="目录文件路径（每行一个章节标题）")
    _add_common_args(toc_parser)

    args = parser.parse_args()

    if args.command == "build":
        cmd_build()
    elif args.command == "run":
        asyncio.run(cmd_run(args.idea, args.lang, args.fmt, args.output))
    elif args.command == "toc":
        asyncio.run(cmd_toc(args.idea, args.toc_file, args.lang, args.fmt, args.output))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
