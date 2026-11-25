"""Implementação de RerankerPort via API de rerank da Jina AI.

Cross-encoder de verdade (lê query+documento juntos, não em separado como
embedding) — é o segundo estágio da busca: a busca híbrida (vetor +
palavra-chave, ver QdrantAdapter) traz um conjunto maior de candidatos, o
reranker reordena por relevância real e corta pro `top_k` pedido.

Escolhida a API hospedada (não um modelo local) de propósito: zero modelo a
mais carregado no container — depois da dor de cabeça com o footprint de
memória do Docling (ver docs/decisoes/010), evitar repetir isso pesou mais
que economizar uma chamada de rede. Ver docs/decisoes/012.
"""

import logging

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

_URL = "https://api.jina.ai/v1/rerank"
_TIMEOUT = 15.0


class JinaRerankerAdapter:
    def __init__(self, settings: Settings) -> None:
        if not settings.jina_api_key:
            raise RuntimeError("JINA_API_KEY é necessária pro reranking (conta grátis em jina.ai).")
        self._api_key = settings.jina_api_key
        self._model = settings.jina_reranker_model
        self._client = httpx.AsyncClient(timeout=_TIMEOUT)

    async def rerank(self, query: str, candidatos: list[dict], *, top_k: int) -> list[dict]:
        if not candidatos:
            return []

        try:
            resposta = await self._client.post(
                _URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self._model,
                    "query": query,
                    "documents": [c["payload"]["texto"] for c in candidatos],
                    "top_n": top_k,
                },
            )
            resposta.raise_for_status()
            resultados = resposta.json()["results"]
        except Exception:
            logger.warning("Falha ao rerankar — devolvendo top_k sem reordenar", exc_info=True)
            return candidatos[:top_k]

        # `reranked`: o score é do cross-encoder. No fallback acima ele não existe, e o score
        # que sobra é o da fusão (RRF), que não é comparável — quem corta por score precisa saber.
        return [
            {**candidatos[r["index"]], "score": r["relevance_score"], "reranked": True}
            for r in resultados
        ]
