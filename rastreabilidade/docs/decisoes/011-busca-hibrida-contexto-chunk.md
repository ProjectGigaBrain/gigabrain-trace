# 011 — Contexto por chunk + busca híbrida (RRF) em `base_conhecimento`

## Contexto
Bug real, reproduzido em teste manual via o cliente de teste (`demo-agente-produtos`):
o agente não achava o "ponto de gota" de um produto (Graxa Multiuso de Grau
Alimentício), mesmo o dado estando no PDF indexado.

Investigando com um script ad-hoc rodando a busca vetorial direto contra o
Qdrant (fora da API, pra medir rank/score sem o corte do `limite`), achamos
a causa: o chunk com a resposta certa (seção "Dados técnicos" — uma tabela
crua: cor, ponto de gota, densidade, testes de bancada) **não menciona o
nome do produto em lugar nenhum do seu próprio texto**. Chunking é por
seção (heading-aware, ver ADR 010); o nome do produto só aparece no chunk
"Descrição do produto".

Quando a query do agente inclui o nome do produto (comportamento normal —
ele tenta ser específico), o embedding da busca puxa pra chunks
descritivos que citam o produto por extenso, e a tabela técnica — que TEM
a resposta mas não repete o nome do produto — fica pra trás. Medido: pra
`"ponto de gota Graxa Multiuso de Grau Alimentício"`, o chunk certo nem
entrava no top 20 de ~50 chunks do projeto. Com a query reduzida a só
`"ponto de gota"`, subia pra #4 — dentro do `limite=5` de então, mas raspando.

Isso é uma limitação conhecida de RAG por chunking ingênuo: o embedding de
um chunk só carrega o que está literalmente escrito nele, sem contexto do
documento em que vive.

## Decisão
Duas mudanças complementares, mantendo Ports & Adapters intacto — nenhuma
delas exigiu tocar `memoria_rag/service.py` além dos pontos de injeção:

**1. Contexto por chunk antes do embedding ("contextual retrieval").**
Nova porta `ContextualizerPort` + adapter `OpenAIContextualizerAdapter`
(`gpt-4.1-mini`, mesma família de modelo barato já usada pelo Mem0). Uma
única chamada por documento — não uma por chunk, pra não multiplicar
custo/latência em documento grande — manda o documento inteiro + todos os
chunks numerados, pede de volta uma frase curta de contexto por chunk.
Essa frase entra **só no texto usado pro embedding**; o `texto` armazenado
no payload do Qdrant (o que é exibido/devolvido) continua o chunk original,
intocado.

**2. Busca híbrida (vetor + full-text) via RRF.**
`QdrantAdapter.search()` ganhou um índice full-text (`TokenizerType.MULTILINGUAL`)
no campo `texto`, criado de forma idempotente em `ensure_collection` (fora do
`if not exists`, pra coleções que já existiam antes ganharem o índice sem
precisar recriar). Quando a busca recebe `query_texto`, ela roda a busca
vetorial e uma busca por palavra-chave (`MatchText`) em paralelo e funde os
dois rankings por Reciprocal Rank Fusion (`k=60`, constante convencional do
paper original, não tunada pra este projeto).

**3. `limite` da busca de documentos subiu de 5 pra 10.**
Efeito colateral observado do contexto por chunk: ele melhora TODOS os
chunks do documento certo ao mesmo tempo (o nome do produto entra no
embedding de cada um), então eles sobem juntos no ranking — um chunk "de
nicho" do mesmo documento (a tabela técnica) pode cair pra 9ª/10ª posição
mesmo com o documento certo dominando o topo do ranking. `limite=5` cortava
esse caso fora com frequência; 5→10 resolveu no teste real.

## Medido (mesmo bug, mesma query, antes/depois)
Query: `"ponto de gota Graxa Multiuso de Grau Alimentício"`.

| Etapa | Posição do chunk certo |
|---|---|
| Antes (chunking simples, `limite=5`) | fora do top 20 |
| Só contexto por chunk (sem mudar `limite`) | #10 de ~50 |
| Contexto por chunk + `limite=10` | incluído (10º de 10 retornados) |
| Teste end-to-end via `/api/chat` | resposta correta: "superior a 250°C" |

A busca híbrida (RRF) sozinha **não resolveu** esse caso específico: o
`MatchText` do Qdrant exige que todos os termos da query estejam no texto
indexado (é essencialmente AND), e a tabela técnica não contém "graxa" nem
"multiuso" — só "ponto de gota". Ela ajuda em queries mais curtas e
literais (termo técnico exato, código de produto), não nesse caso de query
composta e conversacional. Quem resolveu o caso relatado foi o contexto por
chunk.

## Consequências
- Upload de documento fica mais lento (chamada de LLM extra por documento,
  medido ~1-3s pra `gpt-4.1-mini` em documentos deste tamanho) e ganha um
  custo de LLM a mais — aceitável pro volume de um protótipo/artigo, a
  reavaliar se o volume de upload crescer muito.
- Documentos indexados **antes** desta mudança não têm o contexto no
  embedding — só ganham o benefício se forem reenviados (o upload é
  idempotente por hash de conteúdo, então republicar o mesmo arquivo sem
  mudança nenhuma não dispara reprocessamento; é preciso ou mudar o
  conteúdo ou remover o registro antes de reenviar).
- Índice full-text (`MatchText`, tokenizer `MULTILINGUAL`) trata termos por
  AND — não é uma busca "contém qualquer um dos termos", nem faz stemming
  robusto de português (plural, gênero). Suficiente pra reforçar termos
  técnicos exatos citados quase literalmente na query; não é um substituto
  de busca full-text de verdade (Elasticsearch/OpenSearch/Postgres FTS) se
  isso virar requisito real.
- `ContextualizerPort` falha de forma silenciosa e segura: se a chamada
  de LLM falhar ou devolver quantidade errada de contextos, cai pro chunk
  original sem contexto extra (loga warning, não derruba o upload).
