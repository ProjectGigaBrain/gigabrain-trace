from uuid import UUID

from sqlmodel import SQLModel


class MemoriaEscritaRequest(SQLModel):
    """Escrita pós-turno — chamada automática pelo orquestrador, nunca pelo LLM.

    `projeto_agente_id` (não `agente_id` cru) é o que garante isolamento
    determinístico por projeto na hora de repassar pro Mem0 como `agent_id`
    — ver docs/decisoes/.
    """

    passo_execucao_id: UUID
    projeto_agente_id: UUID
    mensagens: list[dict]
    usuario_externo_id: str


class MemoriaBuscaRequest(SQLModel):
    """Busca síncrona — exposta ao LLM como tool (buscar_memoria)."""

    passo_execucao_id: UUID
    projeto_agente_id: UUID
    usuario_externo_id: str
    query: str
    limite: int = 5


class DocumentoUploadRequest(SQLModel):
    projeto_id: UUID
    chave: str
    nome: str
    tipo: str
    formato: str
    origem: str = "upload_humano"
    passo_origem_id: UUID | None = None
    enviado_por: str | None = None
    conteudo_base64: str


class DocumentoBuscaRequest(SQLModel):
    """Busca em base_conhecimento — exposta ao LLM como tool (buscar_documentos).

    limite=10, não 5: com contexto por chunk (ver docs/decisoes/011), TODOS
    os chunks de um documento relevante tendem a subir juntos no ranking
    (o contexto injeta o nome do produto em cada um deles) — então um chunk
    "de nicho" dentro desse mesmo documento (ex: tabela técnica) pode cair
    pra 9ª/10ª posição mesmo sendo o documento certo. Medido empiricamente:
    ver docs/decisoes/011.
    """

    passo_execucao_id: UUID
    projeto_id: UUID
    query: str
    documento_id: UUID | None = None
    limite: int = 10
