# Decisões de Arquitetura (ADRs)

Cada arquivo aqui é uma decisão de design discutida e fechada durante o
planejamento deste projeto — contexto, decisão tomada, e consequência. Servem
tanto de referência de engenharia quanto de material bruto pra seção de
metodologia do artigo.

| # | Decisão |
|---|---|
| [001](001-prompts-versionados.md) | Prompts são imutáveis e versionados por `chave` |
| [002](002-execucoes-snapshot.md) | `execucoes` guarda cópia (snapshot), não só FK |
| [003](003-uso-tokens-buckets.md) | Tokens: uma linha por tipo, nunca coluna fixa |
| [004](004-ferramentas-duas-camadas.md) | Ferramentas: capacidade (agente) x permissão (projeto) |
| [005](005-eventos-execucao-unificado.md) | Erro e guardrail na mesma tabela, por `tipo` |
| [006](006-documentos-mecanismo-nao-politica.md) | Versionamento de documento é decisão de quem chama, não da plataforma |
| [007](007-operacoes-vetoriais-unificado.md) | Uma tabela para bookkeeping de memória e de RAG |
| [008](008-ports-and-adapters.md) | Ports & Adapters só nas dependências voláteis (Mem0, Qdrant, Docling) |
| [009](009-mem0-isolamento-projeto.md) | Isolamento de projeto no Mem0 é determinístico, não decidido pelo modelo |
| [010](010-docling-hibrido-lazy.md) | Parser híbrido: leve por padrão, Docling sob demanda e sem visão |
| [011](011-busca-hibrida-contexto-chunk.md) | Contexto por chunk + busca híbrida (RRF) em `base_conhecimento` |
| [012](012-reranking-cross-encoder-jina.md) | Reranking com cross-encoder (Jina API) como 2º estágio de busca |
| [013](013-self-query-metadados-genericos.md) | Self-query com metadados genéricos extraídos no upload |
| [014](014-self-query-fusao-paralela.md) | Self-query: fusão em paralelo em vez de fallback condicional |
| [015](015-retomar-upload-travado.md) | Reenviar documento travado reprocessa, não devolve a linha quebrada |
| [016](016-integracao-gigabrain-rastreio.md) | Integração com o GigaBrain: rastreio por HTTP, opcional, sem bloquear a conversa |
| [017](017-memoria-de-decisoes.md) | Memória de decisões: registros curtos, só de acréscimo, sem LLM |
| [018](018-mem0-no-twin.md) | Mem0 como memória do Twin sobre o PO, e o que não se duplica |
