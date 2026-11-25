"""Fixtures dos testes.

Nenhum teste aqui precisa de Mem0, Qdrant, Docling ou uma chave de API real
rodando — isso é substituído pelos fakes (tests/fakes.py). Mas o
`memoria_rag/service.py` sempre grava bookkeeping (Documento,
OperacaoVetorial) no Postgres de verdade, então tanto os testes de
`memoria_rag` quanto os de `rastreabilidade` precisam de
`docker-compose up -d postgres` rodando antes, apontando pro DATABASE_URL
(ou TEST_DATABASE_URL) do .env de teste. É exatamente a linha que
desenhamos: Postgres não tem porta porque não é candidato realista a troca;
Mem0/Qdrant/Docling têm porta porque são.
"""

from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.db.models import Execucao, PassoExecucao, Projeto
from app.memoria_rag.service import MemoriaRagService
from tests.fakes import (
    FakeContextualizerPort,
    FakeDocumentParserPort,
    FakeEmbeddingPort,
    FakeMemoryPort,
    FakeQueryAnalyzerPort,
    FakeRerankerPort,
    FakeVectorStorePort,
)


@pytest.fixture
def memoria_rag_service() -> MemoriaRagService:
    return MemoriaRagService(
        memory=FakeMemoryPort(),
        vectorstore=FakeVectorStorePort(),
        parser=FakeDocumentParserPort(),
        embedder=FakeEmbeddingPort(),
        contextualizer=FakeContextualizerPort(),
        reranker=FakeRerankerPort(),
        query_analyzer=FakeQueryAnalyzerPort(),
        docs_collection="base_conhecimento",
    )


@pytest.fixture
async def outro_projeto_id(db_session) -> UUID:
    projeto = Projeto(nome="Outro projeto de teste")
    db_session.add(projeto)
    await db_session.commit()
    await db_session.refresh(projeto)
    return projeto.id


@pytest.fixture
async def db_session():
    """Requer Postgres real (docker-compose up -d postgres) — ver docstring
    do módulo. Cria as tabelas, roda o teste, derruba tudo no final.

    PERIGO: este fixture faz `drop_all()` no teardown. `TEST_DATABASE_URL`
    tem que apontar pra um banco SÓ de teste (nome "agentes_db_test" por
    padrão abaixo, diferente do "agentes_db" real) — já apagamos o banco de
    dev inteiro uma vez apontando isso pro `agentes_db` de verdade por
    engano. Crie o banco de teste uma vez com
    `docker exec quarta-postgres-1 psql -U agentes -c "CREATE DATABASE agentes_db_test"`
    antes de rodar a suíte pela primeira vez.
    """
    import os

    url = os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://agentes:agentes@localhost:5432/agentes_db_test",
    )
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def projeto_id(db_session) -> UUID:
    """`documentos.projeto_id` tem FK de verdade — precisa de uma linha real
    em `projetos`, diferente de `execucoes.projeto_id` (snapshot, sem FK)."""
    projeto = Projeto(nome="Projeto de teste")
    db_session.add(projeto)
    await db_session.commit()
    await db_session.refresh(projeto)
    return projeto.id


@pytest.fixture
async def passo_execucao_id(db_session, projeto_id) -> UUID:
    """operacoes_vetoriais.passo_execucao_id tem FK de verdade — precisa de
    uma execução + passo reais por trás."""
    execucao = Execucao(
        projeto_id=projeto_id, agente_id=projeto_id, versao_agente=1, entrada={}
    )
    db_session.add(execucao)
    await db_session.commit()
    await db_session.refresh(execucao)

    passo = PassoExecucao(execucao_id=execucao.id, indice_passo=0, tipo="tool_call")
    db_session.add(passo)
    await db_session.commit()
    await db_session.refresh(passo)
    return passo.id
