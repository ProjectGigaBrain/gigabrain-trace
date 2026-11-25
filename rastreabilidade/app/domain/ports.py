"""Portas (interfaces) para as dependências externas voláteis.

Só abstraímos o que é realista trocar um dia — já debatido no projeto:
Mem0 (memória), Qdrant (vetor de documentos), Docling (parsing), OpenAI
(embeddings, contexto por chunk, self-query), Jina (rerank). Postgres e
FastAPI ficam de fora de propósito: trocar o banco relacional não seria
"trocar um adapter", seria redesenhar o schema (ele já usa JSONB pra valer),
então abstrair isso agora seria custo sem benefício real. Ver
docs/decisoes/008 pra lista completa e o porquê de cada uma.

Cada Port é um `typing.Protocol` — não exige herança, só que o adapter bata
o formato (mais idiomático em Python que ABC pra este caso). O `service.py`
de cada módulo só conhece estas interfaces; nunca importa `mem0ai`,
`qdrant_client`, `docling` ou `httpx` diretamente. Quem escolhe a
implementação concreta é o composition root (`app/main.py`).
"""

from dataclasses import dataclass
from typing import Protocol


# ---------------------------------------------------------------------------
# Memória (Mem0 por baixo, hoje)
# ---------------------------------------------------------------------------
class MemoryPort(Protocol):
    async def add(
        self, messages: list[dict], *, user_id: str, agent_id: str
    ) -> list[dict]:
        """Envia um par pergunta-resposta (ou lote de mensagens) pra extração.
        Quem decide ADD/UPDATE/DELETE/NOOP é a implementação (hoje, o Mem0).
        Retorna a lista de operações efetivamente aplicadas — vira
        `operacoes_vetoriais.resultados`.
        """
        ...

    async def search(
        self, query: str, *, user_id: str, agent_id: str, limit: int = 5
    ) -> list[dict]:
        """Busca semântica nas memórias já extraídas. Cada resultado tem, no
        mínimo, `id` e `score` — vira `operacoes_vetoriais.resultados`.
        """
        ...


# ---------------------------------------------------------------------------
# Vetor de documentos (Qdrant direto, hoje — não passa pelo Mem0)
# ---------------------------------------------------------------------------
@dataclass
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict


