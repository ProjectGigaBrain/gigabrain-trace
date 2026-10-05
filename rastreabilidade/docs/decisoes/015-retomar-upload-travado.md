# 015 — Reenviar documento travado reprocessa, não devolve a linha quebrada

## Contexto
Bug real, achado em teste de verdade: upload de `0703580050.pdf` deu 500.
Log mostrava `openai.AuthenticationError: ... Your API key has expired` —
nada a ver com a página 8 do PDF (hipótese inicial de quem testou), a chave
da OpenAI tinha expirado. O contextualizador tem fallback seguro pra isso
(ADR 011), mas o embedding não — sem vetor não tem o que indexar, então o
504/500 ali é esperado, não um bug.

O bug de verdade estava um passo adiante: a linha em `documentos` já tinha
sido criada (`status="processando"`) antes do embedding falhar. Depois de
corrigir a chave, reenviar o mesmo arquivo bateria em
`enviar_documento`'s idempotência (`anterior.hash_conteudo == hash novo`) e
devolveria essa linha travada **sem reprocessar nada** — o documento nunca
seria de fato indexado, e ninguém saberia, porque a resposta parece sucesso.

## Decisão
A checagem de idempotência (`memoria_rag/service.py`) agora olha o
`status`, não só o hash:
- hash igual **e** `status == "indexado"` → idempotente de verdade, devolve
  sem reprocessar (comportamento antigo, ainda correto pro caso normal).
- hash igual **mas** `status` travado em `"processando"` → retoma
  processamento na mesma linha/versão (não cria versão nova pro mesmo
  conteúdo — isso violaria o próprio mecanismo de versionamento do ADR 006).
- hash diferente → cria versão nova, como sempre.

Teste novo (`test_enviar_documento_reprocessa_se_upload_anterior_nao_terminou`)
simula a falha real: processa com sucesso, força o status de volta pra
`"processando"` (como uma exceção no meio do processo teria deixado),
reenvia o mesmo conteúdo, confirma que reprocessou (mesmo id, `status`
volta a `"indexado"`, `qtd_chunks` preenchido de novo) em vez de devolver a
linha quebrada.

## Consequências
- Não cobre o caso em que a falha acontece **depois** do upsert no Qdrant
  (ex: erro ao salvar o `Documento` final, mas os pontos já foram
  escritos) — retomar reprocessaria e geraria pontos duplicados no Qdrant,
  já que `enviar_documento` sempre gera `uuid4()` novo pra cada ponto e não
  limpa os antigos antes de reinserir. Não aconteceu neste incidente (a
  falha foi antes do upsert), mas é uma lacuna real, não corrigida agora —
  precisaria de um `delete` por `documento_id` antes do upsert de retomada.
- Continua sem status `"erro"` de verdade — uma falha no meio do processo
  deixa a linha em `"processando"` pra sempre até alguém reenviar o mesmo
  conteúdo. Não há alerta nem retry automático.
