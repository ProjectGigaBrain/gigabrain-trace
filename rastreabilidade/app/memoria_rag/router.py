"""Endpoints do Serviço de Memória/RAG.

/memoria/buscar e /documentos/buscar são as duas expostas ao LLM como
`ferramentas` (buscar_memoria, buscar_documentos) — o LLM decide quando
chamar, o runtime do agente traduz a tool call nessa requisição HTTP.
/memoria/conversas é chamada automaticamente pelo orquestrador, pós-turno,
nunca pelo LLM.
"""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Documento, OperacaoVetorial
from app.db.session import get_session
from app.memoria_rag.schemas import (
    DocumentoBuscaRequest,
    DocumentoRecentesRequest,
    DocumentoUploadRequest,
    MemoriaBuscaRequest,
    MemoriaEscritaRequest,
)
from app.memoria_rag.service import MemoriaRagService

router = APIRouter(prefix="/memoria", tags=["memoria-rag"])
documentos_router = APIRouter(prefix="/documentos", tags=["memoria-rag"])


def get_memoria_rag_service(request: Request) -> MemoriaRagService:
    """Lê o service já montado no composition root (app/main.py) —
    aqui não se decide qual adapter concreto está por trás."""
    return request.app.state.memoria_rag_service


@router.post("/conversas")
async def escrever_memoria(
    dados: MemoriaEscritaRequest,
    session: AsyncSession = Depends(get_session),
    service: MemoriaRagService = Depends(get_memoria_rag_service),
) -> dict:
    op = await service.escrever_memoria(session, dados)
    gravada = isinstance(op, OperacaoVetorial)  # sem passo não há linha de bookkeeping
    return {
        "id": op.id if gravada else None,
        "passo_execucao_id": op.passo_execucao_id,
        "colecao_qdrant": op.colecao_qdrant,
        "operacao": op.operacao,
        "resultados": op.resultados,
        "criado_em": op.criado_em if gravada else None,
    }


@router.post("/buscar")
async def buscar_memoria(
    dados: MemoriaBuscaRequest,
    session: AsyncSession = Depends(get_session),
    service: MemoriaRagService = Depends(get_memoria_rag_service),
) -> list[dict]:
    return await service.buscar_memoria(session, dados)


@documentos_router.post("", response_model=Documento)
async def enviar_documento(
    dados: DocumentoUploadRequest,
    session: AsyncSession = Depends(get_session),
    service: MemoriaRagService = Depends(get_memoria_rag_service),
) -> Documento:
    return await service.enviar_documento(session, dados)


@documentos_router.post("/buscar")
async def buscar_documentos(
    dados: DocumentoBuscaRequest,
    session: AsyncSession = Depends(get_session),
    service: MemoriaRagService = Depends(get_memoria_rag_service),
) -> list[dict]:
    return await service.buscar_documentos(session, dados)


@documentos_router.post("/recentes")
async def documentos_recentes(
    dados: DocumentoRecentesRequest,
    service: MemoriaRagService = Depends(get_memoria_rag_service),
) -> list[dict]:
    return await service.documentos_recentes(dados)
