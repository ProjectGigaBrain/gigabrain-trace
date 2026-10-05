"""Endpoints mínimos de catálogo — só o suficiente pra um consumidor
conseguir criar um projeto e cadastrar um modelo sem tocar o Postgres
direto. CRUD completo de agentes/prompts/ferramentas fica fora do escopo
deste protótipo (ver docs/decisoes/) — isso aqui existe porque, testando a
plataforma com um cliente de verdade, faltava até o básico pra começar.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.catalogo.schemas import ModeloCreate, ProjetoCreate, SessaoCreate
from app.db.models import Modelo, Projeto, Sessao
from app.db.session import get_session

router = APIRouter(tags=["catalogo"])


@router.post("/projetos", response_model=Projeto)
async def criar_projeto(dados: ProjetoCreate, session: AsyncSession = Depends(get_session)) -> Projeto:
    existente = (
        await session.exec(select(Projeto).where(Projeto.nome == dados.nome))
    ).first()
    if existente:
        return existente
    projeto = Projeto(**dados.model_dump())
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
    sessao = Sessao(**dados.model_dump())
    session.add(sessao)
    await session.commit()
    await session.refresh(sessao)
    return sessao
