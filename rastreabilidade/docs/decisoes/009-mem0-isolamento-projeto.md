# 009 — Isolamento de projeto no Mem0 é determinístico, não decidido pelo modelo

## Contexto
Mem0 não tem um campo nativo "projeto" — ele isola por `user_id` +
`agent_id` + `run_id`. Se o `agent_id` passado fosse o `agentes.id` cru
(que é global, reutilizado por vários projetos, de propósito — ver ADR 004),
duas execuções do mesmo agente em projetos diferentes poderiam recuperar
memória uma da outra.

## Decisão
Quem chama o `Mem0Adapter` (o `memoria_rag/service.py`, nunca o LLM
diretamente) usa `projetos_agentes.id` como `agent_id` do Mem0 — não
`agentes.id`. Como cada linha de `projetos_agentes` já é única por
combinação projeto+agente, isso garante isolamento por projeto de graça,
sem precisar de um campo extra no Mem0. Esse id é calculado a partir do
Postgres pelo nosso serviço, antes de qualquer chamada ao Mem0 — o filtro é
aplicado na camada de armazenamento do Mem0, não é o modelo "decidindo"
nada.

## Consequências
- Isolamento correto mesmo se dois projetos, por coincidência, usarem o
  mesmo `usuario_externo_id`.
- Segue a prática documentada pelo próprio Mem0 pra multi-tenant
  (aninhar `agent_id` hierarquicamente).
- Se um dia o Mem0 ganhar um conceito nativo de tenant, a mudança fica
  isolada dentro de `Mem0Adapter` — o resto do sistema não sabe nem
  precisa saber.
