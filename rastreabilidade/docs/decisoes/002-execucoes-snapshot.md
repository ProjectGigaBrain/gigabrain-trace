# 002 — `execucoes` guarda cópia (snapshot), não só FK

## Contexto
Um agente pode ser reconfigurado (nova versão, novo projeto associado)
depois que uma execução já rodou. Se `execucoes` só guardasse chaves
estrangeiras pra `projetos`/`agentes`/`versoes_agente`, uma mudança nesses
registros mudaria retroativamente "o que parece ter rodado" numa execução
antiga — quebra de auditoria.

## Decisão
`execucoes.projeto_id`, `execucoes.agente_id` e `execucoes.versao_agente`
são **cópias** dos valores no momento da execução (não apenas FKs). Mantém-se
também `versao_agente_id` como FK opcional, só pra permitir join fácil com a
configuração completa daquela versão, quando ela ainda existir.

## Consequências
- Uma execução sempre "prova" o que rodou de verdade, mesmo que o cadastro
  de origem mude ou seja removido depois.
- Custo: duplicação de dado entre `execucoes` e `versoes_agente` — aceitável
  porque o propósito das duas tabelas é diferente (uma é auditoria imutável,
  a outra é configuração viva).
