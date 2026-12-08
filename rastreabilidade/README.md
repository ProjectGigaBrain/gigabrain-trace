# gigabrain-trace — Rastreabilidade + Memória/RAG

Plataforma para múltiplos
agentes de IA: rastreabilidade completa de execução (Postgres) e memória +
RAG sobre documentos (Mem0 + Qdrant), atrás de dois serviços — nenhum
consumidor externo acessa banco ou vetor diretamente.

É o serviço de memória e rastreabilidade do
[GigaBrain](https://github.com/ProjectGigaBrain/gigabrain-api), que o usa
quando é iniciado com `--hub`. Como ligar os dois está no
[README da raiz](../README.md#uso-com-o-gigabrain); as decisões da
integração estão nas ADRs [016](docs/decisoes/016-integracao-gigabrain-rastreio.md),
[017](docs/decisoes/017-memoria-de-decisoes.md) e [018](docs/decisoes/018-mem0-no-twin.md).

## Arquitetura

![Arquitetura de Serviços](docs/architecture.webp)

- **Serviço de Rastreabilidade** — recebe eventos de execução (alta
  frequência, fire-and-forget) e grava nas 18 tabelas do Postgres.
- **Serviço de Memória/RAG** — busca síncrona (exposta ao LLM como
  `ferramenta`) + escrita assíncrona pós-turno (Mem0). Ingestão: parser leve
  pra `.md`/`.txt`, Docling sob demanda pra `.pdf`/`.docx` (ver
  [ADR 010](docs/decisoes/010-docling-hibrido-lazy.md)), contexto por chunk
  + metadados genéricos extraídos na mesma chamada de LLM (ADRs
  [011](docs/decisoes/011-busca-hibrida-contexto-chunk.md)/[013](docs/decisoes/013-self-query-metadados-genericos.md)).
  Busca: híbrida (vetor + palavra-chave) → self-query com fusão paralela →
  rerank por cross-encoder (ADRs
  [011](docs/decisoes/011-busca-hibrida-contexto-chunk.md)/[012](docs/decisoes/012-reranking-cross-encoder-jina.md)/[014](docs/decisoes/014-self-query-fusao-paralela.md)).

Schema completo (ER diagram + referência campo a campo de todas as 18
tabelas): [`Schema de Rastreabilidade.mhtml`](Schema%20de%20Rastreabilidade.mhtml)
— referência visual complementar, não fonte de verdade. O código
(`app/db/models/`) e as [ADRs](docs/decisoes/) mandam; abra o arquivo no
navegador (mhtml é suportado nativamente por Chrome/Edge) pra ver o
diagrama e os cards de referência.

## Stack

Python 3.11+, FastAPI, SQLModel + Alembic (Postgres/asyncpg), Mem0
(self-hosted), Qdrant, Docling, OpenAI (embeddings, contexto por chunk,
self-query), Jina (rerank — API hospedada, conta grátis).
## Como rodar

```bash
cp .env.example .env
# edite o .env — os dois obrigatórios que NÃO têm valor de exemplo pronto:
# - OPENAI_API_KEY (embeddings, contexto por chunk e self-query usam a API
#   da OpenAI mesmo que o LLM principal do agente seja outro)
# - JINA_API_KEY (rerank — conta grátis em https://jina.ai)
# Todo o resto (nomes de modelo, prompts, POSTGRES_PASSWORD) já vem com um
# valor de exemplo funcional no .env.example — troque se quiser, não
# precisa pra rodar. Nenhuma dessas variáveis tem default no código
# (`app/config.py`): sem elas, a app falha ao subir, de propósito.

docker compose up --build
```

A API sobe em `http://localhost:8002`. Documentação interativa (gerada
automaticamente pelo FastAPI) em `http://localhost:8002/docs`.

Em desenvolvimento (`APP_ENV=development`, o padrão do `.env.example`), as
tabelas são criadas automaticamente no start. Fora disso, use Alembic:

```bash
alembic revision --autogenerate -m "schema inicial"
alembic upgrade head
```

## Testes

```bash
docker compose up -d postgres   # os testes de bookkeeping precisam de Postgres real
docker exec <container_postgres> psql -U agentes -c "CREATE DATABASE agentes_db_test"  # só na 1a vez
pip install -e ".[dev]"
pytest
```

**Nunca aponte `TEST_DATABASE_URL` pro banco de dev** (`agentes_db`) — o
fixture `db_session` (`tests/conftest.py`) faz `drop_all()` no teardown de
cada rodada.

Os testes de `memoria_rag` usam adapters falsos (`tests/fakes.py`) — não
precisam de Mem0, Qdrant, Docling, Jina nem chave de API real. Ver
[`docs/decisoes/008-ports-and-adapters.md`](docs/decisoes/008-ports-and-adapters.md).

**Ao mexer numa Port** (mudar assinatura de método existente ou criar uma
nova) — `Protocol` não avisa em tempo de import se um fake ficou
desatualizado, só `pytest` rodando de verdade pega isso. Atualize o fake
correspondente em `tests/fakes.py` (e `tests/conftest.py` se for dependência
nova do `MemoriaRagService`) e rode a suíte antes de considerar a mudança
pronta — testar só via `curl`/Docker não é suficiente.

## Segurança

Nenhum dado sensível (senha, chave de API, connection string) fica no
código — tudo entra via variável de ambiente (`.env`, nunca commitado; veja
`.env.example` pro template). `app/config.py` é o único lugar que lê essas
variáveis.

## Estrutura

```
app/
  domain/ports.py           # interfaces: MemoryPort, VectorStorePort, DocumentParserPort,
                             # EmbeddingPort, ContextualizerPort, RerankerPort, QueryAnalyzerPort
  adapters/                 # implementação concreta de cada porta, uma subpasta por porta
    memory/                   # Mem0Adapter
    vectorstore/               # QdrantAdapter (busca híbrida vetor+palavra-chave)
    parsing/                    # DispatchingParserAdapter -> SimpleTextAdapter | DoclingAdapter
    embedding/                   # OpenAIEmbeddingAdapter
    contextualizacao/             # OpenAIContextualizerAdapter (contexto por chunk + metadados)
    reranking/                     # JinaRerankerAdapter
    selfquery/                      # OpenAISelfQueryAdapter
  db/models/                # as 18 tabelas, em 3 módulos (catalogo, projetos, execucao)
  catalogo/                 # endpoints de cadastro: projetos, modelos, sessões, agentes, prompts
  rastreabilidade/           # endpoints + lógica do Serviço de Rastreabilidade
  memoria_rag/                 # endpoints + lógica do Serviço de Memória/RAG
  main.py                       # composition root — só aqui se escolhe a implementação concreta de cada porta
docs/
  architecture.webp          # diagrama de arquitetura
  decisoes/                    # ADRs
migrations/                      # Alembic
scripts/                          # baseline de busca (run_baseline.js + compare_baselines.js) —
                                    # usado nas ADRs 013/014 pra medir antes/depois de mudança de retrieval
tests/
```
