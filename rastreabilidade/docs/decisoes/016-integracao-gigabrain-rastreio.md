# 016 — Integração com o GigaBrain: rastreio por HTTP, opcional, sem bloquear a conversa

## Contexto
O GigaBrain (sistema multiagente de requisitos, outro repositório: `ProjectGigaBrain/gigabrain-api`) precisa que cada agente deixe
rastro na nossa plataforma. Ele é síncrono (SQLite, cliente de LLM síncrono) e é de outro autor:
a integração tem que ser pequena do lado dele, opcional, e nunca pode derrubar uma conversa.

Ao desenhar, três limites do nosso lado apareceram:
1. Os ids eram sempre gerados pelo servidor. Um cliente que envia em segundo plano não pode esperar
   o id da execução pra ligar o passo a ela, nem deixar o relógio do servidor marcar a hora em que o
   evento chegou em vez da hora em que aconteceu.
2. A `chave` de `documentos` era única globalmente: dois projetos do GigaBrain têm o seu "R1", e o
   segundo herdava a versão (e o conteúdo) do primeiro — um vazamento entre projetos.
3. Não havia endpoint pra registrar agente, versão de agente nem prompt.

## Decisão
**Do nosso lado (esta plataforma):**
- `id` e `iniciado_em` opcionais em sessão, execução e passo. Reenviar o mesmo `id` devolve a linha
  existente (idempotente). Tokens e eventos do passo vão dentro dele (`tokens`, `eventos`), na mesma
  transação: uma ida e volta por chamada de LLM.
- `POST /agentes`, `/agentes/{id}/versoes`, `/prompts`, `PATCH /sessoes/{id}`. Todos idempotentes.
  `/prompts` procura o texto entre **todas** as versões da chave (não só a última): um agente que
  alterna entre duas variações do mesmo prompt não cria versão nova a cada alternância (ADR 001).
- `documentos`: unicidade `(projeto_id, chave, versao)` e busca da última versão por projeto.
  Em bancos já criados o `create_all` não altera a restrição: rodar
  `ALTER TABLE documentos DROP CONSTRAINT documentos_chave_versao_key;`
  `ALTER TABLE documentos ADD CONSTRAINT documentos_projeto_id_chave_versao_key UNIQUE (projeto_id, chave, versao);`
- `POST /documentos/buscar`: `passo_execucao_id` opcional (sem passo, sem bookkeeping).

**Do lado do GigaBrain (pacote `gigabrain/hub/`, desligado por padrão):**
- Liga com `--hub` + `GIGABRAIN_HUB_URL`. `GIGABRAIN_HUB_TRACE=0` / `GIGABRAIN_HUB_MEMORY=0`
  desligam cada parte. Só `chat` e `api` aceitam; `evaluate` e `demo` nunca ligam (a memória
  contaminaria uma rodada com a anterior).
- Dois pontos únicos de entrada, já existentes: `Agent.call_llm` (toda chamada de LLM) e
  `Recorder.record` (toda mensagem entre agentes).
- Mapeamento: conversa → sessão (continua aberta depois de aprovar; fecha ao fechar a conversa); uma ação do PO
  (mensagem, reunião, aprovação, rejeição, fechamento) → execução do Twin, e cada agente que ele aciona →
  execução filha (`execucao_pai_id`); chamada de LLM → passo `llm_call` com prompt versionado,
  mensagens, resposta e tokens; mensagem entre agentes → passo `handoff` / `reasoning` / `message` /
  `repository`; busca na memória → passo `retrieval`; decisão gravada → passo `memory_write`.
- Envio em segundo plano, numa fila única, na ordem em que aconteceu; ids determinísticos
  (`uuid5`) pra projeto, sessão, agente e prompt, então reenviar não muda nada. Falha do serviço:
  tenta de novo duas vezes e descarta, com um aviso (não um por passo). O log do próprio GigaBrain
  (`log.db`, `logs/*.jsonl`) guarda tudo, então nada se perde de vez.
- Se o serviço não responde ao abrir a conversa, ela roda sem o hub.

## Consequências
- Prompt com memória é uma versão própria (`gigabrain.twin` v2): dá pra comparar execuções com e
  sem memória pelo `prompt_id`.
- O projeto do GigaBrain vira o projeto `gigabrain:<id>` aqui; renomear o projeto lá não muda o id.
- Não há autenticação no serviço (o token só é enviado se configurado): fora do localhost, falta
  exigir e validar um token.
- Se o processo do GigaBrain cai com itens ainda na fila, eles se perdem do lado de cá (continuam no
  log dele). Não há reenvio a partir do log.
- Os passos do GigaBrain (`message`, `repository`, `reasoning`) ampliam o vocabulário de
  `passos_execucao.tipo`, que já era texto livre.
