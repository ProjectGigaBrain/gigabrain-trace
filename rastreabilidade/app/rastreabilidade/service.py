"""Lógica do Serviço de Rastreabilidade. Só fala com o Postgres via SQLModel
— não precisa de porta/adapter porque, diferente de Mem0/Qdrant/Docling,
trocar o banco relacional não é um cenário realista aqui (ver domain/ports.py).
"""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EventoExecucao, Execucao, PassoExecucao, UsoToken
from app.rastreabilidade.schemas import (
    EventoCreate,
    ExecucaoCreate,
    ExecucaoUpdate,
    PassoCreate,
    TokenCreate,
)


async def abrir_execucao(session: AsyncSession, dados: ExecucaoCreate) -> Execucao:
    campos = dados.model_dump(exclude_none=True)
    if dados.id is not None:
        existente = await session.get(Execucao, dados.id)
        if existente is not None:  # reenvio do mesmo id: idempotente
            return existente
    execucao = Execucao(**campos)
    session.add(execucao)
    await session.commit()
    await session.refresh(execucao)
    return execucao


async def fechar_execucao(session: AsyncSession, execucao_id: UUID, dados: ExecucaoUpdate) -> Execucao:
    execucao = await session.get(Execucao, execucao_id)
    if execucao is None:
        raise HTTPException(status_code=404, detail="Execução não encontrada")
    execucao.status = dados.status
    execucao.saida = dados.saida
    session.add(execucao)
    await session.commit()
    await session.refresh(execucao)
    return execucao


async def registrar_passo(
    session: AsyncSession, execucao_id: UUID, dados: PassoCreate
) -> PassoExecucao:
    execucao = await session.get(Execucao, execucao_id)
    if execucao is None:
        raise HTTPException(status_code=404, detail="Execução não encontrada")
    if dados.id is not None:
        existente = await session.get(PassoExecucao, dados.id)
        if existente is not None:  # reenvio do mesmo id: não duplica passo, tokens nem eventos
            return existente

    campos = dados.model_dump(exclude_none=True, exclude={"tokens", "eventos"})
    passo = PassoExecucao(execucao_id=execucao_id, **campos)
    session.add(passo)
    # Tokens e eventos do passo entram na mesma transação: ou o passo e tudo
    # dele ficam registrados, ou nada — nunca um passo sem os tokens que gastou.
    await session.flush()
    for token in dados.tokens:
        session.add(UsoToken(passo_execucao_id=passo.id, execucao_id=execucao_id, **token.model_dump()))
    for evento in dados.eventos:
        session.add(EventoExecucao(passo_execucao_id=passo.id, **evento.model_dump()))
    await session.commit()
    await session.refresh(passo)
    return passo


async def registrar_token(session: AsyncSession, passo_id: UUID, dados: TokenCreate) -> UsoToken:
    passo = await session.get(PassoExecucao, passo_id)
    if passo is None:
        raise HTTPException(status_code=404, detail="Passo não encontrado")
    token = UsoToken(passo_execucao_id=passo_id, **dados.model_dump())
    session.add(token)
    await session.commit()
    await session.refresh(token)
    return token


async def registrar_evento(
    session: AsyncSession, passo_id: UUID, dados: EventoCreate
) -> EventoExecucao:
    passo = await session.get(PassoExecucao, passo_id)
    if passo is None:
        raise HTTPException(status_code=404, detail="Passo não encontrado")
    evento = EventoExecucao(passo_execucao_id=passo_id, **dados.model_dump())
    session.add(evento)
    await session.commit()
    await session.refresh(evento)
    return evento
