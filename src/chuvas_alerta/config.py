"""Configuração por variável de ambiente (B5: segredo nunca no código)."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .core.fonte_inmet import URL_PADRAO


@dataclass(frozen=True)
class Config:
    ambiente: str = "dev"
    api_key: str = ""
    webhook_secret: str = ""
    fonte_url: str = URL_PADRAO
    usar_fonte_real: bool = False
    rate_limit_por_minuto: int = 120
    max_body_bytes: int = 65536
    docs: bool = True

    @classmethod
    def do_ambiente(cls) -> Config:
        ambiente = os.environ.get("CHUVAS_ENV", "dev").strip().lower()
        api_key = os.environ.get("CHUVAS_API_KEY", "").strip()
        if ambiente == "prod" and not api_key:
            raise RuntimeError(
                "CHUVAS_ENV=prod exige CHUVAS_API_KEY (fail-closed: API pública "
                "sem chave não sobe)."
            )
        return cls(
            ambiente=ambiente,
            api_key=api_key,
            webhook_secret=os.environ.get("CHUVAS_WEBHOOK_SECRET", "").strip(),
            fonte_url=os.environ.get("CHUVAS_FONTE_URL", URL_PADRAO).strip(),
            usar_fonte_real=os.environ.get("CHUVAS_FONTE_REAL", "false").strip().lower() == "true",
            rate_limit_por_minuto=int(os.environ.get("CHUVAS_RATE_LIMIT_PER_MINUTE", "120")),
            max_body_bytes=int(os.environ.get("CHUVAS_MAX_BODY_BYTES", "65536")),
            docs=os.environ.get("CHUVAS_DOCS", "true").strip().lower() == "true",
        )
