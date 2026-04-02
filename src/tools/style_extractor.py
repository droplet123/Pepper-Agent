"""
风格提取工具 (Style Extractor)
读取 data/style_docs/ 下的 .docx 和 .txt 文件，
调用 LLM 提取用户的行文风格指南，并缓存到本地避免重复消耗 Token。

缓存策略：
  - 缓存文件：data/style_docs/.style_cache.txt
  - 失效条件：style_docs/ 目录下任意文档的修改时间晚于缓存文件的修改时间
"""
import logging
from pathlib import Path

from langchain_core.messages import SystemMessage, HumanMessage

logger = logging.getLogger(__name__)

CACHE_FILE = Path(__file__).parent.parent.parent / "data" / "style_docs" / ".style_cache.txt"
STYLE_DOCS_DIR = Path(__file__).parent.parent.parent / "data" / "style_docs"

STYLE_EXTRACT_PROMPT = """请仔细阅读以下用户的历史文档，总结其行文风格，生成一份简洁的"风格指南"。

历史文档内容：
{documents}

请从以下维度进行总结（每条不超过2句话）：
1. **语气与态度**：正式/客观/严谨程度，是否使用第一人称
2. **句式偏好**：长句/短句倾向，是否常用排比、递进等结构
3. **专业术语**：领域专有名词的使用习惯和密度
4. **逻辑推导**：论证方式（演绎/归纳），是否习惯先结论后论据
5. **段落结构**：段落开头方式，过渡句的使用习惯

输出格式为纯文本风格指南，供后续撰写时直接引用。"""


def _read_docx(path: Path) -> str:
    """读取 .docx 文件的纯文本内容。"""
    from docx import Document
    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def _read_txt(path: Path) -> str:
    """读取 .txt 文件内容，自动检测编码。"""
    for encoding in ("utf-8", "gbk", "utf-16"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(errors="ignore")


def _is_cache_valid() -> bool:
    """
    判断缓存是否有效。
    缓存有效条件：缓存文件存在，且比所有风格文档都新。
    """
    if not CACHE_FILE.exists():
        return False
    cache_mtime = CACHE_FILE.stat().st_mtime
    doc_files = list(STYLE_DOCS_DIR.glob("*.docx")) + list(STYLE_DOCS_DIR.glob("*.txt"))
    # 过滤掉缓存文件本身（若扩展名为 .txt）
    doc_files = [f for f in doc_files if f.name != CACHE_FILE.name]
    if not doc_files:
        return False
    return all(cache_mtime > f.stat().st_mtime for f in doc_files)


def extract_style_guide(llm=None) -> str:
    """
    提取用户行文风格指南。

    优先读取本地缓存；若缓存失效或不存在，则调用 LLM 重新提取并更新缓存。

    Args:
        llm: LangChain LLM 实例，为 None 时自动使用默认 DashScope

    Returns:
        str: 风格指南文本；若 style_docs/ 为空则返回空字符串
    """
    # 读取缓存
    if _is_cache_valid():
        logger.info("[StyleExtractor] 使用缓存风格指南")
        return CACHE_FILE.read_text(encoding="utf-8")

    # 收集文档内容
    doc_files = list(STYLE_DOCS_DIR.glob("*.docx")) + list(STYLE_DOCS_DIR.glob("*.txt"))
    doc_files = [f for f in doc_files if f.name != CACHE_FILE.name]

    if not doc_files:
        logger.info("[StyleExtractor] style_docs/ 为空，跳过风格提取")
        return ""

    logger.info(f"[StyleExtractor] 读取 {len(doc_files)} 个风格文档，调用 LLM 提取...")
    texts = []
    for f in doc_files:
        content = _read_docx(f) if f.suffix == ".docx" else _read_txt(f)
        # 每个文档截取前 2000 字，避免超出上下文
        texts.append(f"【文档：{f.name}】\n{content[:2000]}")

    combined = "\n\n".join(texts)

    if llm is None:
        from src.agents.llm_factory import get_llm
        llm = get_llm()

    response = llm.invoke([
        SystemMessage(content="你是一位专业的写作风格分析师。"),
        HumanMessage(content=STYLE_EXTRACT_PROMPT.format(documents=combined)),
    ])
    style_guide = response.content

    # 写入缓存
    CACHE_FILE.write_text(style_guide, encoding="utf-8")
    logger.info("[StyleExtractor] 风格指南已缓存")
    return style_guide
