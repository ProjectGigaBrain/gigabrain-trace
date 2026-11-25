# 018 — Mem0 como memória do Twin sobre o PO, e o que não se duplica

## Contexto
O ADR 017 deixou o Mem0 de fora: o GigaBrain não tem usuário, e o Mem0 reescreve o que extrai, o que
não serve para registro de decisão. Mas há uma classe de coisa que não é registro nem documento e que
o agente que conversa com o PO (o Twin) ganha em lembrar: preferências, contexto do negócio, jeito de
trabalhar ("prefere respostas curtas", "o ano fiscal fecha em março"). Isso é o que o Mem0 faz bem:
extrai fatos curtos de uma conversa, atualiza o que mudou e esquece o que foi desdito.

## Decisão
**Divisão do que vai pra onde — e por que não se duplica:**

| | Base vetorizada (`base_conhecimento`) | Mem0 (`memoria_agente`) |
|---|---|---|
| O que guarda | registros exatos de decisão e os trechos dos anexos | fatos curtos sobre o PO e o projeto, extraídos da conversa |
| Quem escreve | o código do GigaBrain, sem LLM (anexos: contextualização por LLM) | o Mem0, com um LLM, a cada turno de conversa |
| Natureza | histórico: só se acrescenta; é a autoridade sobre decisões | aproximada: consolida, atualiza e esquece |
| Entra no prompt como | `memory` (abertura) e trechos do especialista consultado | `po_memory` (a cada mensagem do PO) |

Alimentar as duas com a mesma coisa custaria uma chamada de LLM a mais por turno, mandaria ao Twin o
mesmo dado duas vezes e, pior, versões que podem se contradizer: o Mem0 atualiza e esquece, os
registros só acrescentam. Então:
- o Mem0 recebe **só a conversa** entre o PO e o Twin. Não recebe aprovações, rejeições, reuniões
  nem anexos (esses ficam exatos na outra base);
- cada turno vai com a mensagem anterior do Twin como contexto ("sim" só significa algo ao lado da
  pergunta). Aprovar ("approved") não é turno de conversa e não vai;
- o prompt do Twin diz que, em decisão, o **registro prevalece** sobre o fato do Mem0; um fato que
  parece velho ou contradiz um registro, ele pergunta ao PO;
- os fatos do Mem0 **não** são fonte para o Critic: são contexto, não origem de requisito.

Uma sobreposição é inevitável e aceita: "rejeite o D2, fora do escopo" está na fala (o Mem0 pode
extrair "relatórios fora do escopo") e também no registro de rejeição.

**Quando:** a cada mensagem do PO, o Twin recebe os fatos que cabem nela (uma busca por embedding,
sem LLM); depois de responder, o turno vai pro Mem0 em segundo plano. Fato com score abaixo de
`GIGABRAIN_HUB_PERSON_MIN_SCORE` (0,2, ainda sem calibrar) não entra.

**Identidade:** `usuario_externo_id` = `GIGABRAIN_HUB_USER` (não há login: um PO por instalação, por
enquanto). `projeto_agente_id` = id determinístico por projeto (`uuid5` de projeto + "twin"), igual em
todas as conversas do projeto e diferente entre projetos: é o isolamento do ADR 009. A plataforma só
usa esse id como chave do Mem0 e não o valida contra `projetos_agentes` (nenhuma rota cria essa
associação ainda).

**A nota no prompt do Twin** passa a existir sempre que a memória está ligada, mesmo antes de haver
passado: o histórico de uma conversa é reenviado a cada mensagem, e o prompt não pode mudar no meio.

**Fila com duas pistas.** Escrever no Mem0 (um LLM) e subir um anexo (outro LLM) leva segundos. A pista
rápida leva o rastro; a lenta leva toda escrita na memória e, antes de cada trabalho, espera a rápida
esvaziar (ele aponta pra um passo que a rápida ainda está enviando). Sem isso, uma escrita lenta segurava
o rastro e fazia a busca seguinte perder o vínculo com o seu passo.

**Bookkeeping (`operacoes_vetoriais`):** numa **busca** guarda só `point_id`, `score` e, pra documento,
`ref` (`chave@vN`), nunca o texto: ele já está no Qdrant e, no passo do agente, junto com o prompt que o
recebeu. Numa **escrita** do Mem0 guarda o que ele decidiu (ADD/UPDATE/DELETE e o fato extraído), a única
trilha de uma extração feita por LLM. `passo_execucao_id` passou a ser opcional em `/memoria/*`.

## Consequências
- Cada turno de conversa custa uma chamada de LLM do Mem0 (mais embeddings). `GIGABRAIN_HUB_PERSON_MEMORY=0`
  desliga só isso e mantém as decisões e os documentos.
- O que o Mem0 guarda é opaco para nós: não controlamos o que ele extrai. O ADD/UPDATE fica no
  bookkeeping, mas a qualidade depende do modelo e do prompt interno do Mem0.
- O corte de 0,2 e a utilidade real dos fatos ainda não foram medidos: depende de rodar com a chave real.
- Um PO por instalação: dois POs no mesmo projeto compartilham o mesmo Mem0 até existir usuário.
- Um fato do Mem0 já extraído **não é apagado** quando o registro correspondente é revertido; vale o
  que o prompt manda (o registro prevalece).
- O Mem0 instalado é a 2.1.0. Nela o número máximo de resultados da busca chama-se `top_k`; o `limit=` que o
  adaptador passava era engolido por `**kwargs` e a busca devolvia até 20 resultados em vez de 5. O adaptador
  agora escolhe o nome pela assinatura da versão instalada. O score dessa versão é híbrido (semântico, palavra-chave e
  entidades) e ela já corta em 0,1 por padrão, então o corte de 0,2 do GigaBrain é só uma primeira estimativa.
- A extração e a busca do Mem0 **nunca rodaram com chave real** neste projeto: só o encanamento (testes com fakes e a
  inicialização do Mem0 real no start). Isso é o primeiro ponto a conferir com a chave da OpenAI.
