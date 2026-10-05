"""Composition root.

Este é o ÚNICO arquivo que decide quais implementações concretas (Mem0,
Qdrant, Docling, OpenAI, Jina) entram atrás de cada porta. Trocar uma peça —
por exemplo, Qdrant por pgvector — significa escrever um novo adapter que
implemente `VectorStorePort` e mudar só o import/instanciação aqui embaixo.
Nenhum outro arquivo do projeto precisa saber que a troca aconteceu.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import SQLModel

from app.adapters.contextualizacao.openai_contextualizer_adapter import (
    OpenAIContextualizerAdapter,
)
from app.adapters.embedding.openai_adapter import OpenAIEmbeddingAdapter
from app.adapters.memory.mem0_adapter import Mem0Adapter
from app.adapters.parsing.dispatching_adapter import DispatchingParserAdapter
from app.adapters.parsing.simple_text_adapter import SimpleTextAdapter
from app.adapters.reranking.jina_reranker_adapter import JinaRerankerAdapter
from app.adapters.selfquery.openai_selfquery_adapter import OpenAISelfQueryAdapter
from app.adapters.vectorstore.qdrant_adapter import QdrantAdapter


def _construir_docling():
    # import de verdade fica aqui dentro, não no topo do arquivo — o
    # `import docling` sozinho já paga boa parte do custo de memória
    # (registro de preset acontece no import, não só na construção do
    # DocumentConverter). Só executa na primeira vez que um pdf/docx chegar.
    from app.adapters.parsing.docling_adapter import DoclingAdapter

    return DoclingAdapter()
from app.catalogo.router import router as catalogo_router
from app.config import get_settings
from app.db.session import get_engine
from app.memoria_rag.router import documentos_router, router as memoria_router
from app.memoria_rag.service import MemoriaRagService
from app.rastreabilidade.router import passos_router, router as rastreabilidade_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # --- composição: aqui, e só aqui, as portas ganham implementação real ---
    memory = Mem0Adapter(settings)
    vectorstore = QdrantAdapter(settings)
    # Docling só é construído (e só então carrega o pipeline pesado) na
    # primeira vez que chegar um pdf/docx de verdade — ver docs/decisoes/010.
    parser = DispatchingParserAdapter(leve=SimpleTextAdapter(), rico_factory=_construir_docling)
    embedder = OpenAIEmbeddingAdapter(settings)
    contextualizer = OpenAIContextualizerAdapter(settings)
    reranker = JinaRerankerAdapter(settings)
    query_analyzer = OpenAISelfQueryAdapter(settings)

    app.state.memoria_rag_service = MemoriaRagService(
        memory=memory,
        vectorstore=vectorstore,
        parser=parser,
        embedder=embedder,
        contextualizer=contextualizer,
        reranker=reranker,
        query_analyzer=query_analyzer,
        docs_collection=settings.qdrant_docs_collection,
    )

    await vectorstore.ensure_collection(
        settings.qdrant_docs_collection, vector_size=1536  # text-embedding-3-small
    )

    if settings.app_env == "development":
        # Conveniência só de dev — em qualquer outro ambiente o schema é
        # gerenciado por Alembic (`alembic upgrade head`), nunca por isto.
        async with get_engine().begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    yield


app = FastAPI(
    title="Plataforma de Agentes — Rastreabilidade + Memória/RAG",
    description=(
        "Serviço de Rastreabilidade (Postgres) + Serviço de Memória/RAG (Mem0 + Qdrant). "
        "Nenhum consumidor externo acessa banco ou vetor diretamente."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# CORS aberto: este é um protótipo acadêmico, consumido só por um cliente
# de teste local (ver docs/decisoes/) — reavaliar antes de qualquer uso real.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(rastreabilidade_router)
app.include_router(passos_router)
app.include_router(memoria_router)
app.include_router(documentos_router)
app.include_router(catalogo_router)


@app.get("/saude", tags=["infra"])
async def saude() -> dict:
    return {"status": "ok"}