class VectorStorePort(Protocol):
    async def upsert(self, collection: str, points: list[VectorPoint]) -> None: ...

    async def search(
        self,
        collection: str,
        query_vector: list[float],
        *,
        filtro: dict,
        query_texto: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        """Cada resultado tem `id`, `score` e `payload` (que inclui o texto do chunk).
        Se `query_texto` vier preenchido, a implementação pode combinar busca
        vetorial com busca por palavra-chave (busca híbrida) — útil pra termos
        técnicos exatos que a busca puramente semântica erra o ranking.
        """
        ...

    async def delete(self, collection: str, point_ids: list[str]) -> None: ...

    async def listar(
        self, collection: str, *, filtro: dict, limit: int = 200
    ) -> list[dict]:
        """Pontos que casam o filtro, SEM busca por similaridade e sem ordem
        garantida (quem chama ordena). Cada resultado tem `id` e `payload`.
        Existe pra consultas por recência ("o que foi decidido por último"),
        que não têm texto de busca: embedar uma pergunta genérica só pra
        ordenar por data seria custo sem sentido.
        """
        ...


# ---------------------------------------------------------------------------
# Parsing / chunking de documento (Docling, hoje)
# ---------------------------------------------------------------------------
@dataclass
class Chunk:
    texto: str
    indice: int
    titulo_secao: str | None = None
    pagina: int | None = None


@dataclass
class DocumentoParseado:
    hash_conteudo: str
    texto_completo: str
    chunks: list[Chunk]


class DocumentParserPort(Protocol):
    async def parse_and_chunk(
        self, conteudo: bytes, *, formato: str, config: dict | None = None
    ) -> DocumentoParseado: ...


# ---------------------------------------------------------------------------
# Embeddings — nem Docling nem o client do Qdrant geram vetor; é um provedor
# à parte (hoje, a API de embeddings da OpenAI — Anthropic não oferece uma).
# ---------------------------------------------------------------------------
class EmbeddingPort(Protocol):
    async def embed(self, textos: list[str]) -> list[list[float]]: ...


# ---------------------------------------------------------------------------
# Contextualização de chunk (técnica "contextual retrieval") — gera, numa
# única chamada por documento, um cabeçalho curto que situa cada chunk
# dentro do documento inteiro. Esse cabeçalho entra só no texto usado pro
# embedding — o `texto` original do chunk continua intacto no payload/exibição.
# Existe pra corrigir um caso real observado: um chunk de tabela técnica
# ("Dados técnicos: ponto de gota, densidade...") não menciona o nome do
# produto, então buscas que citam o produto puxam pra chunks descritivos e
# deixam o dado técnico de fora do ranking.
# ---------------------------------------------------------------------------
@dataclass
class ContextualizacaoResultado:
    contextos: list[str]
    # Metadados genéricos do documento inteiro (não por chunk) — sem schema
    # fixo de propósito: pode ser {"nome": ..., "categoria": ...} pra um
    # catálogo de produto ou {"participantes": [...], "data_reuniao": ...}
    # pra uma ata, a mesma chamada de LLM decide o que faz sentido pro
    # conteúdo. Usado pelo self-query (ver QueryAnalyzerPort) pra filtrar
    # busca por atributo estruturado, não só por similaridade semântica.
    metadados: dict


class ContextualizerPort(Protocol):
    async def contextualizar_chunks(
        self, texto_completo: str, chunks: list[str]
    ) -> ContextualizacaoResultado:
        """`contextos`: uma frase por chunk, na mesma ordem/quantidade de
        `chunks`. `metadados`: atributos genéricos do documento como um todo.
        Implementação devolve contextos vazios e metadados `{}` em caso de
        falha — quem chama trata isso como "sem contexto/metadado extra",
        não erro.
        """
        ...


# ---------------------------------------------------------------------------
# Reranking — segundo estágio de busca, depois da busca híbrida (vetor +
# palavra-chave) já ter trazido um conjunto maior de candidatos. Um
# cross-encoder lê query+chunk juntos (não em separado, como o embedding) e
# reordena por relevância de verdade — ganho de qualidade maior que qualquer
# ajuste do lado só da query (ver docs/decisoes/012).
# ---------------------------------------------------------------------------
class RerankerPort(Protocol):
    async def rerank(
        self, query: str, candidatos: list[dict], *, top_k: int
    ) -> list[dict]:
        """`candidatos`: resultados já buscados (cada um com `id`, `score`,
        `payload` — payload precisa ter `texto`). Retorna os `top_k` melhores
        reordenados, com `score` substituído pelo score do reranker. Se a
        chamada ao reranker falhar, a implementação deve devolver os
        primeiros `top_k` de `candidatos` sem reordenar — quem chama trata
        isso como "sem reranking desta vez", não erro fatal.
        """
        ...


# ---------------------------------------------------------------------------
# Self-query — traduz uma pergunta em linguagem natural em (a) uma busca
# semântica e (b) filtros estruturados sobre os metadados genéricos que o
# ContextualizerPort extraiu no upload (ver acima). Schema descoberto em
# runtime por projeto — quem chama não hardcoda nome de campo nenhum, então
# funciona pra qualquer tipo de conteúdo, não só "produto". Ver docs/decisoes/013.
# ---------------------------------------------------------------------------
@dataclass
class QueryAnalisada:
    busca_semantica: str
    filtros: dict


class QueryAnalyzerPort(Protocol):
    async def analisar_query(
        self, query: str, metadados_disponiveis: dict[str, list[str]]
    ) -> QueryAnalisada:
        """`metadados_disponiveis`: {chave: [valores de exemplo já vistos
        nos documentos deste projeto]} — descoberto dinamicamente, não é um
        schema fixo. Implementação só propõe filtro pra chave que exista em
        `metadados_disponiveis`; se não tiver certeza, devolve `filtros={}`
        e `busca_semantica=query` (equivalente a não ter self-query nessa
        busca). Em caso de falha, mesma coisa — nunca lança.
        """
        ...

