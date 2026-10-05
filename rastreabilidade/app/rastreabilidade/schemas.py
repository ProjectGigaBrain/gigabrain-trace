"""Contratos de request/response do Serviço de Rastreabilidade.

Só os campos que quem chama precisa fornecer — id/criado_em/etc são gerados
pelo servidor, nunca aceitos do cliente.
"""

from uuid import UUID

from sqlmodel import SQLModel


class ExecucaoCreate(SQLModel):
    sessao_id: UUID | None = None
    execucao_pai_id: UUID | None = None
    projeto_id: UUID
    agente_id: UUID
    versao_agente: int
    versao_agente_id: UUID | None = None
    entrada: dict | None = None


class ExecucaoUpdate(SQLModel):
    status: str
    saida: dict | None = None


class PassoCreate(SQLModel):
    passo_pai_id: UUID | None = None
    indice_passo: int
    tentativa: int = 1
    passo_original_id: UUID | None = None
    tipo: str
    prompt_id: UUID | None = None
    ferramenta_id: UUID | None = None
    entrada: dict | None = None
    saida: dict | None = None
    status: str = "success"


class TokenCreate(SQLModel):
    execucao_id: UUID
    modelo_id: int
    tipo_token: str
    quantidade: int


class EventoCreate(SQLModel):
    tipo: str
    categoria: str
    mensagem: str
    detalhe: dict | None = None
