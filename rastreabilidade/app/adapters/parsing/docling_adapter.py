"""Implementação de DocumentParserPort usando Docling — reservado pra
pdf/docx (ver DispatchingParserAdapter; .md/.txt vão pro SimpleTextAdapter,
bem mais leve).

Usa o HybridChunker (respeita estrutura do documento — títulos, seções,
tabelas — e ajusta ao limite de token do modelo de embedding por cima disso).
Ver docs/decisoes/010 pro porquê do OCR/visão desligados por padrão: o
pipeline de visão do Docling pede 6-8GB de memória (OCR sozinho, 2-4GB) —
carregar isso sem necessidade é o que estava pressionando o container.
Reative do_ocr caso precise processar PDF escaneado.

NOTE: a API do Docling muda entre versões (chunking já se moveu de módulo
mais de uma vez, e pipeline_options também). Confira `docling.chunking` /
`docling.datamodel.pipeline_options` na versão fixada no pyproject.toml
antes de rodar pela primeira vez.

Roda em thread separada (`asyncio.to_thread`) porque parsing de PDF é CPU-bound
e a lib não é async nativa.
"""

import asyncio
import hashlib
import tempfile
from pathlib import Path

from docling.chunking import HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from app.domain.ports import Chunk, DocumentoParseado


class DoclingAdapter:
    def __init__(self) -> None:
        pipeline_options = PdfPipelineOptions()
        pipeline_options.do_ocr = False  # liga só se for processar PDF escaneado
        pipeline_options.do_table_structure = True  # mantém extração de tabela, é leve
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
        )
        self._chunker = HybridChunker()

    async def parse_and_chunk(
        self, conteudo: bytes, *, formato: str, config: dict | None = None
    ) -> DocumentoParseado:
        return await asyncio.to_thread(self._parse_sync, conteudo, formato, config or {})

    def _parse_sync(self, conteudo: bytes, formato: str, config: dict) -> DocumentoParseado:
        with tempfile.NamedTemporaryFile(suffix=f".{formato}", delete=False) as tmp:
            tmp.write(conteudo)
            tmp_path = Path(tmp.name)
        try:
            resultado = self._converter.convert(tmp_path)
            doc = resultado.document
            texto_completo = doc.export_to_markdown()

            chunks: list[Chunk] = []
            for i, item in enumerate(self._chunker.chunk(doc)):
                texto = self._chunker.serialize(item) if hasattr(self._chunker, "serialize") else item.text
                titulo = None
                headings = getattr(item.meta, "headings", None) if hasattr(item, "meta") else None
                if headings:
                    titulo = headings[0]
                chunks.append(Chunk(texto=texto, indice=i, titulo_secao=titulo))

            hash_conteudo = hashlib.sha256(texto_completo.encode("utf-8")).hexdigest()
            return DocumentoParseado(
                hash_conteudo=hash_conteudo, texto_completo=texto_completo, chunks=chunks
            )
        finally:
            tmp_path.unlink(missing_ok=True)
