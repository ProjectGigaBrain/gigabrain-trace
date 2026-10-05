"""Testa o fluxo básico de rastreabilidade: abrir execução, registrar passo,
token e evento, fechar execução."""

from uuid import uuid4

from app.db.models import Modelo
from app.rastreabilidade import service
from app.rastreabilidade.schemas import (
    EventoCreate,
    ExecucaoCreate,
    ExecucaoUpdate,
    PassoCreate,
    TokenCreate,
)


async def test_fluxo_completo_de_uma_execucao(db_session):
    modelo = Modelo(
        provedor="anthropic", nome="claude-sonnet-5", modalidade="texto",
        janela_contexto=200_000, status="active",
    )
    db_session.add(modelo)
    await db_session.commit()
    await db_session.refresh(modelo)

    execucao = await service.abrir_execucao(
        db_session,
        ExecucaoCreate(
            projeto_id=uuid4(),
            agente_id=uuid4(),
            versao_agente=1,
            entrada={"mensagem": "olá"},
        ),
    )
    assert execucao.status == "running"

    passo = await service.registrar_passo(
        db_session,
        execucao.id,
        PassoCreate(indice_passo=0, tipo="llm_call", saida={"texto": "oi!"}),
    )
    assert passo.execucao_id == execucao.id

    token = await service.registrar_token(
        db_session,
        passo.id,
        TokenCreate(execucao_id=execucao.id, modelo_id=modelo.id, tipo_token="saida", quantidade=12),
    )
    assert token.quantidade == 12

    evento = await service.registrar_evento(
        db_session,
        passo.id,
        EventoCreate(tipo="erro", categoria="timeout", mensagem="demorou demais"),
    )
    assert evento.tipo == "erro"

    fechada = await service.fechar_execucao(
        db_session, execucao.id, ExecucaoUpdate(status="success", saida={"texto": "oi!"})
    )
    assert fechada.status == "success"


async def test_registrar_passo_em_execucao_inexistente_da_404(db_session):
    from fastapi import HTTPException
    import pytest

    with pytest.raises(HTTPException) as exc:
        await service.registrar_passo(
            db_session, uuid4(), PassoCreate(indice_passo=0, tipo="llm_call")
        )
    assert exc.value.status_code == 404
