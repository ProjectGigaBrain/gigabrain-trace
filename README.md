# gigabrain-trace

Serviço de **rastreabilidade e memória** do GigaBrain. Faz parte da organização
[ProjectGigaBrain](https://github.com/ProjectGigaBrain), junto com:

| Repositório | Conteúdo |
|---|---|
| [`gigabrain-api`](https://github.com/ProjectGigaBrain/gigabrain-api) | agentes, bancos, API REST, dashboard e avaliação |
| [`gigabrain-web`](https://github.com/ProjectGigaBrain/gigabrain-web) | aplicação web em que o PO conversa com o Gêmeo Digital |
| [`gigabrain-dataset`](https://github.com/ProjectGigaBrain/gigabrain-dataset) | reuniões e gabarito usados na avaliação |
| `gigabrain-trace` | este: rastreabilidade de execução e memória dos agentes |

O serviço tem duas partes:

- **Rastreabilidade:** registra cada chamada de LLM e cada mensagem entre agentes (Postgres).
- **Memória/RAG:** guarda as decisões do PO e os documentos anexados e os devolve aos agentes por busca
  (Qdrant), além da memória do Gêmeo sobre o PO (Mem0).

O código e a documentação completa estão em [`rastreabilidade/`](rastreabilidade/README.md).

## Uso com o GigaBrain

O GigaBrain funciona sem este serviço. Ele só é usado quando a API é iniciada com `--hub`:

```bash
# 1. sobe o serviço (Postgres, Qdrant e a API em http://localhost:8002)
cd rastreabilidade
cp .env.example .env        # preencha OPENAI_API_KEY e JINA_API_KEY
docker compose up --build

# 2. no gigabrain-api, aponta para ele
export GIGABRAIN_HUB_URL=http://localhost:8002
python main.py api --hub    # ou: python main.py chat --hub
```

As demais variáveis `GIGABRAIN_HUB_*` estão no
[README do gigabrain-api](https://github.com/ProjectGigaBrain/gigabrain-api#memory-and-traceability-service-optional).
Se o serviço cair, a conversa continua, e o que não foi enviado fica no log do próprio GigaBrain.

As decisões da integração estão registradas nas ADRs:

- [016](rastreabilidade/docs/decisoes/016-integracao-gigabrain-rastreio.md): rastreio por HTTP, opcional, sem bloquear a conversa.
- [017](rastreabilidade/docs/decisoes/017-memoria-de-decisoes.md): memória de decisões (registros curtos, só de acréscimo, sem LLM).
- [018](rastreabilidade/docs/decisoes/018-mem0-no-twin.md): Mem0 como memória do Gêmeo sobre o PO.
