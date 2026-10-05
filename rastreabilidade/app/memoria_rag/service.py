"""Lógica do Serviço de Memória/RAG.

Só conhece as portas (MemoryPort, VectorStorePort, DocumentParserPort,
EmbeddingPort) — nunca importa mem0ai/qdrant_client/docling diretamente.
Quem injeta as implementações concretas é o composition root (app/main.py).

Duas coleções do Qdrant, tratadas de forma bem diferente aqui:
- memoria_agente: nunca tocada direto — só via MemoryPort (Mem0 decide tudo)
- base_conhecimento: tocada direto via VectorStorePort (nosso chunking)
"""

import asyncio
import base64
import logging
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db.models import Documento, OperacaoVetorial
from app.domain.ports import (
    ContextualizerPort,
    DocumentParserPort,
    EmbeddingPort,
    MemoryPort,
    QueryAnalyzerPort,
    RerankerPort,
    VectorPoint,
    VectorStorePort,
)
from app.memoria_rag.schemas import (
    DocumentoBuscaRequest,
    DocumentoUploadRequest,
    MemoriaBuscaRequest,
    MemoriaEscritaRequest,
)

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# Prefixo evita colisão dos metadados genéricos (schema livre, decidido pelo
# LLM por documento) com os campos fixos do payload (documento_id, texto,
# ...). Só valores simples/lista de simples viram filtro — dict aninhado não
# é filtrável por FieldCondition do Qdrant sem achatar mais um nível, e o
# self-query (ver QueryAnalyzerPort) não teria como descrever isso pro LLM
# de forma genérica, então é descartado com aviso.
def _achatar_metadados(metadados: dict) -> dict:
    payload = {}
    for chave, valor in metadados.items():
        if isinstance(valor, dict):
            logger.warning("Metadado '%s' é um dict aninhado — ignorado (não filtrável)", chave)
            continue
        payload[f"meta_{chave}"] = valor
    return payload


