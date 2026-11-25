# 017 — Memória de decisões: registros curtos, só de acréscimo, sem LLM

## Contexto
No GigaBrain a conversa é uma lista de **rascunhos** (D1, D2...): o PO aprova um a um (cada aprovação
salva um requisito e a conversa continua), rejeita, restaura, ou muda um rascunho falando com o Twin ou
enviando mais uma reunião. Mas nada disso ficava registrado como decisão: um rascunho rejeitado ou
mudado só existia no log, sem o motivo em lugar legível, e uma conversa nova começava sem saber o que a
anterior tinha decidido. Queríamos que o que o PO aprovou, o que não aprovou e **por quê** (e o que mudou
de uma versão pra outra) ficasse numa memória que os agentes consultam, inclusive em conversas futuras.

O Mem0 não serve pra isso: ele reescreve e pode descartar detalhes ao extrair fatos, e um registro de
decisão precisa ser exato e auditável.

## Decisão
**O que se grava** (documentos do tipo `decisao`, texto curto montado por código, sem LLM — o mesmo
fato é sempre o mesmo texto):

| Registro | Quando | Chave |
|---|---|---|
| requisito aprovado | PO aprova um rascunho; motivo, quem decidiu, links, o **diff** em relação à versão anterior e o que mudou o rascunho antes | `decision:R3:v2` |
| rascunho rejeitado | botão (`DELETE .../drafts/{id}` com `reason` opcional) ou pedido ao Twin; as palavras do PO são o motivo | `decision:<conversa>:D3:rev1:rejected-N` |
| rascunho restaurado | PO desfaz a rejeição (anula o registro anterior) | `decision:<conversa>:D3:rev1:restored-N` |
| rascunho mudado | o PO falou (ou uma parte posterior da reunião corrigiu): o que mudou e por quê | `decision:<conversa>:D3:rev2:revised` |
| rascunho abandonado | a conversa fecha com ele pendente; motivo se o PO disse (`POST .../close` com `reason`) | `decision:<conversa>:D3:rev1:closed` |
| resumo da sessão | ao fechar a conversa: o que o PO pediu, desfecho dos rascunhos, o que ficou em aberto | `decision:<conversa>:summary` |
| anexo do PO | arquivo enviado no chat: o texto inteiro, como documento (tipo `outro`, com contextualização) | `attachment:<nome>` |

Só se acrescenta, nunca se edita: um requisito que muda ganha um registro novo ao lado do antigo, e uma
rejeição desfeita ganha um "restaurado" em vez de apagar o "rejeitado". O estado atual continua sendo o do
repositório do GigaBrain (fonte da verdade); a memória é o histórico. Isso evita ter que remover do Qdrant
os trechos de versões antigas, e dispensa o resumo por LLM. Repetir rejeição/restauração numera a chave
(`rejected-1`, `rejected-2`) pra não virar "versão 2" do mesmo registro, que deixaria os dois buscáveis.

**Metadados explícitos** (`tipo_registro`, `status_decisao`, `requisito`, `topicos`, `conversa`, `rascunho`,
`origem`...) e `contextualizar: false`: o registro já sabe o que é, então não paga a chamada de LLM do
contextualizador (só o embedding) e pode ser filtrado com exatidão. Anexos são o contrário: são longos e
livres, então usam a contextualização.

**Quando os agentes recebem memória** (busca só quando o Twin já ia consultar, mais uma vez na abertura):
- Ao abrir uma conversa: os registros mais recentes do projeto (`POST /documentos/recentes`, sem
  embedding nem LLM) vão na primeira mensagem do Twin: onde as últimas conversas pararam.
- Quando o Leader aciona um especialista: ele busca na memória (`POST /documentos/buscar`) a pergunta
  que recebeu, sem filtro decidido por nós (`filtros_metadados: {}` pula o self-query) e com corte
  de relevância. O trecho entra no prompt do especialista e vira fonte do requisito salvo.
- Os especialistas que revisam os rascunhos de uma **reunião** não buscam: uma busca por rascunho
  (embedding + rerank, ~1 s) tornaria uma reunião longa lenta demais.
- O prompt só ganha o parágrafo sobre memória quando há memória a entregar (versão própria do prompt).

**Bookkeeping:** `operacoes_vetoriais` guarda de uma busca só `point_id`, `score` e `ref` (`chave@vN`), nunca o texto
(ADR 018): o que o agente viu está no passo dele, junto com o prompt.

**Corte de relevância:** `score_minimo` vale sobre o score do reranker. Se ele falhou, o score que sobra
é o da fusão (~0,03) e não diz nada sobre relevância: quem pediu corte recebe **vazio** (`reranked`
marca os resultados). Num projeto com poucos registros, sem isso toda busca traria todos.

**O Critic aceita a memória como fonte.** O GigaBrain verifica cada requisito contra as fontes que ele
cita (a conversa, os especialistas, requisitos relacionados). Um requisito baseado num documento
recuperado seria reprovado como "sem fundamento" se o trecho não fosse fonte: o que a memória entregou
fica no log (`memory_recall`) e o Critic o lê de lá, como lê o resto.

## Consequências
- A qualidade da busca depende do embedding real e do corte (0,1) que ainda não foi calibrado.
- Não é "memória" no sentido do Mem0: não há consolidação, esquecimento nem resolução de conflito.
  Se uma decisão é revertida, há dois registros e quem lê (o agente) precisa ver a data.
- O resumo da sessão só existe se a conversa for **fechada**; como aprovar não fecha mais, uma
  conversa abandonada sem fechar deixa os registros por rascunho, mas não o resumo.
- Preferências do PO em linguagem solta ficam no Mem0, que registra e busca só a conversa (ADR 018); aqui, nada duplica.
- A mensagem "approval" que a API grava antes de chamar `Council.approve` fica fora do turno e não é
  rastreada (só ela; o resto da aprovação é).
- Organizar épicos (`POST /epics`) não é rastreado: não pertence a uma conversa.
