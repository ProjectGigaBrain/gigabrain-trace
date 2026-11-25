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
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.db.models import Documento, OperacaoVetorial
from app.domain.ports import (
    ContextualizacaoResultado,
    ContextualizerPort,
    DocumentParserPort,
    EmbeddingPort,
    MemoryPort,
    QueryAnalisada,
    QueryAnalyzerPort,
    RerankerPort,
    VectorPoint,
    VectorStorePort,
)
from app.memoria_rag.schemas import (
    DocumentoBuscaRequest,
    DocumentoRecentesRequest,
    DocumentoUploadRequest,
    MemoriaBuscaRequest,
    MemoriaEscritaRequest,
)

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class OperacaoNaoRegistrada:
    """O que uma escrita de memória devolve quando quem chamou não deu um passo: aconteceu, mas não há linha
    de bookkeeping. (Não é um OperacaoVetorial: um modelo de tabela do SQLModel não existe sem a sessão.)"""

    colecao_qdrant: str
    operacao: str
    resultados: list
    passo_execucao_id: None = None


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


def _resumir_busca(resultados: list[dict]) -> list[dict]:
    """O que o bookkeeping guarda de uma BUSCA: o id do ponto, o score e, pra documento, de que
    documento e versão (`ref`). Nunca o texto: ele já está no Qdrant e, no passo do agente que fez a
    busca, junto com o prompt que o recebeu (ver docs/decisoes/007 e 018). Guardar o texto aqui seria
    uma segunda cópia de dado do projeto, visível a quem só precisa saber *o que foi buscado*."""
    resumo = []
    for r in resultados:
        item = {"point_id": r.get("id"), "score": r.get("score")}
        payload = r.get("payload") or {}
        if payload.get("chave_documento"):
            item["ref"] = f"{payload['chave_documento']}@v{payload.get('versao_documento')}"
        resumo.append(item)
    return resumo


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
    ) -> OperacaoVetorial | OperacaoNaoRegistrada:
        resultados = await self._memory.add(
            dados.mensagens,
            user_id=dados.usuario_externo_id,
            agent_id=str(dados.projeto_agente_id),
        )
        # Numa ESCRITA o bookkeeping guarda o que o Mem0 decidiu (ADD/UPDATE/DELETE e o fato extraído):
        # é a única trilha de uma extração feita por LLM, que não é determinística.
        if dados.passo_execucao_id is None:
            return OperacaoNaoRegistrada("memoria_agente", "escrita", resultados)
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
        if dados.passo_execucao_id is not None:
            await self._registrar_operacao(
                session,
                passo_execucao_id=dados.passo_execucao_id,
                colecao="memoria_agente",
                operacao="leitura",
                resultados=_resumir_busca(resultados),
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

        anterior = await self._ultima_versao(session, dados.projeto_id, dados.chave)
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
        if dados.contextualizar:
            contextualizacao = await self._contextualizer.contextualizar_chunks(
                parseado.texto_completo, [c.texto for c in parseado.chunks]
            )
        else:
            contextualizacao = ContextualizacaoResultado(
                contextos=["" for _ in parseado.chunks], metadados={}
            )
        metadados_finais = {**contextualizacao.metadados, **(dados.metadados or {})}
        metadados_payload = _achatar_metadados(metadados_finais)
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
                    "criado_em": _now().isoformat(),
                    **metadados_payload,
                },
            )
            for vetor, chunk in zip(vetores, parseado.chunks)
        ]
        await self._vectorstore.upsert(self._docs_collection, pontos)

        documento.status = "indexado"
        documento.colecao_qdrant = self._docs_collection
        documento.qtd_chunks = len(pontos)
        documento.metadados = metadados_finais or None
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
        if dados.tipo:
            filtro_base["tipo_documento"] = dados.tipo

        if dados.filtros_metadados is not None:
            # Quem chama já decidiu o filtro (ex: o tema de um especialista):
            # não gasta uma chamada de LLM pra redescobri-lo. Filtro exato,
            # sem o ramo de cobertura da fusão — a exatidão é o ponto.
            analisada = QueryAnalisada(busca_semantica=dados.query, filtros={})
            filtro_meta = {f"meta_{k}": v for k, v in dados.filtros_metadados.items()}
            fundir_sem_filtro = False
        else:
            # Self-query (ver docs/decisoes/013): separa a pergunta em busca
            # semântica + filtro estruturado sobre os metadados genéricos
            # vistos nos documentos deste projeto. Descoberto em runtime — se
            # nenhum documento tem metadados ainda, `analisar_query` devolve
            # filtro vazio e a query original, equivalente a não ter self-query.
            metadados_disponiveis = await self._metadados_disponiveis(session, dados.projeto_id)
            analisada = await self._query_analyzer.analisar_query(dados.query, metadados_disponiveis)
            filtro_meta = {f"meta_{k}": v for k, v in analisada.filtros.items()}
            fundir_sem_filtro = True

        janela_pre_rerank = min(max(dados.limite * 3, 20), 30)
        vetor = (await self._embedder.embed([analisada.busca_semantica]))[0]

        if filtro_meta and fundir_sem_filtro:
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
                filtro={**filtro_base, **filtro_meta},
                query_texto=analisada.busca_semantica,
                limit=janela_pre_rerank,
            )

        # Busca híbrida traz um conjunto maior que o pedido (`dados.limite`);
        # o reranker (cross-encoder, lê query+chunk juntos) reordena esse
        # conjunto por relevância de verdade e só então corta pro `limite`
        # final — ver docs/decisoes/012.
        resultados = await self._reranker.rerank(dados.query, candidatos, top_k=dados.limite)
        if dados.score_minimo is not None:
            # O corte só faz sentido sobre o score do reranker. Se ele falhou, o score que sobra é o da
            # fusão (~0,03) e não diz se o trecho é relevante: quem pediu um corte prefere não receber
            # nada a receber ruído (num projeto com poucos registros, toda busca traria todos eles).
            resultados = [r for r in resultados if r.get("reranked") and r["score"] >= dados.score_minimo]
        if dados.passo_execucao_id is not None:
            await self._registrar_operacao(
                session,
                passo_execucao_id=dados.passo_execucao_id,
                colecao=self._docs_collection,
                operacao="leitura",
                resultados=_resumir_busca(resultados),
            )
        return resultados

    async def documentos_recentes(self, dados: DocumentoRecentesRequest) -> list[dict]:
        """Registros mais novos do projeto, sem busca por similaridade.

        Um registro pode ter vários trechos (chunks): junta os do mesmo
        documento, em ordem, e ordena os documentos do mais novo pro mais
        antigo. Ordena em Python sobre `criado_em` (ISO 8601 em UTC, ordena
        como texto) — o volume de um projeto é pequeno, e evita exigir um
        índice numérico no Qdrant só pra isso.
        """
        filtro = {"projeto_id": str(dados.projeto_id)}
        if dados.tipo:
            filtro["tipo_documento"] = dados.tipo
        filtro.update({f"meta_{k}": v for k, v in (dados.filtros_metadados or {}).items()})
        pontos = await self._vectorstore.listar(self._docs_collection, filtro=filtro, limit=500)

        por_documento: dict[str, list[dict]] = {}
        for ponto in pontos:
            por_documento.setdefault(ponto["payload"]["documento_id"], []).append(ponto["payload"])

        documentos = []
        for trechos in por_documento.values():
            trechos.sort(key=lambda t: t.get("indice_chunk", 0))
            primeiro = trechos[0]
            documentos.append(
                {
                    "documento_id": primeiro["documento_id"],
                    "chave": primeiro.get("chave_documento"),
                    "versao": primeiro.get("versao_documento"),
                    "tipo": primeiro.get("tipo_documento"),
                    "criado_em": primeiro.get("criado_em"),
                    "metadados": {
                        k.removeprefix("meta_"): v for k, v in primeiro.items() if k.startswith("meta_")
                    },
                    "texto": "\n\n".join(t["texto"] for t in trechos),
                }
            )
        documentos.sort(key=lambda d: d["criado_em"] or "", reverse=True)
        return documentos[: dados.limite]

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

    async def _ultima_versao(
        self, session: AsyncSession, projeto_id, chave: str
    ) -> Documento | None:
        stmt = (
            select(Documento)
            .where(Documento.projeto_id == projeto_id, Documento.chave == chave)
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
