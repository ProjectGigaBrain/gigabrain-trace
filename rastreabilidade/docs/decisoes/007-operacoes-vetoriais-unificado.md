# 007 — Uma tabela para bookkeeping de memória e de RAG

## Contexto
Memória pessoal (Mem0) e busca em documentos (Qdrant direto) são
conceitualmente diferentes — uma é dinâmica e gerenciada por um LLM
auxiliar, a outra é estática e gerenciada diretamente por nós. Mas o
registro de rastreabilidade de "o que foi tocado no Qdrant, quando, com
que relevância" é estruturalmente idêntico nos dois casos.

## Decisão
`operacoes_vetoriais` é uma tabela só, com `colecao_qdrant`
(`memoria_agente` | `base_conhecimento`) e `operacao` (`leitura` |
`escrita`) diferenciando os casos. `resultados` (JSONB) guarda uma lista de
`{point_id, score}` — uma linha por operação, granularidade por resultado
dentro do JSON (não uma linha por chunk/memória tocado).

## Consequências
- Evita duas tabelas quase idênticas por causa de uma diferença conceitual
  que não muda a estrutura do dado rastreado.
- `resultados` como JSONB preserva o score individual de cada ponto
  retornado numa busca com múltiplos resultados, sem explodir o número de
  linhas.
