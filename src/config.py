"""
统一配置模块
使用 pydantic-settings 从 .env 文件加载配置，所有模块通过 get_settings() 获取单例。
"""
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
        frozen=True,
        case_sensitive=False,
    )

    # LLM
    dashscope_api_key: str = ""
    deepseek_api_key: str = ""
    default_llm: str = "dashscope"          # dashscope | deepseek
    dashscope_model: str = "qwen-plus"
    deepseek_model: str = "deepseek-chat"

    # Embedding
    embedding_model: str = "BAAI/bge-m3"

    # 数据路径
    pdf_dir: str = str(PROJECT_ROOT / "data" / "pdfs")
    vector_store_dir: str = str(PROJECT_ROOT / "data" / "vector_store")


def get_settings() -> Settings:
    return Settings()
