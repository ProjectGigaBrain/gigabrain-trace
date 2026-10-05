"""Endpoints do Serviço de Rastreabilidade.

Alta frequência, fire-and-forget — pensado pra receber eventos de execução
sem que quem chama precise conhecer o schema do Postgres por trás.
"""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EventoExecucao, Execucao, PassoExecucao, UsoToken
from app.db.session import get_session
from app.rastreabilidade import service
from app.rastreabilidade.schemas import (
    EventoCreate,
    ExecucaoCreate,
    ExecucaoUpdate,
    PassoCreate,
    TokenCreate,
)

router = APIRouter(prefix="/execucoes", tags=["rastreabilidade"])


@router.post("", response_model=Execucao)
async def abrir_execucao(
    dados: ExecucaoCreate, session: AsyncSession = Depends(get_session)
) -> Execucao:
    return await service.abrir_execucao(session, dados)


@router.patch("/{execucao_id}", response_model=Execucao)
async def fechar_execucao(
    execucao_id: UUID, dados: ExecucaoUpdate, session: AsyncSession = Depends(get_session)
) -> Execucao:
    return await service.fechar_execucao(session, execucao_id, dados)


@router.post("/{execucao_id}/passos", response_model=PassoExecucao)
async def registrar_passo(
    execucao_id: UUID, dados: PassoCreate, session: AsyncSession = Depends(get_session)
) -> PassoExecucao:
    return await service.registrar_passo(session, execucao_id, dados)


passos_router = APIRouter(prefix="/passos", tags=["rastreabilidade"])


@passos_router.post("/{passo_id}/tokens", response_model=UsoToken)
async def registrar_token(
    passo_id: UUID, dados: TokenCreate, session: AsyncSession = Depends(get_session)
) -> UsoToken:
    return await service.registrar_token(session, passo_id, dados)


@passos_router.post("/{passo_id}/eventos", response_model=EventoExecucao)
async def registrar_evento(
    passo_id: UUID, dados: EventoCreate, session: AsyncSession = Depends(get_session)
) -> EventoExecucao:
    return await service.registrar_evento(session, passo_id, dados)
