# 003 — Tokens: uma linha por tipo, nunca coluna fixa

## Contexto
Provedores de LLM não têm o mesmo vocabulário de tokens: além de
entrada/saída, existem tokens de cache (leitura/escrita), e provedores
futuros podem introduzir tipos novos (ex. tokens de imagem, de raciocínio).
Colunas fixas (`tokens_entrada`, `tokens_saida`, ...) exigiriam uma
migration a cada tipo novo.

## Decisão
`uso_tokens` tem uma linha por `(passo_execucao_id, tipo_token)`, com
`tipo_token` como texto livre (`entrada`, `saida`, `cache_leitura`,
`cache_escrita`, ...) e `quantidade` como o valor. Custo é sempre calculado
em tempo de leitura, juntando com o snapshot de preço vigente em
`custos_modelo` — nunca armazenado fixo em lugar nenhum.

## Consequências
- Novo tipo de token de um provedor = novo valor possível na coluna, zero
  migration.
- Consulta de custo por execução/sessão/projeto é sempre um `SUM` com
  `GROUP BY` diferente sobre a mesma tabela — nenhuma tabela de agregação
  redundante pra manter sincronizada.
