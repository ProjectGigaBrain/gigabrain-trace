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


async def _modelo(db_session) -> Modelo:
    modelo = Modelo(
        provedor="teste", nome="modelo-teste", modalidade="texto", janela_contexto=1000, status="active"
    )
    db_session.add(modelo)
    await db_session.commit()
    await db_session.refresh(modelo)
    return modelo


async def test_execucao_com_id_do_cliente_e_idempotente(db_session):
    """Cliente que envia em segundo plano escolhe o id e pode reenviar sem duplicar."""
    id_cliente = uuid4()
    dados = ExecucaoCreate(id=id_cliente, projeto_id=uuid4(), agente_id=uuid4(), versao_agente=1)

    primeira = await service.abrir_execucao(db_session, dados)
    segunda = await service.abrir_execucao(db_session, dados)

    assert primeira.id == id_cliente
    assert segunda.id == id_cliente


async def test_passo_com_tokens_e_eventos_inline_numa_ida_so(db_session):
    from sqlmodel import select

    from app.db.models import EventoExecucao, UsoToken
    from app.rastreabilidade.schemas import TokenInline

    modelo = await _modelo(db_session)
    execucao = await service.abrir_execucao(
        db_session, ExecucaoCreate(projeto_id=uuid4(), agente_id=uuid4(), versao_agente=1)
    )
    id_passo = uuid4()
    dados = PassoCreate(
        id=id_passo,
        indice_passo=0,
        tipo="llm_call",
        status="error",
        tokens=[
            TokenInline(modelo_id=modelo.id, tipo_token="entrada", quantidade=100),
            TokenInline(modelo_id=modelo.id, tipo_token="saida", quantidade=20),
        ],
        eventos=[EventoCreate(tipo="erro", categoria="falha_api", mensagem="401")],
    )

    passo = await service.registrar_passo(db_session, execucao.id, dados)
    reenviado = await service.registrar_passo(db_session, execucao.id, dados)

    assert passo.id == reenviado.id == id_passo
    tokens = (await db_session.exec(select(UsoToken).where(UsoToken.passo_execucao_id == id_passo))).all()
    eventos = (
        await db_session.exec(select(EventoExecucao).where(EventoExecucao.passo_execucao_id == id_passo))
    ).all()
    assert sorted(t.tipo_token for t in tokens) == ["entrada", "saida"]  # reenvio não duplicou
    assert all(t.execucao_id == execucao.id for t in tokens)
    assert len(eventos) == 1


async def test_catalogo_registra_prompt_sem_editar_e_sem_duplicar(db_session):
    from app.catalogo.router import registrar_prompt
    from app.catalogo.schemas import PromptCreate

    a = await registrar_prompt(PromptCreate(chave="twin", template="texto A"), db_session)
    b = await registrar_prompt(PromptCreate(chave="twin", template="texto B"), db_session)
    a_de_novo = await registrar_prompt(PromptCreate(chave="twin", template="texto A"), db_session)

    assert (a.versao, b.versao) == (1, 2)
    assert a_de_novo.id == a.id  # alternar A -> B -> A não cria versão 3
    outra_chave = await registrar_prompt(PromptCreate(chave="leader", template="texto A"), db_session)
    assert outra_chave.versao == 1


async def test_catalogo_agente_versao_e_sessao_idempotentes(db_session, projeto_id):
    from app.catalogo.router import (
        abrir_sessao,
        criar_agente,
        criar_versao_agente,
        fechar_sessao,
    )
    from app.catalogo.schemas import AgenteCreate, SessaoCreate, SessaoUpdate, VersaoAgenteCreate

    modelo = await _modelo(db_session)
    agente = await criar_agente(AgenteCreate(nome="twin", funcao="conversa com o PO"), db_session)
    de_novo = await criar_agente(AgenteCreate(nome="twin", funcao="outra descrição"), db_session)
    assert agente.id == de_novo.id

    v1 = await criar_versao_agente(agente.id, VersaoAgenteCreate(versao=1, modelo_id=modelo.id), db_session)
    v1_de_novo = await criar_versao_agente(agente.id, VersaoAgenteCreate(versao=1, modelo_id=modelo.id), db_session)
    assert v1.id == v1_de_novo.id

    id_sessao = uuid4()
    sessao = await abrir_sessao(SessaoCreate(id=id_sessao, projeto_id=projeto_id), db_session)
    assert (await abrir_sessao(SessaoCreate(id=id_sessao, projeto_id=projeto_id), db_session)).id == sessao.id
    assert sessao.finalizado_em is None
    fechada = await fechar_sessao(id_sessao, SessaoUpdate(), db_session)
    assert fechada.finalizado_em is not None
