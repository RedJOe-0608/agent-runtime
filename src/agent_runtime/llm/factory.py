def create_llm(provider: str):
    if provider == 'openai':
        return OpenAIProvider()
    elif provider == 'anthropic':
        return AnthropicProvider()

    raise ValueError(f"Unsupported Provider {provider}")