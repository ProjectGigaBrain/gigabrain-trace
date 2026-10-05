"""Implementação de ContextualizerPort via chat completion da OpenAI.

Uma única chamada por documento (não uma por chunk — mais barato e evita
N chamadas em documentos grandes): manda o documento inteiro + todos os
chunks numerados, pede de volta uma frase de contexto por chunk em JSON.

Ver docs/decisoes/011 pro porquê disso existir: um chunk de tabela técnica
pode não mencionar o nome do produto/assunto do documento, e isso faz a
busca vetorial ignorá-lo quando a query cita esse nome.
"""

import json
import logging

from openai import AsyncOpenAI

from app.config import Settings
from app.domain.ports import ContextualizacaoResultado

logger = logging.getLogger(__name__)

# Cap generoso o bastante pra a maioria dos documentos de catálogo/spec
# caberem inteiros, sem deixar o prompt (e o custo/latência) crescer sem
# limite em documentos muito grandes. Não é "modelo/prompt" (parâmetro de
# tuning de negócio) — é uma trava técnica de custo, por isso fica no código.
_MAX_CHARS_DOCUMENTO = 12000


class OpenAIContextualizerAdapter:
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY é necessária pra contextualização de chunk "
                "(mesmo usando outro provedor como LLM principal do agente)."
            )
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_contextualizer_model
        # Template com {documento}/{chunks_numerados}/{n} — vem inteiro da
        # env (OPENAI_CONTEXTUALIZER_PROMPT), não hardcoded aqui: é parâmetro
        # de tuning, não decisão de código (ver instrução do usuário/README).
        self._prompt_template = settings.openai_contextualizer_prompt

    async def contextualizar_chunks(
        self, texto_completo: str, chunks: list[str]
    ) -> ContextualizacaoResultado:
        if not chunks:
            return ContextualizacaoResultado(contextos=[], metadados={})

        chunks_numerados = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(chunks))
        prompt = self._prompt_template.format(
            documento=texto_completo[:_MAX_CHARS_DOCUMENTO],
            chunks_numerados=chunks_numerados,
            n=len(chunks),
        )
        vazio = ContextualizacaoResultado(contextos=["" for _ in chunks], metadados={})

        try:
            resposta = await self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            dados = json.loads(resposta.choices[0].message.content)
            contextos = dados.get("contextos", [])
            metadados = dados.get("metadados", {})
        except Exception:
            logger.warning("Falha ao contextualizar chunks — seguindo sem contexto extra", exc_info=True)
            return vazio

        if len(contextos) != len(chunks):
            logger.warning(
                "Contextualizador devolveu %d contextos pra %d chunks — descartando",
                len(contextos),
                len(chunks),
            )
            return vazio
        if not isinstance(metadados, dict):
            metadados = {}
        return ContextualizacaoResultado(contextos=contextos, metadados=metadados)
