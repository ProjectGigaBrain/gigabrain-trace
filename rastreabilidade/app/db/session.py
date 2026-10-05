"""Engine e sessão async do Postgres.

Só o Serviço de Rastreabilidade e o bookkeeping do Serviço de Memória/RAG
falam com isto diretamente — nenhum consumidor externo tem acesso ao banco.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlmodel.ext.asyncio.session import AsyncSession as SQLModelAsyncSession

from app.config import get_settings

_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(settings.database_url, echo=settings.app_env == "development")
    return _engine


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency do FastAPI: `session: AsyncSession = Depends(get_session)`.

    expire_on_commit=False: sem isso, todo objeto ORM já carregado na sessão
    fica "expirado" a cada commit (inclusive um commit de OUTRO objeto) e
    tentar ler um atributo dele depois dispara um reload síncrono que quebra
    em contexto async (MissingGreenlet). É a recomendação padrão da própria
    documentação do SQLAlchemy pra AsyncSession.
    """
    async with SQLModelAsyncSession(get_engine(), expire_on_commit=False) as session:
        yield session
