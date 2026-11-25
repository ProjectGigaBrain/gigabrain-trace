"""Endpoints mínimos de catálogo — só o suficiente pra um consumidor
conseguir criar um projeto e cadastrar um modelo sem tocar o Postgres
direto. CRUD completo de agentes/prompts/ferramentas fica fora do escopo
deste protótipo (ver docs/decisoes/) — isso aqui existe porque, testando a
plataforma com um cliente de verdade, faltava até o básico pra começar.

Todo POST aqui é idempotente (devolve a linha existente em vez de criar outra
ou dar erro): um cliente que registra o catálogo na partida, sem saber se já
registrou antes, pode chamar de novo sem efeito colateral. `id` opcional
permite ao cliente escolher o id (ver docs/decisoes/016).
"""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.catalogo.schemas import (
    AgenteCreate,
    ModeloCreate,
    ProjetoCreate,
    PromptCreate,
    SessaoCreate,
    SessaoUpdate,
    VersaoAgenteCreate,
)
from app.db.models import Agente, Modelo, Projeto, Prompt, Sessao, VersaoAgente
from app.db.session import get_session

router = APIRouter(tags=["catalogo"])


@router.post("/projetos", response_model=Projeto)
async def criar_projeto(dados: ProjetoCreate, session: AsyncSession = Depends(get_session)) -> Projeto:
    if dados.id is not None:
        por_id = await session.get(Projeto, dados.id)
        if por_id:
            return por_id
    existente = (
        await session.exec(select(Projeto).where(Projeto.nome == dados.nome))
    ).first()
    if existente:
        return existente
    projeto = Projeto(**dados.model_dump(exclude_none=True))
    session.add(projeto)
    await session.commit()
    await session.refresh(projeto)
    return projeto


@router.post("/modelos", response_model=Modelo)
async def criar_modelo(dados: ModeloCreate, session: AsyncSession = Depends(get_session)) -> Modelo:
    existente = (
        await session.exec(
            select(Modelo).where(Modelo.provedor == dados.provedor, Modelo.nome == dados.nome)
        )
    ).first()
    if existente:
        return existente
    modelo = Modelo(**dados.model_dump())
    session.add(modelo)
    await session.commit()
    await session.refresh(modelo)
    return modelo


@router.post("/sessoes", response_model=Sessao)
async def abrir_sessao(dados: SessaoCreate, session: AsyncSession = Depends(get_session)) -> Sessao:
    if dados.id is not None:
        existente = await session.get(Sessao, dados.id)
        if existente:
            return existente
    sessao = Sessao(**dados.model_dump(exclude_none=True))
    session.add(sessao)
    await session.commit()
    await session.refresh(sessao)
    return sessao


@router.patch("/sessoes/{sessao_id}", response_model=Sessao)
async def fechar_sessao(
    sessao_id: UUID, dados: SessaoUpdate, session: AsyncSession = Depends(get_session)
) -> Sessao:
    sessao = await session.get(Sessao, sessao_id)
    if sessao is None:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    if dados.finalizar and sessao.finalizado_em is None:
        sessao.finalizado_em = datetime.now(timezone.utc)
        session.add(sessao)
        await session.commit()
        await session.refresh(sessao)
    return sessao


@router.post("/agentes", response_model=Agente)
async def criar_agente(dados: AgenteCreate, session: AsyncSession = Depends(get_session)) -> Agente:
    if dados.id is not None:
        por_id = await session.get(Agente, dados.id)
        if por_id:
            return por_id
    existente = (await session.exec(select(Agente).where(Agente.nome == dados.nome))).first()
    if existente:
        return existente
    agente = Agente(**dados.model_dump(exclude_none=True))
    session.add(agente)
    await session.commit()
    await session.refresh(agente)
    return agente


@router.post("/agentes/{agente_id}/versoes", response_model=VersaoAgente)
async def criar_versao_agente(
    agente_id: UUID, dados: VersaoAgenteCreate, session: AsyncSession = Depends(get_session)
) -> VersaoAgente:
    agente = await session.get(Agente, agente_id)
    if agente is None:
        raise HTTPException(status_code=404, detail="Agente não encontrado")
    existente = (
        await session.exec(
            select(VersaoAgente).where(
                VersaoAgente.agente_id == agente.id, VersaoAgente.versao == dados.versao
            )
        )
    ).first()
    if existente:
        return existente
    versao = VersaoAgente(agente_id=agente.id, **dados.model_dump(exclude_none=True))
    session.add(versao)
    await session.commit()
    await session.refresh(versao)
    return versao


@router.post("/prompts", response_model=Prompt)
async def registrar_prompt(dados: PromptCreate, session: AsyncSession = Depends(get_session)) -> Prompt:
    """Registra um prompt sem nunca editar um existente (ver docs/decisoes/001).

    Procura, entre TODAS as versões da `chave`, uma com exatamente este
    texto — não só a última: um agente que alterna entre duas variações do
    mesmo prompt (ex: com e sem uma instrução extra) não pode criar uma versão
    nova a cada alternância. Texto novo vira a próxima versão da chave.
    """
    versoes = (
        await session.exec(select(Prompt).where(Prompt.chave == dados.chave).order_by(Prompt.versao))
    ).all()
    for existente in versoes:
        if existente.template == dados.template:
            return existente
    if dados.id is not None and await session.get(Prompt, dados.id):
        raise HTTPException(status_code=409, detail="Já existe um prompt com este id e outro texto")

    proximo = (versoes[-1].versao + 1) if versoes else 1
    prompt = Prompt(
        **dados.model_dump(exclude_none=True), versao=proximo, status="active"
    )
    session.add(prompt)
    try:
        await session.commit()
    except IntegrityError:
        # Dois registros simultâneos da mesma chave: o outro ganhou a corrida,
        # então o texto que queríamos pode já estar lá — relê em vez de falhar.
        await session.rollback()
        for existente in (
            await session.exec(select(Prompt).where(Prompt.chave == dados.chave))
        ).all():
            if existente.template == dados.template:
                return existente
        raise
    await session.refresh(prompt)
    return prompt
