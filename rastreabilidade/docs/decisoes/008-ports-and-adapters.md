# 008 — Ports & Adapters só nas dependências voláteis

## Contexto
Clean Architecture completa (Entities/Use Cases/Interface
Adapters/Frameworks) isola tudo — inclusive o banco de dados e o framework
web — atrás de interfaces. Isso tem custo real de ceremônia (mais
arquivos, mais indireção) e só compensa quando a chance de troca é real.

## Decisão
Aplicar o padrão Ports & Adapters (interfaces em `app/domain/ports.py`, via
`typing.Protocol`) só nas integrações externas que já foram debatidas como
escolhas reais, com alternativa concreta considerada — começou com quatro
(Memória, Vetor, Parsing, Embeddings) e cresceu conforme o pipeline de
busca ganhou estágios novos:
- **Memória** — Mem0 hoje; alternativa considerada: construir a lógica de
  extração/conflito do zero.
- **Vetor de documentos** — Qdrant hoje; alternativa considerada:
  pgvector.
- **Parsing/chunking** — Docling hoje; alternativas consideradas:
  LlamaParse, Unstructured.
- **Embeddings** — OpenAI hoje (Anthropic não expõe API de embeddings).
- **Contextualização de chunk** — OpenAI (`gpt-4.1-mini`) hoje; qualquer LLM
  de chat serve (ver docs/decisoes/011).
- **Reranking** — API da Jina hoje; alternativas consideradas: cross-encoder
  local, Cohere/Voyage, LLM como reranker (ver docs/decisoes/012).
- **Self-query** — OpenAI (`gpt-4.1-mini`) hoje; qualquer LLM de chat serve
  (ver docs/decisoes/013).

**Não** se abstrai o Postgres nem o FastAPI. O schema já usa JSONB
extensivamente — trocar de banco relacional não seria "trocar um adapter",
seria redesenhar o schema; abstrair isso agora seria custo sem benefício
real.

Cada porta é um `Protocol`, não uma classe abstrata — não exige herança,
só que o adapter bata o formato (mais idiomático em Python pra este caso).
A escolha de qual implementação concreta entra atrás de cada porta é feita
uma vez só, no composition root (`app/main.py`).

## Consequências
- Trocar uma dessas peças = escrever um adapter novo + mudar uma linha no
  composition root. Nenhum outro arquivo muda.
- Ganho imediato (não só "no futuro"): os testes de `memoria_rag`
  (`tests/fakes.py`) rodam sem Mem0/Qdrant/Docling/Jina/chave de API reais.
- `rastreabilidade/service.py` fala com o Postgres direto via SQLModel,
  sem porta — decisão deliberada, não esquecimento.
- **Custo real, pago na prática**: mudar a assinatura de um `Protocol` (ex:
  `VectorStorePort.search` ganhar `query_texto`, ou adicionar `Contextualizer`/
  `RerankerPort`) não quebra `mypy`/import — `Protocol` não força
  implementação, então o fake correspondente em `tests/fakes.py` fica
  desatualizado *silenciosamente*, sem erro nenhum, até alguém rodar
  `pytest` de verdade (aconteceu duas vezes seguidas neste projeto: dois
  Ports novos foram adicionados e só testados via Docker/curl manual —
  `pytest` só rodou depois, por acaso, e pegou os fakes quebrados). Regra
  prática: **toda vez que uma assinatura de Port mudar ou um Port novo for
  criado, atualizar o fake correspondente em `tests/fakes.py` (e
  `tests/conftest.py` se for dependência nova do `MemoriaRagService`) e
  rodar `pytest` antes de considerar a mudança pronta** — não só o teste de
  integração manual via `curl`/Docker.
