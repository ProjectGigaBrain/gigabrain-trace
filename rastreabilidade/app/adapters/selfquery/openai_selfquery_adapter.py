"""Implementação de QueryAnalyzerPort via chat completion da OpenAI.

Self-query: separa uma pergunta em linguagem natural em (a) o que buscar
por similaridade semântica e (b) filtros estruturados sobre os metadados
genéricos que o ContextualizerPort extraiu no upload de cada documento
(ver docs/decisoes/013). O LLM só vê as chaves/valores de exemplo que
`metadados_disponiveis` mostra — nunca inventa campo que não existe nos
documentos deste projeto, porque o prompt deixa isso explícito.
"""

import json
import logging

from openai import AsyncOpenAI

from app.config import Settings
from app.domain.ports import QueryAnalisada

logger = logging.getLogger(__name__)


class OpenAISelfQueryAdapter:
    def __init__(self, settings: Settings) -> None:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY é necessária pro self-query.")
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)
        self._model = settings.openai_selfquery_model
        # Template com {query}/{metadados_disponiveis} — vem da env
        # (OPENAI_SELFQUERY_PROMPT), mesmo padrão do contextualizador.
        self._prompt_template = settings.openai_selfquery_prompt

    async def analisar_query(
        self, query: str, metadados_disponiveis: dict[str, list[str]]
    ) -> QueryAnalisada:
        sem_filtro = QueryAnalisada(busca_semantica=query, filtros={})

        if not metadados_disponiveis:
            # Nenhum documento deste projeto tem metadados ainda (upload
            # anterior à existência do self-query, ou contextualizador
            # falhou pra todos) — não tem o que filtrar.
            return sem_filtro

        prompt = self._prompt_template.format(
            query=query,
            metadados_disponiveis=json.dumps(metadados_disponiveis, ensure_ascii=False),
        )

        try:
            resposta = await self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
            )
            dados = json.loads(resposta.choices[0].message.content)
            busca_semantica = dados.get("busca_semantica") or query
            filtros = dados.get("filtros") or {}
        except Exception:
            logger.warning("Falha no self-query — seguindo sem filtro estruturado", exc_info=True)
            return sem_filtro

        if not isinstance(filtros, dict):
            filtros = {}
        # Só aceita filtro pra chave que de fato existe em metadados_disponiveis
        # — trava contra o LLM inventar campo (alucinação de schema).
        filtros_validos = {k: v for k, v in filtros.items() if k in metadados_disponiveis}
        return QueryAnalisada(busca_semantica=busca_semantica, filtros=filtros_validos)
