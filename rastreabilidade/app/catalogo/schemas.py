from uuid import UUID

from sqlmodel import SQLModel


class ProjetoCreate(SQLModel):
    id: UUID | None = None
    nome: str
    config_ingestao: dict | None = None


class ModeloCreate(SQLModel):
    provedor: str
    nome: str
    modalidade: str = "texto"
    janela_contexto: int
    status: str = "active"


class SessaoCreate(SQLModel):
    id: UUID | None = None
    projeto_id: UUID
    usuario_externo_id: str | None = None


class SessaoUpdate(SQLModel):
    finalizar: bool = True


class AgenteCreate(SQLModel):
    id: UUID | None = None
    nome: str
    funcao: str


class VersaoAgenteCreate(SQLModel):
    id: UUID | None = None
    versao: int
    modelo_id: int
    status: str = "active"
    config_modelo: dict | None = None


class PromptCreate(SQLModel):
    id: UUID | None = None
    chave: str
    tipo: str = "system"
    template: str
    esquema_variaveis: dict | None = None