def _fundir_por_rrf(ramos: list[list[dict]], *, limit: int) -> list[dict]:
    """RRF por posição entre os ramos (mesma técnica/constante k=60 do
    QdrantAdapter._search_hibrido, ver docs/decisoes/011) — aqui funde o
    ramo com filtro de self-query e o ramo sem filtro (ver docs/decisoes/014),
    não vetor+palavra-chave. Um ponto que aparece nos dois ramos (o caso
    comum: filtro correto) soma pontuação dos dois e sobe; um que só existe
    no ramo sem filtro (o filtro excluiu ele por engano) ainda entra, só que
    mais pra trás — nunca some da busca por causa só do self-query.
    """
    k = 60
    pontuacoes: dict[str, float] = {}
    itens: dict[str, dict] = {}
    for ramo in ramos:
        for posicao, item in enumerate(ramo):
            pontuacoes[item["id"]] = pontuacoes.get(item["id"], 0.0) + 1.0 / (k + posicao + 1)
            itens[item["id"]] = item
    melhores = sorted(pontuacoes.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [itens[pid] for pid, _ in melhores]


class MemoriaRagService:
    def __init__(
        self,
        memory: MemoryPort,
        vectorstore: VectorStorePort,
        parser: DocumentParserPort,
        embedder: EmbeddingPort,
        contextualizer: ContextualizerPort,
        reranker: RerankerPort,
        query_analyzer: QueryAnalyzerPort,
        docs_collection: str,
    ) -> None:
        self._memory = memory
        self._vectorstore = vectorstore
        self._parser = parser
        self._embedder = embedder
        self._contextualizer = contextualizer
        self._reranker = reranker
        self._query_analyzer = query_analyzer
        self._docs_collection = docs_collection

    # ------------------------------------------------------------------
    # Memória pessoal (Mem0) — escrita é automática/assíncrona (orquestrador
    # chama, nunca o LLM); busca é síncrona (exposta como tool ao LLM).
    # ------------------------------------------------------------------
    async def escrever_memoria(
        self, session: AsyncSession, dados: MemoriaEscritaRequest
    ) -> OperacaoVetorial:
        resultados = await self._memory.add(
            dados.mensagens,
            user_id=dados.usuario_externo_id,
            agent_id=str(dados.projeto_agente_id),
        )
        return await self._registrar_operacao(
            session,
            passo_execucao_id=dados.passo_execucao_id,
            colecao="memoria_agente",
            operacao="escrita",
            resultados=resultados,
        )

    async def buscar_memoria(
        self, session: AsyncSession, dados: MemoriaBuscaRequest
    ) -> list[dict]:
        resultados = await self._memory.search(
            dados.query,
            user_id=dados.usuario_externo_id,
            agent_id=str(dados.projeto_agente_id),
            limit=dados.limite,
        )
        await self._registrar_operacao(
            session,
            passo_execucao_id=dados.passo_execucao_id,
            colecao="memoria_agente",
            operacao="leitura",
            resultados=resultados,
        )
        return resultados

    # ------------------------------------------------------------------
    # Documentos / RAG (Qdrant direto, via Docling pro chunking)
    # ------------------------------------------------------------------
    async def enviar_documento(
        self, session: AsyncSession, dados: DocumentoUploadRequest
    ) -> Documento:
        conteudo = base64.b64decode(dados.conteudo_base64)
        parseado = await self._parser.parse_and_chunk(conteudo, formato=dados.formato)

        anterior = await self._ultima_versao(session, dados.chave)
        mesmo_conteudo = anterior is not None and anterior.hash_conteudo == parseado.hash_conteudo
        if mesmo_conteudo and anterior.status == "indexado":
            return anterior  # idempotente de verdade: mesmo conteúdo, já indexado com sucesso

        if mesmo_conteudo:
            # Mesmo conteúdo, mas o upload anterior não terminou — ficou preso
            # em "processando" (ex: chave da OpenAI expirada no meio do
            # processo, contextualizador/embedding falhou). Retoma na mesma
            # linha/versão em vez de criar uma versão nova pro mesmo conteúdo.
            documento = anterior
        else:
            documento = Documento(
                projeto_id=dados.projeto_id,
                chave=dados.chave,
                versao=(anterior.versao + 1) if anterior else 1,
                hash_conteudo=parseado.hash_conteudo,
                nome=dados.nome,
                tipo=dados.tipo,
                formato=dados.formato,
                origem=dados.origem,
                passo_origem_id=dados.passo_origem_id,
                enviado_por=dados.enviado_por,
                status="processando",
            )
            session.add(documento)
            await session.commit()
            await session.refresh(documento)

        # Contextual retrieval (ver docs/decisoes/011) + metadados genéricos
        # pro self-query (ver docs/decisoes/013), na MESMA chamada de LLM —
        # não é uma chamada a mais por documento. Se falhar, `contextos` vem
        # vazio (embedding cai pro chunk puro) e `metadados` vem `{}`.
        contextualizacao = await self._contextualizer.contextualizar_chunks(
            parseado.texto_completo, [c.texto for c in parseado.chunks]
        )
        metadados_payload = _achatar_metadados(contextualizacao.metadados)
        textos_para_embedding = [
            f"{contexto}\n\n{chunk.texto}" if contexto else chunk.texto
            for contexto, chunk in zip(contextualizacao.contextos, parseado.chunks)
        ]
        vetores = await self._embedder.embed(textos_para_embedding)
        pontos = [
            VectorPoint(
                id=str(uuid4()),
                vector=vetor,
                payload={
                    "documento_id": str(documento.id),
                    "projeto_id": str(documento.projeto_id),
                    "chave_documento": documento.chave,
                    "versao_documento": documento.versao,
                    "indice_chunk": chunk.indice,
                    "titulo_secao": chunk.titulo_secao,
                    "texto": chunk.texto,
                    "tipo_documento": documento.tipo,
                    **metadados_payload,
                },
            )
            for vetor, chunk in zip(vetores, parseado.chunks)
        ]
        await self._vectorstore.upsert(self._docs_collection, pontos)

        documento.status = "indexado"
        documento.colecao_qdrant = self._docs_collection
        documento.qtd_chunks = len(pontos)
        documento.metadados = contextualizacao.metadados or None
        documento.processado_em = _now()
        session.add(documento)
        await session.commit()
        await session.refresh(documento)
        return documento

    async def buscar_documentos(
        self, session: AsyncSession, dados: DocumentoBuscaRequest
    ) -> list[dict]:
        filtro_base = {"projeto_id": str(dados.projeto_id)}
        if dados.documento_id:
            filtro_base["documento_id"] = str(dados.documento_id)

        # Self-query (ver docs/decisoes/013): separa a pergunta em busca
        # semântica + filtro estruturado sobre os metadados genéricos vistos
        # nos documentos deste projeto. Descoberto em runtime — se nenhum
        # documento tem metadados ainda, `analisar_query` devolve filtro
        # vazio e a query original, equivalente a não ter self-query.
        metadados_disponiveis = await self._metadados_disponiveis(session, dados.projeto_id)
        analisada = await self._query_analyzer.analisar_query(dados.query, metadados_disponiveis)
        filtro_meta = {f"meta_{k}": v for k, v in analisada.filtros.items()}

        janela_pre_rerank = min(max(dados.limite * 3, 20), 30)
        vetor = (await self._embedder.embed([analisada.busca_semantica]))[0]

        if filtro_meta:
            # Self-query propôs filtro: roda o ramo filtrado (precisão) e o
            # ramo sem filtro (cobertura) em paralelo e funde por RRF — ver
            # docs/decisoes/014. Substitui o fallback só-em-zero-resultado
            # de antes: aquele não pegava o caso real que encontramos (filtro
            # não zera, só exclui silenciosamente um documento relevante por
            # causa de grafia diferente no metadado, ex: maiúscula/minúscula).
            ramo_filtrado, ramo_sem_filtro = await asyncio.gather(
                self._vectorstore.search(
                    self._docs_collection,
                    vetor,
                    filtro={**filtro_base, **filtro_meta},
                    query_texto=analisada.busca_semantica,
                    limit=janela_pre_rerank,
                ),
                self._vectorstore.search(
                    self._docs_collection,
                    vetor,
                    filtro=filtro_base,
                    query_texto=analisada.busca_semantica,
                    limit=janela_pre_rerank,
                ),
            )
            candidatos = _fundir_por_rrf([ramo_filtrado, ramo_sem_filtro], limit=janela_pre_rerank)
        else:
            candidatos = await self._vectorstore.search(
                self._docs_collection,
                vetor,
                filtro=filtro_base,
                query_texto=analisada.busca_semantica,
                limit=janela_pre_rerank,
            )

        # Busca híbrida traz um conjunto maior que o pedido (`dados.limite`);
        # o reranker (cross-encoder, lê query+chunk juntos) reordena esse
        # conjunto por relevância de verdade e só então corta pro `limite`
        # final — ver docs/decisoes/012.
        resultados = await self._reranker.rerank(dados.query, candidatos, top_k=dados.limite)
        await self._registrar_operacao(
            session,
            passo_execucao_id=dados.passo_execucao_id,
            colecao=self._docs_collection,
            operacao="leitura",
            resultados=resultados,
        )
        return resultados

    # ------------------------------------------------------------------
    async def _metadados_disponiveis(
        self, session: AsyncSession, projeto_id
    ) -> dict[str, list[str]]:
        """Descobre em runtime, sem schema fixo, quais chaves de metadado
        existem nos documentos deste projeto e alguns valores de exemplo —
        é isso que o self-query manda pro LLM pra ele saber o que pode
        filtrar (nunca inventa campo que não apareceu aqui).
        """
        stmt = select(Documento.metadados).where(
            Documento.projeto_id == projeto_id, Documento.metadados.is_not(None)
        )
        disponiveis: dict[str, list[str]] = {}
        for metadados in (await session.exec(stmt)).all():
            for chave, valor in (metadados or {}).items():
                valores = valor if isinstance(valor, list) else [valor]
                vistos = disponiveis.setdefault(chave, [])
                for v in valores:
                    if v not in vistos and len(vistos) < 10:
                        vistos.append(v)
        return disponiveis

    async def _ultima_versao(self, session: AsyncSession, chave: str) -> Documento | None:
        stmt = (
            select(Documento)
            .where(Documento.chave == chave)
            .order_by(Documento.versao.desc())
            .limit(1)
        )
        return (await session.exec(stmt)).first()

    async def _registrar_operacao(
        self, session: AsyncSession, *, passo_execucao_id, colecao: str, operacao: str, resultados
    ) -> OperacaoVetorial:
        op = OperacaoVetorial(
            passo_execucao_id=passo_execucao_id,
            colecao_qdrant=colecao,
            operacao=operacao,
            resultados=resultados,
        )
        session.add(op)
        await session.commit()
        await session.refresh(op)
        return op
