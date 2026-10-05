# 014 — Self-query: fusão em paralelo em vez de fallback condicional

## Contexto
A ADR 013 implementou self-query com um fallback simples: roda a busca com
o filtro estrutural extraído da query; se der zero resultado, refaz sem
filtro. Isso não cobre o caso real encontrado num teste manual (não fazia
parte do baseline de 20 queries): dois PDFs de produtos de limpeza
industrial têm categoria conceitualmente igual mas grafia diferente
(`"Produto de limpeza industrial"` vs `"Produto de Limpeza Industrial"`) —
o match do Qdrant é exato, então filtrar por uma delas exclui a outra **sem
zerar a busca**, e o fallback nunca dispara porque a condição dele é "zero
resultados", não "resultado suspeito".

Perguntamos: qual é o jeito certo de combinar busca filtrada com busca sem
filtro? Pesquisamos antes de implementar (mesmo padrão de rigor da ADR 012).
Achado: é um padrão nomeado e documentado — LangChain chama de
`MergerRetriever`/"LOTR" ou `EnsembleRetriever`, que "agrega a precisão do
retriever com metadado e a abrangência do retriever semântico puro...
respostas mais robustas em casos onde uma estratégia falha sozinha", com
fusão via Reciprocal Rank Fusion e reranking como estágio final. Não é uma
invenção nossa — é o próximo passo natural depois de ter os dois
ingredientes (self-query da ADR 013, RRF que o `QdrantAdapter` já fazia
pra vetor+palavra-chave desde a ADR 011).

## Decisão
Quando o self-query propõe algum filtro, `buscar_documentos` roda dois
ramos **em paralelo** (`asyncio.gather`) contra o Qdrant — mesma
`busca_semantica`, mesma janela de candidatos:
- **ramo filtrado**: `filtro_base + filtro_meta` (precisão)
- **ramo sem filtro**: só `filtro_base` (cobertura)

Os dois são fundidos por RRF *por posição* (não pelos scores brutos, que
já são RRF de outra fusão internamente — ver `_fundir_por_rrf` em
`service.py`), mesma constante `k=60` já usada no `QdrantAdapter`. Um ponto
que aparece nos dois ramos (filtro correto, caso comum) soma pontuação dos
dois e sobe; um que só existe no ramo sem filtro (filtro excluiu ele por
engano) ainda entra na lista, só que mais pra trás — nunca mais some da
busca só por causa de uma grafia diferente no metadado.

O reranker (ADR 012) continua sendo o estágio final, agora sobre o
conjunto fundido — ele que decide de verdade o que sobe pro topo.

Custo: quando o self-query propõe filtro, dobra a chamada ao Qdrant (busca
vetorial local, poucos ms) — **não** dobra chamada de LLM nenhuma (a
análise do self-query já tinha rodado uma vez só, antes da fusão).

## Medido — refazendo as mesmas 20 queries pela 3ª vez
`scripts/run_baseline.js` salvou `scripts/baseline_depois_fusao.json`;
`scripts/compare_baselines.js` fez o diff contra os dois estados anteriores
(`baseline_antes.json`, `baseline_depois.json` — ver ADR 013). Comparamos
três estados: sem self-query (ADR 011/012 puro), self-query com fallback
condicional (ADR 013), self-query com fusão paralela (esta ADR).

| | sem self-query | fallback condicional | fusão paralela |
|---|---|---|---|
| `top1` idêntico ao "sem self-query", nas 20 queries | — | 19/20 | **19/20** |
| queries com resultado cortado (<10) | 0/20 | 6/20 (3-4 resultados) | **0/20** (sempre 10) |
| exclui documento por grafia diferente de metadado (teste manual, fora das 20) | não se aplica (sem filtro) | **sim** (bug) | **não** (corrigido) |

A fusão devolve exatamente o mesmo `top1` que "sem self-query nenhum" em
19 das 20 perguntas — incluindo a Q5 ("qual notebook tem mais RAM?"), que
o fallback condicional tinha "acertado" por coincidência de score quase
empatado (ver correção na ADR 013). Ou seja: **pro conjunto de 20 queries
testado, self-query com fusão não muda o resultado de nenhuma busca
individual de documento único** — seu valor medido está inteiramente no
caso de categoria-cruzada que o fallback condicional deixava passar (teste
manual, não coberto pelas 20 queries originais).

Isso é uma conclusão honesta, não o resultado que esperávamos: self-query
com fusão é uma rede de segurança contra um modo de falha específico
(metadado com grafia inconsistente entre documentos), não uma técnica que
melhorou a precisão nas buscas simples do baseline. Continua valendo a
pena por ser praticamente de graça (sem chamada de LLM extra) e por
eliminar um jeito real de perder resultado relevante silenciosamente — mas
não é o "upgrade de precisão" que a Q5 tinha sugerido erroneamente antes.

## Consequências
- **Correção pós-medição**: o "erro" no `top1` de "qual notebook tem mais
  RAM?" (chunk do UltraBook ranqueado acima do PowerBook) parecia, a
  primeira vista, uma limitação da busca em comparação/agregação entre
  documentos. Testamos pelo `/api/chat` de verdade (não só
  `/documentos/buscar` cru) e o agente respondeu certo (PowerBook Pro 16,
  32GB) mesmo com o `top1` "errado" — porque `buscar_documentos` devolve
  os `limite` (10) melhores chunks, não só o primeiro, e os 3 notebooks
  estavam todos dentro desse conjunto. Quem compara é o LLM que recebe a
  lista inteira como resultado da ferramenta, não o ranking de retrieval.
  **`top1` sozinho não é a métrica certa pra julgar se uma busca serviu ao
  agente** — o que importa é se o conjunto de candidatos devolvido contém
  a informação necessária, não qual deles veio primeiro. Registrado aqui
  pra não repetir o mesmo erro de diagnóstico em medições futuras.
- A raiz do problema (metadado não normalizado entre documentos, ver
  Consequências da ADR 013) continua sem correção — a fusão é rede de
  segurança pro sintoma (exclusão silenciosa), não conserta a causa
  (grafias diferentes pro mesmo conceito). Normalizar na extração
  continua como mitigação futura em aberto.
- Quando o self-query não propõe filtro nenhum (query genérica, sem menção
  a categoria/nome/etc.), o comportamento é idêntico a antes da ADR 013 —
  só um `_metadados_disponiveis` a mais consultado no Postgres e uma
  chamada de LLM a mais pra confirmar que não há filtro a aplicar.
