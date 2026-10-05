"""Implementação de EmbeddingPort usando a API de embeddings da OpenAI.

Usado só pra `base_conhecimento` (chunks de documento) — a coleção
`memoria_agente` gera seu próprio embedding internamente, dentro do Mem0.
Precisa de OPENAI_API_KEY no .env mesmo que o LLM principal seja outro
provedor, já que hoje a Anthropic não expõe uma API de embeddings.
"""

from openai import AsyncOpenAI

from app.config import Settings


class OpenAIEmbeddingAdapter:
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY é necessária pra embeddings de documentos, "
                "mesmo usando outro provedor como LLM principal."
            )
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_embedding_model

    async def embed(self, textos: list[str]) -> list[list[float]]:
        resposta = await self._client.embeddings.create(model=self._model, input=textos)
        return [item.embedding for item in resposta.data]
