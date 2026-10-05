# 001 — Prompts são imutáveis e versionados por `chave`

## Contexto
Prompts mudam com frequência durante o desenvolvimento de um agente, e é
comum precisar reverter uma mudança que piorou o comportamento, ou saber
exatamente qual texto gerou uma resposta específica de produção.

## Decisão
`prompts` não tem uma tabela de identidade separada de uma tabela de
versões. Em vez disso, cada edição é uma **linha nova**, nunca um `UPDATE`
no `template` de uma linha existente. Uma coluna `chave` (texto livre, ex.
`support_agent.system`) agrupa todas as versões do "mesmo" prompt lógico;
`versao` é sequencial dentro da mesma `chave`; `UNIQUE(chave, versao)`
impede duplicidade.

Para saber a versão em uso: `WHERE chave = X AND status = 'active'`.
Para ver o histórico completo: `WHERE chave = X ORDER BY versao`.

## Consequências
- Rollback é só marcar uma versão anterior como `active` de novo.
- Todo `passos_execucao.prompt_id` aponta pra uma versão imutável e
  específica — sempre dá pra reconstruir exatamente o que foi enviado ao
  modelo numa execução passada.
- Uma tabela a menos que o desenho inicial (identidade + versão
  separadas), sem perder histórico.
