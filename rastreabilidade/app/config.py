"""Configuração da aplicação.

Regra de ouro: nenhum valor sensível (senha, chave de API, connection string
com credencial) é escrito no código. Tudo entra via variável de ambiente —
localmente via `.env` (nunca commitado; veja .env.example), em produção via
o mecanismo de secrets da plataforma de deploy.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    # Postgres — construído a partir destes campos, nunca duplicado numa
    # DATABASE_URL solta. Isso evita o clássico bug de trocar a senha em um
    # lugar (POSTGRES_PASSWORD) e esquecer do outro.
    postgres_host: str = "postgres"  # nome do serviço no docker-compose; use
    # "localhost" só se estiver rodando a app fora do Docker.
    postgres_port: int = 5432
    postgres_user: str = "agentes"
    postgres_password: str
    postgres_db: str = "agentes_db"

    qdrant_url: str = "http://qdrant:6333"
    qdrant_api_key: str | None = None
    qdrant_docs_collection: str = "base_conhecimento"

    anthropic_api_key: str | None = None
    openai_api_key: str | None = None

    mem0_collection: str = "memoria_agente"
    mem0_embedding_model_dims: int = 1536
    # Sem default de propósito: nome de modelo é parâmetro de tuning, não
    # decisão de código — muda sem precisar mexer/reconstruir a imagem.
    # Cuidado ao trocar por um modelo "de raciocínio" (o1/o3/gpt-5-...): só
    # aceita temperature=1 e o Mem0 usa temperature=0.1 internamente pra
    # extração, então quebra.
    mem0_llm_model_openai: str
    mem0_llm_model_anthropic: str

    openai_embedding_model: str
    # Modelo (barato/rápido, não é o LLM de chat do agente) e prompt usados
    # só pra gerar o cabeçalho de contexto de cada chunk antes do embedding
    # (contextual retrieval) — ver docs/decisoes/011.
    openai_contextualizer_model: str
    openai_contextualizer_prompt: str

    # Reranking (segundo estágio de busca, depois da híbrida) — API hospedada
    # de propósito, não modelo local: zero footprint de memória a mais no
    # container. Conta grátis em jina.ai. Ver docs/decisoes/012.
    jina_api_key: str
    jina_reranker_model: str

    # Self-query: separa a pergunta em busca semântica + filtro estruturado
    # sobre os metadados genéricos extraídos no upload (mesma chamada do
    # contextualizador). Ver docs/decisoes/013.
    openai_selfquery_model: str
    openai_selfquery_prompt: str

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    """Settings é lido uma vez e cacheado — evita reprocessar o .env a cada request."""
    return Settings()
