"""
PDF 解析工具（基于 PyMuPDF）
将 PDF 文件解析为带元数据的 LangChain Document 列表，
重点保留段落结构，对公式块做标记处理。
"""
from pathlib import Path
import fitz  # PyMuPDF
from langchain_core.documents import Document


def load_pdf(pdf_path: str | Path) -> list[Document]:
    """
    解析单个 PDF 文件，返回 Document 列表（每页一个 Document）。

    Args:
        pdf_path: PDF 文件路径

    Returns:
        list[Document]: 每个 Document 包含页面文本和元数据
                        metadata 包含 source（文件名）、page（页码）
    """
    pdf_path = Path(pdf_path)
    docs = []
    with fitz.open(str(pdf_path)) as pdf:
        for page_num, page in enumerate(pdf):
            # 提取文本块，保留段落结构
            blocks = page.get_text("blocks")  # [(x0,y0,x1,y1,text,block_no,block_type)]
            text_parts = []
            for block in blocks:
                block_text = block[4].strip()
                if not block_text:
                    continue
                # block_type=1 为图片块，跳过
                if block[6] == 1:
                    continue
                text_parts.append(block_text)

            page_text = "\n".join(text_parts)
            if page_text.strip():
                docs.append(Document(
                    page_content=page_text,
                    metadata={"source": pdf_path.name, "page": page_num + 1},
                ))
    return docs


def load_pdfs_from_dir(pdf_dir: str | Path) -> list[Document]:
    """
    批量解析目录下所有 PDF 文件。

    Args:
        pdf_dir: 包含 PDF 文件的目录路径

    Returns:
        list[Document]: 所有 PDF 的 Document 列表
    """
    pdf_dir = Path(pdf_dir)
    all_docs = []
    for pdf_file in sorted(pdf_dir.glob("*.pdf")):
        all_docs.extend(load_pdf(pdf_file))
    return all_docs
