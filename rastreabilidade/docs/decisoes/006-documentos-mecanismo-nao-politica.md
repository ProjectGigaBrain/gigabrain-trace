# 006 — Versionamento de documento é decisão de quem chama, não da plataforma

## Contexto
Documento enviado de novo pode ser: (a) o mesmo conteúdo por engano —
deveria ser ignorado; (b) uma correção do mesmo documento lógico — deveria
virar nova versão; (c) um documento genuinamente diferente. A plataforma
não tem como adivinhar qual das três é a intenção de quem está enviando.

## Decisão
Princípio geral do projeto: **a plataforma oferece mecanismo, não impõe
política**. Aplicado aqui:
- `documentos` segue o mesmo padrão de `prompts` (`chave` + `versao`,
  nunca `UPDATE`, sempre nova linha).
- `hash_conteudo` (sha-256 do texto extraído/normalizado, não do arquivo
  bruto) é calculado e exposto, mas só dispara um comportamento automático
  óbvio: mesmo `chave` + mesmo hash = não reprocessa (dedup exata, evita
  gasto de embedding à toa).
- Decidir se um novo envio é "nova versão de X" ou "documento
  independente" é explícito de quem chama o endpoint (passando ou não uma
  referência à versão anterior) — a plataforma nunca infere isso por
  nome de arquivo ou heurística própria.

## Consequências
- Nenhum workflow de negócio fica hardcoded na plataforma — diferentes
  agentes/projetos podem ter políticas de versionamento diferentes sem
  exigir mudança de schema.
- `status` em `documentos` reflete só o estado técnico do pipeline
  (`enviado`/`processando`/`indexado`/`erro`), nunca um julgamento de
  "ativo" vs. "obsoleto" — isso também fica com quem consome.
