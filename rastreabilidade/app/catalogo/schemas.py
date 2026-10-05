from uuid import UUID

from sqlmodel import SQLModel


class ProjetoCreate(SQLModel):
    nome: str
    config_ingestao: dict | None = None


class ModeloCreate(SQLModel):
    provedor: str
    nome: str
    modalidade: str = "texto"
    janela_contexto: int
    status: str = "active"


class SessaoCreate(SQLModel):
    projeto_id: UUID
    usuario_externo_id: str | None = None
