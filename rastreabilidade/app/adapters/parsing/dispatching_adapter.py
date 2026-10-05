"""Implementa DocumentParserPort escolhendo o parser certo por formato —
leve (SimpleTextAdapter) pra md/txt, Docling só quando o formato realmente
precisa (pdf/docx). Ver docs/decisoes/010.

O `memoria_rag/service.py` continua falando só com DocumentParserPort — não
sabe (nem precisa saber) que por baixo existem dois parsers, nem que um
deles é construído tarde de propósito.
"""

from typing import Callable

from app.domain.ports import DocumentoParseado

FORMATOS_LEVES = {"md", "txt", "markdown"}


class DispatchingParserAdapter:
    def __init__(self, leve, rico_factory: Callable[[], object]) -> None:
        self._leve = leve
        self._rico_factory = rico_factory
        self._rico = None  # construído só na primeira vez que precisar — Docling
        # carrega modelo no __init__ (é o que pesa no container), não faz
        # sentido pagar esse custo se ninguém nunca mandar pdf/docx.

    async def parse_and_chunk(
        self, conteudo: bytes, *, formato: str, config: dict | None = None
    ) -> DocumentoParseado:
        if formato.lower() in FORMATOS_LEVES:
            return await self._leve.parse_and_chunk(conteudo, formato=formato, config=config)
        if self._rico is None:
            self._rico = self._rico_factory()
        return await self._rico.parse_and_chunk(conteudo, formato=formato, config=config)
