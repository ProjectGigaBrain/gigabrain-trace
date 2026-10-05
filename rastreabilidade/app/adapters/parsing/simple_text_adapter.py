"""Parser leve pra `.md`/`.txt` — sem nenhum modelo carregado, sem
dependência pesada. Existe porque o Docling (usado só pra pdf/docx) tem
pipeline de visão que pede 6-8GB de memória (mesmo OCR sozinho pede 2-4GB) —
ver docs/decisoes/010. Pra um markdown ou txt simples, isso é custo sem
ganho: um chunker por título já captura a maior parte do benefício de
"respeitar a estrutura do documento" sem carregar nada em memória.

Se o documento tiver título (`# `, `## `, ...), cada seção vira um chunk.
Sem título nenhum (.txt puro), agrupa parágrafos até um teto de caracteres.
"""

import hashlib
import re

from app.domain.ports import Chunk, DocumentoParseado

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$", re.MULTILINE)
_MAX_CHARS_SEM_TITULO = 1500


class SimpleTextAdapter:
    async def parse_and_chunk(
        self, conteudo: bytes, *, formato: str, config: dict | None = None
    ) -> DocumentoParseado:
        texto = conteudo.decode("utf-8", errors="replace")
        hash_conteudo = hashlib.sha256(texto.encode("utf-8")).hexdigest()

        if formato == "md" and _HEADING_RE.search(texto):
            chunks = self._chunk_por_titulo(texto)
        else:
            chunks = self._chunk_por_paragrafo(texto)

        return DocumentoParseado(hash_conteudo=hash_conteudo, texto_completo=texto, chunks=chunks)

    def _chunk_por_titulo(self, texto: str) -> list[Chunk]:
        posicoes = [m.start() for m in _HEADING_RE.finditer(texto)] + [len(texto)]
        titulos = [m.group(2).strip() for m in _HEADING_RE.finditer(texto)]
        chunks = []
        for i, (inicio, fim) in enumerate(zip(posicoes, posicoes[1:])):
            secao = texto[inicio:fim].strip()
            if secao:
                chunks.append(Chunk(texto=secao, indice=len(chunks), titulo_secao=titulos[i]))
        if not chunks:  # texto antes do primeiro título, se houver
            chunks.append(Chunk(texto=texto.strip(), indice=0, titulo_secao=None))
        return chunks

    def _chunk_por_paragrafo(self, texto: str) -> list[Chunk]:
        paragrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
        chunks: list[Chunk] = []
        atual = ""
        for p in paragrafos:
            candidato = f"{atual}\n\n{p}" if atual else p
            if len(candidato) > _MAX_CHARS_SEM_TITULO and atual:
                chunks.append(Chunk(texto=atual, indice=len(chunks)))
                atual = p
            else:
                atual = candidato
        if atual:
            chunks.append(Chunk(texto=atual, indice=len(chunks)))
        return chunks or [Chunk(texto=texto.strip(), indice=0)]
