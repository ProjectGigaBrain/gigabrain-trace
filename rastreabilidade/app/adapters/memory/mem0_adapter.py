"""Implementação de MemoryPort usando Mem0 (self-hosted, Apache-2.0).

O isolamento por projeto NÃO é decidido pelo Mem0 — é determinístico, calculado
por quem chama este adapter (o `memoria_rag/service.py`), que já deve passar um
`agent_id` aninhado por projeto (ex: `projeto_agente_id`, não o `agente_id` cru),
seguindo a prática recomendada do próprio Mem0 pra multi-tenant. Ver
docs/decisoes/ pra o raciocínio completo.

NOTE: o SDK do Mem0 (`from mem0 import Memory`) é síncrono — usamos
`asyncio.to_thread` pra não bloquear o event loop do FastAPI. Confira o schema
exato de config na versão instalada (docs.mem0.ai/open-source/configuration)
antes de rodar pela primeira vez; a lib evolui rápido.
"""

import asyncio
import inspect

from mem0 import Memory

from app.config import Settings


def _palavra_do_limite(busca) -> str:
    """Como a `search` desta versão do Mem0 chama o número máximo de resultados.

    Na 2.x é `top_k`; antes era `limit`. O erro de usar o nome errado não aparece: a 2.x aceita `**kwargs` e
    engole o `limit`, então a busca devolveria até 20 resultados (o padrão) em vez dos poucos pedidos.
    """
    return "top_k" if "top_k" in inspect.signature(busca).parameters else "limit"


class Mem0Adapter:
    def __init__(self, settings: Settings) -> None:
        llm_provider, llm_key, llm_model = self._pick_llm(settings)
        self._memory = Memory.from_config(
            {
                "vector_store": {
                    "provider": "qdrant",
                    "config": {
                        "url": settings.qdrant_url,
                        "api_key": settings.qdrant_api_key,
                        "collection_name": settings.mem0_collection,
                        "embedding_model_dims": settings.mem0_embedding_model_dims,
                    },
                },
                "llm": {
                    "provider": llm_provider,
                    "config": {"api_key": llm_key, "model": llm_model},
                },
            }
        )
        self._limite = _palavra_do_limite(self._memory.search)

    @staticmethod
    def _pick_llm(settings: Settings) -> tuple[str, str, str]:
        if settings.anthropic_api_key:
            return "anthropic", settings.anthropic_api_key, settings.mem0_llm_model_anthropic
        if settings.openai_api_key:
            return "openai", settings.openai_api_key, settings.mem0_llm_model_openai
        raise RuntimeError(
            "Configure ANTHROPIC_API_KEY ou OPENAI_API_KEY no .env — o Mem0 precisa de um LLM."
        )

    async def add(self, messages: list[dict], *, user_id: str, agent_id: str) -> list[dict]:
        result = await asyncio.to_thread(
            self._memory.add, messages, user_id=user_id, agent_id=agent_id
        )
        return result.get("results", result) if isinstance(result, dict) else result

    async def search(
        self, query: str, *, user_id: str, agent_id: str, limit: int = 5
    ) -> list[dict]:
        # NOTE: diferente de add(), esta versão do Mem0 rejeita user_id/agent_id
        # como kwarg direto em search() — exige filters={...}. Isso já mudou de
        # versão pra versão da lib; se atualizar o mem0ai, confira de novo.
        result = await asyncio.to_thread(
            self._memory.search,
            query,
            filters={"user_id": user_id, "agent_id": agent_id},
            **{self._limite: limit},
        )
        return result.get("results", result) if isinstance(result, dict) else result
