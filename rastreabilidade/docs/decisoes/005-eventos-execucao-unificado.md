# 005 — Erro e guardrail na mesma tabela, por `tipo`

## Contexto
Um passo de execução pode falhar por dois motivos bem diferentes: uma
falha técnica (timeout, erro de API, schema inválido) ou um bloqueio
deliberado de política de segurança (PII detectado, prompt injection). Os
dois precisam de rastro, mas não deveriam exigir duas tabelas quase
idênticas.

## Decisão
`eventos_execucao` é uma tabela só, com `tipo` (`erro` | `guardrail`)
diferenciando os dois casos — mesmo padrão já usado em
`passos_execucao.tipo` e `uso_tokens.tipo_token`. `categoria` guarda a
classificação específica dentro do tipo; `detalhe` (JSONB) guarda o payload
estruturado que fizer sentido pra cada caso (stack trace vs. trecho que
disparou a política).

Ligada direto a `passo_execucao_id` — o próprio passo já sabe qual
tool/prompt estava envolvido, então não precisa duplicar essa referência
aqui.

## Consequências
- Uma consulta só responde "tudo que deu errado ou foi barrado nesse
  passo", sem UNION entre tabelas.
- `detalhe` como JSONB evita colunas nullable específicas de cada tipo.
