"""Adapters falsos — implementam as mesmas portas que Mem0Adapter/QdrantAdapter/
DoclingAdapter/OpenAIEmbeddingAdapter, só que em memória. É o ganho prático
imediato de ter as portas: testa a lógica de `memoria_rag/service.py` sem
precisar de Mem0, Qdrant, Docling ou uma chave de API de verdade rodando.
"""

import hashlib

from app.domain.ports import (
    Chunk,
    ContextualizacaoResultado,
    DocumentoParseado,
    QueryAnalisada,
    VectorPoint,
)


class FakeMemoryPort:
    def __init__(self) -> None:
        self.escritas: list[dict] = []

    async def add(self, messages: list[dict], *, user_id: str, agent_id: str) -> list[dict]:
        registro = {"user_id": user_id, "agent_id": agent_id, "messages": messages}
        self.escritas.append(registro)
        return [{"id": f"mem-{len(self.escritas)}", "event": "ADD"}]

    async def search(
        self, query: str, *, user_id: str, agent_id: str, limit: int = 5
    ) -> list[dict]:
        return [{"id": "mem-1", "score": 0.9, "text": f"memória falsa sobre: {query}"}]


def _casa(valor, esperado) -> bool:
    """Igual ao MatchValue do Qdrant: valor em lista casa se a lista contém."""
    return esperado in valor if isinstance(valor, list) else valor == esperado


class FakeVectorStorePort:
    def __init__(self) -> None:
        self.pontos: dict[str, list[VectorPoint]] = {}

    async def ensure_collection(self, collection: str, vector_size: int) -> None:
        self.pontos.setdefault(collection, [])

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        self.pontos.setdefault(collection, []).extend(points)

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        *,
        filtro: dict,
        query_texto: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        candidatos = self.pontos.get(collection, [])
        return [
            {"id": p.id, "score": 0.75, "payload": p.payload}
            for p in candidatos
            if all(_casa(p.payload.get(k), v) for k, v in filtro.items())
        ][:limit]

    async def listar(self, collection: str, *, filtro: dict, limit: int = 200) -> list[dict]:
        return [
            {"id": p.id, "payload": p.payload}
            for p in self.pontos.get(collection, [])
            if all(_casa(p.payload.get(k), v) for k, v in filtro.items())
        ][:limit]

    async def delete(self, collection: str, point_ids: list[str]) -> None:
        self.pontos[collection] = [p for p in self.pontos.get(collection, []) if p.id not in point_ids]


class FakeDocumentParserPort:
    async def parse_and_chunk(
        self, conteudo: bytes, *, formato: str, config: dict | None = None
    ) -> DocumentoParseado:
        texto = conteudo.decode("utf-8", errors="ignore")
        return DocumentoParseado(
            hash_conteudo=hashlib.sha256(texto.encode()).hexdigest(),
            texto_completo=texto,
            chunks=[Chunk(texto=texto, indice=0)],
        )


class FakeEmbeddingPort:
    async def embed(self, textos: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in textos]


class FakeContextualizerPort:
    def __init__(self) -> None:
        self.chamadas = 0

    async def contextualizar_chunks(
        self, texto_completo: str, chunks: list[str]
    ) -> ContextualizacaoResultado:
        self.chamadas += 1
        return ContextualizacaoResultado(contextos=["" for _ in chunks], metadados={})


class FakeRerankerPort:
    """Não reordena — só corta pro top_k, e finge que o cross-encoder rodou (`reranked`)."""

    async def rerank(self, query: str, candidatos: list[dict], *, top_k: int) -> list[dict]:
        return [{**c, "reranked": True} for c in candidatos[:top_k]]


class FakeRerankerQueFalha:
    """Igual o fallback real quando a API do reranker cai: devolve sem reordenar e sem `reranked`."""

    async def rerank(self, query: str, candidatos: list[dict], *, top_k: int) -> list[dict]:
        return candidatos[:top_k]


class FakeQueryAnalyzerPort:
    """Não propõe filtro nenhum — equivalente a self-query desligado."""

    def __init__(self) -> None:
        self.chamadas = 0

    async def analisar_query(
        self, query: str, metadados_disponiveis: dict[str, list[str]]
    ) -> QueryAnalisada:
        self.chamadas += 1
        return QueryAnalisada(busca_semantica=query, filtros={})
