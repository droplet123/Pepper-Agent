"""
LLM 工厂
根据配置返回 DashScope（主）或 DeepSeek（备）的 ChatOpenAI 实例。
两者均兼容 OpenAI 格式接口，统一用 langchain-openai 调用。
"""
from functools import lru_cache
from langchain_openai import ChatOpenAI
from src.config import get_settings


@lru_cache(maxsize=4)
def get_llm(provider: str | None = None, temperature: float = 0.3) -> ChatOpenAI:
    """
    获取 LLM 实例（带缓存）。

    Args:
        provider: "dashscope" | "deepseek" | None（None 时使用配置默认值）
        temperature: 生成温度，默认 0.3（适合学术写作）

    Returns:
        ChatOpenAI: 配置好的 LLM 实例
    """
    settings = get_settings()
    provider = provider or settings.default_llm

    if provider == "deepseek":
        return ChatOpenAI(
            model=settings.deepseek_model,
            api_key=settings.deepseek_api_key,
            base_url="https://api.deepseek.com/v1",
            temperature=temperature,
        )
    else:  # dashscope（默认）
        return ChatOpenAI(
            model=settings.dashscope_model,
            api_key=settings.dashscope_api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            temperature=temperature,
        )
