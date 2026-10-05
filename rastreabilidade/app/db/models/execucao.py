"""Zona EXECUÇÃO — rastreabilidade: o que de fato aconteceu.

sessoes, execucoes, passos_execucao, uso_tokens, eventos_execucao,
operacoes_vetoriais.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.db.models._common import ts_field


class Sessao(SQLModel, table=True):
    """Agrupa várias execuções que pertencem à mesma conversa/usuário."""

    __tablename__ = "sessoes"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    projeto_id: UUID = Field(foreign_key="projetos.id")
    usuario_externo_id: str | None = Field(
        default=None,
        description="Identificador do usuário real, do lado de fora da plataforma. Texto livre, não é FK.",
    )
    iniciado_em: datetime = ts_field(default_now=True, nullable=False)
    finalizado_em: datetime | None = ts_field(nullable=True)


class Execucao(SQLModel, table=True):
    """Um turno completo do agente: de um input até um output.

    projeto_id / agente_id / versao_agente são SNAPSHOT (cópia), não apenas
    FK — garantem que a execução continue provando o que rodou de verdade
    mesmo se o registro de origem mudar depois.
    """

    __tablename__ = "execucoes"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    sessao_id: UUID | None = Field(default=None, foreign_key="sessoes.id")
    execucao_pai_id: UUID | None = Field(
        default=None,
        foreign_key="execucoes.id",
        description="Handoff: se outro agente disparou esta execução, aponta pra execução 'mãe'.",
    )
    projeto_id: UUID = Field(description="snapshot")
    agente_id: UUID = Field(description="snapshot")
    versao_agente: int = Field(description="snapshot")
    versao_agente_id: UUID | None = Field(default=None, foreign_key="versoes_agente.id")
    status: str = Field(default="running", description="running | success | error | timeout")
    entrada: dict | None = Field(default=None, sa_column=Column(JSONB))
    saida: dict | None = Field(default=None, sa_column=Column(JSONB))
    iniciado_em: datetime = ts_field(default_now=True, nullable=False)


class PassoExecucao(SQLModel, table=True):
    """As etapas internas de uma execução: cada chamada de LLM, cada tool
    call, cada busca de contexto — todas com o mesmo execucao_id.

    tentativa + passo_original_id encadeiam retentativas: uma tool que falha
    e é chamada de novo vira um novo passo, apontando pra tentativa original.
    """

    __tablename__ = "passos_execucao"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    execucao_id: UUID = Field(foreign_key="execucoes.id")
    passo_pai_id: UUID | None = Field(default=None, foreign_key="passos_execucao.id")
    indice_passo: int
    tentativa: int = Field(default=1)
    passo_original_id: UUID | None = Field(default=None, foreign_key="passos_execucao.id")
    tipo: str = Field(
        description="llm_call | tool_call | reasoning | memory_read | memory_write | retrieval | handoff"
    )
    prompt_id: UUID | None = Field(default=None, foreign_key="prompts.id")
    ferramenta_id: UUID | None = Field(default=None, foreign_key="ferramentas.id")
    entrada: dict | None = Field(default=None, sa_column=Column(JSONB))
    saida: dict | None = Field(default=None, sa_column=Column(JSONB))
    status: str = Field(default="success", description="success | error")
    iniciado_em: datetime = ts_field(default_now=True, nullable=False)


class UsoToken(SQLModel, table=True):
    """Uma linha por tipo de token consumido — nunca colunas fixas.
    É a partir daqui que custo é calculado, em qualquer nível (junto com
    custos_modelo)."""

    __tablename__ = "uso_tokens"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    passo_execucao_id: UUID = Field(foreign_key="passos_execucao.id")
    execucao_id: UUID = Field(
        foreign_key="execucoes.id",
        description="Denormalizado — soma custo de um turno sem precisar passar pelos passos.",
    )
    modelo_id: int = Field(foreign_key="modelos.id")
    tipo_token: str = Field(description="entrada | saida | cache_leitura | cache_escrita | imagem | ...")
    quantidade: int


class EventoExecucao(SQLModel, table=True):
    """Erro técnico e bloqueio de guardrail na mesma tabela, diferenciados
    pelo `tipo` — mesmo padrão de passos_execucao.tipo e uso_tokens.tipo_token.
    """

    __tablename__ = "eventos_execucao"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    passo_execucao_id: UUID = Field(foreign_key="passos_execucao.id")
    tipo: str = Field(description="erro | guardrail")
    categoria: str = Field(
        description="timeout, falha_api, schema_invalido (erro) | pii_detectado, prompt_injection (guardrail)"
    )
    mensagem: str
    detalhe: dict | None = Field(default=None, sa_column=Column(JSONB))
    criado_em: datetime = ts_field(default_now=True, nullable=False)


class OperacaoVetorial(SQLModel, table=True):
    """Ponte entre um passo e o Qdrant: leitura ou escrita, tanto em
    memoria_agente (via Mem0) quanto em base_conhecimento (documentos) —
    a diferença é só o valor de `colecao_qdrant`.

    `resultados` é uma lista de {point_id, score} — uma linha por operação,
    granularidade por resultado dentro do JSON.
    """

    __tablename__ = "operacoes_vetoriais"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    passo_execucao_id: UUID = Field(foreign_key="passos_execucao.id")
    colecao_qdrant: str = Field(description="memoria_agente | base_conhecimento")
    operacao: str = Field(description="leitura | escrita")
    resultados: list | None = Field(default=None, sa_column=Column(JSONB))
    criado_em: datetime = ts_field(default_now=True, nullable=False)
