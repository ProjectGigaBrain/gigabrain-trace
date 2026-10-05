"""Modelos SQLModel — as 18 tabelas do schema, organizadas nas mesmas 3 zonas
do diagrama (docs/architecture.svg e o artifact de schema): Catálogo, Projetos, Execução.

Reexporta tudo aqui para que `from app.db.models import Agente, Execucao, ...`
funcione sem precisar saber em qual submódulo cada tabela mora.
"""

from app.db.models.catalogo import (
    Agente,
    VersaoAgente,
    Modelo,
    CustoModelo,
    Prompt,
    Ferramenta,
    VersaoAgenteFerramenta,
)
from app.db.models.projetos import (
    Projeto,
    ProjetoAgente,
    ProjetoAgentePrompt,
    ProjetoAgenteFerramenta,
    Documento,
)
from app.db.models.execucao import (
    Sessao,
    Execucao,
    PassoExecucao,
    UsoToken,
    EventoExecucao,
    OperacaoVetorial,
)

__all__ = [
    "Agente",
    "VersaoAgente",
    "Modelo",
    "CustoModelo",
    "Prompt",
    "Ferramenta",
    "VersaoAgenteFerramenta",
    "Projeto",
    "ProjetoAgente",
    "ProjetoAgentePrompt",
    "ProjetoAgenteFerramenta",
    "Documento",
    "Sessao",
    "Execucao",
    "PassoExecucao",
    "UsoToken",
    "EventoExecucao",
    "OperacaoVetorial",
]
