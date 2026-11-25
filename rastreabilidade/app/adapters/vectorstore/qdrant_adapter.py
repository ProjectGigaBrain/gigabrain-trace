"""Implementação de VectorStorePort usando o Qdrant direto — usado só pra
`base_conhecimento` (chunks de documento). A coleção `memoria_agente` não
passa por aqui: aquela é gerenciada internamente pelo Mem0.
"""

from qdrant_client import AsyncQdrantClient, models

from app.config import Settings
from app.domain.ports import VectorPoint


class QdrantAdapter:
    def __init__(self, settings: Settings) -> None:
        self._client = AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)

    async def ensure_collection(self, collection: str, vector_size: int) -> None:
        """Idempotente — chamar no startup ou antes do primeiro upsert.
        Índices ficam fora do `if not exists`: criar índice em campo que já
        tem o mesmo índice é no-op no Qdrant, e isso garante que uma coleção
        criada antes de um índice novo existir (ex: `texto`, adicionado
        depois pra busca híbrida — ver docs/decisoes/011) acaba ganhando ele
        no próximo restart, sem precisar recriar a coleção.
        """
        exists = await self._client.collection_exists(collection)
        if not exists:
            await self._client.create_collection(
                collection_name=collection,
                vectors_config=models.VectorParams(size=vector_size, distance=models.Distance.COSINE),
            )

        # projeto_id é filtro obrigatório em toda busca — indexar pra performance
        await self._client.create_payload_index(
            collection_name=collection, field_name="projeto_id", field_schema="keyword"
        )
        await self._client.create_payload_index(
            collection_name=collection, field_name="documento_id", field_schema="keyword"
        )
        # Índice full-text no texto do chunk — usado na busca híbrida
        # (ver search()) pra pegar termos técnicos exatos que a busca
        # puramente vetorial às vezes deixa fora do ranking.
        await self._client.create_payload_index(
            collection_name=collection,
            field_name="texto",
            field_schema=models.TextIndexParams(
                type=models.TextIndexType.TEXT,
                tokenizer=models.TokenizerType.MULTILINGUAL,
                lowercase=True,
            ),
        )

    async def upsert(self, collection: str, points: list[VectorPoint]) -> None:
        await self._client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in points
            ],
        )

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        *,
        filtro: dict,
        query_texto: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        condicoes = [
            models.FieldCondition(key=k, match=models.MatchValue(value=v)) for k, v in filtro.items()
        ]

        if not query_texto:
            resultado = await self._client.query_points(
                collection_name=collection,
                query=query_vector,
                query_filter=models.Filter(must=condicoes),
                limit=limit,
            )
            return [
                {"id": str(p.id), "score": p.score, "payload": p.payload} for p in resultado.points
            ]

        return await self._search_hibrido(
            collection, query_vector, query_texto, condicoes=condicoes, limit=limit
        )

    async def _search_hibrido(
        self, collection: str, query_vector: list[float], query_texto: str, *, condicoes: list, limit: int
    ) -> list[dict]:
        """Combina busca vetorial (semântica) com busca por palavra-chave
        (full-text no campo `texto`) via Reciprocal Rank Fusion — cada ponto
        recebe 1/(k+posição) por ranking em que aparece, somado entre os dois.
        Corrige o caso em que um chunk tem o termo exato buscado mas não é
        semanticamente parecido com a query inteira (ex: uma tabela técnica
        que não menciona o nome do produto). k=60 é a constante convencional
        do paper original de RRF, não foi tunado pra este projeto.
        """
        janela = max(limit * 4, 20)
        k = 60

        densos = await self._client.query_points(
            collection_name=collection,
            query=query_vector,
            query_filter=models.Filter(must=condicoes),
            limit=janela,
        )
        palavras_chave, _ = await self._client.scroll(
            collection_name=collection,
            scroll_filter=models.Filter(
                must=condicoes + [models.FieldCondition(key="texto", match=models.MatchText(text=query_texto))]
            ),
            limit=janela,
            with_payload=True,
        )

        pontuacoes: dict[str, float] = {}
        payloads: dict[str, dict] = {}
        for ranking in (densos.points, palavras_chave):
            for posicao, ponto in enumerate(ranking):
                pid = str(ponto.id)
                pontuacoes[pid] = pontuacoes.get(pid, 0.0) + 1.0 / (k + posicao + 1)
                payloads[pid] = ponto.payload

        melhores = sorted(pontuacoes.items(), key=lambda item: item[1], reverse=True)[:limit]
        return [{"id": pid, "score": score, "payload": payloads[pid]} for pid, score in melhores]

    async def delete(self, collection: str, point_ids: list[str]) -> None:
        await self._client.delete(
            collection_name=collection,
            points_selector=models.PointIdsList(points=point_ids),
        )

    async def listar(self, collection: str, *, filtro: dict, limit: int = 200) -> list[dict]:
        condicoes = [
            models.FieldCondition(key=k, match=models.MatchValue(value=v)) for k, v in filtro.items()
        ]
        pontos, _ = await self._client.scroll(
            collection_name=collection,
            scroll_filter=models.Filter(must=condicoes),
            limit=limit,
            with_payload=True,
        )
        return [{"id": str(p.id), "payload": p.payload} for p in pontos]
