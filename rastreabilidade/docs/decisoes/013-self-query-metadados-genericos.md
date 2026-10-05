# 013 — Self-query com metadados genéricos extraídos no upload

## Contexto
Depois do rerank (ADR 012), reavaliamos query expansion (HyDE/multi-query) e
self-query como próximos passos. Pra query expansion a pesquisa anterior já
tinha achado evidência contra (ver ADR 012); self-query ficou como aposta
mais promissora, e mais barata: a mesma chamada de LLM que já gera o
contexto por chunk no upload (`ContextualizerPort`, ver ADR 011) pode
devolver, na mesma resposta, atributos genéricos do documento — sem custo
de LLM extra no upload.

## Decisão
**Extração de metadados, genérica de propósito.** O prompt do
contextualizador ganhou uma segunda tarefa: extrair de 2 a 6 atributos que
façam sentido pro documento em questão, sem nomes de chave fixos no prompt
nem no código — o LLM decide `"categoria"`/`"fabricante"` pra uma ficha
técnica de produto, ou `"participantes"`/`"data_reuniao"` pra uma ata,
sem a plataforma saber a diferença. Guardado em `documentos.metadados`
(JSONB, mesmo padrão "mecanismo não política" do ADR 006) e espelhado no
payload do Qdrant com prefixo `meta_` (evita colisão com os campos fixos).

**Self-query descobre o schema em runtime, não declara upfront.**
Diferente do `SelfQueryRetriever` clássico do LangChain (que exige um
`AttributeInfo` declarado à mão por schema), `MemoriaRagService._metadados_disponiveis`
consulta o Postgres por projeto e monta `{chave: [valores de exemplo]}`
dinamicamente. O prompt do self-query (`OPENAI_SELFQUERY_PROMPT`) manda só
isso pro LLM, com a instrução explícita de nunca propor filtro pra chave
que não esteja na lista — trava contra alucinação de campo.

**Nunca deixa o self-query piorar a busca — versão inicial, substituída.**
A primeira versão só refazia a busca sem filtro se o filtro zerasse os
resultados. Isso não cobria o caso real que apareceu na medição abaixo
(filtro não zera, só exclui silenciosamente um documento relevante) — ver
**ADR 014**, que troca esse fallback condicional por rodar os dois ramos em
paralelo e fundir sempre, e também corrige uma conclusão errada que tinha
ficado registrada aqui (ver "Medido" abaixo, riscado).

## Metodologia de medição
Rodamos as mesmas 20 perguntas (`scripts/baseline_queries.json`) contra o
pipeline de produção antes e depois do self-query entrar no ar —
`scripts/run_baseline.js` salva `scripts/baseline_antes.json` /
`baseline_depois.json`, `scripts/compare_baselines.js` faz o diff.

## Medido
> **Correção (ver ADR 014):** o item abaixo sobre "qual notebook tem mais
> memória RAM?" estava errado — não foi o self-query que corrigiu a query,
> foi coincidência de score quase empatado (0.134 vs 0.133 — dentro da
> margem de ruído, não uma vitória clara). Rodando de novo com a fusão da
> ADR 014, essa mesma query volta a errar (UltraBook, não PowerBook) — ver
> a tabela completa na ADR 014. Deixado aqui riscado por transparência, não
> apagado.

- **Nenhuma das 20 queries piorou o `top1`** (documento/seção certo
  continuou certo em todos os casos onde já estava certo antes).
- ~~**Uma query corrigida de verdade**: "qual notebook tem mais memória RAM?"
  — antes respondia UltraBook X1 (8GB, errado); depois, PowerBook Pro 16
  (32GB, certo). O self-query filtrou pra só os chunks do catálogo de
  notebooks (`categoria=notebooks`), reduzindo de 10 pra 4 candidatos —
  com menos ruído de documentos de outra categoria competindo no rerank, o
  cross-encoder acertou.~~ Ver correção acima.
- **6 de 20 queries tiveram o filtro de categoria aplicado**, cortando o
  conjunto de candidatos de 10 pra 3-4 (perguntas sobre mouse/teclado
  filtraram pra só `acessorios.md`; perguntas sobre notebook filtraram pra
  só `catalogo-produtos.md`). Score do `top1` subiu em alguns casos (menos
  concorrência de chunks irrelevantes no rerank) e caiu ligeiramente em
  outros (poucos pontos, sem trocar o documento/seção escolhido).
- **Risco real encontrado, fora das 20 queries do baseline**: testando
  manualmente `"produtos de limpeza industrial"`, o self-query filtrou pra
  só `12.02.0032.pdf` (categoria `"Produto de limpeza industrial"`,
  minúsculo) e excluiu `12.02.0030.pdf`, que tem categoria equivalente mas
  com capitalização diferente (`"Produto de Limpeza Industrial"`) — o LLM
  extrator não normaliza esses valores entre documentos, e o match no
  Qdrant é exato. Não deu zero resultado (por isso o fallback de segurança
  não disparou), só ficou mais estreito do que deveria. **Corrigido na
  ADR 014** (fusão em paralelo em vez de fallback condicional).

## Consequências
- Toda busca em `base_conhecimento` ganha mais uma chamada de LLM
  (`gpt-4.1-mini`, síncrona) antes do embedding — soma à latência que o
  rerank (ADR 012) já adicionava. Aceitável pro volume de protótipo; se
  ficar perceptível, dá pra rodar embedding e self-query em paralelo
  (`asyncio.gather`) já que são independentes um do outro — não feito
  agora por não ser gargalo observado.
- **Metadados não são normalizados entre documentos.** O mesmo conceito
  (categoria de limpeza industrial) pode aparecer com grafias diferentes
  em documentos diferentes, porque cada upload roda a extração isolado, sem
  ver o que já foi extraído de outros documentos do projeto. Filtro exato
  nesse cenário pode excluir documento relevante silenciosamente (resultado
  não-vazio, então o fallback de "zerou, tenta sem filtro" não ajuda aqui).
  Mitigação futura, não implementada: normalizar valores conhecidos do
  projeto no prompt do contextualizador (mandar as chaves/valores já vistos
  nos outros documentos, pedir pra reusar quando o conceito for o mesmo) —
  mesma ideia de "descoberta em runtime" que o self-query já usa pro lado
  da busca, aplicada também no lado da extração.
- Documentos indexados antes desta mudança não têm `metadados` — self-query
  simplesmente não propõe filtro pra eles (`metadados_disponiveis` vazio
  pro projeto == comportamento idêntico a antes de existir self-query).
- `Documento.metadados` é uma coluna nova em tabela já existente — em dev,
  `create_all()` não faz `ALTER TABLE` (só cria tabela que falta). Rodamos
  `ALTER TABLE documentos ADD COLUMN metadados JSONB` manualmente; em
  produção isso seria uma migration do Alembic de verdade.
