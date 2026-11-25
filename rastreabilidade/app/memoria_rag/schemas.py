from uuid import UUID

from sqlmodel import SQLModel


class MemoriaEscritaRequest(SQLModel):
    """Escrita pós-turno — chamada automática pelo orquestrador, nunca pelo LLM.

    `projeto_agente_id` (não `agente_id` cru) é o que garante isolamento
    determinístico por projeto na hora de repassar pro Mem0 como `agent_id`
    — ver docs/decisoes/.
    """

    # Opcional: sem passo não há bookkeeping em operacoes_vetoriais (quem chama não está
    # rastreando), mas a escrita acontece igual.
    passo_execucao_id: UUID | None = None
    projeto_agente_id: UUID
    mensagens: list[dict]
    usuario_externo_id: str


class MemoriaBuscaRequest(SQLModel):
    """Busca síncrona — exposta ao LLM como tool (buscar_memoria)."""

    passo_execucao_id: UUID | None = None  # opcional, como na busca de documentos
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
    # Metadados fornecidos por quem envia (ex: um registro de decisão que já
    # sabe o seu próprio tipo/tema) — entram no payload como `meta_<chave>` e
    # podem ser filtrados com exatidão na busca, sem depender do LLM extrator.
    # Prevalecem sobre os extraídos pelo LLM quando a chave coincide.
    metadados: dict | None = None
    # False pula a chamada de LLM do contextualizador (contexto por chunk +
    # extração de metadados): pra um texto curto e já estruturado ela custa
    # uma chamada paga sem acrescentar nada. Ver docs/decisoes/017.
    contextualizar: bool = True


class DocumentoBuscaRequest(SQLModel):
    """Busca em base_conhecimento — exposta ao LLM como tool (buscar_documentos).

    limite=10, não 5: com contexto por chunk (ver docs/decisoes/011), TODOS
    os chunks de um documento relevante tendem a subir juntos no ranking
    (o contexto injeta o nome do produto em cada um deles) — então um chunk
    "de nicho" dentro desse mesmo documento (ex: tabela técnica) pode cair
    pra 9ª/10ª posição mesmo sendo o documento certo. Medido empiricamente:
    ver docs/decisoes/011.
    """

    # Opcional: sem passo não há bookkeeping em operacoes_vetoriais (quem chama
    # não está rastreando esta busca), mas ela funciona igual.
    passo_execucao_id: UUID | None = None
    projeto_id: UUID
    query: str
    documento_id: UUID | None = None
    limite: int = 10
    # Presente (mesmo `{}`) = filtro estruturado já decidido por quem chama:
    # pula o self-query (uma chamada de LLM por busca) e filtra por igualdade
    # exata nos metadados (`meta_<chave>`; valor em lista casa se contém).
    # Ausente = comportamento de sempre (self-query descobre o filtro).
    filtros_metadados: dict | None = None
    # Restringe a `tipo` do documento (ex: "decisao"). Ausente = todos.
    tipo: str | None = None
    # Descarta resultados com score do reranker abaixo disto. Ausente = não corta. Se o reranker
    # falhou nesta busca, devolve vazio (sem ele não há como saber se o trecho é relevante).
    score_minimo: float | None = None


class DocumentoRecentesRequest(SQLModel):
    projeto_id: UUID
    tipo: str | None = None
    filtros_metadados: dict | None = None
    limite: int = 10
