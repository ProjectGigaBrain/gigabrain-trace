"""Zona PROJETOS — montagem: o que cada projeto usa, com qual versão, e com
quais permissões.

projetos, projetos_agentes, projetos_agentes_prompts,
projetos_agentes_ferramentas, documentos.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.db.models._common import ts_field


class Projeto(SQLModel, table=True):
    """O tenant: quem está usando a plataforma. Agentes, prompts e
    ferramentas são globais — é aqui que um projeto escolhe quais usar.
    """

    __tablename__ = "projetos"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    nome: str
    config_ingestao: dict | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="Config padrão de chunking/parsing pra documentos deste projeto.",
    )
    criado_em: datetime = ts_field(default_now=True, nullable=False)
    atualizado_em: datetime = ts_field(default_now=True, nullable=False)


class ProjetoAgente(SQLModel, table=True):
    """A montagem: qual agente está habilitado em qual projeto, e travado
    (ou não) numa versão específica.
    """

    __tablename__ = "projetos_agentes"
    __table_args__ = (UniqueConstraint("projeto_id", "agente_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    projeto_id: UUID = Field(foreign_key="projetos.id")
    agente_id: UUID = Field(foreign_key="agentes.id")
    versao_agente_id: UUID | None = Field(
        default=None,
        foreign_key="versoes_agente.id",
        description="Se nulo, usa a versão ativa mais recente automaticamente.",
    )
    adicionado_em: datetime = ts_field(default_now=True, nullable=False)


class ProjetoAgentePrompt(SQLModel, table=True):
    """Qual prompt (versão exata) está de fato em uso por um agente dentro
    de um projeto específico."""

    __tablename__ = "projetos_agentes_prompts"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    projeto_agente_id: UUID = Field(foreign_key="projetos_agentes.id")
    prompt_id: UUID = Field(foreign_key="prompts.id")


class ProjetoAgenteFerramenta(SQLModel, table=True):
    """Camada de PERMISSÃO: das ferramentas que o agente é capaz de usar
    (versoes_agente_ferramentas), quais estão de fato liberadas pra esse projeto.
    """

    __tablename__ = "projetos_agentes_ferramentas"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    projeto_agente_id: UUID = Field(foreign_key="projetos_agentes.id")
    ferramenta_id: UUID = Field(foreign_key="ferramentas.id")
    criado_em: datetime = ts_field(default_now=True, nullable=False)


class Documento(SQLModel, table=True):
    """Conhecimento de projeto: upload humano ou saída de um agente.
    Mesmo padrão de identidade+versão de `Prompt` (chave + versao) — a
    plataforma nunca decide sozinha quando criar uma versão nova, isso é
    explícito de quem chama o endpoint (mecanismo, não política).
    """

    __tablename__ = "documentos"
    # A chave é única POR PROJETO, não global: dois projetos têm o seu "R1" ou
    # "ata.md" sem se enxergarem (ver docs/decisoes/016).
    __table_args__ = (UniqueConstraint("projeto_id", "chave", "versao"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    projeto_id: UUID = Field(foreign_key="projetos.id")
    chave: str = Field(index=True)
    versao: int
    hash_conteudo: str = Field(
        index=True, description="sha-256 do conteúdo extraído/normalizado — dedup exata."
    )
    nome: str
    tipo: str = Field(description="requisitos | especificacao | codigo_existente | saida_agente | outro")
    formato: str = Field(description="pdf | docx | md | txt | ...")
    config_ingestao: dict | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description="Override de chunking/parsing só pra este documento. Se nulo, usa o do projeto.",
    )
    origem: str = Field(description="upload_humano | gerado_por_agente")
    passo_origem_id: UUID | None = Field(
        default=None,
        foreign_key="passos_execucao.id",
        description="Preenchido quando origem = gerado_por_agente.",
    )
    status: str = Field(default="enviado", description="enviado | processando | indexado | erro")
    colecao_qdrant: str | None = None
    qtd_chunks: int | None = None
    metadados: dict | None = Field(
        default=None,
        sa_column=Column(JSONB),
        description=(
            "Atributos genéricos extraídos do documento no upload (mesma chamada de "
            "LLM do contexto por chunk) — sem schema fixo, usado pelo self-query "
            "(ver docs/decisoes/013). Ex: {'categoria': 'lubrificante'} num catálogo, "
            "{'participantes': [...]} numa ata — decidido pelo LLM, não pela plataforma."
        ),
    )
    enviado_por: str | None = Field(
        default=None, description="usuario_externo_id de quem fez upload, quando origem = upload_humano."
    )
    criado_em: datetime = ts_field(default_now=True, nullable=False)
    processado_em: datetime | None = ts_field(nullable=True)
