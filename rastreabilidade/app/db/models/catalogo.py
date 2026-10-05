"""Zona CATÁLOGO — entidades reutilizáveis por qualquer projeto.

agentes, versoes_agente, modelos, custos_modelo, prompts, ferramentas,
versoes_agente_ferramentas.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.db.models._common import ts_field


class Agente(SQLModel, table=True):
    """Identidade estável do agente — o que não muda entre versões.
    Não pertence a nenhum projeto: é reutilizável por quantos projetos quiserem.
    """

    __tablename__ = "agentes"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    nome: str
    funcao: str = Field(description="Papel/objetivo do agente — pra que ele foi feito.")
    criado_em: datetime = ts_field(default_now=True, nullable=False)
    atualizado_em: datetime = ts_field(default_now=True, nullable=False)


class VersaoAgente(SQLModel, table=True):
    """Tudo que muda ao longo do tempo num agente: modelo usado, configuração,
    e em que estágio de vida está. Nunca se edita uma versão publicada —
    cria-se a próxima.
    """

    __tablename__ = "versoes_agente"
    __table_args__ = (UniqueConstraint("agente_id", "versao"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    agente_id: UUID = Field(foreign_key="agentes.id")
    versao: int
    status: str = Field(description="draft | active | deprecated | disabled")
    modelo_id: int = Field(foreign_key="modelos.id")
    config_modelo: dict | None = Field(default=None, sa_column=Column(JSONB))
    criado_em: datetime = ts_field(default_now=True, nullable=False)
    atualizado_em: datetime = ts_field(default_now=True, nullable=False)
    publicado_em: datetime | None = ts_field(nullable=True)


class Modelo(SQLModel, table=True):
    """Catálogo dos modelos de LLM disponíveis, normalizado."""

    __tablename__ = "modelos"
    __table_args__ = (UniqueConstraint("provedor", "nome"),)

    id: int | None = Field(default=None, primary_key=True)
    provedor: str
    nome: str
    modalidade: str = Field(description="texto | visao | audio")
    janela_contexto: int
    status: str = Field(description="active | deprecated")


class CustoModelo(SQLModel, table=True):
    """Série temporal de snapshots de preço — não um valor fixo.
    Alimentada por job periódico; o custo de uma execução é calculado a
    partir do snapshot vigente, nunca armazenado fixo em lugar nenhum.
    """

    __tablename__ = "custos_modelo"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    modelo_id: int = Field(foreign_key="modelos.id")
    preco_entrada: float
    preco_saida: float
    preco_cache_leitura: float | None = None
    preco_cache_escrita: float | None = None
    moeda: str = "USD"
    capturado_em: datetime = ts_field(default_now=True, nullable=False)


class Prompt(SQLModel, table=True):
    """Catálogo global e versionado de prompts. Cada edição é uma linha
    nova (`chave` agrupa as versões) — nunca se dá UPDATE em `template`.
    """

    __tablename__ = "prompts"
    __table_args__ = (UniqueConstraint("chave", "versao"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    chave: str = Field(index=True, description="Identidade lógica compartilhada entre versões.")
    tipo: str = Field(description="system | skill | tool | other")
    versao: int
    status: str = Field(description="draft | active | deprecated | archived")
    template: str
    esquema_variaveis: dict | None = Field(default=None, sa_column=Column(JSONB))
    criado_em: datetime = ts_field(default_now=True, nullable=False)


class Ferramenta(SQLModel, table=True):
    """Catálogo global de ferramentas (functions/tools) que agentes podem chamar
    — inclui tanto tools de negócio quanto as que a própria plataforma expõe
    (buscar_memoria, buscar_documentos).
    """

    __tablename__ = "ferramentas"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    nome: str
    descricao: str
    esquema_entrada: dict | None = Field(default=None, sa_column=Column(JSONB))
    esquema_saida: dict | None = Field(default=None, sa_column=Column(JSONB))
    versao: int
    status: str = Field(description="active | deprecated | disabled")
    criado_em: datetime = ts_field(default_now=True, nullable=False)


class VersaoAgenteFerramenta(SQLModel, table=True):
    """Camada de CAPACIDADE: quais ferramentas essa versão do agente sabe/foi
    desenhada pra usar — independente de qualquer projeto.
    """

    __tablename__ = "versoes_agente_ferramentas"

    versao_agente_id: UUID = Field(foreign_key="versoes_agente.id", primary_key=True)
    ferramenta_id: UUID = Field(foreign_key="ferramentas.id", primary_key=True)
