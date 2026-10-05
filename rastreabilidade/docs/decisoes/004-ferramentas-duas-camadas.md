# 004 — Ferramentas: capacidade (agente) x permissão (projeto)

## Contexto
Um agente pode ser tecnicamente capaz de chamar uma ferramenta (ex.
`enviar_email`), mas nem todo projeto que reaproveita esse agente deve
necessariamente ter essa ferramenta habilitada.

## Decisão
Duas tabelas de ligação, não uma:
- `versoes_agente_ferramentas` — **capacidade**: o que essa versão do
  agente sabe/foi desenhada pra usar, independente de projeto.
- `projetos_agentes_ferramentas` — **permissão**: das ferramentas que o
  agente é capaz de usar, quais estão de fato liberadas pra um projeto
  específico.

## Consequências
- Impede que um projeto ligue uma ferramenta que o agente nunca foi
  desenhado pra chamar (guarda-corpo de integridade).
- O mesmo agente pode ter permissões diferentes em projetos diferentes sem
  duplicar o cadastro do agente.
- Custo: um join a mais nas consultas de "quais ferramentas esse
  projeto+agente realmente tem".
