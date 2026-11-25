"""Contratos de request/response do Serviço de Rastreabilidade.

Só os campos que quem chama precisa fornecer — criado_em/etc são gerados
pelo servidor, nunca aceitos do cliente. Exceção deliberada: `id` e
`iniciado_em` são OPCIONAIS (ver docs/decisoes/016). Um cliente que envia
eventos em segundo plano (fire-and-forget) não pode esperar o servidor
devolver um id pra ligar o passo à execução, nem pode deixar o relógio do
servidor registrar a hora em que o evento chegou em vez da hora em que
aconteceu. Reenviar o mesmo `id` é idempotente: devolve a linha existente.
"""

from datetime import datetime
from uuid import UUID

from sqlmodel import SQLModel


class ExecucaoCreate(SQLModel):
    id: UUID | None = None
    sessao_id: UUID | None = None
    execucao_pai_id: UUID | None = None
    projeto_id: UUID
    agente_id: UUID
    versao_agente: int
    versao_agente_id: UUID | None = None
    entrada: dict | None = None
    iniciado_em: datetime | None = None


class ExecucaoUpdate(SQLModel):
    status: str
    saida: dict | None = None


class TokenInline(SQLModel):
    """Tokens de um passo, enviados junto com ele (uma ida e volta só)."""

    modelo_id: int
    tipo_token: str
    quantidade: int


class EventoCreate(SQLModel):
    tipo: str
    categoria: str
    mensagem: str
    detalhe: dict | None = None


class PassoCreate(SQLModel):
    id: UUID | None = None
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
    iniciado_em: datetime | None = None
    tokens: list[TokenInline] = []
    eventos: list[EventoCreate] = []


class TokenCreate(SQLModel):
    execucao_id: UUID
    modelo_id: int
    tipo_token: str
    quantidade: int
