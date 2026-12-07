from agent_runtime.llm.base import BaseLLM


def create_llm(provider: str = "openai", model: str | None = None) -> BaseLLM:
    if provider == "openai":
        from agent_runtime.llm.openai import OpenAIProvider

        return OpenAIProvider(model=model) if model else OpenAIProvider()

    raise ValueError(f"Unsupported LLM provider: {provider}")