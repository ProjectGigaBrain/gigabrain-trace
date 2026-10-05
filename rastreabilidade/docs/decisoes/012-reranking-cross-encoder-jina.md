# 012 — Reranking com cross-encoder (Jina API) como 2º estágio de busca

## Contexto
Depois de corrigir o caso do "ponto de gota" com contexto por chunk + busca
híbrida (ver docs/decisoes/011), a pergunta natural foi: dá pra melhorar
ainda mais a qualidade do ranking com expansão de query (HyDE, multi-query)?

Pesquisamos antes de implementar (a pedido explícito, não decisão nossa).
Achado central, direto ao ponto do caso que motivou tudo isso: **"query
expansion methods (HyDE, multi-query) provide limited benefit for precise
numerical queries. HyDE underperforms vanilla dense retrieval"** — e
"ponto de gota = 250°C" é exatamente esse tipo de query. HyDE também tem
risco de puxar a busca pra direção errada se o LLM alucinar o documento
hipotético, e mede queda de ~5% de efetividade na média em benchmarks.

O que a literatura de produção aponta como maior ganho de qualidade depois
de busca híbrida não é do lado da query — é **reranking com cross-encoder**
como segundo estágio: recuperar um conjunto maior de candidatos e reordenar
lendo query+chunk juntos (não em separado, como embedding faz). Benchmark
citado: Recall@5 de 0.816 com reranking vs 0.695 só com RRF híbrido (+17%).

## Decisão
Nova porta `RerankerPort` + adapter `JinaRerankerAdapter`
(`jina-reranker-v3.5`, multilíngue, cobre PT-BR). Fluxo em
`buscar_documentos`: a busca híbrida já existente traz uma janela maior de
candidatos (`min(max(limite*3, 20), 30)`) em vez do `limite` final; o
reranker reordena esse conjunto por relevância real e só então corta pro
`limite` pedido. O `score` de cada resultado passa a ser o `relevance_score`
do cross-encoder, não mais o score frágil de fusão RRF.

**API hospedada, não modelo local — escolha deliberada.** Depois da dor de
cabeça com o footprint de memória do Docling (docs/decisoes/010), evitar
carregar mais um modelo (mesmo pequeno, ~500MB-1GB) no container pesou mais
que economizar uma chamada de rede. Comparamos:
- Cross-encoder local (torch/transformers já instalados via Docling) — de
  graça, mas mais um modelo residente no container.
- API hospedada (Cohere, Voyage, Jina) — zero footprint de memória, mas
  provedor novo, chave nova, custo por chamada.
- LLM como reranker via `gpt-4.1-mini` (zero dependência nova) — descartado:
  não é a técnica testada como "cross-encoder" na literatura, mais lento e
  caro por busca (chamada de LLM completa a cada pergunta do usuário, não
  só no upload como o contextualizador).
- A OpenAI não tem endpoint de rerank — checamos antes de decidir.

Jina venceu entre as APIs hospedadas: tier gratuito generoso o bastante pra
um protótipo (na casa de milhões de tokens/mês, 100 req/min — bem acima do
volume de teste deste projeto), cobertura multilíngue real (não só inglês),
e sem precisar validar cartão de crédito pra começar.

Modelo e chave saem 100% de env (`JINA_RERANKER_MODEL`, `JINA_API_KEY`) —
nenhum default hardcoded, mesmo padrão do resto da config (ver ADR 011 e a
regra geral do projeto: nada de modelo/prompt/parâmetro de tuning vive no
código).

## Consequências
- Toda busca em `base_conhecimento` (não só upload) agora depende de uma
  chamada de rede externa a mais — se a Jina cair ou a chave expirar, o
  adapter degrada de forma segura: loga warning e devolve os primeiros
  `limite` candidatos da busca híbrida sem reordenar (não derruba a busca).
- Adiciona latência por busca (uma chamada HTTP síncrona antes de devolver
  resultado) — aceitável pro volume de um protótipo; reavaliar se buscas
  ficarem perceptivelmente lentas.
- `httpx` passou de dependência de dev (só testes) pra dependência direta do
  projeto — é código de produção chamando a API da Jina agora, não só
  `TestClient`.
- Mesma ressalva do reranker no futuro: se o volume ou o custo da API
  crescerem, o mesmo modelo (`jina-reranker-v3.5` tem peso aberto) pode
  rodar local via `transformers` sem mudar `RerankerPort` nem
  `memoria_rag/service.py` — só trocar o adapter, exatamente o ponto de
  Ports & Adapters (ADR 008).
