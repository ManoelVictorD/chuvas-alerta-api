"""Configuração por variável de ambiente (segredo nunca no código).

Fail-closed (auditoria 13/12, B5): produção é ``prod`` OU ``production``
(e qualquer ambiente que não seja ``dev`` explícito é tratado como não-dev).
Sem ``CHUVAS_API_KEY`` a escrita de webhook fica desligada (503) salvo
``CHUVAS_ENV=dev`` explícito com cliente em loopback — esquecer a variável
nunca expõe criar/apagar/testar webhook. Em ``prod``/``production`` sem
chave a API nem sobe — e chave fraca também não (auditoria 14/12,
importante 1): presença não basta, exige força mínima (comprimento,
variedade e entropia estimada), senão o rate limit vira a única defesa
contra força bruta numa chave adivinhável.
"""

from __future__ import annotations

import math
import os
from collections import Counter
from dataclasses import dataclass

from .core.fonte_inmet import URL_PADRAO

AMBIENTES_PRODUCAO = frozenset({"prod", "production"})

# Força mínima das chaves em produção (importante 1, 14/12). Gere com:
#   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
COMPRIMENTO_MINIMO_CHAVE = 32
ENTROPIA_MINIMA_BITS = 128.0
_CARACTERES_DISTINTOS_MINIMO = 12
_FRACOS_CONHECIDOS = (
    "changeme",
    "change-me",
    "placeholder",
    "troque",
    "senha",
    "password",
    "exemplo",
    "example",
    "teste",
    "test",
    "admin",
    "segredo",
    "secret",
)


def chave_forte(valor: str) -> bool:
    """Força mínima: >=32 caracteres, sem espaços (frase/placeholder não
    passa), >=12 caracteres distintos, entropia de Shannon estimada
    >=128 bits e sem marcador conhecido de valor fraco/placeholder."""
    if len(valor) < COMPRIMENTO_MINIMO_CHAVE:
        return False
    if any(c.isspace() for c in valor):
        return False
    minusculo = valor.lower()
    if any(fraco in minusculo for fraco in _FRACOS_CONHECIDOS):
        return False
    contagem = Counter(valor)
    if len(contagem) < _CARACTERES_DISTINTOS_MINIMO:
        return False
    entropia_por_caractere = -sum(
        (n / len(valor)) * math.log2(n / len(valor)) for n in contagem.values()
    )
    return entropia_por_caractere * len(valor) >= ENTROPIA_MINIMA_BITS


def _exigir_chave_forte(nome: str, valor: str) -> None:
    if not chave_forte(valor):
        raise RuntimeError(
            f"{nome} fraca demais para produção (fail-closed): exige pelo "
            f"menos {COMPRIMENTO_MINIMO_CHAVE} caracteres aleatórios, sem "
            'espaços. Gere com: python3 -c "import secrets; '
            'print(secrets.token_urlsafe(32))"'
        )


def _inteiro(nome: str, padrao: int, minimo: int, maximo: int) -> int:
    bruto = os.environ.get(nome, "").strip()
    if not bruto:
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise RuntimeError(
            f"{nome} precisa ser um inteiro (recebido: valor não numérico)."
        ) from None
    if not minimo <= valor <= maximo:
        raise RuntimeError(f"{nome} fora da faixa aceita ({minimo} a {maximo}).")
    return valor


def _booleano(nome: str, padrao: bool) -> bool:
    bruto = os.environ.get(nome, "").strip().lower()
    if not bruto:
        return padrao
    if bruto in ("true", "1", "sim"):
        return True
    if bruto in ("false", "0", "nao", "não"):
        return False
    raise RuntimeError(f"{nome} precisa ser true ou false.")


@dataclass(frozen=True)
class Config:
    ambiente: str = "dev"
    api_key: str = ""
    # Chave de cifra dos segredos de webhook em repouso (não é o segredo de
    # assinatura: cada assinatura tem o seu, devolvido uma vez e guardado
    # cifrado com esta chave; sem ela, uma chave efêmera por processo).
    webhook_secret: str = ""
    fonte_url: str = URL_PADRAO
    usar_fonte_real: bool = False
    rate_limit_por_minuto: int = 120
    max_body_bytes: int = 65536
    docs: bool = True
    # Despacho real do webhook: None = ligado fora de dev (em dev, ligar
    # explicitamente evita entrega acidental durante desenvolvimento).
    webhook_despacho: bool | None = None

    @property
    def producao(self) -> bool:
        return self.ambiente in AMBIENTES_PRODUCAO

    @property
    def dev(self) -> bool:
        return self.ambiente == "dev"

    @classmethod
    def do_ambiente(cls) -> Config:
        # Sem CHUVAS_ENV explícito: NÃO é dev (fail-closed, B5).
        ambiente = os.environ.get("CHUVAS_ENV", "").strip().lower() or "production"
        api_key = os.environ.get("CHUVAS_API_KEY", "").strip()
        if ambiente in AMBIENTES_PRODUCAO and not api_key:
            raise RuntimeError(
                "CHUVAS_ENV=prod/production exige CHUVAS_API_KEY (fail-closed: "
                "API pública sem chave não sobe)."
            )
        webhook_secret = os.environ.get("CHUVAS_WEBHOOK_SECRET", "").strip()
        if ambiente in AMBIENTES_PRODUCAO:
            _exigir_chave_forte("CHUVAS_API_KEY", api_key)
            if webhook_secret:
                _exigir_chave_forte("CHUVAS_WEBHOOK_SECRET", webhook_secret)
        return cls(
            ambiente=ambiente,
            api_key=api_key,
            webhook_secret=webhook_secret,
            fonte_url=os.environ.get("CHUVAS_FONTE_URL", URL_PADRAO).strip(),
            usar_fonte_real=_booleano("CHUVAS_FONTE_REAL", False),
            rate_limit_por_minuto=_inteiro("CHUVAS_RATE_LIMIT_PER_MINUTE", 120, 1, 100_000),
            max_body_bytes=_inteiro("CHUVAS_MAX_BODY_BYTES", 65536, 1024, 10_000_000),
            # /docs desligado por padrão fora de dev (B6); CHUVAS_DOCS força.
            docs=_booleano("CHUVAS_DOCS", ambiente == "dev"),
            webhook_despacho=(
                _booleano("CHUVAS_WEBHOOK_DESPACHO", False)
                if os.environ.get("CHUVAS_WEBHOOK_DESPACHO", "").strip()
                else None
            ),
        )
