"""
RAG 检索工具
封装为 LangChain Tool，供 Research Agent 在 LangGraph 节点中调用。
"""
from langchain_core.tools import tool
from langchain_community.vectorstores import FAISS

from src.config import get_settings
from src.tools.vector_store import load_vector_store

_store: FAISS | None = None


def get_store() -> FAISS:
    """懒加载向量库单例。"""
    global _store
    if _store is None:
        settings = get_settings()
        _store = load_vector_store(settings.vector_store_dir)
    return _store


@tool
def rag_retrieve(query: str, k: int = 6) -> str:
    """
    在本地向量库中检索与 query 最相关的文献片段。

    Args:
        query: 检索查询字符串（关键词或问题）
        k: 返回的文档片段数量，默认 6

    Returns:
        str: 拼接后的检索结果文本，每条以 [来源:文件名 第N页] 开头
    """
    store = get_store()
    results = store.similarity_search(query, k=k)
    if not results:
        return "未检索到相关文献。"

    parts = []
    for doc in results:
        src = doc.metadata.get("source", "未知")
        page = doc.metadata.get("page", "?")
        parts.append(f"[来源:{src} 第{page}页]\n{doc.page_content}")
    return "\n\n---\n\n".join(parts)
