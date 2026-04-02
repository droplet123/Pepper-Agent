"""
向量库管理工具（FAISS + 本地 BGE-M3 Embedding）
提供向量库的构建、持久化和加载功能。
"""
from pathlib import Path
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.config import get_settings

_embeddings: HuggingFaceEmbeddings | None = None


def get_embeddings() -> HuggingFaceEmbeddings:
    """
    获取 Embedding 模型单例（懒加载，首次调用时初始化）。

    Returns:
        HuggingFaceEmbeddings: BGE-M3 本地 embedding 模型
    """
    global _embeddings
    if _embeddings is None:
        settings = get_settings()
        _embeddings = HuggingFaceEmbeddings(
            model_name=settings.embedding_model,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


def build_vector_store(docs: list[Document], persist_dir: str | Path) -> FAISS:
    """
    从 Document 列表构建 FAISS 向量库并持久化到磁盘。

    Args:
        docs: 待索引的 Document 列表
        persist_dir: 向量库持久化目录

    Returns:
        FAISS: 构建完成的向量库实例
    """
    persist_dir = Path(persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    splitter = RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=64)
    chunks = splitter.split_documents(docs)

    embeddings = get_embeddings()
    store = FAISS.from_documents(chunks, embeddings)
    store.save_local(str(persist_dir))
    return store


def load_vector_store(persist_dir: str | Path) -> FAISS:
    """
    从磁盘加载已持久化的 FAISS 向量库。

    Args:
        persist_dir: 向量库持久化目录

    Returns:
        FAISS: 加载完成的向量库实例

    Raises:
        FileNotFoundError: 若目录不存在或向量库文件缺失
    """
    persist_dir = Path(persist_dir)
    if not (persist_dir / "index.faiss").exists():
        raise FileNotFoundError(f"向量库不存在：{persist_dir}，请先运行 build 命令。")
    return FAISS.load_local(str(persist_dir), get_embeddings(), allow_dangerous_deserialization=True)
