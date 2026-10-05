# 010 — Parser híbrido: leve por padrão, Docling sob demanda e sem visão

## Contexto
Rodando a plataforma em ambiente com recurso limitado (WSL2/Docker Desktop),
o container `app` ficava em ~650-740MB de memória logo no startup — antes de
processar qualquer documento. Investigando, achamos a causa: o Docling
registra o pipeline de visão (`granite_vision_v4`) já na construção do
`DocumentConverter()`, mesmo sem nenhum PDF ter chegado ainda. O pipeline de
visão do Docling pede **6-8GB** de memória; OCR sozinho, **2-4GB** — bem acima
do teto de 2GB que colocamos no container (ver ADR sobre o resource limit).
Isso deixava o processo frágil: qualquer pico real de uso (upload de PDF
complexo) tinha margem pra estourar o limite e derrubar não só o container
mas, num ambiente já instável, a VM do Docker Desktop inteira.

## Decisão
Duas mudanças, mantendo a arquitetura de Ports & Adapters intacta:

1. **`DispatchingParserAdapter`** escolhe o parser por formato: `.md`/`.txt`
   vão pro `SimpleTextAdapter` (chunking por título/parágrafo, zero modelo
   carregado); só `.pdf`/`.docx` vão pro Docling — que é onde ele realmente
   ganha da alternativa leve (layout complexo, tabela, scan).
2. **Docling é construído tarde** (`rico_factory`, não uma instância pronta)
   — só na primeira vez que um pdf/docx de verdade chega. Se ninguém nunca
   mandar PDF numa sessão, o custo de memória do Docling nunca é pago.
3. Quando o Docling É usado, **OCR e visão ficam desligados por padrão**
   (`PdfPipelineOptions(do_ocr=False)`) — reativar caso vá processar PDF
   escaneado de verdade, sabendo que isso volta a pedir memória de verdade.

Referência de mercado: a prática recomendada é "comece com um conversor
leve (MarkItDown/similar) pra fonte simples; suba pro Docling quando
tabela/scan/layout complexo começarem a degradar a qualidade" — é
exatamente essa a régua usada aqui.

## Consequências
- Container inicia leve; só paga o custo do Docling quando (e se) for
  usado.
- `memoria_rag/service.py` não muda nada — ainda só conhece
  `DocumentParserPort`, não sabe que agora tem dois parsers por trás nem
  que um deles carrega tarde.
- PDF escaneado vai precisar de `do_ocr=True` explícito (hoje não exposto
  via API — ficaria em `documentos.config_ingestao`, já preparado pra isso,
  mas sem implementação ainda).
