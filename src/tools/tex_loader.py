"""
LaTeX 源文件解析工具
读取 .tex 文件，剥离 LaTeX 命令，按 \\section{} 边界切分，
返回带元数据的 LangChain Document 列表，接口与 pdf_loader.py 一致。
"""
import re
from pathlib import Path
from langchain_core.documents import Document


def _strip_latex(text: str) -> str:
    """
    迭代剥离 LaTeX 命令，处理最多 3 层嵌套花括号。

    处理顺序：
    1. 移除 \\begin{env}...\\end{env} 环境块（保留内容）
    2. 迭代 3 轮移除 \\command{...} 形式（保留花括号内文本）
    3. 移除行内公式 $...$ 和块公式 $$...$$
    4. 移除剩余 LaTeX 命令（\\word）和注释（% 开头的行）

    Args:
        text: 原始 LaTeX 文本

    Returns:
        str: 剥离命令后的纯文本
    """
    # 移除块公式 $$...$$
    text = re.sub(r'\$\$.*?\$\$', '[公式]', text, flags=re.DOTALL)
    # 移除行内公式 $...$
    text = re.sub(r'\$[^$\n]+\$', '[公式]', text)
    # 移除 \begin{env}...\end{env}，保留内容（先去掉标签本身）
    text = re.sub(r'\\begin\{[^}]*\}', '', text)
    text = re.sub(r'\\end\{[^}]*\}', '', text)
    # 迭代 3 轮：\\command{内容} → 内容（处理嵌套）
    for _ in range(3):
        text = re.sub(r'\\[a-zA-Z]+\{([^{}]*)\}', r'\1', text)
    # 移除剩余 \\command（无参数）
    text = re.sub(r'\\[a-zA-Z]+\*?', '', text)
    # 移除 % 注释行
    text = re.sub(r'%.*', '', text)
    # 清理多余空行
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def load_tex(tex_path: str | Path) -> list[Document]:
    """
    解析单个 .tex 文件，按 \\section{} 切分，返回 Document 列表。

    Args:
        tex_path: .tex 文件路径

    Returns:
        list[Document]: 每个 Document 对应一个 section，
                        metadata 包含 source（文件名）和 section（标题）
    """
    tex_path = Path(tex_path)
    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            raw = tex_path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raw = tex_path.read_text(errors="ignore")

    # 按 \section 切分（含 \subsection、\subsubsection）
    pattern = re.compile(r'(\\(?:sub)*section\*?\{[^}]*\})', re.MULTILINE)
    parts = pattern.split(raw)

    docs = []
    # parts[0] 是 \section 之前的导言区，跳过
    i = 1
    while i < len(parts) - 1:
        header = parts[i]          # \\section{标题}
        body = parts[i + 1]        # 该 section 的正文
        i += 2

        # 提取标题文本
        title_match = re.search(r'\{([^}]*)\}', header)
        title = title_match.group(1) if title_match else header

        clean_body = _strip_latex(body)
        if clean_body.strip():
            docs.append(Document(
                page_content=clean_body,
                metadata={"source": tex_path.name, "section": title},
            ))

    # 若无 \section，将整个文件作为一个 Document
    if not docs:
        clean = _strip_latex(raw)
        if clean.strip():
            docs.append(Document(
                page_content=clean,
                metadata={"source": tex_path.name, "section": "全文"},
            ))

    return docs


def load_tex_from_dir(tex_dir: str | Path) -> list[Document]:
    """
    批量解析目录下所有 .tex 文件。

    Args:
        tex_dir: 包含 .tex 文件的目录路径

    Returns:
        list[Document]: 所有 .tex 文件的 Document 列表
    """
    tex_dir = Path(tex_dir)
    all_docs = []
    for tex_file in sorted(tex_dir.glob("*.tex")):
        all_docs.extend(load_tex(tex_file))
    return all_docs
