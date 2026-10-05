"""Helper compartilhado pelas 3 zonas do schema.

Todo timestamp do projeto é `timestamptz` (with time zone) — foi assim que
desenhamos desde o início do schema, e o código sempre grava
`datetime.now(timezone.utc)` (timezone-aware). O tipo `datetime` puro do
Python, sem `sa_column` explícito, faz o SQLModel criar a coluna como
TIMESTAMP WITHOUT TIME ZONE — incompatível com datetime timezone-aware
(asyncpg rejeita a mistura). `ts_field` fixa isso em um lugar só.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Column, DateTime
from sqlmodel import Field


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def ts_field(*, default_now: bool = False, nullable: bool = True, **kwargs: Any) -> Any:
    """Campo de timestamp com timezone.

    default_now=True   -> preenchido automaticamente na criação (criado_em, iniciado_em, ...)
    nullable=False      -> obrigatório (junto com default_now=True na prática)
    """
    return Field(
        default_factory=now_utc if default_now else None,
        sa_column=Column(DateTime(timezone=True), nullable=nullable),
        **kwargs,
    )
